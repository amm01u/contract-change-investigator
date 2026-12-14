"""Collect a reusable ten-award USAspending pilot and archive each response."""

import hashlib
import json
import re
import time
from datetime import UTC, date, datetime, timedelta
from email.utils import parsedate_to_datetime
from decimal import Decimal
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
BASE = "https://api.usaspending.gov"
COHORT = ROOT / "config" / "nasa_fy2025_pilot.json"
NASA = "National Aeronautics and Space Administration"
START, END = "2024-10-01", "2025-09-30"
CODES = ["A", "B", "C", "D"]
SIZE = 10
TIMEOUT = 20
ATTEMPTS = 3
MAX_INLINE_WAIT = 60
PAGE_LIMIT = 100
SEARCH = "/api/v2/search/spending_by_award/"
TRANSACTIONS = "/api/v2/transactions/"
SELECTION = "First 10 distinct generated IDs in API Award ID ascending order"
FILTERS = {
    "award_type_codes": CODES,
    "agencies": [{"type": "awarding", "tier": "toptier", "name": NASA}],
    "time_period": [{"start_date": START, "end_date": END, "date_type": "new_awards_only"}],
}
FIELDS = [
    "Award ID", "generated_internal_id", "Awarding Agency", "Base Obligation Date",
    "Recipient Name", "Recipient UEI", "Award Amount", "Start Date", "End Date",
    "Description", "Contract Award Type",
]


class PilotError(Exception):
    pass


class RequestFailed(PilotError):
    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


class CollectionStopped(PilotError):
    """A failure that must propagate past per-award error handling."""


class NoRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None  # urllib raises HTTPError without opening the target


_OPENER = build_opener(NoRedirects())


def urlopen(request, timeout):
    parts = urlsplit(request.full_url)
    if parts.scheme != "https" or parts.netloc.lower() not in {
        "api.usaspending.gov", "api.usaspending.gov:443"
    }:
        raise CollectionStopped("Blocked request outside the USAspending HTTPS origin")
    return _OPENER.open(request, timeout=timeout)


def utc_now():
    return datetime.now(UTC)


def retry_deadline(value, received):
    value = (value or "").strip()
    if re.fullmatch(r"[0-9]+", value):
        try:
            return received + timedelta(seconds=int(value))
        except (OverflowError, ValueError):
            # Never turn an unrepresentably long delay into a short retry.
            return datetime.max.replace(tzinfo=UTC)
    try:
        deadline = parsedate_to_datetime(value)
        if deadline.tzinfo is None:  # legacy HTTP asctime format
            deadline = deadline.replace(tzinfo=UTC)
        return deadline.astimezone(UTC)
    except (ValueError, TypeError, OverflowError):
        return None


def check_resume(manifest):
    if "resume_after" in manifest:
        deadline = datetime.fromisoformat(manifest["resume_after"])
        if deadline.tzinfo is None or deadline > utc_now():
            raise CollectionStopped(f"Collection paused until {deadline.isoformat()}")


def check_saved_cooldowns():
    """A fresh command must also honor pauses recorded by earlier runs."""
    for family in ("nasa_cohort", "nasa_pilot"):
        for path in (ROOT / "data" / "raw" / family).glob("*/manifest.json"):
            check_resume(json.loads(path.read_bytes()))


def now():
    return datetime.now(UTC).isoformat()


def write_json(path, data, mode="w"):
    with path.open(mode, encoding="utf-8") as stream:
        json.dump(data, stream, indent=2)
        stream.write("\n")


def require(condition, message):
    if not condition:
        raise PilotError(message)


def award_id_valid(value):
    return isinstance(value, str) and re.fullmatch(r"CONT_AWD_[A-Za-z0-9_.-]+", value)


def parse_date(value):
    require(isinstance(value, str), f"Expected date string, got {value!r}")
    try:
        parsed = date.fromisoformat(value)
    except ValueError as error:
        raise PilotError(f"Invalid date: {value!r}") from error
    require(parsed.isoformat() == value, f"Expected YYYY-MM-DD, got {value!r}")
    return value


