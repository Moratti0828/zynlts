"""The optional editable view is a paired diagnostic, never a new population."""
import json
from types import SimpleNamespace
import unittest

from backend import development_variant as dv
from backend import experiment_v2 as runner
from scripts import audit_shortcuts as audit


class DevelopmentVariantTests(unittest.TestCase):
    def test_both_versions_are_selectable_and_distinct_but_share_the_gold(self):
        bridge = SimpleNamespace(ROOT=audit.ROOT, all_objects=lambda kind: [])
        banks = runner.banks(bridge)
        old, new = banks[dv.SOURCE], banks[dv.VARIANT]
        self.assertEqual(old, json.loads(audit.BANK.read_bytes()))
        self.assertNotEqual(runner.digest(old), runner.digest(new))
        self.assertFalse(runner.bank_info(dv.VARIANT, new)["formal_eligible"])
        self.assertIs(new["formal"], False)
        self.assertEqual(new["human_review_count"], 0)
        changed = 0
        for a, b in zip(old["articles"], new["articles"], strict=True):
            self.assertEqual(a["paragraphs"], b["paragraphs"])
            for q, r in zip(a["questions"], b["questions"], strict=True):
                fixed = {k: v for k, v in r.items() if k not in ("options", "distractor_revision")}
                self.assertEqual({k: v for k, v in q.items() if k != "options"}, fixed)
                if q["kind"] == "choice":
                    gold = q["correct_option"]
                    self.assertEqual(list(q["options"]), list(r["options"]))
                    before, after = q["options"][gold], r["options"][gold]
                    self.assertEqual(before.replace(" ", ""), after.replace(" ", ""))
                    if a["language"] == "zh":
                        self.assertEqual(before, after)
                    changed += int("distractor_revision" in r)
        self.assertEqual(changed, 125)
        results = audit.report(new)["revision"]
        self.assertEqual(results["blockers"], {})
        self.assertEqual(results["length_ranks"], {"zh": [16, 17, 17, 15], "en": [17, 16, 17, 13]})

    def test_reject_incompatible_or_ambiguous_edits(self):
        for patch in ({"C": "other"}, {"B": "different"}, {"A": " RIGHT "},
                      {"A": "ＲＩＧＨＴ"}, {"A": "two\nlines"}, {"A": "wrong"}):
            items = [{"language": "en", "id": "a", "questions": [
                {"kind": "choice", "id": "q", "options": {"A": "wrong", "B": "right"}, "correct_option": "B"}]}]
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                dv.revise(items, "en", {"a": {"q": patch}})
        with self.assertRaises(ValueError):
            dv.revise(items, "zh", {"a": {"q": {"A": "new"}}})
