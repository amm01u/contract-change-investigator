"""A single read-only publication snapshot per Streamlit rerun."""
from datetime import UTC
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import re

import duckdb

ROOT = Path(__file__).resolve().parents[1]
HOME = ROOT / ".local/pipeline"
ZERO = Decimal("0.00")
AMOUNTS = ("positive_obligations", "negative_obligations", "net_obligations")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def rows(db, sql):
    result = db.sql(sql)
    return [dict(zip(result.columns, record)) for record in result.fetchall()]


def publication(pointer=HOME / "current.json"):
    meta = json.loads(pointer.read_text())
    stages = ("collection", "validation", "warehouse", "dbt_checks", "comparison", "publication")
    require(meta["status"] == "ready" and all(meta["stages"][s]["status"] == "passed" for s in stages)
            and meta["summary"]["status"] == "verified", "Publication checks are unresolved.")
    require(meta["metric"] == "net_obligations_v1" and meta["cohort"] == "nasa-fy2025-v1",
            "Incompatible metric or cohort.")
    execution = meta["dagster_run_id"]
    require(re.fullmatch(r"[a-f0-9-]{36}", execution), "Invalid publication ID.")
    folder = HOME / "executions" / execution
    keys = list(dict.fromkeys((meta["old_run"], meta["new_run"])))
    require(all(re.fullmatch(r"\d{8}T\d{6}Z-[a-f0-9]{12}", k) for k in keys), "Invalid source ID.")
    reports = {}
    for key in [*keys, "comparison"]:
        path = folder / ("comparison.duckdb" if key == "comparison" else f"{key}/warehouse.duckdb")
        require(path == Path(meta["outputs"][key]) == path.resolve(), "Mixed or unsafe publication paths.")
        with duckdb.connect(str(path), read_only=True) as db:
            if key == "comparison":
                summary, = rows(db, "select * from comparison_summary")
                require(summary["status"] == "verified" and summary["residual"] == 0
                        and summary["old_run"] == keys[0] and summary["new_run"] == keys[-1]
                        and summary["metric_version"] == meta["metric"]
                        and summary["cohort_version"] == meta["cohort"]
                        and summary["cohort_sha256"] == meta["cohort_sha256"]
                        and str(summary["period_start"])[:7] == meta["month"]
                        and all(str(summary[k]) == str(meta["summary"][k]) for k in summary),
                        "Comparison identity or reconciliation failed.")
                changes = rows(db, "select * from fct_transaction_changes order by award_id, transaction_id")
                continue
            run, = rows(db, "select * from ingestion_runs")
            require(run["run_id"] == key and run["cohort_version"] == meta["cohort"]
                    and run["cohort_sha256"] == meta["cohort_sha256"]
                    and run["manifest_sha256"] == meta["stages"]["validation"]["details"][key]["manifest_sha256"],
                    "Incompatible observation identity.")
            months = rows(db, "select * from mart_monthly_obligations order by action_month")
            suppliers = rows(db, """select * from mart_supplier_commitments
                                     order by positive_obligations desc, supplier_key""")
            awards = rows(db, "select award_id, piid, reconciliation_status from mart_reconciliation_status")
            names = {a["award_id"]: a["piid"] for a in awards}
            counts = sum(m["transaction_count"] for m in months)
            require(len(names) == len(awards) == run["expected_awards"] == 200
                    and counts == run["expected_transactions"]
                    and not any(m["missing_amount_count"] for m in months), "Incomplete collection or amounts.")
            totals = {k: sum((m[k] for m in months), ZERO) for k in AMOUNTS}
            require(all(sum((s[k] for s in suppliers), ZERO) == totals[k] for k in AMOUNTS),
                    "Supplier and monthly totals disagree.")
            reports[key] = dict(run=run, contracts=names, months=months, suppliers=suppliers,
                                warnings=[a for a in awards if a["reconciliation_status"] != "matched"],
                                totals=totals)
    require(reports[keys[0]]["contracts"].keys() == reports[keys[-1]]["contracts"].keys()
            and reports[keys[0]]["run"]["collection_started_at"] <= reports[keys[-1]]["run"]["collection_started_at"],
            "Incompatible contract membership or observation order.")
    return meta, reports, changes


