"""Checks against the archived October records, with no live model or database."""
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from backend import reading_history as history

ROOT = Path(__file__).resolve().parents[1]


class OctoberHistoryTests(unittest.TestCase):
    def test_unique_runs_and_distinct_scales(self):
        data = history.october(ROOT)
        self.assertEqual([data[k] for k in ("base_models", "configurations", "recent_articles",
                                          "recent_questions", "reference_articles", "reference_questions")],
                         [10, 11, 40, 320, 100, 300])
        self.assertEqual([(group["id"], len(group["runs"]), group["calls"], group["errors"],
                           sum(run["correct"] for run in group["runs"])) for group in data["rounds"]],
                         [("20261020", 28, 2064, 270, 1195), ("20261025", 23, 1862, 218, 1090)])
        runs = [run for group in data["rounds"] for run in group["runs"]]
        self.assertEqual(len({r["id"] for r in runs}), 51)
        self.assertEqual(sum(r["calls"] for r in runs), 3926)
        self.assertEqual(len({r["model_id"] for r in runs}), 11)
        self.assertNotIn("raw_response", json.dumps(data))
        self.assertTrue(all(r["source"].startswith("output/") and "\\" not in r["source"] for r in runs))

    def test_each_diagnostic_links_to_the_same_archived_answer(self):
        from backend.archive import response_errors
        archive = response_errors(ROOT)
        expansion = next(g for g in history.october(ROOT)["rounds"] if g["id"] == "20261025")
        errors = {}
        for run in expansion["runs"]:
            for row in history.archived_run(ROOT, run["id"])["results"]:
                if row["error"]:
                    errors[(run["id"], row["attempt_id"])] = row
        self.assertEqual(len(errors), 218)
        for case in archive["cases"]:
            row = errors.pop((case["run_id"], case["attempt_id"]))
            for key in ("model_id", "article_id", "question_id", "error", "raw_response"):
                self.assertEqual(row[key], case[key])
        self.assertFalse(errors)

    def test_archived_run_roundtrips_original_and_rejects_unknown_ids(self):
        for group in history.october(ROOT)["rounds"]:
            entry = group["runs"][0]
            original = json.loads((ROOT / entry["source"]).read_bytes())
            self.assertEqual(history.archived_run(ROOT, entry["id"]), original)
        with self.assertRaises(FileNotFoundError):
            history.archived_run(ROOT, "run-000000000000")
        for value in ("../output", "run-000000000000.json", None, [], "run-000000000000/.."):
            with self.subTest(value=value), self.assertRaises(ValueError):
                history.archived_run(ROOT, value)

    def test_cache_is_detached_and_does_not_reparse_the_runs(self):
        index = history.october(ROOT)
        index["rounds"][0]["runs"].clear()
        with patch.object(history, "_read", side_effect=AssertionError("unexpected reparse")):
            self.assertEqual(len(history.october(ROOT)["rounds"][0]["runs"]), 28)

    def test_verified_index_cannot_mask_a_changed_or_missing_file(self):
        records = [r for group in history.october(ROOT)["rounds"] for r in group["runs"]]
        with tempfile.TemporaryDirectory() as dirname:
            root = Path(dirname)
            for rel in [*history._DELIVERIES, *(r["source"] for r in records)]:
                (root / rel).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(ROOT / rel, root / rel)
            self.assertEqual(history.october(root), history.october(ROOT))
            changed = root / records[0]["source"]
            changed.write_bytes(b"{}")
            with self.assertRaisesRegex(ValueError, "校验失败"):
                history.october(root)
            with self.assertRaises(ValueError):
                history.archived_run(root, records[-1]["id"])
            changed.unlink()
            with self.assertRaises(FileNotFoundError):
                history.october(root)

    def test_repeated_attempt_id_and_missing_result_are_rejected(self):
        job = json.loads((ROOT / "output/delivery-20261020.json").read_bytes())["runs"][0]
        run = json.loads((ROOT / job["json"]).read_bytes())
        with self.assertRaisesRegex(ValueError, "调用重复"):
            history._summarize(run, job["json"], job, {run["attempts"][0]["id"]})
        run["results"].pop()
        with self.assertRaisesRegex(ValueError, "交付清单不一致"):
            history._summarize(run, job["json"], job, set())
