import unittest
from unittest.mock import patch

from scripts import verify_peer_history as proofs


class PeerHistory(unittest.TestCase):
    def simulate(self, *, bad_match=None, different_parent=False, edited=False):
        parts = [b"a" * 110000, b"b" * 2764]
        expected = {local: sha for _, local, sha in proofs.PEER}
        if bad_match:
            expected[bad_match] = "0" * 40
        def git(*args):
            if args[0] == "merge-base":
                return b""
            if args[0] == "rev-parse":
                if args[1].endswith("^"):
                    return b"000" if different_parent else proofs.BEFORE.encode()
                return expected[args[1].removeprefix("HEAD:")].encode()
            if "--name-only" in args:
                return b"name\0"*18
            return (parts[0] if not edited else b"c" * 110000) if args[-1].startswith(":!") else parts[1]
        with patch.object(proofs,"git",side_effect=git), patch.object(proofs,"EXPECTED",proofs.hashlib.sha256(b"".join(parts)).hexdigest()):
            return proofs.verify()

    def test_all_four_artifacts_and_original_patch_are_required(self):
        result = self.simulate()
        self.assertFalse(result["independent_current_signoff"])
        self.assertEqual(len(result["matched_files"]), 4)
        for _, path, _ in proofs.PEER:
            with self.assertRaises(ValueError):
                self.simulate(bad_match=path)
        for change in (dict(different_parent=True), dict(edited=True)):
            with self.assertRaises(ValueError):
                self.simulate(**change)
