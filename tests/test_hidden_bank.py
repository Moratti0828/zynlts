"""Constructed in-memory checks only. The fixture is never a reviewed corpus."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest

from scripts import audit_hidden_bank as gate


def synthetic_bank():
    articles = []
    for n in range(100):
        key, text = f"private_fixture_{n}", f"Private passage {n}"
        pid = key + ":p001"
        questions = []
        for i, dim in enumerate([1, 2, 3, 4, 5, 1 + n % 5, 6, 6]):
            reviews = [dict(reviewer_id=name, decision="accepted", reviewed_at="2025-10-13")
                       for name in ("fixture_alpha", "fixture_beta")]
            question = dict(id=str(i), dimension=f"D{dim}", prompt="Private question",
                            human_reviews=reviews, adjudication_complete=True)
            if dim == 6:
                question.update(kind="unanswerable", evidence_sets=[], missing_information="none")
            else:
                question.update(kind="short", answers=["Private answer"], evidence_sets=[[pid]],
                                reasoning_steps=["fixture"], operation="fixture")
            questions.append(question)
        articles.append(dict(id=key, language="zh" if n < 50 else "en", split="hidden",
                            source_cluster_id=key, agency_group=f"fixture_org_{n % 10}",
                            source_url=f"https://example.org/{key}", rights="fixture",
                            date_evidence="fixture", published_at="2025-03-02", first_published_at="2025-03-02",
                            annotation_state="frozen", paragraphs=[{"id": pid, "text": text}],
                            presented_text_sha256=gate.digest(text.encode()), questions=questions))
    return {"schema_version": "reading-bank-v2", "articles": articles}


class HiddenPreflightTests(unittest.TestCase):
    def test_quota_and_review_gate_is_read_only(self):
        bank = synthetic_bank()
        before = json.dumps(bank)
        result = gate.audit(bank)
        self.assertEqual(result["status"], "CHECKS_PASSED", result)
        self.assertEqual(before, json.dumps(bank))
        for secret in ("fixture_alpha", "Private", "private_fixture_", "example.org"):
            self.assertNotIn(secret, json.dumps(result))
        a = bank["articles"][0]
        a["questions"][0]["human_reviews"].pop()
        a["questions"].pop()
        a["language"] = "en"
        issues = gate.audit(bank)["blockers"]
        for reason in ("formal_bank_validation_failed", "language_quota", "wrong_answerability_mix"):
            self.assertIn(reason, issues)

    def test_public_and_internal_overlap_are_independent_of_article_ids(self):
        bank = synthetic_bank()
        a, b, c, d, e = bank["articles"][:5]
        demo = gate.load(gate.DATA / "corpus.json")["articles"][0]
        source = gate.load(gate.DATA / "annotation/dev-collection40-20261025.json")["articles"][0]
        text = demo["text"].replace("\n", " ")  # renaming and whitespace cannot hide duplicates
        a["text"] = "Independent metadata cannot hide the model-visible text"
        a["paragraphs"][0]["text"] = text
        a["presented_text_sha256"] = gate.digest(text.encode())
        b["source_cluster_id"] = source["related_candidates_blocked_from_hidden_split"][-1]
        c["source_url"] = demo["source_url"] + "#section"
        d["source_url"] = c["source_url"]
        e["first_published_at"] = None
        issues = gate.audit(bank)["blockers"]
        for reason in ("public_identity", "public_url", "public_text_or_source", "reused_url",
                       "publication_date_unverified"):
            self.assertIn(reason, issues)
        self.assertNotIn("formal_bank_validation_failed", issues)

    def test_cli_reports_gaps_and_rejects_malformed_private_input_without_echoing_it(self):
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(gate.main(["--require-ready"]), 1)
        self.assertIn("no_private_bank_supplied", json.loads(out.getvalue())["blockers"])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "private.json"
            path.write_text('{"private": 0, "private": 1}', encoding="utf-8")
            with redirect_stdout(io.StringIO()) as out:
                self.assertEqual(gate.main(["--bank", str(path)]), 2)
            self.assertNotIn("private", out.getvalue())
