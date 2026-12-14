"""Freeze the NASA FY2025 cohort and collect resumable baseline and refresh runs."""

import argparse
import fcntl
import hashlib
import json
import re
import time
from collections import Counter
from decimal import Decimal
from pathlib import Path

from . import nasa_pilot as pilot

FAMILY = "nasa_cohort"
VERSION = "nasa-fy2025-v1"
COHORT_PATH = Path("config/nasa_fy2025_v1.json")
SELECTION = "Deduplicate by generated award ID, sort IDs lexically, and take up to 200"
CURSOR_KEYS = ("last_record_unique_id", "last_record_sort_value")
SEARCH_LIMIT = 100
# The public API uses a cursor to continue beyond its offset window.
SEARCH_OFFSET_WINDOW = 50_000
ERRORS = (pilot.PilotError, OSError, ValueError, KeyError, TypeError)


def run_directory():
    return pilot.ROOT / "data" / "raw" / FAMILY


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_json(path):
    return json.loads(path.read_bytes(), parse_float=Decimal)


def source_versions():
    return {"nasa_cohort.py": digest(Path(__file__)),
            "nasa_pilot.py": digest(Path(pilot.__file__))}


class CohortRun(pilot.Run):
    transaction_limit = 100

    def __init__(self, kind, resume_id=None, cohort_sha256=None):
        if resume_id is None:
            super().__init__(FAMILY, VERSION)
            self.manifest.update(kind=kind, collector_files=source_versions(), sessions=[])
            if cohort_sha256 is not None:
                self.manifest["cohort_sha256"] = cohort_sha256
        else:
            pilot.require(re.fullmatch(r"[0-9]{8}T[0-9]{6}Z-[a-f0-9]{12}", resume_id),
                          "Invalid run ID")
            self.folder = run_directory() / resume_id
            self.manifest = read_json(self.folder / "manifest.json")
            pilot.require(self.manifest["run_id"] == resume_id
                          and self.manifest["cohort_version"] == VERSION
                          and self.manifest["status"] == "incomplete",
                          "Only an incomplete run for this cohort can be resumed")
            pilot.check_resume(self.manifest)
            self.last_request = time.monotonic()

        self.cached = {}
        for event in self.manifest["requests"]:
            if "file" not in event:
                continue
            path = self.folder / event["file"]
            staged = path.with_suffix(".pending")
            if not path.exists() and staged.exists() and digest(staged) == event["sha256"]:
                staged.replace(path)
            if not path.exists():
                # An interrupted disk write may leave only a partial response.
                event["error"] = "Response archive was interrupted"
                continue
            pilot.require(digest(path) == event["sha256"], f"Saved response hash changed: {path}")
            if event.get("http_status") == 200 and "field_signature_sha256" in event and "error" not in event:
                logical_name = event["name"].split("/requests/", 1)[1]
                pilot.require(logical_name not in self.cached, f"Duplicate checkpoint: {logical_name}")
                self.cached[logical_name] = event

        self.session = len(self.manifest["sessions"]) + 1
        self.manifest["sessions"].append({"number": self.session, "started_at": pilot.now(),
                                          "ended_at": None, "collector_files": source_versions()})
        self.manifest["ended_at"] = None
        self.save()

    def persist_response(self, path, raw):
        staged = path.with_suffix(".pending")
        super().persist_response(staged, raw)
        # Journal the hash before publishing, so a crash can recover the staged file.
        self.save()
        staged.replace(path)

    def request(self, endpoint, name, payload=None):
        event = self.cached.get(name)
        if event is not None:
            pilot.require(event["endpoint"] == endpoint and event["parameters"] == payload,
                          f"Saved request parameters differ for {name}")
            return read_json(self.folder / event["file"])
        return super().request(endpoint, f"session-{self.session:03}/requests/{name}", payload)


