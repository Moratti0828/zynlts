"""Use synthetic timings and a mock Git history. Do not run a benchmark or sign anything."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts import peer_bundle as bundle

TARGET = "a" * 40


class PeerBundleTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.folder = self.tmp / "return"
        self.folder.mkdir()
        self.data = json.loads((bundle.ROOT / bundle.exp.ARCHIVE).read_bytes())
        self.data["executed_at"] = "2001-01-01T00:00:02+00:00"
        self.data["environment"] = dict(platform="Linux", machine="arm64", python="3.12.1")
        for row in self.data["runs"]:
            row["elapsed_s"] = 2.0 if row["variant"] == "candidate" else 1.0
        self.data.update(median_s=dict(baseline=1.0, candidate=2.0), decision="retain_baseline_or_investigate")
        self.receipt = dict(system="Linux", python="3.12.1", completed_utc="2001-01-01T00:00:01Z")
        self.verify_receipt = self.enterContext(patch.object(bundle.peer, "check"))
        self.verify_exp = self.enterContext(patch.object(bundle.exp, "check", side_effect=self.replay))
        self.no_execution = self.enterContext(patch.object(bundle.subprocess, "run", side_effect=AssertionError))

    def replay(self, *, history, replicate, source_commit, result_sha256):
        self.assertTrue(history)
        self.assertEqual(source_commit, bundle.exp.COMMIT)
        raw = replicate.read_bytes()
        self.assertEqual(bundle.peer.digest(raw), result_sha256)
        doc = json.loads(raw)
        checked = bundle.exp.verify(doc)
        return {"replication": {**doc, "same_decision": False, "checked_values": checked["checked_values"]}}

    def deposit(self):
        bundle.save(self.folder / "receipt.json", self.receipt)
        bundle.save(self.folder / "result.json", self.data)
        hashes = [bundle.peer.digest((self.folder / k).read_bytes()) for k in ("receipt.json", "result.json")]
        bundle.save(self.folder / "manifest.json", bundle.manifest(TARGET, *hashes))

    def test_preserve_slower_decision_in_static_replay(self):
        self.deposit()
        result = bundle.check(self.folder, TARGET)
        self.assertFalse(result["same_decision"])
        self.assertEqual(result["decision"], "retain_baseline_or_investigate")
        self.assertEqual(result["checked_values"], 3120)
        self.verify_receipt.assert_called_once_with(self.receipt, TARGET)
        self.no_execution.assert_not_called()

    def test_wrong_target_and_modified_result_rejected_before_replay(self):
        self.deposit()
        for target in ("a" * 7, "b" * 40):
            with self.assertRaises(ValueError):
                bundle.check(self.folder, target)
        (self.folder / "result.json").write_text("{}")
        with self.assertRaises(ValueError):
            bundle.check(self.folder, TARGET)
        self.verify_exp.assert_not_called()

    def test_old_timing_cannot_be_reused_with_newer_receipt(self):
        self.receipt["completed_utc"] = "2001-01-01T00:00:03Z"
        self.deposit()
        with self.assertRaises(ValueError):
            bundle.check(self.folder, TARGET)

    def test_do_not_read_extra_files_duplicate_fields_or_oversize_input(self):
        self.deposit()
        (self.folder / "unexpected.py").write_text("raise AssertionError")
        with self.assertRaises(ValueError):
            bundle.check(self.folder, TARGET)
        for raw in (b'{"x":1,"x":2}', b'{}         '):
            (self.tmp / "test.json").write_bytes(raw)
            with self.assertRaises(ValueError):
                bundle.read(self.tmp / "test.json", 99 if b"x" in raw else 5)
        self.no_execution.assert_not_called()

    def test_failure_preserved_without_local_paths_and_never_overwritten(self):
        self.data["environment"]["platform"] = "private machine"
        self.data["environment"]["machine"] = "private machine"
        self.data["runs"][0]["error"] = "/private/folder"
        self.data.update(status="FAIL", decision="reject_candidate", outputs_identical=False)
        path = self.folder / "result.json"
        bundle.save_result(path, self.data)
        self.assertNotIn(b"private", path.read_bytes())
        self.assertEqual(json.loads(path.read_bytes())["status"], "FAIL")
        with self.assertRaises(FileExistsError):
            bundle.save_result(path, self.data)

    def test_unpinned_input_cannot_be_staged(self):
        archive = (bundle.ROOT / bundle.exp.ARCHIVE).read_bytes()
        for replies in ([b"wrong archive"], [archive, b"wrong source"]):
            with patch.object(bundle.peer, "git", side_effect=replies), self.assertRaises(ValueError):
                bundle.stage(self.tmp / "stage")
        self.assertFalse((self.tmp / "stage").exists())

    def test_only_expected_blobs_written_to_new_temporary_tree(self):
        sources = {s: b"example" for s in bundle.SOURCES}
        fixture = {"source_sha256": {k: bundle.peer.digest(v) for k, v in sources.items()}}
        archive = bundle.peer.canonical(fixture)
        def git(*args):
            self.assertEqual(args[:2], ("cat-file", "blob"))
            sha, path = args[2].split(":")
            self.assertEqual(sha, bundle.exp.COMMIT)
            return archive if path == bundle.exp.ARCHIVE else sources[path]
        tree = self.tmp / "stage"
        with patch.object(bundle.exp, "PIN", bundle.peer.digest(archive)), patch.object(bundle.peer, "git", git):
            bundle.stage(tree)
        self.assertEqual({p.relative_to(tree).as_posix() for p in tree.rglob("*") if p.is_file()}, set(sources))
