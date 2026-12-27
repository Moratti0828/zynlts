"""Fixed DEV-PAIR-01 message references and synthetic, offline receipt checks."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts import paired_pilot as pilot


# SHA-256 of [[article_id, question_id, messages], ...] using the corresponding
# historical messages() and data. Pin the result so shallow clones need no Git.
PROMPT_SETS = {
    "A": "456224f0108812903cb453fac6cd94ac895960c694a2b9f36fc0df36b8dbe24a",  # d29eac4
    "B": "520b067b9f11b4bb424dfc5e7186cd48c2743cfab49cb4d9e8dec80efaebb3b6",  # 81d36b4
}


def synthetic_row(job, pair_index):
    identity, article, q, _ = job
    # Every four pairs contain both wrong, only A correct, only B correct, both
    # correct. Errors are deliberately malformed JSON and must stay in the totals.
    if pair_index % 4 in (3, 1 if identity["arm"] == "A" else 2):
        refusal = q["kind"] == "unanswerable"
        raw = json.dumps(dict(answer=q.get("correct_option", q.get("value", q.get("answers", [""])[0])),
                              unit=q.get("unit", ""), evidence_ids=[] if refusal else q["evidence_sets"][0],
                              abstain=refusal, confidence=0.9))
    else:
        raw = "malformed fixture"
    return dict(identity, prompt_sha256=identity["messages_sha256"], raw=raw,
                score=pilot.score(article, q, raw), planned_tokens=1024, input_tokens=1024,
                output_tokens=64, elapsed_s=0.1, endpoint="ollama_generate_raw", finish="stop")


class PairedPilotTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        header, cls.jobs = pilot.plan()
        cls.record = dict(design=header, started="2026-12-27T14:00:00+00:00",
                          ollama={"version": "0.13.5"}, dependencies={"tokenizers": "0.22.2", "jinja2": "3.1.6"})
        cls.rows = [synthetic_row(job, i // 2) for i, job in enumerate(cls.jobs)]

    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(pilot, "Loopback", side_effect=AssertionError("offline checks only")))

    def stage(self, rows=None, record=None):
        (self.folder / "plan.json").write_text(
            json.dumps(self.record if record is None else record), encoding="utf-8")
        records = self.rows if rows is None else rows
        (self.folder / "rows.jsonl").write_text(
            "".join(json.dumps(r) + "\n" for r in records), encoding="utf-8")

    def refuse(self, **values):
        with tempfile.TemporaryDirectory() as folder, patch.object(self, "folder", Path(folder)):
            self.stage(**values)
            with self.assertRaises(ValueError):
                pilot.verify(self.folder, finalize=True)
            for name in ("report.json", "complete.json"):
                self.assertFalse((self.folder / name).exists())

    def test_exact_message_sets_match_historical_commits_and_pair_order(self):
        self.assertEqual(len(self.jobs), 64)
        self.assertEqual("".join(job[0]["arm"] for job in self.jobs), "ABBA" * 16)
        for arm, expected in PROMPT_SETS.items():
            values = [[a["id"], q["id"], messages] for row, a, q, messages in self.jobs if row["arm"] == arm]
            data = json.dumps(values, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
            self.assertEqual(hashlib.sha256(data).hexdigest(), expected)
        for a, b in zip(self.jobs[::2], self.jobs[1::2]):
            for key in ("article_id", "question_id", "kind", "language"):
                self.assertEqual(a[0][key], b[0][key])
            self.assertEqual(a[1]["paragraphs"], b[1]["paragraphs"])
            for key in ("correct_option", "value", "unit", "absolute_tolerance", "answers", "evidence_sets"):
                self.assertEqual(a[2].get(key), b[2].get(key))

    def test_replay_keeps_errors_and_all_four_directions_in_the_denominator(self):
        self.stage()
        report = pilot.verify(self.folder, finalize=True)
        self.assertEqual(pilot.verify(self.folder), report)
        self.assertEqual((report["formal"], report["calls"], report["pairs"]), (False, 64, 32))
        groups = report["groups"]
        self.assertEqual({key: group["pairs"] for key, group in groups.items()},
                         dict(all=32, en=16, zh=16, choice=16, short=3, numeric=5,
                              unanswerable=8, changed=28, unchanged=4))
        overall = groups["all"]
        for key in ("both", "A_only", "B_only", "neither"):
            self.assertEqual(overall[key], 8)
        self.assertEqual(overall["A"], dict(correct=16, error=16, refused_correctly=4,
                                             answerable=24, joint_answerable=12))
        self.assertEqual(overall["B"], dict(correct=16, error=16, refused_correctly=8,
                                             answerable=24, joint_answerable=8))
        self.assertEqual(groups["unanswerable"]["B"]["joint_answerable"], 0)

    def test_missing_duplicate_or_reordered_records_cannot_finish(self):
        for rows in (self.rows[:-1], [self.rows[1], *self.rows[1:]], self.rows[::-1]):
            self.refuse(rows=rows)

    def test_output_limit_is_recorded_and_kept_as_an_error_when_json_is_incomplete(self):
        row = {**self.rows[0], "input_tokens": 7168, "planned_tokens": 7168,
               "output_tokens": 512, "finish": "length"}
        self.stage(rows=[row, *self.rows[1:]])
        group = pilot.verify(self.folder, finalize=True)["groups"]["all"]
        self.assertEqual((group["pairs"], group["A"]["error"]), (32, 16))

    def test_invalid_runtime_data_or_score_cannot_finish(self):
        for change in ({"messages_sha256": "f" * 64}, {"prompt_sha256": "abc"},
                       {"prompt_sha256": "F" * 64}, {"planned_tokens": 1024.0},
                       {"planned_tokens": True, "input_tokens": 1}, {"input_tokens": 1023},
                       {"input_tokens": 7169, "planned_tokens": 7169},
                       {"output_tokens": True}, {"output_tokens": 513}, {"elapsed_s": True},
                       {"elapsed_s": float("nan")}, {"elapsed_s": float("inf")},
                       {"endpoint": "ollama_chat_conservative"}, {"finish": "unknown"},
                       {"score": {**self.rows[0]["score"], "correct": False}},
                       {"score": {**self.rows[0]["score"], "correct": 1}}):
            with self.subTest(change=change):
                self.refuse(rows=[{**self.rows[0], **change}, *self.rows[1:]])
        for key in ("prompt_sha256", "finish"):
            row = self.rows[0].copy()
            row.pop(key)
            self.refuse(rows=[row, *self.rows[1:]])

    def test_wrong_design_or_missing_run_metadata_cannot_finish(self):
        for change in ({"started": "2026-12-27T14:00:00"}, {"started": "bad"},
                       {"ollama": {}}, {"ollama": {"version": False}},
                       {"dependencies": {"jinja2": "3.1.6"}}, {"dependencies": {"tokenizers": "0.22.2"}}):
            with self.subTest(change=change):
                self.refuse(record={**self.record, **change})
        for key in ("started", "ollama", "dependencies"):
            record = self.record.copy()
            record.pop(key)
            self.refuse(record=record)
        record = deepcopy(self.record)
        record["design"]["config"]["temperature"] = 1
        self.refuse(record=record)

    def test_report_and_completion_marker_must_match_recalculation(self):
        self.stage()
        report = pilot.verify(self.folder, finalize=True)
        marker = self.folder / "complete.json"
        marker.write_text(json.dumps(dict(status="complete", report_sha256="f"*64)), encoding="utf-8")
        with self.assertRaises(ValueError):
            pilot.verify(self.folder)
        report["groups"]["all"]["B_only"] += 1
        path = self.folder / "report.json"
        path.write_text(json.dumps(report), encoding="utf-8")
        marker.write_text(json.dumps(dict(status="complete", report_sha256=pilot.sha(path))), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Report mismatch"):
            pilot.verify(self.folder)


class SnapshotReplayTests(unittest.TestCase):
    def test_issued_archive_and_native_receipt(self):
        result = pilot.verify(pilot.ARCHIVE)
        self.assertEqual(result["calls"], 64)
        self.assertEqual((result["groups"]["all"]["both"], result["groups"]["all"]["neither"]), (18, 14))
        self.assertEqual(result["groups"]["unchanged"]["pairs"], 4)

    def test_restore_keeps_download_record_and_refuses_different_file_or_existing_target(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp)
            original = src / "manifest.json"
            original.write_text("new receipt", encoding="utf-8")
            frozen = src / "saved.json"
            files = {}
            for name in ("tokenizer.json", "tokenizer_config.json"):
                (src / name).write_bytes(name.encode())
                files[name] = {"bytes": len(name), "sha256": pilot.sha(src / name)}
            pilot.write(frozen, {"files": files})
            with patch.object(pilot, "manifest", return_value=frozen):
                dest = src / "copy"
                pilot.restore_tokenizer(src, dest)
                self.assertEqual((dest / "manifest.json").read_bytes(), frozen.read_bytes())
                self.assertEqual(original.read_text(), "new receipt")
                with self.assertRaises(FileExistsError):
                    pilot.restore_tokenizer(src, dest)
                (src / "tokenizer.json").write_bytes(b"bad")
                with self.assertRaises(ValueError):
                    pilot.restore_tokenizer(src, src / "failed")
                self.assertFalse((src / "failed").exists())
