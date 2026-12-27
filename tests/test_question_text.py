"""Check what reviewers and the model actually see, without querying a model."""
import json
from pathlib import Path
import re
import unittest

from backend import experiment_v2 as runner
from backend.question_text import public_prompt, public_task
from scripts import human_review as hr, review_form

DATA = Path(__file__).resolve().parents[1] / "data" / "annotation"


def articles(name):
    return json.loads((DATA / name).read_text(encoding="utf-8"))["articles"]


class QuestionTextTest(unittest.TestCase):
    def test_the_two_controls_and_blind_forms_share_the_same_public_text(self):
        items = articles("dev-collection40-20261025.json")
        original = runner.digest(items)
        tasks = {}
        for article in items:
            for q in article["questions"]:
                key = (article["id"], q["id"])
                tasks[key] = public_task(q)
                self.assertNotRegex(tasks[key], r"(?i)拒答|abstain|the2026 prize")
                for mode in ("with_context", "no_context"):
                    content = runner.messages(article, q, mode)[1]["content"]
                    self.assertTrue(content.endswith("<question>\n" + tasks[key] + "\n</question>"))
                if q["kind"] == "numeric":
                    self.assertIn(q["unit"], tasks[key])
        self.assertEqual(len(tasks), 320)
        for slot in "AB":
            sheet, lookup = hr.worksheet({"nonce": "test", "version": hr.VERSION}, items, slot)
            for article in sheet["articles"]:
                for item in article["items"]:
                    aid, q, _ = lookup[item["item"]]
                    options = "".join(f"\n{k}. {v}" for k, v in item["options"].items())
                    self.assertEqual(item["prompt"] + options, tasks[aid, q["id"]])
        # The former perfect classifier must now do no better than always
        # predicting answerable on this archived development collection.
        correct = sum(bool(re.search(r"拒答|abstain|[?？]$", tasks[a["id"], q["id"]], re.I))
                      == (q["kind"] == "unanswerable") for a in items for q in a["questions"])
        self.assertLessEqual(correct, 240)
        self.assertEqual(runner.digest(items), original)

    def test_reordered_option_objects_cannot_change_display_for_the_same_digest(self):
        article = articles("dev-collection40-20261025.json")[0]
        q = next(q for q in article["questions"] if q["kind"] == "choice")
        flipped = dict(q, options=dict(reversed(list(q["options"].items()))))
        self.assertEqual(runner.digest(q), runner.digest(flipped))
        self.assertEqual(public_task(q), public_task(flipped))
        for mode in ("with_context", "no_context"):
            self.assertEqual(runner.messages(article, q, mode), runner.messages(article, flipped, mode))
        sheet, _ = hr.worksheet({"version": hr.VERSION, "nonce": "test"},
                                [dict(article, questions=[flipped])], "A")
        self.assertEqual(list(sheet["articles"][0]["items"][0]["options"]), sorted(q["options"]))

    def test_external_reference_questions_are_unchanged(self):
        for name in ("reference-cmrc2018-20261025.json", "reference-squad2-20261025.json"):
            for article in articles(name):
                for q in article["questions"]:
                    self.assertEqual(public_prompt(q["prompt"]), q["prompt"])

    def test_keep_constraints_and_unknown_wording_never_consult_private_fields(self):
        for stem, fragment in (
            ("哪种材料？只写化学式，省略空格。", "化学式，省略空格"),
            ("Which survey? Give its abbreviation.", "abbreviation"),
            ('How many? Count only that list. Write the number in answer and unit="items".',
             "Count only that list"),
            ('What total? Write the number in millions and unit="million GBP".', 'in millions'),
            ("哪种？只写第一项，不得省略序号。", "只写第一项，不得省略序号。"),
            ("What does 'Abstain' mean?", "What does 'Abstain' mean?"),
        ):
            self.assertIn(fragment, public_prompt(stem))
        task = {"prompt": "Which? Abstain if the excerpt does not determine it.",
                "options": {"B": "beta", "A": "alpha"}}
        for kind in ("short", "unanswerable", "numeric"):
            self.assertEqual(public_task(dict(task, kind=kind, unit="SECRET", answers=["PRIVATE"])),
                             "Which?\nA. alpha\nB. beta")

    def test_previous_worksheets_can_still_be_validated_without_mixing_batches(self):
        items = articles("dev-collection40-20261025.json")[:1]
        old, lookup = hr.worksheet({"version": hr.LEGACY_VERSION, "nonce": "test"}, items, "A")
        new, _ = hr.worksheet({"version": hr.VERSION, "nonce": "test"}, items, "A")
        for form in (old, new):
            review_form.validate(form)
        self.assertNotEqual(old["batch"], new["batch"])
        self.assertNotEqual(old["articles"], new["articles"])
        for item in old["articles"][0]["items"]:
            self.assertEqual(item["prompt"], lookup[item["item"]][1]["prompt"])
        self.assertNotEqual(runner.PROMPT_VERSION, runner.CITATION_PROMPT_VERSION)