class Run:
    transaction_limit = 10

    def __init__(self, family="nasa_pilot", cohort_version="nasa-fy2025-pilot-v1"):
        run_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ-") + uuid4().hex[:12]
        self.folder = ROOT / "data" / "raw" / family / run_id
        self.folder.mkdir(parents=True)
        self.last_request = float("-inf")
        self.manifest = {
            "run_id": run_id, "started_at": now(), "ended_at": None,
            "status": "incomplete", "cohort_version": cohort_version,
            "collector_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            "request_policy": {"minimum_interval_seconds": 1, "max_attempts": ATTEMPTS,
                               "socket_timeout_seconds": TIMEOUT},
            "selected_award_ids": [], "discovery": {"pages": 0, "records": 0},
            "awards": {}, "requests": [], "failures": [],
        }
        self.save()

    def save(self):
        temporary = self.folder / "manifest.tmp"
        write_json(temporary, self.manifest)
        temporary.replace(self.folder / "manifest.json")

    def archive(self, event, name, raw):
        try:
            data = json.loads(raw, parse_float=Decimal)
        except (ValueError, UnicodeError):
            data = None
        suffix = "json" if data is not None else "body"
        path = self.folder / f"{name}.{suffix}"
        event.update(file=str(path.relative_to(self.folder)),
                     sha256=hashlib.sha256(raw).hexdigest())
        if isinstance(data, dict):
            results = data.get("results")
            shape = []
            if isinstance(results, list):
                shape = sorted({tuple(sorted(row)) for row in results if isinstance(row, dict)})
            event["field_signature_sha256"] = hashlib.sha256(
                json.dumps([sorted(data), shape]).encode()
            ).hexdigest()
            if isinstance(results, list):
                event["records"] = len(results)
        self.persist_response(path, raw)
        return data

    def persist_response(self, path, raw):
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as stream:
            stream.write(raw)

    def wait_for_request(self, delay):
        remaining = 1 - (time.monotonic() - self.last_request)
        deadline = self.manifest.get("resume_after")
        if deadline:
            until = datetime.fromisoformat(deadline)
            cooldown = (until - utc_now()).total_seconds()
            if cooldown > MAX_INLINE_WAIT:
                raise CollectionStopped(f"Collection paused until {deadline}")
            remaining = max(remaining, cooldown)
        time.sleep(max(delay, remaining, 0))
        if deadline:
            check_resume(self.manifest)
            del self.manifest["resume_after"]
        self.last_request = time.monotonic()

    def request(self, endpoint, name, payload=None):
        method = "GET" if payload is None else "POST"
        request = Request(
            BASE + endpoint, method=method,
            data=None if payload is None else json.dumps(payload).encode(),
            headers={"Accept": "application/json", "Content-Type": "application/json",
                     "User-Agent": "contract-change-investigator/nasa-pilot"},
        )
        delay = 0
        for attempt in range(1, ATTEMPTS + 1):
            self.wait_for_request(delay)
            event = {"started_at": now(), "method": method, "endpoint": endpoint,
                     "parameters": payload, "attempt": attempt, "name": name}
            self.manifest["requests"].append(event)
            self.save()
            path = f"{name}-attempt-{attempt}"
            try:
                with urlopen(request, timeout=TIMEOUT) as response:
                    event["http_status"] = response.status
                    data = self.archive(event, path, response.read())
                require(isinstance(data, dict), f"Expected JSON object from {endpoint}")
                return data
            except HTTPError as error:
                with error:
                    event["http_status"] = error.code
                    event["error"] = str(error)
                    received = utc_now()
                    deadline = retry_deadline(error.headers.get("Retry-After"), received)
                    if deadline and deadline > received:
                        event["retry_after"] = self.manifest["resume_after"] = deadline.isoformat()
                        self.save()  # durable even if reading the error body is interrupted
                    if 300 <= error.code < 400:
                        event["error"] = f"Blocked HTTP redirect ({error.code})"
                        raise CollectionStopped(event["error"]) from error
                    if deadline and deadline - received > timedelta(seconds=MAX_INLINE_WAIT):
                        raise CollectionStopped(f"Collection paused until {deadline.isoformat()}") from error
                    self.archive(event, path, error.read())
                if error.code not in {408, 429, 500, 502, 503, 504}:
                    raise RequestFailed(str(error), error.code) from error
                delay = 2 ** (attempt - 1)
            except (URLError, TimeoutError, ConnectionError) as error:
                event["error"] = str(error)
                delay = 2 ** (attempt - 1)
            except PilotError as error:
                event["error"] = str(error)
                raise
            finally:
                event["ended_at"] = now()
                self.save()
        raise RequestFailed(f"{method} {endpoint} after {ATTEMPTS} attempts: {event['error']}",
                            event.get("http_status"))


