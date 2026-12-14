"""Load the completed NASA baseline into the local DuckDB warehouse."""

from collections import Counter
from decimal import Decimal
from pathlib import Path

import duckdb

from src.ingestion import nasa_cohort as cohort
from src.ingestion import nasa_pilot as pilot

DATABASE = pilot.ROOT / ".local" / "warehouse.duckdb"
CENT = Decimal("0.01")

DDL = """
create schema if not exists landing;
create table if not exists landing.ingestion_runs (
    run_id varchar primary key, cohort_version varchar not null,
    collection_started_at timestamptz not null, collection_ended_at timestamptz not null,
    response_window_started_at timestamptz not null, response_window_ended_at timestamptz not null,
    manifest_file varchar not null, manifest_sha256 varchar not null,
    cohort_file varchar not null, cohort_sha256 varchar not null,
    expected_awards integer not null, expected_transactions integer not null,
    expected_positive integer not null, expected_zero integer not null, expected_negative integer not null
);
create table if not exists landing.awards (
    run_id varchar, award_id varchar, piid varchar not null, award_type varchar not null,
    date_signed date not null, description varchar, reported_obligation decimal(24,2),
    agency_code varchar not null, agency_name varchar not null,
    supplier_uei varchar, supplier_name varchar,
    api_transaction_count integer not null,
    observed_at timestamptz not null, source_file varchar not null, source_sha256 varchar not null,
    count_source_file varchar not null, count_observed_at timestamptz not null,
    primary key (run_id, award_id)
);
create table if not exists landing.transactions (
    run_id varchar, award_id varchar, transaction_id varchar, action_date date not null,
    signed_obligation decimal(24,2), action_type varchar, action_type_description varchar,
    modification_number varchar, description varchar,
    observed_at timestamptz not null, source_file varchar not null, source_sha256 varchar not null,
    source_page integer not null, source_row integer not null,
    primary key (run_id, award_id, transaction_id)
);
"""


def relative(path):
    return str(path.relative_to(pilot.ROOT))


def money(value):
    if value is None:
        return None
    pilot.require(type(value) in (int, Decimal), f"Expected JSON number for obligation: {value!r}")
    amount = Decimal(value)
    pilot.require(amount.is_finite() and abs(amount) < 10**22 and amount == amount.quantize(CENT),
                  f"Obligation cannot be stored exactly as DECIMAL(24,2): {value!r}")
    return amount


def find_baseline():
    matches = []
    for file in cohort.run_directory().glob("*/manifest.json"):
        manifest = cohort.read_json(file)
        if (manifest.get("kind"), manifest.get("status"), manifest.get("cohort_version")) == (
            "baseline", "complete", cohort.VERSION
        ):
            matches.append((file, manifest))
    pilot.require(len(matches) == 1, f"Expected one complete {cohort.VERSION} baseline, found {len(matches)}")
    return matches[0]


