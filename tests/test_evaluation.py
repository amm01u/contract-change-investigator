"""Offline integrity and scoring checks. No model calls."""
import copy
import unittest

from evals.run import HERE, read, hashfile
from evals.score import score, summarize


class EvaluationTests(unittest.TestCase):
    def test_case_freeze(self):
        manifest=read("case-freeze.json")
        for path,expected in manifest["hashes"].items():
            self.assertEqual(hashfile(HERE/path),expected)
        for split,count in [("dev",10),("held",20)]:
            cases=read(split+".json")
            key=read(split+"-key.json")
            self.assertEqual(len(cases),count)
            self.assertEqual({c["id"] for c in cases}, set(key))
            for c in cases:
                self.assertNotIn("answerable", c)
                self.assertNotIn("sql",c)
                if split=="held":
                    self.assertNotEqual(c["context"]["month"],"2026-11")

    def test_failures_stay_in_denominator(self):
        case=read("runs/dev1/dev01-A.json")
        key=read("dev-key.json")["dev01"]
        rows=[]
        for failure in ("failed","timeout","rejected","missing"):
            event=dict(case,answer=None,outcome=failure)
            rows.append(score(event,key,{},[]))
        metrics=summarize(rows)
        self.assertEqual(metrics["success_answerable"],[0,4])
        self.assertEqual(metrics["incomplete"],[4,4])
        self.assertEqual(len(metrics["outcomes"]),4)

    def test_forged_amount_and_evidence_fail(self):
        event=copy.deepcopy(read("runs/dev1/dev01-A.json"))
        event["answer"]["summary"]["difference"]="111.00"
        event["answer"]["evidence_ids"]=["made-up"]
        result=score(event,read("dev-key.json")["dev01"],{},[])
        self.assertFalse(result["success"])
        self.assertFalse(result["numerical"])
        self.assertFalse(result["ref_valid"])
