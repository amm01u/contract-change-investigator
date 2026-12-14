"""Read-only checks of the local published reporting bundle."""
from decimal import Decimal
import json
import unittest
from unittest.mock import patch

import duckdb
from streamlit.testing.v1 import AppTest

from dashboard import reporting as data


@unittest.skipUnless((data.HOME / "current.json").exists(), "requires published reporting outputs")
class DashboardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.meta, cls.reports, cls.changes = data.publication()
        cls.old, cls.new = cls.meta["old_run"], cls.meta["new_run"]

    def test_independent_monthly_sql(self):
        months = set()
        for key, report in self.reports.items():
            payload = json.loads(data.export(self.meta, self.reports, [key], period="full history", **report))
            self.assertEqual(list(payload["observations"]), [key])
            self.assertEqual(Decimal(payload["totals"]["net_obligations"]),
                             sum(Decimal(m["net_obligations"]) for m in payload["months"]))
            self.assertEqual(Decimal(payload["totals"]["positive_obligations"]),
                             sum(Decimal(s["positive_obligations"]) for s in payload["suppliers"]))
            with duckdb.connect(self.meta["outputs"][key], read_only=True) as db:
                totals = db.sql("""
                    select strftime(action_date, '%Y-%m'), count(*),
                           sum(greatest(signed_obligation,0)), sum(least(signed_obligation,0)),
                           sum(signed_obligation)
                    from landing.transactions group by 1 order by 1
                """).fetchall()
                self.assertEqual(totals, [(str(m["action_month"])[:7], m["transaction_count"],
                                          *(m[k] for k in data.AMOUNTS)) for m in report["months"]])
                months.update(row[0] for row in totals)
                supplier = db.sql("""
                    select a.supplier_uei, sum(greatest(t.signed_obligation,0)) as pos
                    from landing.transactions t join landing.awards a using(run_id,award_id)
                    group by 1 order by pos desc limit 1
                """).fetchone()
                top = report["suppliers"][0]
                self.assertEqual(supplier, (top["supplier_uei"], top["positive_obligations"]))
                self.assertAlmostEqual(supplier[1] / report["totals"]["positive_obligations"],
                                       top["positive_obligation_share"], places=11)
        for month in months:
            summary, changes = data.compare(self.meta, self.reports, self.changes, self.old, self.new, month)
            self.assertEqual(summary["residual"], 0)
            self.assertEqual(sum(c["contribution"] for c in changes), summary["difference"])

    def test_november_evidence_and_export(self):
        if self.new != "20261212T210924Z-4b1c00a0ad31" or self.old != "20261128T075845Z-ef7a866c9702":
            self.skipTest("requires Milestone 6 pair")
        s, changes = data.compare(self.meta, self.reports, self.changes, self.old, self.new, "2026-11")
        self.assertEqual([s[k] for k in ("old_total", "new_total", "difference", "explained", "residual")],
                         list(map(Decimal, ["1650181.21", "2207436.64", "557255.43", "557255.43", "0"])))
        record, = changes
        self.assertEqual(record["contract"], "80AFRC25FA053")
        self.assertEqual(data.evidence(record["new"])["modification_number"], "P00004")
        with self.assertRaises(ValueError):
            data.evidence(dict(record["new"], source_file="../outside.json"))
        with self.assertRaises(ValueError):
            data.evidence(dict(record["new"], source_sha256="bad"))
        exported = json.loads(data.export(self.meta, self.reports, [self.old, self.new], summary=s, changes=changes))
        self.assertEqual(exported["changes"][0]["contribution"], "557255.43")
        self.assertEqual(exported["metric_version"], self.meta["metric"])
        self.assertEqual(exported["cohort_version"], self.meta["cohort"])
        self.assertEqual(exported["observations"][self.new]["collection_started_at"][:10], "2026-12-12")

    def test_selection_and_failures(self):
        result, changes = data.compare(self.meta, self.reports, self.changes, self.old, self.old, "2026-11")
        self.assertEqual((result["difference"], changes), (0, []))
        with self.assertRaises(ValueError):
            data.compare(self.meta, self.reports, self.changes, self.new, "other", "2026-11")
        with patch.dict(self.reports[self.old], warnings=["unresolved"]), self.assertRaises(ValueError):
            data.compare(self.meta, self.reports, self.changes, self.old, self.new, "2026-11")
        with patch("dashboard.reporting.Path.read_text", return_value=json.dumps(dict(self.meta, status="failed"))):
            with self.assertRaises(ValueError):
                data.publication()

    def test_pages(self):
        app = AppTest.from_file(str(data.ROOT / "dashboard/app.py"), default_timeout=30).run()
        self.assertFalse(app.exception or app.error)
        self.assertEqual(len(app.metric), 3)
        self.assertEqual(len(app.dataframe), 2)
        app.radio[0].set_value("What changed?").run()
        self.assertFalse(app.exception or app.error)
        self.assertEqual(app.metric[-1].value, "$0.00")
        if self.new == "20261212T210924Z-4b1c00a0ad31" and self.meta["month"] == "2026-11":
            self.assertEqual(app.dataframe[0].value.iloc[0]["Modification"], "P00004")
            app.selectbox[2].select("2025-09").run()
            self.assertEqual(app.metric[2].value, "$0.00")
            self.assertEqual(len(app.dataframe[0].value), 2)
        with patch.object(data, "publication", side_effect=FileNotFoundError):
            app.run()
            self.assertTrue(app.error)
            self.assertFalse(app.metric)
