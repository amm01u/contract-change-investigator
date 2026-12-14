"""Run one local Dagster materialization with no daemon, schedules or retries."""
import argparse
from contextlib import contextmanager
from datetime import date
import fcntl
import json
import os
from pathlib import Path
import re
import subprocess
import sys

import dagster as dg
import duckdb

from src.ingestion import nasa_cohort as cohort, nasa_pilot as pilot
from src.warehouse import compare, load_baseline as baseline

HOME = pilot.ROOT / ".local" / "pipeline"
PROJECT = pilot.ROOT / "dbt"
RUN_ID = r"[0-9]{8}T[0-9]{6}Z-[a-f0-9]{12}"


def save(path, value):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, indent=2, default=str) + "\n")
    temporary.replace(path)


@contextmanager
def exclusive(path):
    with path.open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise RuntimeError(f"Another writer holds {path}") from error
        yield


def check_selection(options):
    if options.cohort != cohort.VERSION:
        raise ValueError(f"Incompatible cohort. Expected {cohort.VERSION}")
    if options.metric != compare.METRIC:
        raise ValueError(f"Incompatible metric. Expected {compare.METRIC}")
    if not re.fullmatch(r"\d{4}-\d{2}", options.month):
        raise ValueError("Expected one YYYY-MM reporting month")
    date.fromisoformat(options.month + "-01")
    for key in (options.old, options.new, options.resume):
        if key and not re.fullmatch(RUN_ID, key):
            raise ValueError(f"Invalid source run ID {key}")


def collect(options, record):
    check_selection(options)
    _, base = baseline.find_baseline()
    expected = base["cohort_sha256"]
    old = cohort.read_json(cohort.run_directory() / options.old / "manifest.json")
    compare.validate(old, expected)
    if options.new:
        return options.new, expected
    # Mirror the collector CLI's critical section, including its startup guard.
    with exclusive(cohort.run_directory() / ".collector.lock"):
        pilot.check_saved_cooldowns()
        if cohort.digest(pilot.ROOT / cohort.COHORT_PATH) != expected:
            raise ValueError("Frozen cohort hash changed")
        if options.resume:
            previous = cohort.read_json(cohort.run_directory() / options.resume / "manifest.json")
            if previous.get("kind") != "refresh" or previous.get("cohort_sha256") != expected:
                raise ValueError("Resume requires a refresh of the original frozen cohort")
            run = cohort.CohortRun(None, options.resume)
        else:
            run = cohort.CohortRun("refresh", cohort_sha256=expected)
        key = run.manifest["run_id"]
        record(new_run=key)
        if cohort.execute(run):
            record(resume_after=run.manifest.get("resume_after"))
            raise RuntimeError(f"Incomplete collection {key}: {run.manifest['failures'][-1:]}")
        return key, expected


def validate(key, expected):
    folder = cohort.run_directory() / key
    manifest = cohort.read_json(folder / "manifest.json")
    compare.validate(manifest, expected)
    for event in manifest["requests"]:
        if "file" in event:
            path = (folder / event["file"]).resolve()
            if not path.is_relative_to(folder) or cohort.digest(path) != event["sha256"]:
                raise ValueError(f"Invalid response archive {path}")
        elif event.get("http_status") == 200 and "error" not in event:
            raise ValueError("Successful response missing its archive")
    return compare.read_run(key, expected)


def build(folder, database):
    profile = {"contract_change_investigator": {"target": "warehouse", "outputs": {
        "warehouse": {"type": "duckdb", "path": str(database), "schema": "main", "threads": 1}
    }}}
    # JSON is valid YAML. A private profile keeps dbt away from Milestone 4.
    (folder / "profiles.yml").write_text(json.dumps(profile))
    log = folder / "build.log"
    command = [str(Path(sys.executable).with_name("dbt")), "build", "--project-dir", str(PROJECT),
               "--profiles-dir", str(folder), "--target", "warehouse", "--exclude", "smoke_check",
               "--target-path", str(folder / "target"), "--log-path", str(folder / "logs")]
    with log.open("w") as output:
        result = subprocess.run(command, cwd=folder, stdout=output, stderr=subprocess.STDOUT,
                                env={**os.environ, "DBT_SEND_ANONYMOUS_USAGE_STATS": "false"})
    if result.returncode:
        raise RuntimeError(f"dbt build failed. See {log}")
    results = json.loads((folder / "target/run_results.json").read_text())["results"]
    counts = {kind: sum(r["unique_id"].startswith(kind + ".") for r in results)
              for kind in ("model", "test")}
    if min(counts.values()) < 12 or any(r["status"] not in ("pass", "success") for r in results):
        raise RuntimeError(f"Incomplete or unsuccessful dbt checks. See {log}")
    return counts


def run_pipeline(options, home=HOME):
    home = home.resolve()
    home.mkdir(parents=True, exist_ok=True)
    with exclusive(home / "writer.lock"):
        return materialize(options, home)