def month_total(report, month):
    return next(((m["transaction_count"], m["net_obligations"]) for m in report["months"]
                 if str(m["action_month"])[:7] == month), (0, ZERO))


def compare(meta, reports, pairs, old, new, month):
    require(old in reports and new in reports and (old == new or (old, new) ==
            (meta["old_run"], meta["new_run"])), "Choose observations in chronological order.")
    require(not reports[old]["warnings"] and not reports[new]["warnings"],
            "Unresolved contract checks prevent comparison.")
    old_count, before = month_total(reports[old], month)
    new_count, after = month_total(reports[new], month)
    changes = []
    labels = {"newly_observed": "Newly observed", "missing_in_new": "Missing in newer observation",
              "amount_changed": "Amount revision", "date_changed": "Date change",
              "grouping_changed": "Supplier or group change", "metadata_changed": "Metadata edit"}
    if old != new:
        for pair in pairs:
            flags = [label for flag, label in labels.items() if pair[flag]]
            if not flags:
                continue
            sides = []
            for field, key in (("prior", old), ("current_record", new)):
                item = pair[field].copy()
                if item["run_id"] is None:
                    sides.append(None)
                    continue
                require(item["run_id"] == key and item["award_id"] == pair["award_id"]
                        and item["transaction_id"] == pair["transaction_id"], "Evidence identity mismatch.")
                item["in_period"] = str(item["action_date"])[:7] == month
                sides.append(item)
            if not any(x and x["in_period"] for x in sides):
                continue
            a, b = [x["signed_obligation"] if x and x["in_period"] else ZERO for x in sides]
            award = pair["award_id"]
            changes.append(dict(contract=reports[new]["contracts"][award], award_id=award,
                                transaction_id=pair["transaction_id"], change=", ".join(flags),
                                old=sides[0], new=sides[1], old_contribution=a, new_contribution=b,
                                contribution=b-a))
    explained = sum((c["contribution"] for c in changes), ZERO)
    difference = after - before
    result = dict(old_run=old, new_run=new, month=month, old_records=old_count, new_records=new_count,
                  old_total=before, new_total=after, difference=difference, explained=explained,
                  residual=difference-explained)
    if (old, new, month) == (meta["old_run"], meta["new_run"], meta["month"]):
        require(all(str(v) == str(meta["summary"][k]) for k, v in result.items() if k != "month"),
                "Published bridge and monthly calculation disagree.")
    return result, sorted(changes, key=lambda r: -abs(r["contribution"]))


def evidence(record):
    folder = ROOT / "data/raw/nasa_cohort" / record["run_id"]
    path = ROOT / record["source_file"]
    require(re.fullmatch(r"\d{8}T\d{6}Z-[a-f0-9]{12}", record["run_id"])
            and path.resolve() == path and path.is_relative_to(folder)
            and path.suffix == ".json", "Evidence path blocked.")
    raw = path.read_bytes()
    require(sha256(raw).hexdigest() == record["source_sha256"], "Evidence hash mismatch.")
    index = record["source_row"] - 1
    data = json.loads(raw, parse_float=Decimal)["results"]
    require(0 <= index < len(data) and data[index]["id"] == record["transaction_id"],
            "Source row does not match the transaction.")
    return data[index]


def export(meta, reports, keys, **payload):
    observations = {k: {field: reports[k]["run"][field].astimezone(UTC).isoformat()
                        for field in ("collection_started_at", "collection_ended_at",
                                      "response_window_started_at", "response_window_ended_at")} for k in keys}
    return json.dumps(dict(publication=meta["dagster_run_id"], cohort_version=meta["cohort"],
                           metric_version=meta["metric"], observations=observations, **payload),
                      default=str, indent=2)
