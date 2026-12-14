"""Six read-only operations bound to one verified publication and UI selection."""
from datetime import UTC
from decimal import Decimal
from hashlib import sha256
import json
from typing import Literal

import duckdb
from pydantic import BaseModel, ConfigDict, Field

from dashboard import reporting as data


class Empty(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Page(Empty):
    limit: int = Field(default=5, ge=1, le=12)


class History(Page):
    contract: str = Field(pattern=r"^[A-Za-z0-9_.-]{1,120}$")
    modification: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_.-]{1,40}$")
    observation: Literal["old", "new"] = "new"


TOOLS = {
    "list_snapshots": (Empty, "List selected observation IDs and successful response windows."),
    "get_metric_definition": (Empty, "Explain the selected net obligation definition."),
    "compare_metric": (Empty, "Calculate both selected month totals and signed change. Start here."),
    "get_changed_records": (Page, "Retrieve changed actions for this comparison, largest contributions first."),
    "get_contract_history": (History, "Inspect lifetime actions by contract PIID and optional modification."),
    "get_quality_status": (Empty, "Check collection and reconciliation for both observations."),
}


def schema(name):
    model, description = TOOLS[name]
    return {"type": "function", "function": {"name": name, "description": description,
                                            "parameters": model.model_json_schema()}}


def encode(value):
    return json.dumps(value, default=str, sort_keys=True, separators=(",", ":"))


def digest(value):
    return sha256(encode(value).encode()).hexdigest()


def query(db, sql, args):
    cursor = db.execute(sql, args)
    names = [field[0] for field in cursor.description]
    return [dict(zip(names, row)) for row in cursor.fetchall()]


def reference(item):
    if not item or not item["run_id"]:
        return None
    try:
        row = data.evidence(item)
        data.require(row["action_date"] == str(item["action_date"])
                     and row["federal_action_obligation"] == item["signed_obligation"]
                     and row["modification_number"] == item["modification_number"], "Evidence mismatch")
    except (OSError, ValueError, IndexError, KeyError, TypeError):
        return None
    return {"id": f"{item['run_id']}/{item['award_id']}/{item['transaction_id']}",
            "source": item["source_file"], "row": item["source_row"], "sha256": item["source_sha256"],
            "observed_at": item["observed_at"].astimezone(UTC).isoformat()}


def action(item):
    if not item or not item["run_id"]:
        return None
    # Never send descriptions or other free-text source content to the model.
    return dict(date=item["action_date"], amount=item["signed_obligation"],
                modification=item["modification_number"], evidence=reference(item))


