"""Regression checks for failures that the peer's print-only scripts cannot signal."""
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import verify_peer as gate


class PeerGateTests(unittest.TestCase):
    def test_source_changes_allowed_but_behavior_and_count_checked(self):
        fixture = gate.ROUND / "after.jsonl"
        rows = [json.loads(line) for line in fixture.read_bytes().splitlines()]
        rows[0]["blob"] = "f" * 40

        def replay():
            stdout = "\n".join(json.dumps(row) for row in rows)
            with patch.object(subprocess, "run", return_value=subprocess.CompletedProcess([], 0, stdout)):
                return gate.replay(gate.RECEIPTS / "original.py", fixture, 20)

        self.assertEqual(replay()[0]["blob"], "f" * 40)
        rows[4]["queued"] = True
        with self.assertRaisesRegex(ValueError, "queued"):
            replay()
        rows.pop()
        with self.assertRaisesRegex(ValueError, "need 20 rows"):
            replay()

    def test_receipt_allows_crlf_but_not_rewritten_data(self):
        data = (gate.ROUND / "after.jsonl").read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "receipt.jsonl"
            path.write_text(data, encoding="utf-8", newline="\r\n")
            gate.frozen(path, gate.RECEIPT_SHA256)
            path.write_text(data.replace("false", "true", 1), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                gate.frozen(path, gate.RECEIPT_SHA256)
