"""Ensure stale comparisons are detected even without access to a full Git history."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts import verify_peer as gate, peer_sensitivity as sensitivity


def rows(name):
    return [json.loads(line) for line in (gate.ROUND / name).read_bytes().splitlines()]


class PeerSensitivityTests(unittest.TestCase):
    def test_local_inputs_are_checked_before_any_probe_runs(self):
        gate.verify_inputs()
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)
            for path in (*gate.LOCAL_PINS, "after.jsonl"):
                (directory / path).write_bytes((gate.ROUND / path).read_bytes())
            with patch.object(gate, "ROUND", directory), patch.object(gate, "execute") as execute:
                for name in gate.LOCAL_PINS:
                    path = directory / name
                    raw = path.read_bytes()
                    path.write_bytes(raw + b' ')
                    with self.subTest(name=name), self.assertRaisesRegex(ValueError, "SHA-256"):
                        gate.main()
                    path.write_bytes(raw)
                execute.assert_not_called()

    def test_staging_stops_on_unknown_bytes(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(sensitivity, 'git', return_value=b'unexpected'):
            with self.assertRaisesRegex(ValueError, "source mismatch"):
                sensitivity.stage(Path(temp))
            self.assertEqual(list(Path(temp).iterdir()), [])

    def test_controls_distinguish_old_intermediate_and_current(self):
        original, intermediate, after = (rows(p) for p in ("4359717.jsonl", "before.jsonl", "after.jsonl"))
        extra, fixed = sensitivity.old_supplement(), rows("after-extra.jsonl")
        self.assertEqual(len(extra[0]["plan"]), 4)
        self.assertEqual(len(rows("before-extra.jsonl")[0]["plan"]), 2)
        report = sensitivity.compare(original, extra, after, fixed)
        self.assertEqual((report["peer_changed"], report["local_changed"]), (11, 5))
        self.assertEqual(report["independent_signoff"], False)
        for stale in (intermediate, after):
            with self.assertRaisesRegex(ValueError, "pre-fix"):
                sensitivity.compare(stale, extra, after, fixed)
        with self.assertRaisesRegex(ValueError, "pre-fix"):
            sensitivity.compare(original, extra, after, extra)

    def test_rows_are_sorted_by_probe_not_reordered_or_coerced(self):
        self.assertRaisesRegex(ValueError, "Missing", sensitivity.differences, [{"case": "a"}], [])
        self.assertRaisesRegex(ValueError, "Different", sensitivity.differences,
                               [{"case": "a"}], [{"case": "b"}])
        self.assertEqual(len(sensitivity.differences([{"case": "a", "v": False}],
                                                     [{"case": "a", "v": 0}])), 1)