class Investigation:
    def __init__(self, publication, old, new, month):
        self.meta, reports, _ = publication
        data.require((old, new) == (self.meta["old_run"], self.meta["new_run"]) and old != new,
                     "Choose the two distinct published observations in chronological order.")
        data.require(month in {str(m["action_month"])[:7] for r in reports.values() for m in r["months"]},
                     "Select an available action month.")
        self.old, self.new, self.month = old, new, month
        self.path = self.meta["outputs"]["comparison"]
        self.contracts = reports[new]["contracts"]
        self.scope = dict(publication=self.meta["dagster_run_id"], old_run=old, new_run=new, month=month,
                          metric=self.meta["metric"], cohort=self.meta["cohort"])
        self.observations = {}
        for key in (old, new):
            r = reports[key]
            times = {f: r["run"][f].astimezone(UTC).isoformat() for f in
                     ("collection_started_at", "collection_ended_at",
                      "response_window_started_at", "response_window_ended_at")}
            self.observations[key] = dict(**times, contracts=len(r["contracts"]),
                                          transactions=r["run"]["expected_transactions"],
                                          warnings=len(r["warnings"]), manifest_sha256=r["run"]["manifest_sha256"])
        self.expected, _ = data.compare(self.meta, reports, publication[2], old, new, month)
        self.comparison_id = digest(self.scope)

    def call(self, name, arguments):
        data.require(name in TOOLS, "Unknown tool")
        args = TOOLS[name][0].model_validate(arguments).model_dump()
        result = dict(filters=self.scope, observations=self.observations, complete=True,
                      comparison_id=self.comparison_id)
        if name == "get_metric_definition":
            result["definition"] = "Signed USD commitments by action month, not payments. New minus old."
        elif name == "get_quality_status":
            result["quality"] = self.meta["summary"]["status"]
        elif name != "list_snapshots":
            with duckdb.connect(self.path, read_only=True) as db:
                if name == "get_contract_history":
                    result.update(self.history(db, **args))
                else:
                    result.update(self.bridge(db, **args))
        return args, result

    def bridge(self, db, limit=0):
        # Reassign both dates for the selected month, independent of the publication's default month.
        sql = """
          with changes as (
            select *, case when strftime(prior.action_date,'%Y-%m')=? then prior.signed_obligation else 0 end a,
                      case when strftime(current_record.action_date,'%Y-%m')=? then current_record.signed_obligation else 0 end b
            from fct_transaction_changes
            where (newly_observed or missing_in_new or amount_changed or date_changed
                   or grouping_changed or metadata_changed)
              and (strftime(prior.action_date,'%Y-%m')=? or strftime(current_record.action_date,'%Y-%m')=?)
          )
          select *, b-a as contribution, sum(b-a) over () as aggregate_usd, count(*) over () as records
          from changes order by abs(b-a) desc, award_id, transaction_id limit ?
        """
        rows = query(db, sql, [self.month]*4 + [max(1, limit)])
        count = rows[0]["records"] if rows else 0
        total = rows[0]["aggregate_usd"] if rows else data.ZERO
        sums = query(db, """
          select coalesce(sum(signed_obligation) filter(where run_id=?),0) as old_total,
                 coalesce(sum(signed_obligation) filter(where run_id=?),0) as new_total,
                 new_total-old_total as difference, ?::decimal(38,2) as explained,
                 difference-explained as residual
          from landing.transactions where strftime(action_date,'%Y-%m')=?
        """, [self.old, self.new, total, self.month])[0]
        data.require(all(self.expected[k] == v for k, v in sums.items()), "SQL and reporting layer disagree")
        items = []
        for r in rows[:limit]:
            flags = [k for k in ("newly_observed", "missing_in_new", "amount_changed", "date_changed",
                                 "grouping_changed", "metadata_changed") if r[k]]
            items.append(dict(contract=self.contracts[r["award_id"]], award_id=r["award_id"],
                              transaction_id=r["transaction_id"], flags=flags, old=action(r["prior"]),
                              new=action(r["current_record"]), old_contribution=r["a"],
                              new_contribution=r["b"], contribution=r["contribution"]))
        return dict(summary={**self.expected, **sums}, **page(items, count, total, "contribution"))

    def history(self, db, contract, observation, modification, limit):
        key = self.old if observation == "old" else self.new
        matches = [k for k, piid in self.contracts.items() if contract in (k, piid)]
        data.require(len(matches) == 1, "Contract absent or ambiguous in this cohort")
        records = query(db, """
            select *, count(*) over () as records, sum(signed_obligation) over () as aggregate_usd
            from landing.transactions where run_id=? and award_id=?
            and (? is null or modification_number=?)
            order by action_date desc, transaction_id limit ?
        """, [key, matches[0], modification, modification, limit])
        items = [dict(**action(r), transaction_id=r["transaction_id"]) for r in records]
        return dict(contract=contract, run_id=key, modification=modification, period="lifetime",
                    **page(items, records[0]["records"] if records else 0,
                           records[0]["aggregate_usd"] if records else data.ZERO, "amount"))


def page(items, count, total, field):
    shown = sum((row[field] for row in items), Decimal("0.00"))
    return dict(records=items, full_count=count, aggregate_usd=total, remainder_count=count-len(items),
                remainder_usd=total-shown, truncated=count > len(items))
