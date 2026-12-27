"""Synthetic local receipts never count as a partner's execution."""
from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts import peer_receipt as receipt

ROOT = Path(__file__).resolve().parents[1]
OLD = "a" * 40
NEW = "b" * 40


def git_objects(*args):
    """Simulate two object trees even on shallow or source-only checkouts."""
    if args[:2] == ("cat-file", "-t"):
        return b"commit\n"
    revision, name = args[-1].split(":")
    if args[0] == "rev-parse":
        return revision.encode()
    if name == "backend/server.py":
        return revision.encode()
    return (ROOT / name).read_bytes()


def seal(doc):
    doc.pop("checksum", None)
    doc["checksum"] = receipt.digest(receipt.canonical(doc))
    return doc


class ReceiptTests(unittest.TestCase):
    def setUp(self):
        self.git = self.enterContext(patch.object(receipt, "git", side_effect=git_objects))
        hashes, data = receipt.reference(OLD)
        original = receipt.claims(OLD, hashes, data)
        original.update(system="Linux", python="3.11.7", completed_utc="2026-01-05T00:00:00Z")
        self.doc = seal(original)

    def test_static_verification_uses_the_agreed_revision_and_never_runs_receipt_code(self):
        with patch.object(receipt, "execute", side_effect=AssertionError("unexpected execution")):
            receipt.check(self.doc, OLD)
            with self.assertRaises(ValueError):
                receipt.check(self.doc, NEW)
            renamed = seal(dict(self.doc, commit=NEW))
            with self.assertRaises(ValueError):
                receipt.check(renamed, NEW)
        self.git.reset_mock()
        with self.assertRaises(ValueError):
            receipt.check(self.doc, "main")
        self.git.assert_not_called()

    def test_resealed_changes_and_forged_signoff_are_not_accepted(self):
        changes = [("peer_cases", 15), ("recovery_cases", 3), ("dirty", 0),
                   ("identity_verified", True), ("peer_signoff", "signed"), ("reviewer", "someone"),
                   ("file_sha256_lf", {}), ("output_sha256_json", {}), ("model_calls", False)]
        for key, value in changes:
            with self.subTest(key=key), self.assertRaises(ValueError):
                receipt.check(seal({**self.doc, key: value}), OLD)
        bad = deepcopy(self.doc)
        bad["archive"]["legacy_inventory_complete"] = 1
        with self.assertRaises(ValueError):
            receipt.check(seal(bad), OLD)
        del bad["archive"]
        with self.assertRaises(ValueError):
            receipt.check(seal(bad), OLD)

    def test_cli_rejects_missing_fields_oversize_and_duplicate_keys_without_echoing_private_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "private-user.json"
            for raw in (b'{"checksum":"x","checksum":"y"}', b'{"private-user":"secret"}', b" " * 32769):
                p.write_bytes(raw)
                with redirect_stdout(StringIO()) as logs:
                    self.assertEqual(receipt.main(["check", str(p), "--target", OLD]), 1)
                self.assertEqual(json.loads(logs.getvalue())["status"], "NOT_VERIFIED")
                self.assertNotIn("private-user", logs.getvalue())
                self.assertNotIn("secret", logs.getvalue())
            with redirect_stdout(StringIO()):
                self.assertEqual(receipt.main(["run", "--output", str(p)]), 1)
            self.assertEqual(p.read_bytes(), raw)

    def test_dirty_checkout_and_changed_head_do_not_yield_receipts(self):
        with patch.object(receipt, "git", side_effect=[b"", b" M private-file"]):
            with self.assertRaisesRegex(ValueError, "dirty checkout"):
                receipt.run()
        _, results = receipt.reference(OLD)
        with patch.object(receipt, "reference", return_value=({}, results)), \
             patch.object(receipt, "execute", side_effect=lambda name, state: results[name]), \
             patch.object(receipt, "clean_head", side_effect=[OLD, NEW]):
            with self.assertRaisesRegex(ValueError, "changed"):
                receipt.run()

    def test_fixed_output_only_no_local_paths_or_untrusted_extra_fields(self):
        hashes, results = receipt.reference(OLD)
        hashes.pop("backend/server.py")
        with patch.object(receipt, "reference", return_value=(hashes, results)), \
             patch.object(receipt, "execute", side_effect=lambda name, state: results[name]), \
             patch.object(receipt, "clean_head", return_value=OLD):
            fresh = receipt.run(OLD)
            receipt.check(fresh, OLD)
            self.assertIsNone(fresh["peer_signoff"])
            self.assertNotIn(str(ROOT), json.dumps(fresh))
            self.assertEqual(fresh["archive"]["rows"], 1862)
            with patch.object(receipt, "execute", return_value={"unexpected": True}):
                with self.assertRaisesRegex(ValueError, "unexpected regression output"):
                    receipt.run()
