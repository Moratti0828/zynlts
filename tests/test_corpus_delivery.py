"""Small in-memory Git fixtures with independent local files. No Git history required."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts import check_corpus_delivery as corpus


class CorpusDelivery(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.data = {"first.txt": b"first\r\n", "other.metadata.json": b"{}", "other.html": b"text"}
        self.files = {}
        for key, raw in self.data.items():
            (self.root / key).write_bytes(raw)
            self.files[key] = dict(bytes=len(raw), sha256=corpus.digest(raw))
        self.current = {name: name for name in self.data}
        self.old = {"first.txt": "first.txt"}

    def compare(self):
        with patch.object(corpus, "blobs", return_value=self.data.items()):
            return corpus.compare(self.files, self.old, self.current, self.root)

    def test_counts_only_previously_missing_paths(self):
        result = self.compare()
        self.assertEqual(result["matched_before"], 1)
        self.assertEqual(result["matched_checkout"], 3)
        self.assertEqual(result["restored_by_suffix"], {".html": 1, ".metadata.json": 1})
        self.assertEqual(result["restored_bytes"], 6)

    def test_untracked_files_cannot_fill_git_gap(self):
        del self.current["other.html"]
        with self.assertRaisesRegex(ValueError, "HEAD lacks"):
            self.compare()

    def test_both_git_trees_are_checked(self):
        for tree in (self.current, self.old):
            tree["first.txt"] = "other.html"
            with self.assertRaisesRegex(ValueError, "Git bytes"):
                self.compare()
            tree["first.txt"] = "first.txt"

    def test_same_size_local_change_and_link_are_rejected(self):
        (self.root / "other.html").write_bytes(b"edit")
        with self.assertRaisesRegex(ValueError, "Checkout mismatch"):
            self.compare()
        with patch.object(corpus.stat, "S_ISREG", return_value=False), self.assertRaises(ValueError):
            corpus.checkout(self.root, "first.txt", self.files["first.txt"])

    def test_bad_git_type_or_size_rejected_before_blob_read(self):
        for line in (b"120000 blob abc 7", b"100644 blob abc 8"):
            with patch.object(corpus, "git", return_value=line + b"\tfirst.txt\0"), self.assertRaises(ValueError):
                corpus.objects("HEAD", self.files)
