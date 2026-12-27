"""Archive verification cannot grant a new acceptance decision for SparseVision."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts import verify_sv_review as audit


class SparseVisionArchiveTests(unittest.TestCase):
    def setUp(self):
        self.rows = [json.loads(line) for line in audit.pinned("results.jsonl").splitlines()]

    def test_disagreements_affect_different_decisions(self):
        report = audit.verify()
        self.assertEqual(report["cases"], 20)
        self.assertEqual(report["inconsistent"], 2)
        self.assertEqual([d["line"] for d in report["discrepancies"]], [3, 13])
        self.assertEqual(report["final_gate_disagreements"], 1)
        self.assertFalse(report["current_peer_version_verified"])
        self.assertFalse(report["peer_code_executed"])

    def test_unrouted_flip_never_changes_exact_check_or_routed_predictions(self):
        for profile in (audit.FIXED, audit.ADDITIVE):
            for numerator, gap, expected in ((14,25,False), (15,25,True), (16,25,True),
                                             (15,0,False), (15,-1,False)):
                a, b = [audit.reconstruct(profile, numerator, gap, bit) for bit in (False, True)]
                self.assertEqual((a["exact"], b["exact"]), (expected, expected))
                self.assertEqual(a["routed_prediction_sha256"], b["routed_prediction_sha256"])
                self.assertEqual(a["reported"] != b["reported"], (numerator, gap) == (15, 25))
                if gap <= 0:
                    self.assertIsNone(b["display_fraction"])

    def test_omit_duplicate_relabel_and_corrected_summary_are_rejected(self):
        for changes in (dict(exact=1), dict(reported=True), dict(correct_dense=1251),
                        dict(routed_prediction_sha256="0" * 64), dict(part_of_final_gate=False)):
            rows = list(self.rows)
            rows[2] = {**rows[2], **changes}
            with self.subTest(changes=changes), self.assertRaisesRegex(ValueError, "row 3"):
                audit.check(rows)
        for rows in (self.rows[:-1], self.rows[:1] + self.rows[2:3] + self.rows[2:],
                     self.rows[:-1] + [dict(case="summary", total=20, inconsistent=0)]):
            with self.assertRaises(ValueError):
                audit.check(rows)

    def test_source_pin_survives_windows_newlines_but_rejects_edits(self):
        raw = audit.pinned("results.jsonl")
        with tempfile.TemporaryDirectory() as tmp, patch.object(audit, "ARCHIVE", Path(tmp)):
            path = Path(tmp) / "results.jsonl"
            path.write_bytes(raw.replace(b"\n", b"\r\n"))
            self.assertEqual(audit.pinned(path.name), raw)
            path.write_bytes(raw.replace(b'"case": "source"', b'"case": "modified"'))
            with self.assertRaisesRegex(ValueError, "bytes"):
                audit.pinned(path.name)