def discover(run):
    candidates = {}
    seen_pages = set()
    seen_cursors = set()
    cursor = {}
    page = 1
    rows_seen = 0
    while True:
        payload = {"filters": pilot.FILTERS, "fields": pilot.FIELDS + ["NAICS", "PSC"],
                   "subawards": False, "sort": "Award ID", "order": "asc",
                   "page": page, "limit": SEARCH_LIMIT, **cursor}
        try:
            result = run.request(pilot.SEARCH, f"discovery/page-{page:06}", payload)
        except pilot.RequestFailed as error:
            if error.status in {400, 422}:
                raise pilot.PilotError(f"Discovery page {page} rejected. Check API pagination and result limits: {error}") from error
            raise
        rows, metadata = pilot.page_data(result, page)
        pilot.require(page == 1 or rows, f"Discovery page {page} was empty after hasNext")
        page_ids = []
        for row in rows:
            award_id = row.get("generated_internal_id")
            pilot.require(pilot.award_id_valid(award_id) and row.get("Award ID")
                          and row.get("Awarding Agency") == pilot.NASA,
                          f"Invalid NASA award result on page {page}")
            base_date = pilot.parse_date(row.get("Base Obligation Date"))
            pilot.require(pilot.START <= base_date <= pilot.END,
                          f"Base obligation date outside FY2025 for {award_id}")
            page_ids.append(award_id)
            candidates.setdefault(award_id, row)
        page_key = tuple(page_ids)
        pilot.require(page_key not in seen_pages, f"Discovery repeated the same results on page {page}")
        seen_pages.add(page_key)
        rows_seen += len(rows)
        has_next = metadata["hasNext"]
        offset = (page - 1) * SEARCH_LIMIT
        run.manifest["discovery"] = {
            "pages": page, "records": rows_seen, "distinct_candidates_seen": len(candidates),
            "api_has_next": has_next, "used_cursor": bool(cursor),
            "crossed_offset_window": offset >= SEARCH_OFFSET_WINDOW,
            "pagination_completed": False,
        }
        run.save()

        # A cursor-based terminal response can contain exactly one full page.
        if not has_next:
            pilot.require(cursor or rows_seen < SEARCH_OFFSET_WINDOW,
                          "Discovery terminated at the offset window without a cursor")
            run.manifest["discovery"]["pagination_completed"] = True
            run.save()
            return candidates

        cursor = {key: metadata.get(key) for key in CURSOR_KEYS}
        cursor_key = tuple(cursor.values())
        pilot.require(type(cursor_key[0]) is int and isinstance(cursor_key[1], str)
                      and cursor_key[1] not in {"", "None"},
                      f"Missing search cursor after page {page}; candidate list may be truncated")
        pilot.require(cursor_key not in seen_cursors,
                      f"Search cursor repeated after page {page}; candidate list may be truncated")
        seen_cursors.add(cursor_key)
        page += 1


def freeze_or_read_cohort(run):
    path = pilot.ROOT / COHORT_PATH
    if not path.exists():
        pilot.require(run.manifest["kind"] == "baseline", "Collect a baseline before refreshing")
        candidates = discover(run)
        sorted_ids = sorted(candidates)
        cohort = {
            "version": VERSION, "selection_method": SELECTION,
            "duplicate_policy": "Keep metadata from the first observation of a generated ID",
            "discovery_run_id": run.manifest["run_id"],
            "discovery": run.manifest["discovery"], "frozen_at": pilot.now(),
            "filters": pilot.FILTERS, "candidate_count": len(sorted_ids),
            "selected_count": min(len(sorted_ids), 200),
            "selected_award_ids": sorted_ids[:200],
            "candidates": [candidates[key] for key in sorted_ids],
        }
        path.parent.mkdir(exist_ok=True)
        temporary = run.folder / "cohort.tmp"
        # Raw JSON keeps numeric types. Decimal metadata in the catalog uses exact strings.
        temporary.write_text(json.dumps(cohort, indent=2, default=str) + "\n", encoding="utf-8")
        temporary.replace(path)

    cohort = read_json(path)
    ids = [row["generated_internal_id"] for row in cohort["candidates"]]
    selected = cohort["selected_award_ids"]
    pilot.require(cohort["version"] == VERSION and cohort["filters"] == pilot.FILTERS
                  and cohort["selection_method"] == SELECTION
                  and cohort["discovery"]["pagination_completed"]
                  and all(pilot.award_id_valid(award_id) for award_id in ids)
                  and ids == sorted(set(ids))
                  and len(ids) == cohort["candidate_count"]
                  and selected == ids[:200] and len(selected) == cohort["selected_count"],
                  "Frozen candidate and selection metadata are inconsistent")
    current_hash = digest(path)
    pilot.require(run.manifest.get("cohort_sha256", current_hash) == current_hash,
                  "The frozen cohort changed since this run started")
    run.manifest.update(candidate_count=len(ids), selected_award_ids=selected,
                        cohort_file=str(COHORT_PATH), cohort_sha256=current_hash)
    return selected


class AwardRequests:
    """Keep rejected collections archived while exposing one active pass per award."""

    def __init__(self, run, collection_pass):
        self.run = run
        self.prefix = f"collection-{collection_pass:03}/"
        self.transaction_limit = run.transaction_limit

    def request(self, endpoint, name, payload=None):
        return self.run.request(endpoint, self.prefix + name, payload)

    def save(self):
        self.run.save()


