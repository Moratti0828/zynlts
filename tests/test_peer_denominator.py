"""Recreate the E3 Monday/Friday timeout fixture across both response contracts."""
import hashlib
import unittest

from backend import benchmark_v2 as grader


def gate_results(*, legacy, complete):
    passage = "The east gate opens on Monday. The west gate opens on Friday."
    questions = [dict(id=side, prompt=f"When does the {side} gate open?", kind="short",
                      answers=[day], dimension="D1", evidence_sets=[["gate:p001"]])
                 for side, day in [("east", "Monday"), ("west", "Friday")]]
    article = dict(id="gate", language="en", source_cluster_id="gate-schedule", annotation_state="candidate",
                   questions=questions, paragraphs=[{"id": "gate:p001", "text": passage}],
                   presented_text_sha256=hashlib.sha256(passage.encode()).hexdigest())
    bank = dict(schema_version="reading-bank-v2", articles=[article])
    answer = dict(answer="Monday", abstain=False, evidence_ids=["gate:p001"])
    if complete:
        answer.update(unit="", confidence=1.0)
    tasks = [dict(model_id="offline", article_id="gate", question_id="east", response=answer),
             dict(model_id="offline", article_id="gate", question_id="west", error="timeout")]
    result = grader.evaluate(bank, tasks, ["offline"], allow_draft=True, bootstrap_repetitions=0, legacy=legacy)
    summary = result["summaries"]["offline"]["en"]
    return {"scores": {r["question_id"]: r["short_em"] for r in result["rows"]},
            "planned": summary["by_question_kind"]["short"]["planned_questions"],
            "em": summary["primary_metrics"]["short_em"],
            "errors": {r["question_id"]: r["error"] for r in result["rows"]}}


class PublicE3Review(unittest.TestCase):
    def test_original_three_fields_in_legacy_mode_and_complete_modern_response(self):
        expected = dict(scores={"east": 1, "west": 0}, planned=2, em=0.5, errors={"east": None, "west": "timeout"})
        self.assertEqual(gate_results(legacy=True, complete=False), expected)
        self.assertEqual(gate_results(legacy=False, complete=True), expected)

    def test_malformed_modern_response_stays_in_denominator(self):
        result = gate_results(legacy=False, complete=False)
        self.assertEqual(result["planned"], 2)
        self.assertEqual(result["em"], 0)
        self.assertEqual(result["scores"], {"east": 0, "west": 0})
        self.assertTrue(result["errors"]["east"])
        self.assertEqual(result["errors"]["west"], "timeout")
