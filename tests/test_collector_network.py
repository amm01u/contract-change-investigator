"""Offline tests at urllib's transport boundary. All archives are disposable."""
from contextlib import redirect_stdout
from datetime import UTC, datetime, timedelta
from email.message import Message
from email.utils import format_datetime
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.request import HTTPSHandler, HTTPHandler, Request

from src.ingestion import nasa_cohort as cohort
from src.ingestion import nasa_pilot as pilot


def response(status, **headers):
    stream = io.BytesIO(b"{}")
    stream.code = stream.status = status
    stream.msg = "simulated"
    stream.headers = Message()
    for key, value in headers.items():
        stream.headers[key] = value
    stream.info = lambda: stream.headers
    return stream


class CollectorNetworkTests(unittest.TestCase):
    def setUp(self):
        folder = pilot.ROOT / ".tmp"
        folder.mkdir(exist_ok=True)
        root = self.enterContext(tempfile.TemporaryDirectory(dir=folder))
        self.enterContext(patch.object(pilot, "ROOT", Path(root)))
        self.enterContext(redirect_stdout(io.StringIO()))
        self.start = datetime(2026, 1, 1, tzinfo=UTC)
        self.elapsed = 0
        self.enterContext(patch.object(pilot, "utc_now", side_effect=self.clock))
        self.enterContext(patch.object(pilot.time, "monotonic", side_effect=lambda: self.elapsed))
        self.enterContext(patch.object(pilot.time, "sleep", side_effect=self.advance))
        self.transport = self.enterContext(patch.object(HTTPSHandler, "https_open"))
        self.http = self.enterContext(patch.object(HTTPHandler, "http_open",
                                                   side_effect=AssertionError("HTTP contacted")))
        self.enterContext(patch("socket.getaddrinfo", side_effect=AssertionError("network access")))

    def clock(self):
        return self.start + timedelta(seconds=self.elapsed)

    def advance(self, seconds):
        self.elapsed += seconds

    def test_initial_origin(self):
        for origin in ("http://api.usaspending.gov", "https://api.usaspending.gov.example",
                       "https://api.usaspending.gov:444", "https://user@api.usaspending.gov",
                       "https://api.usaspending.gov@other.example"):
            with self.assertRaises(pilot.CollectionStopped):
                pilot.urlopen(Request(origin + "/"), 20)
        self.transport.assert_not_called()
        self.transport.return_value = response(200)
        pilot.urlopen(Request(pilot.BASE + ":443/"), 20).close()
        self.transport.assert_called_once()

    def test_redirects_never_followed(self):
        for location in ("https://other.example/", "http://api.usaspending.gov/", "/elsewhere"):
            for status in (301, 302, 303, 307, 308):
                with self.subTest(status=status, location=location):
                    self.transport.reset_mock()
                    self.transport.side_effect = [response(status, Location=location)]
                    run = pilot.Run()
                    with self.assertRaisesRegex(pilot.CollectionStopped, "Blocked HTTP redirect"):
                        run.request("/test", "detail")
                    self.transport.assert_called_once()
                    self.http.assert_not_called()
                    self.assertIn("Blocked", run.manifest["requests"][0]["error"])

    def test_both_formats(self):
        for value in ("12", format_datetime(self.start + timedelta(seconds=12), usegmt=True)):
            self.elapsed = 0
            self.transport.side_effect = [response(429, **{"Retry-After": value}), response(200)]
            self.assertEqual(pilot.Run().request("/test", "detail"), {})
            self.assertEqual(self.elapsed, 12)

    def test_final_attempt_cooldown_applies_to_next_award(self):
        run = pilot.Run()
        self.transport.side_effect = [response(503), response(503),
                                      response(429, **{"Retry-After": "17"}), response(200)]
        with self.assertRaises(pilot.RequestFailed):
            run.request("/first", "first")
        self.assertEqual(self.elapsed, 3)
        run.request("/second", "second")
        self.assertEqual(self.elapsed, 20)

    def test_stop_and_resume(self):
        run = cohort.CohortRun("refresh")
        ids = ["CONT_AWD_FIRST", "CONT_AWD_SECOND"]
        run.manifest.update(selected_award_ids=ids, candidate_count=2)
        self.transport.side_effect = [response(429, **{"Retry-After": "180"}), response(200)]
        with patch.object(cohort, "freeze_or_read_cohort", return_value=ids):
            self.assertEqual(cohort.execute(run), 1)
        self.assertEqual(run.manifest["awards"][ids[1]]["passes"], [])
        path = run.folder / "manifest.json"
        saved = path.read_bytes()
        manifest = cohort.read_json(path)
        self.assertEqual(manifest["status"], "incomplete")
        self.assertEqual(manifest["resume_after"], (self.start + timedelta(seconds=180)).isoformat())
        self.advance(179)
        with self.assertRaisesRegex(pilot.CollectionStopped, "paused until"):
            cohort.CohortRun(None, manifest["run_id"])
        self.assertEqual(saved, path.read_bytes())
        self.transport.assert_called_once()
        self.advance(1)
        resumed = cohort.CohortRun(None, manifest["run_id"])
        self.assertEqual(resumed.request("/test", "detail"), {})
        self.assertNotIn("resume_after", resumed.manifest)

    def test_long_http_date_blocks_fresh_command(self):
        run = cohort.CohortRun("refresh")
        until = self.start + timedelta(seconds=90)
        self.transport.side_effect = [response(503, **{"Retry-After": format_datetime(until, usegmt=True)})]
        with self.assertRaises(pilot.CollectionStopped):
            run.request("/first", "first")
        stderr = io.StringIO()
        with patch("sys.argv", ["nasa_cohort", "refresh"]), patch("sys.stderr", stderr):
            with self.assertRaises(SystemExit) as stopped:
                cohort.main()
        self.assertEqual(stopped.exception.code, 1)
        self.assertIn("paused until", stderr.getvalue())
        self.assertEqual(len(list(cohort.run_directory().glob("*/manifest.json"))), 1)
        self.transport.assert_called_once()
        self.advance(90)
        pilot.check_saved_cooldowns()

    def test_missing_and_malformed_headers(self):
        for headers in ({}, {"Retry-After": "later"}, {"Retry-After": "-2"}):
            self.elapsed = 0
            self.transport.reset_mock()
            self.transport.side_effect = [response(429, **headers) for _ in range(3)]
            with self.assertRaises(pilot.RequestFailed):
                pilot.Run().request("/test", "detail")
            self.assertEqual(self.transport.call_count, 3)
            self.assertEqual(self.elapsed, 3)