def page_data(data, page):
    rows = data.get("results")
    metadata = data.get("page_metadata")
    require(isinstance(rows, list) and all(isinstance(row, dict) for row in rows),
            "Expected an array of result objects")
    require(isinstance(metadata, dict) and metadata.get("page") == page
            and type(metadata.get("hasNext")) is bool, f"Invalid page metadata for page {page}")
    require(rows or not metadata["hasNext"], f"Empty page {page} claims more results")
    return rows, metadata


def discover(run):
    ids = {}
    cursor = {}
    page = 1
    progress = run.manifest["discovery"]
    while len(ids) < SIZE:
        payload = {"filters": FILTERS, "fields": FIELDS, "subawards": False,
                   "sort": "Award ID", "order": "asc", "limit": SIZE, "page": page, **cursor}
        data = run.request(SEARCH, f"discovery/page-{page:04}", payload)
        rows, metadata = page_data(data, page)
        progress.update(pages=page, records=progress["records"] + len(rows),
                        api_has_next=metadata["hasNext"])
        for row in rows:
            award_id = row.get("generated_internal_id")
            require(award_id_valid(award_id), f"Invalid generated award ID: {award_id!r}")
            require(row.get("Award ID") and row.get("Awarding Agency") == NASA,
                    f"Missing award number or unexpected awarding agency for {award_id}")
            base_date = parse_date(row.get("Base Obligation Date"))
            require(START <= base_date <= END, f"Base obligation date outside FY2025 for {award_id}")
            ids.setdefault(award_id, None)
        run.save()
        if not metadata["hasNext"] or len(ids) >= SIZE:
            break
        require(page < PAGE_LIMIT, "Discovery exceeded the pilot page limit")
        cursor = {k: metadata[k] for k in ("last_record_unique_id", "last_record_sort_value")
                  if metadata.get(k) is not None}
        page += 1
    return list(ids)[:SIZE]


def load_or_freeze_cohort(run):
    if not COHORT.exists():
        ids = discover(run)
        require(len(ids) == SIZE, f"Expected {SIZE} distinct contracts, found {len(ids)}")
        COHORT.parent.mkdir(exist_ok=True)
        write_json(COHORT, {"version": run.manifest["cohort_version"], "method": SELECTION,
                            "discovery_run_id": run.manifest["run_id"], "filters": FILTERS,
                            "selected_award_ids": ids}, mode="x")
    cohort = json.loads(COHORT.read_bytes())
    ids = cohort["selected_award_ids"]
    require(cohort["version"] == run.manifest["cohort_version"]
            and cohort["filters"] == FILTERS and cohort["method"] == SELECTION
            and isinstance(ids, list) and len(ids) == SIZE
            and all(award_id_valid(item) for item in ids) and len(set(ids)) == SIZE,
            "Saved cohort does not match the pilot criteria")
    return ids


def transaction_history(run, award_id, folder, stats):
    seen = set()
    page = 1
    while True:
        payload = {"award_id": award_id, "page": page, "limit": run.transaction_limit,
                   "sort": "action_date", "order": "asc"}
        data = run.request(TRANSACTIONS, f"{folder}/page-{page:04}", payload)
        rows, metadata = page_data(data, page)
        stats["pages"] += 1
        stats["records"] += len(rows)
        for row in rows:
            required = {"id", "type", "action_date", "action_type", "action_type_description",
                        "modification_number", "description", "federal_action_obligation"}
            require(required <= row.keys(), f"Missing transaction fields: {sorted(required - row.keys())}")
            tx_id = row["id"]
            require(isinstance(tx_id, str) and tx_id.strip() and tx_id not in seen,
                    f"Missing or duplicate transaction ID: {tx_id!r}")
            require(row["type"] in CODES, f"Unexpected transaction award type for {tx_id}")
            seen.add(tx_id)
            action_date = parse_date(row["action_date"])
            amount = row["federal_action_obligation"]
            require(type(amount) in (int, Decimal) and Decimal(amount).is_finite(),
                    f"Invalid signed obligation for {tx_id}: {amount!r}")
            sign = "positive" if amount > 0 else "negative" if amount < 0 else "zero"
            stats["sign_counts"][sign] += 1
            stats["outside_fy2025"] += int(not START <= action_date <= END)
        if not metadata["hasNext"]:
            require(metadata.get("next") is None, f"Terminal page {page} advertised a next page")
            stats["pagination_completed"] = True
            return
        require(metadata.get("next") == page + 1, f"Invalid next page after page {page}")
        page += 1
        run.save()


