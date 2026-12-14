"""Offline Dagster recovery checks using the two local November report archives."""
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

import duckdb

from orchestration import pipeline as flow

OLD = "20261128T075845Z-ef7a866c9702"
NEW = "20261212T210924Z-4b1c00a0ad31"


def options(*source):
    return flow.arguments(["--old", OLD, "--month", "2026-11", "--metric", flow.compare.METRIC,
                           "--cohort", flow.cohort.VERSION, *(source or ("--new", NEW))])


@unittest.skipUnless(all((flow.cohort.run_directory() / k / "manifest.json").exists()
                         for k in (OLD, NEW)), "requires both project-local source archives")
class PipelineTests(unittest.TestCase):
    def setUp(self):
        temp = flow.pilot.ROOT / ".tmp"
        temp.mkdir(exist_ok=True)
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory(dir=temp)))
        self.http = self.enterContext(patch.object(flow.pilot, "urlopen",
                                                   side_effect=AssertionError("live HTTP disabled")))

    def failure(self, args, stage):
        before = set(self.home.glob("executions/*/execution.json"))
        with self.assertRaisesRegex(RuntimeError, "Dagster execution failed"):
            flow.run_pipeline(args, self.home)
        path, = set(self.home.glob("executions/*/execution.json")) - before
        state = json.loads(path.read_text())
        self.assertEqual(state["stages"][stage]["status"], "failed")
        self.assertEqual(state["stages"]["publication"]["status"], "skipped")
        return state

    def test_exclusion_and_incompatible_selection(self):
        with flow.exclusive(self.home / "writer.lock"), self.assertRaisesRegex(RuntimeError, "writer"):
            flow.run_pipeline(options(), self.home)
        args = options()
        args.metric = "v2"
        state = self.failure(args, "collection")
        self.assertIn("Incompatible metric", state["stages"]["collection"]["error"])
        self.http.assert_not_called()

    def test_interrupted_refresh_and_resume_id(self):
        # Use a disposable copy of the catalog and baseline manifest. Interrupt
        # before the first response and check the next session reuses its ID.
        root = self.home / "project"
        for file in (flow.cohort.COHORT_PATH, Path("data/raw/nasa_cohort") / OLD / "manifest.json"):
            (root / file).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(flow.pilot.ROOT / file, root / file)
        self.http.side_effect = KeyboardInterrupt
        with patch.object(flow.pilot, "ROOT", root):
            first = self.failure(options("--refresh"), "collection")
            key = first["new_run"]
            self.assertEqual(first["stages"]["validation"]["status"], "skipped")
            second = self.failure(options("--resume", key), "collection")
            self.assertNotEqual(first["dagster_run_id"], second["dagster_run_id"])
            self.assertEqual(second["new_run"], key)
            manifest = flow.cohort.read_json(flow.cohort.run_directory() / key / "manifest.json")
            self.assertEqual(len(manifest["sessions"]), 2)
            self.assertEqual(self.http.call_count, 2)
            self.assertFalse((self.home / "current.json").exists())

    def test_reload_completed_run(self):
        _, base = flow.baseline.find_baseline()
        snapshot = flow.validate(NEW, base["cohort_sha256"])
        with duckdb.connect() as db:
            db.execute(flow.baseline.DDL)
            for _ in range(2):
                flow.compare.load(db, snapshot)
                self.assertEqual(db.sql("""
                    select (select count(*) from landing.ingestion_runs),
                           (select count(*) from landing.awards),
                           count(*), count(distinct (run_id,award_id,transaction_id))
                    from landing.transactions
                """).fetchone(), (1, 200, 999, 999))

    def test_failures_then_recovery(self):
        pointer = self.home / "current.json"
        original = flow.run_pipeline(options(), self.home)
        saved = pointer.read_bytes()
        hashes = {path: flow.cohort.digest(path) for path in original["outputs"].values()}
        real_digest = flow.cohort.digest

        def corrupt_one(path):
            if NEW in path.parts and path.name.endswith("attempt-1.json"):
                return "wrong hash"
            return real_digest(path)

        with patch.object(flow.cohort, "digest", side_effect=corrupt_one):
            failed = self.failure(options(), "validation")
            self.assertIn("Invalid response archive", failed["stages"]["validation"]["error"])
            self.assertEqual(failed["stages"]["warehouse"]["status"], "skipped")
        self.assertEqual(pointer.read_bytes(), saved)

        project = self.home / "broken_dbt"
        shutil.copytree(flow.PROJECT, project, ignore=shutil.ignore_patterns("target", "logs"))
        (project / "tests/warehouse/controlled_failure.sql").write_text("select 1 as unexpected_row")
        with patch.object(flow, "PROJECT", project):
            failed = self.failure(options(), "dbt_checks")
            self.assertEqual(failed["stages"]["comparison"]["status"], "skipped")
            log = self.home / "executions" / failed["dagster_run_id"] / OLD / "build.log"
            self.assertIn("controlled_failure", log.read_text())
        self.assertEqual(pointer.read_bytes(), saved)
        self.assertEqual(hashes, {path: real_digest(path) for path in hashes})

        with duckdb.connect(str(original["outputs"]["comparison"]), read_only=True) as reader:
            recovered = flow.run_pipeline(options(), self.home)
            self.assertEqual(reader.sql("select count(*) from landing.transactions").fetchone(), (1987,))
        self.assertNotEqual(pointer.read_bytes(), saved)
        result = json.loads(pointer.read_text())
        self.assertEqual(result["dagster_run_id"], recovered["dagster_run_id"])
        self.assertEqual([result["summary"][k] for k in
                          ("old_total", "new_total", "difference", "explained", "residual")],
                         ["1650181.21", "2207436.64", "557255.43", "557255.43", "0.00"])
        with duckdb.connect(result["outputs"]["comparison"], read_only=True) as db:
            self.assertEqual(db.sql("""select count(*), count(distinct (run_id,award_id,transaction_id))
                                        from landing.transactions""").fetchone(), (1987, 1987))
        self.http.assert_not_called()