def materialize(options, home):
    state = dict(vars(options), old_run=options.old, new_run=options.new or options.resume,
                 stages={}, started_at=pilot.now())
    folders = {}
    snapshots = {}
    outputs = {}

    def record(**values):
        state.update(values)
        save(work / "execution.json", state)

    def stage(name, previous=None):
        state["stages"][name] = {"status": "pending"}

        def decorate(action):
            @dg.asset(name=name, deps=[previous] if previous else [], retry_policy=dg.RetryPolicy(max_retries=0))
            def asset(context):
                nonlocal work
                if work is None:
                    work = home / "executions" / context.run.run_id
                    work.mkdir(parents=True)
                    state["dagster_run_id"] = context.run.run_id
                    print(f"Execution log: {work / 'execution.json'}", flush=True)
                entry = state["stages"][name]
                entry.update(status="running", started_at=pilot.now())
                record()
                try:
                    details = action()
                    entry.update(status="passed", details=details)
                    context.add_output_metadata({"details": dg.MetadataValue.json(details)})
                except BaseException as error:
                    entry.update(status="failed", error=f"{type(error).__name__}: {error}")
                    raise
                finally:
                    entry["ended_at"] = pilot.now()
                    record()
            return asset
        return decorate

    work = None

    @stage("collection")
    def collection():
        key, expected = collect(options, record)
        record(new_run=key, cohort_sha256=expected)
        return {"old": options.old, "new": key, "mode": "saved" if options.new else
                "resume" if options.resume else "refresh"}

    @stage("validation", collection)
    def validation():
        for key in dict.fromkeys((options.old, state["new_run"])):
            snapshots[key] = validate(key, state["cohort_sha256"])
        if snapshots[options.old][0][2] > snapshots[state["new_run"]][0][2]:
            raise ValueError("Selected old run starts after the new run")
        return {k: {"awards": len(v[1]), "transactions": len(v[2]), "manifest_sha256": v[0][7]}
                for k, v in snapshots.items()}

    @stage("warehouse", validation)
    def warehouse():
        for key, snapshot in snapshots.items():
            folder = work / key
            folder.mkdir()
            folders[key] = folder
            outputs[key] = folder / "warehouse.duckdb"
            with duckdb.connect(str(outputs[key])) as db:
                db.execute(baseline.DDL)
                db.begin()
                compare.load(db, snapshot)
                db.commit()
        return {k: str(path) for k, path in outputs.items()}

    @stage("dbt_checks", warehouse)
    def dbt_checks():
        return {key: build(folder, outputs[key]) for key, folder in folders.items()}

    @stage("comparison", dbt_checks)
    def comparison():
        outputs["comparison"] = work / "comparison.duckdb"
        with duckdb.connect(str(outputs["comparison"])) as db:
            compare.compare(db, snapshots[options.old], snapshots[state["new_run"]],
                            options.month, metric=options.metric)
            report = db.sql("select * from comparison_summary")
            summary = dict(zip(report.columns, report.fetchone()))
        record(summary=summary)
        if summary["status"] != "verified":
            raise ValueError("Unverified comparison. Inspect summary and award_checks")
        for side in ("old", "new"):
            key = summary[side + "_run"]
            with duckdb.connect(str(outputs[key]), read_only=True) as db:
                totals = db.execute("""
                    select coalesce(sum(transaction_count),0), coalesce(sum(net_obligations),0)
                    from mart_monthly_obligations where run_id=? and cohort_version=? and action_month=?
                """, [key, options.cohort, summary["period_start"]]).fetchone()
                if totals != (summary[side + "_records"], summary[side + "_total"]):
                    raise ValueError(f"dbt and comparison disagree for {key}")
        return {k: str(v) for k, v in summary.items()}

    @stage("publication", comparison)
    def publication():
        for path in outputs.values():
            if Path(str(path) + ".wal").exists():
                raise RuntimeError(f"Uncheckpointed database {path}")
            path.chmod(0o444)
        return {k: str(path) for k, path in outputs.items()}

    result = dg.materialize_to_memory(
        [collection, validation, warehouse, dbt_checks, comparison, publication],
        raise_on_error=False)
    for entry in state["stages"].values():
        if entry["status"] == "pending":
            entry["status"] = "skipped"
    if not result.success:
        record(status="failed", ended_at=pilot.now())
        reason = next((f"{name}: {entry['error']}" for name, entry in state["stages"].items()
                       if "error" in entry), "See Dagster event log")
        raise RuntimeError(f"Dagster execution failed. {reason}\nSee {work / 'execution.json'}")

    # Switch one small pointer only after every asset and Dagster itself succeeded.
    pointer = home / "current.json"
    try:
        record(status="ready", ended_at=pilot.now(), outputs=outputs)
        save(pointer, state)
    except OSError as error:
        state["stages"]["publication"].update(status="failed", error=str(error))
        record(status="failed")
        raise
    return state


def arguments(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("old", "month", "cohort", "metric"):
        parser.add_argument("--" + name, required=True)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--new", help="Offline replay of a completed source run")
    source.add_argument("--refresh", action="store_true", help="Start one live frozen-cohort refresh")
    source.add_argument("--resume", help="Resume this incomplete refresh ID")
    return parser.parse_args(argv)


if __name__ == "__main__":
    try:
        state = run_pipeline(arguments())
        print(json.dumps(state["summary"], indent=2, default=str))
        print(f"Published {HOME / 'current.json'}")
    except (RuntimeError, OSError) as error:
        raise SystemExit(str(error)) from error
