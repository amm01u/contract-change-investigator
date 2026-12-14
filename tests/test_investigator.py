"""Controlled planner tests with real, read-only Milestone 6 SQL and source evidence."""
import copy
from decimal import Decimal
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from src.agent import investigator as agent
from src.agent.tools import data, Investigation, TOOLS


def planner(*names):
    calls = iter(names)
    def step(messages, remaining, options):
        return {"eval_count": 12, "message": {"content": json.dumps({"choice": next(calls)})}}
    return step


@unittest.skipUnless((data.HOME / "current.json").exists(), "requires published pair")
class AgentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pub = data.publication()
        cls.keys = list(cls.pub[1])
        if cls.keys != ["20261128T075845Z-ef7a866c9702", "20261212T210924Z-4b1c00a0ad31"]:
            raise unittest.SkipTest("requires verified November pair")
        cls.scope = Investigation(cls.pub, *cls.keys, "2026-11")

    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory(dir=data.ROOT / ".tmp")))

    def ask(self, question, *names):
        return agent.investigate(self.pub, *self.keys, "2026-11", question, model=planner(*names),
                                 audit=self.folder)

    def test_six_tools_and_remainders(self):
        for name in TOOLS:
            args = {"contract": "80AFRC25FA053", "limit": 1} if name == "get_contract_history" else {}
            _, result = self.scope.call(name, args)
            self.assertEqual(set(result["observations"]), set(self.keys))
            self.assertTrue(result["complete"])
            if name == "get_contract_history":
                self.assertTrue(result["truncated"])
                self.assertEqual(result["aggregate_usd"], result["records"][0]["amount"]+result["remainder_usd"])
        september = Investigation(self.pub, *self.keys, "2025-09")
        _, page = september.call("get_changed_records", {"limit": 1})
        self.assertEqual((page["full_count"], page["remainder_count"]), (2, 1))
        self.assertNotIn("description", agent.compact(page))
        for name, args in [("sql", {}), ("get_changed_records", {"limit": 999}),
                           ("get_contract_history", {"contract": "../../outside"}),
                           ("compare_metric", {"sql": "write"})]:
            with self.assertRaises(ValueError):
                self.scope.call(name, args)

    def test_explanation_and_validation(self):
        q = "Explain the change and drill into 80AFRC25FA053 P00004."
        event = self.ask(q, "compare_metric", "get_changed_records",
                         "get_contract_history 80AFRC25FA053 P00004", "DONE")
        answer = event["answer"]
        self.assertEqual(answer["status"], "verified")
        self.assertEqual(answer["summary"]["difference"], Decimal("557255.43"))
        self.assertEqual(answer["history"]["records"][0]["modification"], "P00004")
        self.assertEqual(len(answer["evidence_ids"]), 1)
        self.assertTrue(answer["observations"][self.keys[0]]["response_window_started_at"].startswith("2026-12-01"))
        results = {a["tool"]: self.scope.call(a["tool"], a["arguments"])[1] for a in event["activity"]}
        for field in ("amount", "citation"):
            tampered = copy.deepcopy(answer)
            if field == "amount":
                tampered["summary"]["difference"] += 1
            else:
                tampered["evidence_ids"].append("invented")
            with self.assertRaises(ValueError):
                agent.validate_answer(tampered, self.scope, results, q)

    def test_missing_ambiguity_and_refusal(self):
        self.assertIn("clarification", self.ask("Compare September"))
        self.assertTrue(agent.clarify("Why?", None, None, None))
        with patch.object(data, "evidence", side_effect=FileNotFoundError):
            answer = self.ask("What changed?", "compare_metric", "get_changed_records", "DONE")["answer"]
            self.assertEqual(answer["status"], "partial")
            self.assertFalse(answer["evidence_ids"])
        answer = self.ask("Was it late?", "compare_metric", "get_changed_records", "DONE")["answer"]
        self.assertEqual(answer["status"], "partial")
        self.assertIn("cannot be established", str(answer["unresolved"]))

    def test_boundaries(self):
        event = self.ask("Explain", "read_file", "sql")
        self.assertEqual(len(event["activity"]), 2)
        self.assertEqual(event["answer"]["status"], "insufficient_evidence")
        with patch.object(agent, "MAX_CALLS", 1):
            self.assertEqual(self.ask("Explain", "compare_metric")["answer"]["status"], "partial")
        with patch.object(agent, "OUTPUT_TOKENS", 12):
            self.assertEqual(self.ask("Explain", "compare_metric")["answer"]["status"], "partial")

    def test_page_unavailable_and_context_reset(self):
        with patch.object(agent, "local_api", side_effect=ConnectionRefusedError), patch.object(
                agent, "investigate", side_effect=lambda *a: self.original(*a, audit=self.folder)):
            app = AppTest.from_file(str(data.ROOT / "dashboard/app.py"), default_timeout=30).run()
            app.radio[0].set_value("Ask the investigator").run()
            self.assertTrue(app.info)
            for box, key in zip(app.selectbox, self.keys + ["2026-11"]):
                box.select(key)
            app.run()
            app.text_input[0].set_value("What changed?")
            app.button[0].click().run()
            self.assertFalse(app.exception)
            self.assertIn("unavailable", app.warning[0].value)
            app.selectbox[2].select("2025-09").run()
            self.assertFalse(app.warning)
            for page in ("Overview", "What changed?"):
                app.radio[0].set_value(page).run()
                self.assertTrue(app.metric)
                self.assertFalse(app.exception)

    original = staticmethod(agent.investigate)