def collect_rows(file, manifest):
    run_id = manifest["run_id"]
    stats = manifest["summary"]
    selected = manifest["selected_award_ids"]
    catalog_path = pilot.ROOT / cohort.COHORT_PATH
    catalog = cohort.read_json(catalog_path)
    pilot.require(run_id == file.parent.name and not stats["unresolved_discovery"]
                  and not stats["unresolved_awards"] and manifest["cohort_file"] == str(cohort.COHORT_PATH)
                  and catalog["selected_award_ids"] == selected and len(set(selected)) == len(selected)
                  and set(selected) == set(manifest["awards"])
                  and cohort.digest(catalog_path) == manifest["cohort_sha256"],
                  "Baseline manifest and frozen cohort disagree")

    responses = {}
    for event in manifest["requests"]:
        if event.get("http_status") == 200 and "file" in event and "error" not in event:
            name = event["name"].split("/requests/", 1)[1]
            path = (file.parent / event["file"]).resolve()
            pilot.require(path.is_relative_to(file.parent) and name not in responses
                          and cohort.digest(path) == event["sha256"], f"Invalid archive: {path}")
            responses[name] = (event, path)

    awards, transactions = [], []
    signs = Counter()
    for award_id in selected:
        award = manifest["awards"][award_id]
        pilot.require(pilot.award_id_valid(award_id) and award["status"] == "complete",
                      f"Unaccepted award: {award_id}")
        pass_number = award["accepted_pass"]
        observation = award["accepted_observation"]
        status = award["passes"][pass_number - 1]["observations"][observation - 1]
        prefix = f"collection-{pass_number:03}/awards/{award_id}"
        history = f"{prefix}/history-{observation}"
        detail_event, detail_path = responses[f"{prefix}/detail"]
        count_event, count_path = responses[f"{history}/count"]
        detail = cohort.read_json(detail_path)
        count = cohort.read_json(count_path)["transactions"]
        agency = detail["awarding_agency"]["toptier_agency"]
        recipient = detail.get("recipient") or {}
        pilot.require(detail["generated_unique_award_id"] == award_id
                      and detail["type"] in pilot.CODES and detail["category"] == "contract"
                      and agency["name"] == pilot.NASA and status["count_check"] == "matched"
                      and status["pagination_completed"] and type(count) is int,
                      f"Unverified detail or history: {award_id}")
        awards.append((run_id, award_id, detail["piid"], detail["type"], detail["date_signed"],
                       detail["description"], money(detail["total_obligation"]),
                       agency["code"], agency["name"], recipient.get("recipient_uei"),
                       recipient.get("recipient_name"), count, detail_event["ended_at"],
                       relative(detail_path), detail_event["sha256"], relative(count_path),
                       count_event["ended_at"]))

        transaction_ids = set()
        for number in range(1, status["pages"] + 1):
            event, path = responses[f"{history}/page-{number:04}"]
            params = event["parameters"]
            rows, metadata = pilot.page_data(cohort.read_json(path), number)
            more = number < status["pages"]
            pilot.require(params["award_id"] == award_id and params["page"] == number
                          and set(params) == {"award_id", "page", "limit", "sort", "order"}
                          and metadata["hasNext"] == more
                          and metadata.get("next") == (number + 1 if more else None),
                          f"Invalid or filtered transaction page: {path}")
            for rank, row in enumerate(rows, 1):
                tx = row["id"]
                pilot.require(isinstance(tx, str) and tx.strip() and tx not in transaction_ids,
                              f"Duplicate or missing transaction key in {path}: {tx!r}")
                transaction_ids.add(tx)
                amount = money(row["federal_action_obligation"])
                sign = ("missing" if amount is None else "positive" if amount > 0
                        else "negative" if amount < 0 else "zero")
                signs[sign] += 1
                transactions.append((run_id, award_id, tx, pilot.parse_date(row["action_date"]), amount,
                                     row["action_type"], row["action_type_description"],
                                     row["modification_number"], row["description"], event["ended_at"],
                                     relative(path), event["sha256"], number, rank))
        pilot.require(len(transaction_ids) == count == status["records"] == status["api_count"],
                      f"Transaction counts disagree for {award_id}")

    pilot.require(len(awards) == stats["selected_contracts"] == stats["complete_awards"]
                  and len(transactions) == stats["transactions"]
                  and all(signs[sign] == stats[sign] for sign in ("positive", "zero", "negative")),
                  "Baseline counts or obligation signs disagree with the manifest")
    events = [event for event, _ in responses.values()]
    run = (run_id, manifest["cohort_version"], manifest["started_at"], manifest["ended_at"],
           min(e["started_at"] for e in events), max(e["ended_at"] for e in events),
           relative(file), cohort.digest(file), relative(catalog_path), manifest["cohort_sha256"],
           len(awards), len(transactions), signs["positive"], signs["zero"], signs["negative"])
    return run, awards, transactions


def load():
    file, manifest = find_baseline()
    run, awards, transactions = collect_rows(file, manifest)
    DATABASE.parent.mkdir(exist_ok=True)
    with duckdb.connect(str(DATABASE)) as connection:
        connection.begin()
        connection.execute(DDL)
        existing = connection.execute("select run_id, manifest_sha256 from landing.ingestion_runs").fetchall()
        pilot.require(not existing or existing == [(run[0], run[7])],
                      "Warehouse already contains a different baseline or manifest")
        for table, rows in (("transactions", transactions), ("awards", awards), ("ingestion_runs", [run])):
            connection.execute(f"delete from landing.{table} where run_id = ?", [run[0]])
            if rows:
                placeholders = ", ".join("?" for _ in rows[0])
                connection.executemany(f"insert into landing.{table} values ({placeholders})", rows)
        connection.commit()
    print(f"Loaded {run[0]} into {relative(DATABASE)} with {len(awards)} awards and {len(transactions)} transactions.")


if __name__ == "__main__":
    try:
        load()
    except (pilot.PilotError, OSError, ValueError, KeyError, duckdb.Error) as error:
        raise SystemExit(str(error)) from error
