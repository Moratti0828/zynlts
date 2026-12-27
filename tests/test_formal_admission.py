"""Synthetic records test the admission rules, never certify a reviewer or a benchmark."""
from datetime import datetime, timezone
import hashlib
import unittest

from backend import benchmark_v2 as scorer
from backend.experiment_v2 import bank_info


def fixture():
    question = {"id": "q", "prompt": "Which city?", "kind": "short", "dimension": "D1",
                "answers": ["Oslo"], "evidence_sets": [["a:p1"]], "adjudication_complete": True,
                "human_reviews": [{"reviewer_id": label, "decision": "accepted", "reviewed_at": "2025-05-01"}
                                  for label in ("fixtureA", "fixtureB")]}
    article = {"id": "a", "language": "en", "source_cluster_id": "a", "annotation_state": "frozen",
               "split": "hidden", "paragraphs": [{"id": "a:p1", "text": "Oslo"}],
               "presented_text_sha256": hashlib.sha256(b"Oslo").hexdigest(), "questions": [question]}
    return {"schema_version": "reading-bank-v2", "articles": [article]}, article, question


class FormalAdmissionTests(unittest.TestCase):
    def assert_draft_only(self, bank):
        with self.assertRaises(ValueError):
            scorer.validate_bank_records(bank)
        self.assertFalse(bank_info("fixture", bank)["formal_eligible"])
        with self.assertRaises(ValueError):
            scorer.evaluate(bank, [], ["m"], bootstrap_repetitions=0)
        draft = scorer.evaluate(bank, [], ["m"], allow_draft=True, bootstrap_repetitions=0)
        self.assertFalse(draft["formal"])

    def test_reviewed_hidden_record_alone_cannot_enter_formal_mode(self):
        bank, article, q = fixture()
        q["human_reviews"][0]["reviewed_at"] = datetime.now(timezone.utc).isoformat()
        for split in ("hidden", "hidden_test"):
            article["split"] = split
            self.assertEqual(scorer.validate_bank_records(bank), [article])
            self.assertFalse(bank_info("fixture", bank)["formal_eligible"])
            with self.assertRaisesRegex(ValueError, "language_quota"):
                scorer.evaluate(bank, [], ["m"], bootstrap_repetitions=0)
        for split in ("development", "reference", "", None):
            article["split"] = split
            self.assert_draft_only(bank)
        for level, key, value in [(0, "formal", False), (0, "split", "development"),
                                  (0, "annotation_origin", "external_public_benchmark"),
                                  (1, "formal", False), (1, "annotation_origin", "external_public_benchmark"),
                                  (2, "formal", False), (2, "annotation_state", "ai_checked")]:
            with self.subTest(key=key, level=level):
                records = fixture()
                records[level][key] = value
                self.assert_draft_only(records[0])

    def test_blank_or_equivalent_reviewers_and_invalid_times_cannot_pass(self):
        for key, values in [("reviewer_id", [" ", "  FIXTUREa ", "ｆixtureＡ", 123, []]),
                            ("reviewed_at", ["invalid", "2025-02-30", "2025-01-01T12:00", "2999-01-01", True])]:
            for value in values:
                with self.subTest(key=key, value=value):
                    bank, _, q = fixture()
                    q["human_reviews"][1][key] = value
                    self.assert_draft_only(bank)

    def test_adjudication_and_review_types_are_strict(self):
        for field, invalid in [("adjudication_complete", ["false", 1, {}]),
                               ("human_reviews", [None, "yes", [None], [], [{}]])]:
            for value in invalid:
                with self.subTest(key=field, value=value):
                    bank, _, q = fixture()
                    q[field] = value
                    self.assert_draft_only(bank)
