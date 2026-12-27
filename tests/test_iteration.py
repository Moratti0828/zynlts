"""Iteration counts can be tested from the pinned report even in a shallow CI checkout."""
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from scripts import verify_iteration as it


class IterationTests(unittest.TestCase):
    def test_avoid_double_counting_a_commit_touching_app_scripts_and_tests(self):
        paths = it.classify(["3\t2\tbackend/server.py", "1\t0\tscripts/run.py", "8\t0\ttests/test_api.py"])
        totals = it.stats([dict(paths, committed_at="2026-12-27T22:36:13+08:00")])
        self.assertEqual(totals["implementation"], 1)
        self.assertEqual(totals["app_with_tests"], 1)
        self.assertEqual(totals["implementation_with_tests"], 1)
        self.assertEqual(totals["tools_only"], 0)

    def test_archive_scripts_and_binary_or_empty_changes_do_not_earn_credit(self):
        paths = it.classify(["3\t1\treview/case.py", "1\t0\tevidence/example.py",
                             "0\t0\tfrontend/site.js", "-\t-\tfrontend/data.css",
                             "3\t0\tscripts/README.md", "2\t0\ttests/examples.py"])
        self.assertEqual(paths, {})

    def test_tool_with_tests_and_test_only_are_distinguished(self):
        rows = [dict(committed_at="2026-12-27", **it.classify(paths)) for paths in (
            ["1\t3\ttests/test_api.js"], ["3\t0\tscripts/verify.py", "1\t1\ttests/test_cli.ps1"], [])]
        counts = it.stats(rows)
        self.assertEqual(counts["tools_only_with_tests"], 1)
        self.assertEqual(counts["tests_only"], 1)
        self.assertEqual(counts["outside_scope"], 1)
        self.assertEqual(counts["implementation"], 1)

    def test_shallow_history_is_not_reported_as_original(self):
        with patch.object(it, "git", side_effect=[it.FROZEN.encode(), it.FROZEN.encode()]):
            with self.assertRaises(ValueError):
                it.report()

    def test_frozen_periods_reconcile_to_each_annotated_commit(self):
        report = Path(__file__).resolve().parents[1] / "evidence/milestones/iteration.json"
        data = json.loads(report.read_bytes())
        rows = data["commits"]
        ids = [r["commit"] for r in rows]
        self.assertEqual(len(set(ids)), len(rows))
        self.assertNotIn(it.FIRST, ids)
        self.assertEqual(ids[-1], it.FROZEN)
        split = ids.index(it.REVIEWED) + 1
        for name, part in (("to_old_review", rows[:split]), ("after_old_review", rows[split:]),
                           ("since_import", rows)):
            for key, value in it.stats(part).items():
                self.assertEqual(data[name][key], value)
        counts = data["after_old_review"]
        self.assertEqual((counts["commits"], counts["implementation"], counts["implementation_with_tests"]),
                         (46, 37, 32))
        self.assertEqual(counts["commit_dates"], {"2026-12-27": 46})