def collect(run, selected):
    awards = run.manifest["awards"]
    for award_id in selected:
        awards.setdefault(award_id, {"status": "incomplete", "passes": []})
    run.save()
    for number, award_id in enumerate(selected, 1):
        award = awards[award_id]
        if award["status"] == "complete":
            continue
        passes = award["passes"]
        if not passes or passes[-1]["status"] == "failed":
            passes.append({"status": "in_progress", "observations": []})
        current = passes[-1]
        # Replay checkpointed responses to rebuild validation state without counting a row twice.
        current.update(observations=[], details_verified=False)
        run.save()
        try:
            pilot.collect_award(AwardRequests(run, len(passes)), award_id, current)
            pilot.require(current["observations"][-1]["count_check"] == "matched",
                          f"Transaction count unavailable for {award_id}")
        except ERRORS as error:
            current.update(status="failed", error=str(error))
            run.manifest["failures"].append({"award_id": award_id, "session": run.session,
                                             "collection_pass": len(passes), "error": str(error)})
            run.save()
            if isinstance(error, pilot.CollectionStopped):
                raise
            if isinstance(error, pilot.RequestFailed) and error.status is None:
                # A network outage would otherwise burn retries for every remaining award.
                raise
        else:
            current["status"] = award["status"] = "complete"
            award["accepted_pass"] = len(passes)
            award["accepted_observation"] = len(current["observations"])
            run.save()
        if number % 10 == 0 or number == len(selected):
            print(f"Checked {number}/{len(selected)} cohort positions.", flush=True)


def summarize(manifest):
    awards = manifest["awards"]
    totals = Counter({"pages": 0, "records": 0, "positive": 0, "zero": 0, "negative": 0})
    unresolved = []
    for award_id, award in awards.items():
        if award["status"] == "complete":
            accepted = award["passes"][award["accepted_pass"] - 1]
            observation = accepted["observations"][award["accepted_observation"] - 1]
            totals.update(pages=observation["pages"], records=observation["records"])
            totals.update(observation["sign_counts"])
        else:
            unresolved.append(award_id)
    requests = manifest["requests"]
    return {
        "eligible_candidates": manifest.get("candidate_count"),
        "selected_contracts": len(manifest["selected_award_ids"]),
        "complete_awards": len(awards) - len(unresolved),
        "transaction_pages": totals["pages"], "transactions": totals["records"],
        "positive": totals["positive"], "zero": totals["zero"], "negative": totals["negative"],
        "request_attempts": len(requests),
        "failed_or_interrupted_requests": sum(
            e.get("http_status") != 200 or not e.get("file", "").endswith(".json") or "error" in e
            for e in requests
        ),
        "http_retry_attempts": sum(e["attempt"] > 1 for e in requests),
        "unresolved_discovery": "candidate_count" not in manifest,
        "unresolved_awards": unresolved,
    }


def execute(run):
    manifest = run.manifest
    print(f"Run manifest: {run.folder.relative_to(pilot.ROOT) / 'manifest.json'}", flush=True)
    try:
        selected = freeze_or_read_cohort(run)
        print(f"Eligible candidates: {manifest['candidate_count']}. Selected: {len(selected)}.", flush=True)
        collect(run, selected)
        if all(award["status"] == "complete" for award in manifest["awards"].values()):
            manifest["status"] = "complete"
    except (KeyboardInterrupt, *ERRORS) as error:
        message = str(error) or type(error).__name__
        manifest["failures"].append({"session": run.session, "error": message})
        print(message)
    finally:
        ended_at = pilot.now()
        manifest["sessions"][-1]["ended_at"] = ended_at
        manifest["ended_at"] = ended_at
        manifest["summary"] = summarize(manifest)
        run.save()
    print(f"Run status: {manifest['status']}")
    print(json.dumps(manifest["summary"], indent=2))
    return int(manifest["status"] != "complete")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("baseline", help="freeze the cohort and start its baseline")
    commands.add_parser("refresh", help="start a new run using the frozen cohort")
    resume = commands.add_parser("resume", help="continue an incomplete run")
    resume.add_argument("run_id")
    args = parser.parse_args()
    folder = run_directory()
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / ".collector.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            parser.exit(1, "A NASA cohort collector is already running.\n")
        try:
            pilot.check_saved_cooldowns()
            if args.command == "resume":
                return execute(CohortRun(None, args.run_id))
            baselines = [manifest for path in folder.glob("*/manifest.json")
                         if (manifest := read_json(path)).get("kind") == "baseline"]
            if args.command == "baseline" and baselines:
                pilot.require(False, f"Baseline already exists: {baselines[0]['run_id']}. "
                              "Use resume for an incomplete run.")
            if args.command == "refresh":
                baseline = next((m for m in baselines if m["status"] == "complete"), None)
                pilot.require(baseline is not None, "A complete baseline is required before refreshing")
                return execute(CohortRun("refresh", cohort_sha256=baseline["cohort_sha256"]))
            return execute(CohortRun("baseline"))
        except ERRORS as error:
            parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    raise SystemExit(main())
