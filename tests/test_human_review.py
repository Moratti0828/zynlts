"""Synthetic worksheets only. No reviewer identities or real annotations."""
import contextlib
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest

from scripts import human_review as hr


class HumanReviewTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "batch"
        self.bank = {"schema_version": "reading-bank-v2", "formal": False, "articles": []}
        for aid, language in (("A", "zh"), ("B", "en")):
            self.bank["articles"].append({
                "id": aid, "language": language, "source_cluster_id": aid, "annotation_state": "ai_checked",
                "paragraphs": [{"id": aid + ":p001", "text": "North"}, {"id": aid + ":p002", "text": "South"}],
                "presented_text_sha256": hashlib.sha256(b"North\n\nSouth").hexdigest(),
                "questions": [{"id": "q01", "prompt": "Direction?", "kind": "short", "dimension": "D1",
                               "answers": ["North", "PRIVATE_ALIAS"], "evidence_sets": [[aid + ":p001"]],
                               "human_reviews": [{"id": "PRIVATE_HISTORY"}]},
                              {"id": "q02", "prompt": "Speed?", "kind": "unanswerable", "dimension": "D6",
                               "missing_information": "PRIVATE_REASON", "evidence_sets": []}]})
        self.snapshot = hr.digest(self.bank)
        hr.prepare(self.bank, self.path)

    def reply(self, slot, modify=None):
        form = hr.read(self.path / f"{slot}.json")
        form.update(reviewer_id="TEST_" + slot, independent_human=True,
                    reviewed_at=datetime.now(timezone.utc).isoformat())
        for article in form["articles"]:
            for item in article["items"]:
                result = item["review"]
                result.update(dimension="D6", verdict="clear", reason="synthetic fixture")
                if item["prompt"] == "Direction?":
                    result.update(dimension="D1", answer="north", evidence_ids=["p1"])
        if modify:
            modify(form)
        hr.save(self.path / f"{slot}-reply.json", form)

    def test_blind_non_overwriting_partial_assignment(self):
        folder = self.path / "pilot"
        summary = hr.prepare(self.bank, folder, ["A"])
        self.assertEqual((summary["questions"], summary["bank_questions"]), (2, 4))
        for slot in "AB":
            content = (folder / f"{slot}.json").read_text()
            for key in ("q01", "PRIVATE", "evidence_sets", "unanswerable", "D6", "answers", "human_reviews"):
                self.assertNotIn(key, content)
        with self.assertRaises(FileExistsError):
            hr.prepare(self.bank, folder)
        with self.assertRaises(ValueError):
            hr.prepare(self.bank, folder / "invalid", ["B", "B"])

    def test_complete_returns_do_not_freeze_or_publish(self):
        self.reply("A")
        self.reply("B")
        report = hr.check(self.bank, self.path)
        self.assertEqual(hr.digest(self.bank), self.snapshot)
        self.assertEqual(report["summary"]["questions"], 4)
        self.assertEqual(report["queue"], [])
        self.assertFalse(report["summary"]["formal"])
        self.assertFalse(report["summary"]["identity_verified"])
        self.assertEqual(report["summary"]["identical_reviews"], 4)
        self.assertEqual(report["summary"]["independence_warning"], "ALL_REVIEWS_AND_REASONS_MATCH")
        self.assertNotIn("TEST_A", json.dumps(report))
        self.assertNotIn("North", json.dumps(report))

    def test_identical_judgments_but_different_reasons_do_not_trigger_full_match(self):
        self.reply("A")
        self.reply("B", lambda f: f["articles"][0]["items"][0]["review"].update(reason="another basis"))
        summary = hr.check(self.bank, self.path)["summary"]
        self.assertEqual(summary["identical_reviews"], 3)
        self.assertIsNone(summary["independence_warning"])
        self.assertFalse(summary["identity_verified"])
        self.assertFalse(summary["formal"])

    def test_draft_file_and_nonempty_refusal_are_not_completed_v2_reviews(self):
        hr.save(self.path / "A-reply.json", ["reading-blind-draft-v1", hr.VERSION, "fixture", "A", 0, []])
        with self.assertRaisesRegex(ValueError, "回执"):
            hr.check(self.bank, self.path)
        (self.path / "A-reply.json").unlink()
        def placeholder(form):
            item = next(i for i in form["articles"][0]["items"] if i["prompt"] == "Speed?")
            item["review"]["answer"] = "无法从文章确定"
        self.reply("A", placeholder)
        with self.assertRaisesRegex(ValueError, "格式不符"):
            hr.check(self.bank, self.path)

    def test_choice_and_numeric_show_options_but_hide_gold_and_check_units(self):
        article = self.bank["articles"][0]
        article["questions"] = [
            {"id": "c", "kind": "choice", "dimension": "D2", "prompt": "Which?",
             "options": {"A": "North", "B": "South"}, "correct_option": "A",
             "evidence_sets": [["A:p001"]]},
            {"id": "n", "kind": "numeric", "dimension": "D4", "prompt": "Count?",
             "operation": "PRIVATE_FORMULA", "value": "2", "unit": "items",
             "evidence_sets": [["A:p001", "A:p002"]]}]
        folder = self.path / "types"
        hr.prepare(self.bank, folder, ["A"])
        for slot in "AB":
            form = hr.read(folder / f"{slot}.json")
            for secret in ("correct_option", "PRIVATE_FORMULA", '"value"'):
                self.assertNotIn(secret, json.dumps(form))
            form.update(reviewer_id="TEST_" + slot, independent_human=True,
                        reviewed_at=datetime.now(timezone.utc).isoformat())
            for item in form["articles"][0]["items"]:
                review = item["review"]
                review.update(verdict="clear", reason="synthetic fixture")
                if item["prompt"] == "Which?":
                    self.assertEqual(item["options"], {"A": "North", "B": "South"})
                    review.update(answer="A", dimension="D2", evidence_ids=["p1"])
                else:
                    review.update(answer="2", dimension="D4", evidence_ids=["p2", "p1"],
                                  unit="items" if slot == "A" else "hours")
            hr.save(folder / f"{slot}-reply.json", form)
        issue, = hr.check(self.bank, folder)["queue"]
        self.assertEqual(issue["question_id"], "n")
        self.assertEqual(set(issue["flags"]), {"B"})
        self.assertEqual(issue["flags"]["B"]["issues"], ["answer"])
        path = folder / "B-reply.json"
        reply = hr.read(path)
        item = next(i for i in reply["articles"][0]["items"] if i["prompt"] == "Which?")
        item["review"]["answer"] = "Z"
        path.write_text(json.dumps(reply))
        with self.assertRaisesRegex(ValueError, "格式不符"):
            hr.check(self.bank, folder)
        item["review"]["answer"] = "B"
        path.write_text(json.dumps(reply))
        self.assertEqual({row["question_id"] for row in hr.check(self.bank, folder)["queue"]}, {"c", "n"})

    def test_invalid_or_missing_returns_are_rejected(self):
        self.reply("A")
        with self.assertRaises(FileNotFoundError):
            hr.check(self.bank, self.path)
        for change in (lambda f: f.update(reviewer_id="test_a"),
                       lambda f: f.update(independent_human=1),
                       lambda f: f.update(reviewed_at="2020-01-01T00:00:00+00:00"),
                       lambda f: f.update(reviewed_at="2999-01-01T00:00:00+00:00"),
                       lambda f: f.update(slot="A"),
                       lambda f: f["articles"].pop(),
                       lambda f: f["articles"][0]["items"].pop(),
                       lambda f: f["articles"][0]["items"][0].update(prompt="New"),
                       lambda f: f["articles"][0]["items"][0]["review"].update(reason=" "),
                       lambda f: f["articles"][0]["items"][0]["review"].update(evidence_ids=["p9"])):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.reply("B", change)
                hr.check(self.bank, self.path)
            (self.path / "B-reply.json").unlink()
        self.reply("B")
        self.bank["articles"][0]["questions"][0]["answers"] = ["new alias"]
        with self.assertRaises(ValueError):
            hr.check(self.bank, self.path)

    def test_queue_groups_disputes_by_article_and_question(self):
        def dissent(form):
            item = next(i for i in form["articles"][1]["items"] if i["prompt"] == "Direction?")
            item["review"].update(answer="East", evidence_ids=["p2"], dimension="D2", verdict="revise")

        self.reply("A", dissent)
        self.reply("B", dissent)
        bank = self.path / "synthetic.json"
        hr.save(bank, self.bank)
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            code = hr.main(["check", str(bank), str(self.path), "--report", "queue.json"])
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(stdout.getvalue())["flagged_questions"], 1)
        self.assertNotIn("q01", stdout.getvalue())
        issue, = hr.read(self.path / "queue.json")["queue"]
        self.assertEqual((issue["article_id"], issue["question_id"]), ("B", "q01"))
        for slot in "AB":
            self.assertEqual(issue["flags"][slot]["issues"], ["revise", "dimension", "answer", "evidence"])

    def test_duplicate_json_fields_are_rejected(self):
        path = self.path / "malformed.json"
        path.write_text('{"independent_human":false, "independent_human":true}')
        with self.assertRaises(ValueError):
            hr.read(path)
