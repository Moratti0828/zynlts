"""Q14 source comparison and invariance under changes outside the routed set."""
from hashlib import sha1, sha256
from pathlib import Path
import tempfile
import unittest

from scripts import verify_sv_current as review


class PublicSourceComparison(unittest.TestCase):
    def test_offline_scope_never_claims_external_execution(self):
        report = review.verify()
        self.assertIsNone(report["files_read_from_supplied_tree"])
        self.assertFalse(report["third_party_confirmation"])
        self.assertFalse(report["peer_code_executed"])
        self.assertEqual(report["archived_cases"], 20)
        self.assertEqual([(d["line"], d["affects_final_gate"]) for d in report["discrepancies"]],
                         [(3, True), (13, False)])

    def test_missing_file_cannot_be_replaced_with_offline_results(self):
        with tempfile.TemporaryDirectory() as tmp, self.assertRaises(FileNotFoundError):
            review.verify(Path(tmp))

    def test_source_identity_raw_bytes_and_function_without_execution(self):
        raw = b"raise RuntimeError()\n\ndef gate(a):\n    return a\n"
        blob = sha1(b"blob %d\0" % len(raw) + raw, usedforsecurity=False).hexdigest()
        digest = sha256(raw).hexdigest()
        source = review.compare_source(raw, blob, digest, "gate")
        self.assertEqual(source["lines"], [3, 4])
        self.assertEqual(source["function_sha256"], sha256(raw[raw.index(b"def gate"):]).hexdigest())
        for case in [(raw, "0" * 40, digest, "gate"), (raw, blob, "0" * 64, "gate"),
                     (raw.replace(b"\n", b"\r\n"), blob, digest, "gate"), (raw, blob, digest, "other")]:
            with self.subTest(case=case), self.assertRaises(ValueError):
                review.compare_source(*case)

    def test_offsets_are_counterfactuals_and_nonpositive_gaps_never_pass(self):
        edge = review.sweep(15, 25)
        self.assertEqual((edge["offsets"], edge["integer_pass"], edge["percent_pass"]), (912, 912, 591))
        self.assertEqual((edge["adjacent_percent_flips"], edge["adjacent_integer_flips"]), (114, 0))
        for gain, gap, expected in [(14, 25, 0), (16, 25, 912), (15, 0, 0), (15, -1, 0)]:
            result = review.sweep(gain, gap)
            self.assertEqual(result["integer_pass"], expected)
            self.assertEqual(result["disagreements"], 0)
