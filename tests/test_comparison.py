"""Controlled observations only. No government data is used in these examples."""
import csv
from decimal import Decimal
from pathlib import Path
import unittest

import duckdb

from src.warehouse.compare import compare, validate

FIXTURE = Path(__file__).parent / "fixtures" / "controlled_changes.csv"


def controlled(side):
    timestamp = "2025-11-01" if side == "old" else "2025-12-01"
    awards, transactions = [], []
    with FIXTURE.open() as source:
        rows = list(csv.DictReader(source))
    for award in ("A", "B"):
        selected = [(i, r) for i, r in enumerate(rows, 2)
                    if r["side"] == side and r["award"] == award]
        total = sum(Decimal(r["amount"]) for _, r in selected)
        supplier = selected[0][1]["supplier"]
        awards.append((side, award, award, "A", timestamp, None, total, "X", "Example",
                       supplier, supplier, len(selected), timestamp, FIXTURE.name, side,
                       FIXTURE.name, timestamp))
        for i, r in selected:
            transactions.append((side, award, r["id"], r["date"], Decimal(r["amount"]),
                                 None, None, None, r["description"], timestamp,
                                 FIXTURE.name, side, 1, i))
    signs = [sum((t[4] > 0) - (t[4] < 0) == sign for t in transactions) for sign in (1, 0, -1)]
    run = (side, "controlled", *([timestamp] * 4), FIXTURE.name, side, FIXTURE.name,
           "sample", len(awards), len(transactions), *signs)
    return run, awards, transactions


class ComparisonTests(unittest.TestCase):
    def setUp(self):
        self.db = duckdb.connect()
        self.addCleanup(self.db.close)
        self.old = controlled("old")
        self.new = controlled("new")

    def report(self, month="2025-09", **kwargs):
        compare(self.db, self.old, self.new, month, controlled=True, **kwargs)
        return self.db.sql("""select old_total,new_total,difference,explained,residual,status
                              from comparison_summary""").fetchone()

    def test_exact_bridge(self):
        self.assertEqual(self.report(), (Decimal("77.10"), Decimal("79.35"), Decimal("2.25"),
                                         Decimal("2.25"), 0, "verified"))
        rows = self.db.sql("""select award_id,transaction_id,contribution
                              from mart_report_change_bridge""").fetchall()
        self.assertEqual(len(rows), 9)
        self.assertEqual({(a, t): c for a, t, c in rows}, {
            ("A", "correct"): Decimal("2.25"), ("A", "enter"): 20, ("A", "exit"): -30,
            ("A", "edit"): 0, ("A", "absent"): 5, ("A", "positive"): 8,
            ("A", "zero"): 0, ("A", "negative"): -3, ("B", "correct"): 0})
        flags = self.db.sql("""
            select sum(newly_observed), sum(missing_in_new), count(uncertainty),
                   sum(amount_changed), sum(date_changed), sum(metadata_only), sum(grouping_changed),
                   count(prior.source_row), count(current_record.source_row)
            from fct_transaction_changes
        """).fetchone()
        self.assertEqual(flags, (3, 1, 4, 1, 2, 1, 1, 6, 8))
        self.assertEqual(self.report("2025-08")[2:5], (-20, -20, 0))
        self.assertEqual(self.report("2025-10")[2:5], (30, 30, 0))
        self.assertEqual(self.db.sql("select count(*) from landing.transactions").fetchone(), (14,))

    def test_identical(self):
        self.new = self.old
        self.assertEqual(self.report()[2:], (0, 0, 0, "verified"))
        self.assertEqual(self.db.sql("select added, missing, revised from comparison_summary").fetchone(),
                         (0, 0, 0))

    def test_reject(self):
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            validate({"status": "incomplete"}, "sample")
        with self.assertRaisesRegex(ValueError, "metric"):
            self.report(metric="net_obligations_v2")
        with self.assertRaisesRegex(ValueError, "month"):
            self.report("2025-09/2025-10")
        run, awards, transactions = self.new
        self.new = (*run[:9], "other", *run[10:]), awards, transactions
        with self.assertRaisesRegex(ValueError, "cohort"):
            self.report()
        self.new = run, awards, transactions[:-1]
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            self.report()

    def test_unknown_amount(self):
        tx = self.new[2][0]
        self.new[2][0] = (*tx[:4], None, *tx[5:])
        result = self.report()
        self.assertEqual(result[1:3], (None, None))
        self.assertEqual(result[-2:], (None, "partial"))
