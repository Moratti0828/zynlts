"""History is read-only and counts inference separately from replay and timing."""
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from backend import study_history as history

ROOT = Path(__file__).resolve().parents[1]


class StudyHistoryTest(unittest.TestCase):
    def test_comparisons_and_microbenchmark(self):
        with patch("backend.experiment_v2.call_model", side_effect=AssertionError("unexpected inference")):
            result = history.studies(ROOT)
        first, second = result["comparisons"]
        self.assertEqual([(r["id"], r["calls"], r["pairs"]) for r in (first, second)],
                         [("dev-pair-01", 64, 32), ("dev-id-02", 64, 32)])
        self.assertEqual([first[k]["correct"] for k in "AB"], [18, 18])
        self.assertEqual([second[k]["correct"] for k in "AB"], [16, 16])
        self.assertEqual([second[k]["joint_answerable"] for k in "AB"], [2, 6])
        for record in result["comparisons"]:
            report = json.loads((ROOT / record["source"]).read_bytes())
            for arm in "AB":
                self.assertEqual(record[arm], report["groups"]["all"][arm])
        timing = result["engineering"]
        self.assertEqual((timing["id"], timing["cases"], timing["rounds"], timing["outputs"]),
                         ("EXP-001", 26, 3, 3120))
        self.assertIs(timing["identical"], True)
        self.assertAlmostEqual(timing["baseline_ms"], 16.380, places=3)
        self.assertAlmostEqual(timing["candidate_ms"], 12.949, places=3)
        self.assertNotIn("calls", timing)

    def test_completed_demo_exports_only(self):
        demos = history.studies(ROOT)["demos"]
        self.assertEqual(len(demos), 4)
        self.assertEqual(len({d["id"] for d in demos}), 4)
        self.assertEqual(sum(d["calls"] for d in demos), 8)
        self.assertEqual(sum(d["errors"] for d in demos), 0)
        for entry in demos:
            raw = history.archived_demo(ROOT, entry["id"])
            self.assertEqual(raw, json.loads((ROOT / entry["source"]).read_bytes()))
            self.assertEqual(raw["status"], "completed")
            self.assertEqual(entry["calls"], len(raw["attempts"]))
            self.assertEqual(entry["correct"], sum(r["metrics"]["answer_correct"] for r in raw["results"]))

    def test_unknown_run_cannot_read_another_path(self):
        for rid in ("run-123456abcdef", "../delivery", "local-en/plan.json", None):
            with self.subTest(run=rid), self.assertRaises(KeyError):
                history.archived_demo(ROOT, rid)

    def test_changed_inputs_do_not_produce_history_totals(self):
        read = Path.read_bytes
        for path in ("output/live-demo-20261026/delivery.json",
                     "output/live-demo-20261026/browser-server/verification.json",
                     "output/live-demo-20261026/local-zh/run-3c2034d26172.json",
                     "evidence/dev-pair-01/complete.json",
                     "evidence/dev-id-02/rows.jsonl",
                     "evidence/EXP-001-20261117/result.json"):
            def tamper(p):
                return b'{}' if p == ROOT / path else read(p)
            with self.subTest(path=path), patch.object(Path, "read_bytes", tamper), self.assertRaises(ValueError):
                history.studies(ROOT)
