"""Small fixtures exercise the archive verifier without Git history or private files."""
from io import BytesIO
import json
from pathlib import Path
import tarfile
import tempfile
import unittest

from scripts import trace_milestones as trace


class MilestonesTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "sample.tar.gz"
        self.raw = b'def do_POST():\n    if path == "/api/runs":\n        raise RuntimeError()\n'
        self.rows = [("backend/server.py", self.raw), ("report.json", b'{"valid": true}')]
        self.checks = {"backend/server.py": trace.digest(self.raw)}
        self.records = {"report.json": {"valid": True}}

    def pack(self, rows):
        with tarfile.open(self.path, "w:gz") as out:
            for name, payload in rows:
                member = tarfile.TarInfo(name)
                if payload is None:
                    member.type = tarfile.SYMTYPE
                    member.linkname = "elsewhere"
                    out.addfile(member)
                else:
                    member.size = len(payload)
                    out.addfile(member, BytesIO(payload))
        return trace.digest(self.path.read_bytes())

    def test_digest_and_record_match_without_writing_members(self):
        receipt = trace.check_tar(self.path, self.checks, self.records, self.pack(self.rows))
        self.assertTrue(receipt["pinned_by_public_record"])
        self.assertEqual(receipt["post_paths"], ["/api/runs"])
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])
        unpinned = trace.check_tar(self.path, self.checks, self.records, None)
        self.assertFalse(unpinned["pinned_by_public_record"])

    def test_rejects_wrong_archive_even_when_members_match(self):
        self.pack(self.rows)
        with self.assertRaises(ValueError):
            trace.check_tar(self.path, self.checks, self.records, "0" * 64)

    def test_rejects_corruption_and_ambiguous_or_extra_entries(self):
        source, record = self.rows
        for rows in ([source], [record], self.rows + [source], self.rows + [("../extra", b"")],
                     [(source[0], None), record], [(source[0], self.raw + b" "), record],
                     [source, (record[0], b'{"valid":1}')],
                     [source, (record[0], b'{"valid":false, "valid":true}')]):
            with self.subTest(members=len(rows)), self.assertRaises(ValueError):
                trace.check_tar(self.path, self.checks, self.records, self.pack(rows))

    def test_post_detection_is_static_and_restricted(self):
        source = b'''raise RuntimeError("never execute")
def do_GET():
    if path == "/api/demo/runs":
        return
def do_POST():
    if path != "/api/runs":
        return
    if path == "/api/v2/runs":
        return
    if path == "/private":
        return
'''
        self.assertEqual(trace.post_paths(source), ["/api/v2/runs"])

    def test_public_and_local_summaries_agree_without_leaking_member_names(self):
        root = Path(__file__).resolve().parents[1] / "evidence/milestones"
        public = json.loads((root / "public.json").read_bytes())
        local = json.loads((root / "local-check.json").read_bytes())
        bundles = local.pop("archives")
        self.assertEqual(sum(r["file_digests_verified"] for r in bundles.values()), 1880)
        self.assertEqual(sum(r["embedded_records_verified"] for r in bundles.values()), 6)
        self.assertEqual(sum(r["pinned_by_public_record"] for r in bundles.values()), 4)
        self.assertEqual(local.pop("october11_zip")["matched"], 109)
        self.assertTrue(local["six_tar_files_checked"])
        local["six_tar_files_checked"] = False
        self.assertEqual(local["october13"].pop("bytes_verified_across_git_and_payload"), 16)
        self.assertEqual(local, public)
        self.assertNotIn("archives", public)
        self.assertFalse(public["six_tar_files_checked"])
        self.assertEqual([r["status"] for r in public["october13_runs"]], ["failed", "completed"])
