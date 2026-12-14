import io
import json
import tempfile
import unittest
from collections import Counter
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from src.ingestion import nasa_cohort as cohort
from src.ingestion import nasa_pilot as pilot


def award_key(number):
    return f"CONT_AWD_TEST{number:03}_8000_-NONE-_-NONE-"


def discovery_row(number):
    return {"generated_internal_id": award_key(number), "Award ID": f"TEST{number:03}",
            "Awarding Agency": pilot.NASA, "Base Obligation Date": "2025-06-01"}


def page(rows, number, more, **metadata):
    return {"results": rows, "page_metadata": {"page": number, "hasNext": more,
            "next": number + 1 if more else None, **metadata}}


class CohortTests(unittest.TestCase):
    def setUp(self):
        output = pilot.ROOT / ".tmp"
        output.mkdir(exist_ok=True)
        workspace = self.enterContext(tempfile.TemporaryDirectory(dir=output))
        self.workspace = Path(workspace)
        self.enterContext(patch.object(pilot, "ROOT", self.workspace))
        self.enterContext(patch.object(pilot.time, "sleep"))
        self.enterContext(redirect_stdout(io.StringIO()))

    def test_cursor_enumeration_and_lexical_selection(self):
        run = cohort.CohortRun("baseline")
        responses = [
            page([discovery_row(n) for n in range(100, 200)], 1, True,
                 last_record_unique_id=199, last_record_sort_value="TEST199"),
            page([discovery_row(n) for n in range(100)], 2, True,
                 last_record_unique_id=99, last_record_sort_value="TEST099"),
            page([discovery_row(5), discovery_row(200)], 3, False),
        ]
        with patch.object(cohort, "SEARCH_OFFSET_WINDOW", 200), patch.object(
            run, "request", side_effect=responses
        ) as request:
            self.assertEqual(cohort.freeze_or_read_cohort(run), [award_key(n) for n in range(200)])
        last_body = request.call_args.args[2]
        self.assertEqual(last_body["last_record_sort_value"], "TEST099")
        self.assertEqual(last_body["last_record_unique_id"], 99)
        catalog = cohort.read_json(self.workspace / cohort.COHORT_PATH)
        self.assertEqual(catalog["candidate_count"], 201)
        self.assertEqual(catalog["discovery"]["records"], 202)
        self.assertTrue(catalog["discovery"]["crossed_offset_window"])
        self.assertTrue(catalog["discovery"]["pagination_completed"])

    def test_missing_cursor_leaves_discovery_incomplete(self):
        run = cohort.CohortRun("baseline")
        with patch.object(run, "request", return_value=page([discovery_row(1)], 1, True)):
            self.assertEqual(cohort.execute(run), 1)
        self.assertTrue(run.manifest["summary"]["unresolved_discovery"])
        self.assertIn("Missing search cursor", run.manifest["failures"][0]["error"])
        self.assertFalse((self.workspace / cohort.COHORT_PATH).exists())

    def test_resume_preserves_completed_award_and_partial_history(self):
        hits = Counter()

        def fake_api(request, timeout):
            endpoint = request.full_url.removeprefix(pilot.BASE)
            body = json.loads(request.data) if request.data else None
            identity = endpoint
            if endpoint == pilot.SEARCH:
                self.assertEqual(body["filters"], pilot.FILTERS)
                data = page([discovery_row(1), discovery_row(2)], 1, False)
            elif endpoint == pilot.TRANSACTIONS:
                award_id, number = body["award_id"], body["page"]
                self.assertNotIn("filters", body)
                identity = (award_id, number)
                amounts = [5, 0] if number == 1 else [-2]
                rows = [
                    {"id": f"tx-{number}-{i}", "type": "C", "action_date": "2026-01-01",
                     "action_type": None, "action_type_description": None, "description": None,
                     "modification_number": "0", "federal_action_obligation": amount}
                    for i, amount in enumerate(amounts)
                ]
                data = page(rows, number, number == 1)
            elif endpoint.startswith("/api/v2/awards/count/transaction/"):
                data = {"transactions": 3}
            else:
                data = {
                    "generated_unique_award_id": endpoint.split("/")[-2], "piid": "TEST",
                    "category": "contract", "type": "C",
                    "awarding_agency": {"toptier_agency": {"name": pilot.NASA}},
                    "recipient": {}, "description": None, "total_obligation": 3,
                    "date_signed": "2025-06-01",
                }
            hits[identity] += 1
            response = io.BytesIO(json.dumps(data).encode())
            response.status = 200
            return response

        original_replace = Path.replace

        def interrupt_before_publish(path, target):
            if path.suffix == ".pending" and award_key(2) in path.parts and "page-0001" in path.name:
                raise KeyboardInterrupt
            return original_replace(path, target)

        run = cohort.CohortRun("baseline")
        with patch.object(pilot, "urlopen", side_effect=fake_api):
            with patch.object(Path, "replace", interrupt_before_publish):
                self.assertEqual(cohort.execute(run), 1)
            previous = {path: path.read_bytes() for path in run.folder.rglob("*.json")
                        if path.name != "manifest.json"}
            self.assertEqual(run.manifest["summary"]["complete_awards"], 1)
            self.assertEqual(len(list(run.folder.rglob("*.pending"))), 1)
            resumed = cohort.CohortRun(None, run.manifest["run_id"])
            self.assertEqual(cohort.execute(resumed), 0)
            self.assertTrue(all(path.read_bytes() == raw for path, raw in previous.items()))
            self.assertFalse(list(run.folder.rglob("*.pending")))
            self.assertEqual(set(hits.values()), {1})
            self.assertEqual(resumed.manifest["summary"]["transactions"], 6)
            self.assertEqual(resumed.manifest["summary"]["transaction_pages"], 4)
            self.assertEqual([resumed.manifest["summary"][sign] for sign in
                              ("positive", "zero", "negative")], [2, 2, 2])
            self.assertEqual(resumed.manifest["summary"]["unresolved_awards"], [])
            self.assertEqual(len(list(run.folder.rglob("*attempt-*.json"))), 9)

            refresh = cohort.CohortRun("refresh", cohort_sha256=resumed.manifest["cohort_sha256"])
            self.assertEqual(cohort.execute(refresh), 0)
            self.assertNotEqual(refresh.folder, run.folder)
            self.assertEqual(refresh.manifest["selected_award_ids"], resumed.manifest["selected_award_ids"])
            self.assertEqual(hits[pilot.SEARCH], 1)


if __name__ == "__main__":
    unittest.main()
