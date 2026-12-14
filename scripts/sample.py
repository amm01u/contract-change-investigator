"""Offline portfolio example. Never opens the production warehouse or publication."""
import argparse
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import tempfile

import duckdb

from src.warehouse import compare, load_baseline

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "samples/real"
MONTH = "2026-11"
COHORT = "november-action-extract-v1"
EXPECTED = (12, 13, Decimal("1650181.21"), Decimal("2207436.64"),
            Decimal("557255.43"), Decimal("557255.43"), Decimal("0.00"), "verified")
TX = "CONT_TX_8000_8000_80AFRC25FA053_P00004_80AFRC24DA008_0"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def cents(value):
    return load_baseline.money(Decimal(value))


def read_extract(filename, directory=SAMPLE):
    require(filename in ("baseline.json", "later.json"), "Unknown sample")
    manifest = json.loads((directory / "manifest.json").read_text())
    require(manifest["metric"] == compare.METRIC and manifest["month"] == MONTH, "Incompatible sample")
    raw = (directory / filename).read_bytes()
    checksum = sha256(raw).hexdigest()
    require(checksum == manifest["files"][filename], f"Sample checksum failed for {filename}")
    return json.loads(raw), checksum


def snapshot(filename, directory=SAMPLE):
    source, checksum = read_extract(filename, directory)
    key = source["run_id"]
    ref = "samples/real/" + filename
    awards, transactions = [], []
    for award in source["awards"]:
        aid = award["award_id"]
        start = len(transactions)
        for i, page in enumerate(award["pages"], 1):
            require(page["page"] == i, "Page order mismatch")
            for j, row in enumerate(page["results"], 1):
                require(row["source_row"] == j, "Source row mismatch")
                transactions.append((key, aid, row["id"], row["action_date"],
                                     cents(row["federal_action_obligation"]), row["action_type"], None,
                                     row["modification_number"], None, page["observed_at"], ref, checksum, i, j))
        require(len(transactions)-start == award["api_count"], "Incomplete award history")
        awards.append((key, aid, award["piid"], award["award_type"], award["date_signed"], None,
                       cents(award["reported_obligation"]), award["agency_code"], award["agency_name"],
                       award["supplier_uei"], award["supplier_name"], award["api_count"],
                       award["observed_at"], ref, checksum, ref, award["count_observed_at"]))
    ids = sorted({a[1] for a in awards})
    require(len(awards) == len(ids) == 13, "Expected 13 unique contracts")
    membership = sha256(json.dumps(ids).encode()).hexdigest()
    signs = [sum((t[4] > 0)-(t[4] < 0) == sign for t in transactions) for sign in (1, 0, -1)]
    run = (key, COHORT, source["started"], source["ended"], source["response_start"], source["response_end"],
           ref, checksum, ref, membership, len(awards), len(transactions), *signs)
    return run, awards, transactions


def validate_evidence(record, directory=SAMPLE):
    source, checksum = read_extract("later.json", directory)
    require(record["run_id"] == source["run_id"] and record["source_sha256"] == checksum
            and record["source_file"] == "samples/real/later.json", "Evidence source mismatch")
    award, = [a for a in source["awards"] if a["award_id"] == record["award_id"]]
    page, = [p for p in award["pages"] if p["page"] == record["source_page"]]
    index = record["source_row"] - 1
    require(0 <= index < len(page["results"]), "Evidence row out of bounds")
    row = page["results"][index]
    require(row["id"] == record["transaction_id"] == TX
            and row["source_row"] == index + 1
            and row["modification_number"] == record["modification_number"] == "P00004"
            and row["action_date"] == str(record["action_date"]) == "2026-11-30"
            and cents(row["federal_action_obligation"]) == record["signed_obligation"] == EXPECTED[4],
            "Evidence identity or value mismatch")
    return award["piid"], page["response_sha256"]


def build_snapshot(folder, observation, expected_count, expected_total):
    # Import Dagster only for the optional dbt path.
    from orchestration.pipeline import build
    folder.mkdir()
    database = folder / "warehouse.duckdb"
    with duckdb.connect(str(database)) as db:
        db.execute(load_baseline.DDL)
        compare.load(db, observation)
    checks = build(folder, database)
    with duckdb.connect(str(database), read_only=True) as db:
        month = db.execute("""select transaction_count, net_obligations from mart_monthly_obligations
                              where action_month = date '2026-11-01'""").fetchall()
        matched = db.sql("""select count(*) from mart_reconciliation_status
                            where reconciliation_status='matched'""").fetchone()[0]
    require(month == [(expected_count, expected_total)] and matched == 13, "dbt reconciliation failed")
    print(f"{folder.name} dbt passed {checks['model']} models and {checks['test']} tests")


def run(with_dbt=False, directory=SAMPLE):
    observations = [snapshot(name, directory) for name in ("baseline.json", "later.json")]
    if with_dbt:
        temp = ROOT / ".tmp"
        temp.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=temp) as work:
            for i, label in enumerate(("baseline", "later")):
                build_snapshot(Path(work)/label, observations[i], EXPECTED[i], EXPECTED[i+2])
    with duckdb.connect() as db:
        compare.compare(db, *observations, MONTH)
        summary, = db.sql("""select old_records,new_records,old_total,new_total,difference,
                                    explained,residual,status from comparison_summary""").fetchall()
        require(summary == EXPECTED, f"Unexpected comparison {summary}")
        checks = db.sql("select count(*), count(*) filter(where unresolved) from award_checks").fetchone()
        require(checks == (26, 0), "Lifetime reconciliation failed")
        changed, = db.sql("""select current_record, contribution, newly_observed, prior.run_id
                             from mart_report_change_bridge where contribution <> 0""").fetchall()
        record, delta, added, prior = changed
        require(added and prior is None and delta == summary[4], "Unexpected signed contribution")
        piid, original_hash = validate_evidence(record, directory)
    print("Real extract • November 2026 • 13 selected contracts • all 26 lifetime checks matched")
    for i, (run, _, tx) in enumerate(observations):
        print(f"{run[0]} | {len(tx)} history rows | {summary[i]} November actions | ${summary[i+2]:,.2f}")
    print(f"Difference +${summary[4]:,.2f} | explained +${summary[5]:,.2f} | residual ${summary[6]:,.2f}")
    print(f"Newly observed {piid} {record['modification_number']} on {record['action_date']}")
    print(f"{record['source_file']} | page {record['source_page']} | row {record['source_row']} | {TX}")
    print(f"Original transaction response SHA-256 {original_hash}")
    return summary, record


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dbt", action="store_true", help="Build and test both private dbt warehouses first")
    run(parser.parse_args().dbt)
