"""Portable release checks, without published warehouses or live requests."""
from decimal import Decimal
import gzip
from hashlib import sha256
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts import sample


class SampleTests(unittest.TestCase):
    def test_sample_reconciles_without_network(self):
        with patch("socket.getaddrinfo", side_effect=AssertionError("No network")):
            result, row = sample.run()
        self.assertEqual(result, (12, 13, Decimal("1650181.21"), Decimal("2207436.64"),
                                  Decimal("557255.43"), Decimal("557255.43"), 0, "verified"))
        self.assertEqual(row["modification_number"], "P00004")
        for field, bad in (("source_row", 4), ("transaction_id", "made-up"),
                           ("signed_obligation", 0), ("source_file", "../another.json"),
                           ("run_id", "wrong observation")):
            with self.subTest(field=field), self.assertRaises(ValueError):
                sample.validate_evidence({**row, field: bad})

    def test_modified_extract_is_rejected(self):
        scratch = sample.ROOT / ".tmp"
        scratch.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=scratch) as work:
            for name in ("manifest.json", "later.json"):
                (Path(work)/name).write_bytes((sample.SAMPLE/name).read_bytes())
            with (Path(work)/"later.json").open("ab") as file:
                file.write(b" ")
            with self.assertRaisesRegex(ValueError, "checksum"):
                sample.snapshot("later.json", Path(work))

    def test_frozen_membership_and_selection(self):
        raw = gzip.decompress((sample.ROOT/"config/nasa_fy2025_v1.json.gz").read_bytes())
        manifest = json.loads((sample.SAMPLE/"manifest.json").read_text())
        self.assertEqual(sha256(raw).hexdigest(), manifest["parent_cohort_sha256"])
        cohort = json.loads(raw)
        self.assertEqual(len(set(cohort["selected_award_ids"])), 200)
        active = set()
        memberships = []
        for name in ("baseline.json", "later.json"):
            _, awards, transactions = sample.snapshot(name)
            memberships.append({a[1] for a in awards})
            active.update(t[1] for t in transactions if t[3].startswith("2026-11"))
        self.assertEqual(memberships, [active,active])
        self.assertTrue(active < set(cohort["selected_award_ids"]))
