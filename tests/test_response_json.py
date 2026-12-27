"""Ambiguous JSON must never become a correct answer via last-field-wins decoding."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from backend.experiment_v2 import parse_response

ROOT = Path(__file__).resolve().parents[1]
DUPLICATE = r'{"answer":"wrong","\u0061nswer":"Paris","abstain":false,"unit":"","evidence_ids":[],"confidence":1}'


class ResponseJSONTests(unittest.TestCase):
    def test_duplicate_after_decoding_escapes_is_an_invalid_response(self):
        with self.assertRaisesRegex(ValueError, "重复字段"):
            parse_response(DUPLICATE)

    def test_ambiguous_external_file_is_rejected_before_writing_scores(self):
        with tempfile.TemporaryDirectory() as tmp:
            inputs, output = Path(tmp) / "input.json", Path(tmp) / "report.json"
            inputs.write_text('[{"response":' + DUPLICATE + '}]', encoding="utf-8")
            result = subprocess.run([sys.executable, "scripts/score_benchmark_v2.py", "--bank",
                "data/annotation/dev-collection40-20261025.json", "--responses", str(inputs), "--model-ids",
                "fixture", "--allow-draft", "--output", str(output)], cwd=ROOT, capture_output=True, encoding="utf-8")
            self.assertEqual(result.returncode, 2)
            self.assertIn("重复字段", result.stderr)
            self.assertFalse(output.exists())
