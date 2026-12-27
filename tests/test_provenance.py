"""Historical claims can be missing even when a later verification passed."""
from contextlib import redirect_stdout
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from scripts import verify_provenance as trace


class ProvenanceTests(unittest.TestCase):
    def test_later_record_never_counts_as_original_or_reconstructs_a_missing_file(self):
        versions = {"src": [(0, "v1"), (1, "v2")], "deleted": [(0, "v1"), (1, None)],
                    "late": [(2, "v1")], "ok": [(0, "v1")], "old": [(1, "v2")]}
        claims = {k: "expected" for k in (*versions, "missing")}
        actual = trace.compare(claims, versions, {"v1": "expected", "v2": "changed"}, 1, ["a", "b", "c"])
        self.assertEqual(actual["total"], 6)
        self.assertEqual(actual["exact"], 1)
        self.assertEqual(actual["first_exact_elsewhere"], {"src": "a", "deleted": "a", "late": "c"})
        self.assertEqual(actual["unmatched_in_history"], {"old": "different_bytes", "missing": "absent_at_snapshot"})

    def test_optional_and_required_modes_are_explicit_when_history_is_unavailable(self):
        for argv, code in [([], 0), (["--require-history"], 2), (["--archive", "private.zip"], 2)]:
            with patch.object(trace, "git", return_value=b"true\n"), redirect_stdout(StringIO()) as out:
                self.assertEqual(trace.main(argv), code)
                self.assertEqual(json.loads(out.getvalue())["status"], "HISTORY_UNAVAILABLE")

    def test_windows_paths_are_relocated_without_exposing_host_names(self):
        self.assertEqual(trace.relative(r"C:\owner\reading-bench\tests\test.py"), "tests/test.py")
        for bad in (r"C:\other\tests\test.py", "../outside", "/root"):
            with self.assertRaises(ValueError):
                trace.relative(bad)

    def test_local_package_is_bound_to_the_git_manifest_and_outputs_counts_only(self):
        original = b"abc"
        manifest = json.dumps({"files": [{"path": "private.txt", "bytes": 3,
                                          "sha256": sha256(original).hexdigest()}]}).encode()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "name.zip"
            for actual, status in [(original, "MATCH"), (b"abd", "MISMATCH"), (None, "MISMATCH")]:
                with ZipFile(path, "w") as package:
                    package.writestr("reading-bench/output/delivery-manifest.json", manifest)
                    if actual:
                        package.writestr("reading-bench/private.txt", actual)
                report = trace.archive_report(path, manifest)
                self.assertNotIn("private.txt", json.dumps(report))
                self.assertEqual(report["status"], status)
                self.assertEqual(report["matched"], int(actual == original))
                self.assertEqual(report["missing"], int(actual is None))
                self.assertEqual(report["different"], int(actual == b"abd"))
            with self.assertRaisesRegex(ValueError, "manifest"):
                trace.archive_report(path, manifest + b" ")
            self.assertEqual(list(Path(directory).iterdir()), [path])
