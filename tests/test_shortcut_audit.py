"""No model calls. Counterexamples are constructed in memory."""
from copy import deepcopy
import json
import unittest

from backend.shortcut_audit import blockers, measure
from scripts.audit_shortcuts import report


def article(language, questions):
    return {"id": "private-id", "language": language, "questions": questions}


def choices(n, hits, fixed=False):
    questions = []
    for index in range(n):
        target = 0 if fixed else index % 4
        longest = target if index < hits else (target + 1) % 4
        options = {k: k * (3 if pos == longest else 1) for pos, k in enumerate("BCDA")}
        questions.append(dict(prompt="Pick one?", kind="choice", options=options,
                              correct_option="BCDA"[target]))
    return questions


class ShortcutTests(unittest.TestCase):
    def test_earlier_task_leak_and_residual_length_bias_are_reproducible(self):
        data = report()
        old, new = data["previous_d29eac4"]["all"], data["current"]["all"]
        self.assertEqual(old["counts"], dict(answerable=240, unanswerable=80))
        self.assertEqual(old["refusal_predictions"]["cue"], dict(tp=56, tn=240, fp=0, fn=24))
        self.assertEqual(old["refusal_predictions"]["cue_or_final_question_mark"],
                         dict(tp=80, tn=240, fp=0, fn=0))
        self.assertIn("shortcut_answerability", old["flags"])
        self.assertEqual(new["refusal_predictions"]["cue"], dict(tp=0, tn=240, fp=0, fn=80))
        self.assertGreater(new["refusal_predictions"]["cue_or_final_question_mark"]["fp"], 0)
        self.assertNotIn("shortcut_answerability", new["flags"])
        self.assertEqual(new["four_choice"], old["four_choice"])
        self.assertEqual(new["four_choice"], dict(total=128, longest_hits=111, unique_longest=121,
            unique_longest_hits=109, correct_positions=[33, 33, 31, 31], other_arities_excluded=0))
        self.assertEqual(data["current_blockers_by_scope_count"], {"shortcut_longest_choice": 3})

    def test_choice_gate_at_threshold_and_per_language(self):
        self.assertFalse(blockers([article("zh", choices(31, 31))]))
        self.assertFalse(blockers([article("zh", choices(32, 23))]))
        group = [article("zh", choices(32, 24)), article("en", choices(32, 0))]
        saved = deepcopy(group)
        self.assertEqual(blockers(group), {"shortcut_longest_choice": 1})
        self.assertEqual(group, saved)
        self.assertEqual(blockers([article("en", choices(32, 0, fixed=True))]),
                         {"shortcut_choice_position": 2})

    def test_equal_length_uses_display_order_and_non_four_arity_is_counted(self):
        q = dict(prompt="Pick one", kind="choice",
                 options={"B": "yy", "A": "zz", "C": "b", "D": "a"}, correct_option="B")
        other = {**q, "options": {"A": "a", "B": "b"}}
        result = measure([article("en", [q, other])])["all"]["four_choice"]
        self.assertEqual(result["total"], 1)
        self.assertEqual(result["longest_hits"], 1)
        self.assertEqual(result["unique_longest"], 0)
        self.assertEqual(result["other_arities_excluded"], 1)

    def test_gate_needs_both_classes_and_perfect_separation(self):
        positives = [dict(prompt="Abstain here?", kind="unanswerable")] * 16
        negatives = [dict(prompt="Private question?", kind="short")] * 16
        self.assertFalse(blockers([article("en", positives[:-1] + negatives)]))
        group = [article("en", positives + negatives)]
        self.assertEqual(blockers(group), {"shortcut_answerability": 2})
        self.assertNotIn("private", json.dumps(measure(group)).lower())
        group[0]["questions"][0] = dict(prompt="No cue?", kind="unanswerable")
        self.assertFalse(blockers(group))
        self.assertFalse(blockers([]))
