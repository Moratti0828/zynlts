"""Archived diagnostics must reproduce the original rows, including failed attempts."""
from collections import Counter
import json
from pathlib import Path
import unittest

from backend.archive import response_errors

ROOT = Path(__file__).resolve().parents[1]


class ArchiveTests(unittest.TestCase):
    def test_october_cases_match_original_runs(self):
        archive = response_errors(ROOT)
        self.assertEqual(archive["counts"]["attempts"], 1862)
        self.assertEqual(len(archive["cases"]), 218)
        self.assertEqual(Counter(row["error"] for row in archive["cases"]), {
            "refusal_contains_answer_or_evidence": 137,
            "拒答的unit必须为空": 69,
            "empty_substantive_answer": 9,
            "模型未返回有效JSON，原始响应保留并计失败": 3,
        })
        originals = {}
        for run_id, path in archive["runs"].items():
            run = json.loads((ROOT / path).read_bytes())
            self.assertEqual(run["id"], run_id)
            originals[run_id] = {row["attempt_id"]: row for row in run["results"]}
        for row in archive["cases"]:
            original = originals[row["run_id"]][row["attempt_id"]]
            with self.subTest(attempt=row["attempt_id"]):
                for key in ("article_id", "question_id", "model_id", "raw_response", "error", "metrics"):
                    self.assertEqual(row[key], original[key])
                self.assertEqual(row["frozen_question"]["prompt"], original["question"])
