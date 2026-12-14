"""Compare two completed frozen NASA observations for one calendar month."""
import argparse
from datetime import date
from pathlib import Path
import re
import subprocess

import duckdb

from . import load_baseline as baseline
from ..ingestion import nasa_cohort as cohort
from ..ingestion import nasa_pilot as pilot

SQL = Path(__file__).with_suffix(".sql")
METRIC = "net_obligations_v1"
DATABASE = pilot.ROOT / ".local" / "comparison.duckdb"


def validate(manifest, expected_hash):
    if manifest.get("status") != "complete":
        raise ValueError(f"Incomplete run {manifest.get('run_id')}")
    if (manifest.get("kind") not in ("baseline", "refresh")
            or manifest.get("cohort_version") != cohort.VERSION
            or manifest.get("cohort_sha256") != expected_hash):
        raise ValueError("Incompatible frozen cohort or run type")


def read_run(run_id, expected_hash):
    if not re.fullmatch(r"[0-9]{8}T[0-9]{6}Z-[a-f0-9]{12}", run_id):
        raise ValueError("Invalid run ID")
    path = cohort.run_directory() / run_id / "manifest.json"
    manifest = cohort.read_json(path)
    validate(manifest, expected_hash)
    return baseline.collect_rows(path, manifest)


def load(db, snapshot):
    run, awards, transactions = snapshot
    existing = db.execute("select manifest_sha256 from landing.ingestion_runs where run_id=?",
                          [run[0]]).fetchone()
    if existing and existing != (run[7],):
        raise ValueError("Manifest changed for an existing run ID")
    for table, rows in (("ingestion_runs", [run]), ("awards", awards), ("transactions", transactions)):
        db.execute(f"delete from landing.{table} where run_id=?", [run[0]])
        if rows:
            db.executemany(f"insert into landing.{table} values ({','.join('?' * len(rows[0]))})", rows)


def revision():
    if (pilot.ROOT / ".git").exists():
        result = subprocess.run(["git", "rev-parse", "HEAD"], cwd=pilot.ROOT,
                                capture_output=True, text=True)
        return result.stdout.strip() or None
    return None


def compare(db, old, new, month, *, metric=METRIC, controlled=False):
    if metric != METRIC:
        raise ValueError(f"Incompatible metric version. Expected {METRIC}")
    if not re.fullmatch(r"\d{4}-\d{2}", month):
        raise ValueError("Use one shared YYYY-MM reporting month")
    period = date.fromisoformat(month + "-01")
    before, after = old[0], new[0]
    if (before[1], before[9]) != (after[1], after[9]) or (
            {a[1] for a in old[1]} != {a[1] for a in new[1]}):
        raise ValueError("Incompatible cohort version, hash or award membership")
    if before[2] > after[2]:
        raise ValueError("Old run must start before the new run")
    db.begin()
    try:
        db.execute(baseline.DDL)
        load(db, old)
        if before[0] != after[0]:
            load(db, new)
        elif old != new:
            raise ValueError("Conflicting observations for one run ID")
        db.execute("""create or replace table comparison as
                      select ? as old_run, ? as new_run, ? as period_start, ? as metric_version,
                             ? as cohort_version, ? as cohort_sha256, ? as data_kind,
                             ?::varchar as git_commit, ? as sql_sha256""",
                   [before[0], after[0], period, metric, before[1], before[9],
                    "controlled" if controlled else "live", revision(), cohort.digest(SQL)])
        db.execute(SQL.read_text())
        invalid = db.execute("""
            select r.run_id from landing.ingestion_runs r
            join comparison p on r.run_id in (p.old_run, p.new_run)
            where expected_awards <> (select count(*) from award_checks a where a.run_id=r.run_id)
               or expected_transactions <> (select count(*) from landing.transactions t where t.run_id=r.run_id)
               or exists (select 1 from award_checks where records <> api_transaction_count)
        """).fetchall()
        if invalid:
            raise ValueError("Incomplete award or transaction coverage")
        if db.sql("""
            select count(*) <> count(distinct (award_id, transaction_id))
                or count(prior.run_id) <> (select expected_transactions from landing.ingestion_runs
                                           where run_id = (select old_run from comparison))
                or count(current_record.run_id) <> (select expected_transactions from landing.ingestion_runs
                                                    where run_id = (select new_run from comparison))
            from mart_report_change_bridge
        """).fetchone()[0]:
            raise ValueError("Matching duplicated or lost transaction keys")
        db.commit()
    except Exception:
        db.rollback()
        raise
    return db.sql("select * from comparison_summary").fetchone()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("old_run")
    parser.add_argument("new_run")
    parser.add_argument("month")
    parser.add_argument("--metric", default=METRIC)
    args = parser.parse_args()
    _, base = baseline.find_baseline()
    snapshots = {key: read_run(key, base["cohort_sha256"])
                 for key in dict.fromkeys((args.old_run, args.new_run))}
    DATABASE.parent.mkdir(exist_ok=True)
    with duckdb.connect(str(DATABASE)) as db:
        compare(db, snapshots[args.old_run], snapshots[args.new_run], args.month, metric=args.metric)
        report = db.sql("select * from comparison_summary")
        for name, value in zip(report.columns, report.fetchone()):
            print(f"{name} = {value}")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, KeyError, pilot.PilotError, duckdb.Error) as error:
        raise SystemExit(str(error)) from error