def collect_award(run, award_id, stats):
    encoded = quote(award_id, safe="")
    folder = f"awards/{encoded}"
    detail = run.request(f"/api/v2/awards/{encoded}/", f"{folder}/detail")
    agency = detail.get("awarding_agency") or {}
    top_tier = agency.get("toptier_agency") or {}
    require(detail.get("generated_unique_award_id") == award_id
            and detail.get("category") == "contract" and detail.get("piid")
            and detail.get("type") in CODES and top_tier.get("name") == NASA
            and {"recipient", "description", "total_obligation", "date_signed"} <= detail.keys(),
            f"Award detail fields or scope failed validation for {award_id}")
    stats["details_verified"] = True
    for observation in (1, 2):
        attempt = {"pages": 0, "records": 0, "pagination_completed": False,
                   "sign_counts": dict.fromkeys(("positive", "zero", "negative"), 0),
                   "outside_fy2025": 0}
        stats["observations"].append(attempt)
        prefix = f"{folder}/history-{observation}"
        transaction_history(run, award_id, prefix, attempt)
        try:
            count = run.request(f"/api/v2/awards/count/transaction/{encoded}/",
                                f"{prefix}/count").get("transactions")
        except RequestFailed as error:
            attempt.update(count_check="unavailable", count_error=str(error))
            if error.status in {404, 501}:
                return
            raise
        require(type(count) is int and count >= 0, f"Invalid transaction count for {award_id}")
        matches = count == attempt["records"]
        attempt.update(api_count=count, count_check="matched" if matches else "mismatch",
                       count_difference=attempt["records"] - count)
        run.save()
        if matches:
            return
    raise PilotError(f"Count mismatch for {award_id}: downloaded {attempt['records']}, API returned {count}")


def main():
    try:
        check_saved_cooldowns()
    except (PilotError, OSError, ValueError, TypeError) as error:
        raise SystemExit(str(error)) from error
    run = Run()
    manifest = run.manifest
    print(f"Run manifest: {run.folder.relative_to(ROOT) / 'manifest.json'}", flush=True)
    try:
        ids = load_or_freeze_cohort(run)
        manifest["selected_award_ids"] = ids
        manifest["cohort_file"] = str(COHORT.relative_to(ROOT))
        manifest["cohort_sha256"] = hashlib.sha256(COHORT.read_bytes()).hexdigest()
        manifest["awards"] = {item: {"status": "incomplete", "observations": []} for item in ids}
        run.save()
        for award_id, stats in manifest["awards"].items():
            try:
                collect_award(run, award_id, stats)
            except CollectionStopped:
                raise
            except (PilotError, OSError) as error:
                manifest["failures"].append({"award_id": award_id, "error": str(error)})
            else:
                count_check = stats["observations"][-1]["count_check"]
                stats["status"] = "complete" if count_check == "matched" else "complete_count_unavailable"
            run.save()
        if not manifest["failures"]:
            checked = all(stats["status"] == "complete" for stats in manifest["awards"].values())
            manifest["status"] = "complete" if checked else "complete_count_unavailable"
    except (PilotError, OSError, ValueError, KeyError, TypeError, KeyboardInterrupt) as error:
        manifest["failures"].append({"error": str(error) or type(error).__name__})
    finally:
        manifest["ended_at"] = now()
        run.save()
    print(f"Pilot status: {manifest['status']}. Selected awards: {len(manifest['selected_award_ids'])}.")
    for failure in manifest["failures"]:
        print(failure["error"])
    return int(manifest["status"] == "incomplete")


if __name__ == "__main__":
    raise SystemExit(main())
