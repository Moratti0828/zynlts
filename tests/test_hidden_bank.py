"""Constructed in-memory checks only. The fixture is never a reviewed corpus."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from backend import benchmark_v2 as scorer, experiment_v2 as runner
from scripts import audit_hidden_bank as gate


def synthetic_bank():
    articles = []
    spec = gate.load(gate.DATA / "benchmark-spec-v2.json")
    for n in range(100):
        lang = "zh" if n < 50 else "en"
        domain = spec["domain_targets"][n % 6]["id"]
        size = ("short", "medium", "longer")[n // 6 % 3]
        length = spec["length_targets"][lang][size][0] + 1
        key = f"private_fixture_{n}"
        text = ("测" if lang == "zh" else "Private ") * length + str(n)
        pid = key + ":p001"
        questions = []
        for i, dim in enumerate([1, 2, 3, 4, 5, 1 + n % 5, 6, 6]):
            reviews = [dict(reviewer_id=name, decision="accepted", reviewed_at="2025-10-13")
                       for name in ("fixture_alpha", "fixture_beta")]
            question = dict(id=str(i), dimension=f"D{dim}", prompt=f"Private question {i}?",
                            human_reviews=reviews, adjudication_complete=True)
            if dim == 6:
                question.update(kind="unanswerable", evidence_sets=[], missing_information="none")
            else:
                question.update(kind="short", answers=["Private answer"], evidence_sets=[[pid]],
                                reasoning_steps=["fixture"], operation="fixture")
            questions.append(question)
        articles.append(dict(id=key, language=lang, split="hidden", domain=domain, length_bin=size,
                            source_cluster_id=key, agency_group=f"fixture_org_{n % 10}",
                            source_url=f"https://example.org/{key}", rights="fixture",
                            date_evidence="fixture", published_at="2025-03-02", first_published_at="2025-03-02",
                            annotation_state="frozen", paragraphs=[{"id": pid, "text": text}],
                            presented_text_sha256=gate.digest(text.encode()), questions=questions))
    return {"schema_version": "reading-bank-v2", "articles": articles}


class HiddenPreflightTests(unittest.TestCase):
    def test_formal_admission_requires_full_bank_and_response_coverage(self):
        bank = synthetic_bank()
        self.assertTrue(runner.bank_info("fixture", bank)["formal_eligible"])
        rows = [{"model_id": "m", "article_id": a["id"], "question_id": q["id"],
                 "response": dict(answer="", unit="", evidence_ids=[], confidence=0.2, abstain=True)}
                for a in bank["articles"] for q in a["questions"]]
        complete = scorer.evaluate(bank, rows, ["m"], bootstrap_repetitions=0)
        self.assertTrue(complete["formal"])
        self.assertEqual(complete["bank_admission"], gate.audit(bank))
        partial = scorer.evaluate(bank, rows[:-1], ["m"], bootstrap_repetitions=0)
        self.assertFalse(partial["formal"])
        self.assertFalse(partial["execution_complete"])
        self.assertEqual(len(partial["rows"]), 800)
        all_errors = [{**r, "error": "fixture"} for r in rows]
        self.assertFalse(scorer.evaluate(bank, all_errors, ["m"], bootstrap_repetitions=0)["formal"])

    def test_public_overlap_blocks_all_formal_paths_even_after_renaming(self):
        bank = synthetic_bank()
        bank["articles"][0]["source_url"] = gate.load(gate.DATA / "corpus.json")["articles"][0]["source_url"]
        self.assertFalse(runner.bank_info("fixture", bank)["formal_eligible"])
        self.assertIn("public_url", gate.audit(bank)["blockers"])
        with self.assertRaisesRegex(ValueError, "public_url"):
            scorer.evaluate(bank, [], ["m"], bootstrap_repetitions=0)
        bridge = MagicMock()
        with patch.object(runner, "banks", return_value={"fixture": bank}):
            with self.assertRaisesRegex(ValueError, "public_url"):
                runner.create_run(dict(bank_id="fixture", model_ids=["m"]), bridge)
        bridge.put.assert_not_called()
        bridge.model_status.assert_not_called()
        self.assertFalse(scorer.evaluate(bank, [], ["m"], True, 0)["formal"])

    def test_formal_subset_blocked_before_model_or_queue(self):
        bank = synthetic_bank()
        bridge = MagicMock()
        bridge.iso_date.side_effect = lambda x: x
        with patch.object(runner, "banks", return_value={"fixture": bank}):
            with self.assertRaisesRegex(ValueError, "子集"):
                runner.create_run(dict(bank_id="fixture", model_ids=["m"], question_limit=799), bridge)
        bridge.model_status.assert_not_called()
        bridge.put.assert_not_called()

    def test_incomplete_legacy_snapshot_cannot_resume_or_execute_as_formal(self):
        bank = synthetic_bank()
        bank["articles"].pop()
        run = dict(id="fixture", protocol=runner.PROTOCOL, status="interrupted", results=[], plan=[{}],
                   config=dict(grader_version=scorer.VERSION, prompt_version=runner.PROMPT_VERSION,
                               runner_version=runner.RUNNER_VERSION, allow_draft=False),
                   snapshots=dict(bank=bank, bank_sha256=runner.digest(bank)))
        bridge = MagicMock()
        bridge.get.return_value = run
        with self.assertRaisesRegex(ValueError, "language_quota"):
            runner.resume_run(run["id"], bridge)
        bridge.QUEUE.submit.assert_not_called()
        runner.execute_run(run["id"], bridge)
        self.assertEqual(run["status"], "failed")
        self.assertIn("language_quota", run["error"])
        bridge.model_status.assert_not_called()

    def test_offline_grader_refuses_invalid_formal_bank_before_writing(self):
        bank = synthetic_bank()
        bank["articles"].pop()
        with tempfile.TemporaryDirectory() as tmp:
            path, responses, output = (Path(tmp) / name for name in ("bank.json", "rows.json", "scores.json"))
            path.write_text(json.dumps(bank), encoding="utf-8")
            responses.write_text("[]", encoding="utf-8")
            result = subprocess.run([sys.executable, "-B", str(gate.DATA.parent / "scripts/score_benchmark_v2.py"),
                                     "--bank", str(path), "--responses", str(responses), "--output", str(output),
                                     "--model-ids", "m", "--bootstrap", "0"], capture_output=True, encoding="utf-8")
            self.assertEqual(result.returncode, 2)
            self.assertIn("language_quota", result.stderr)
            self.assertNotIn("fixture_alpha", result.stderr)
            self.assertFalse(output.exists())

    def test_hidden_strata_and_normalized_questions_are_required(self):
        bank = synthetic_bank()
        a, b, c, d = bank["articles"][:4]
        del a["domain"]
        del b["length_bin"]
        c["length_bin"] = "longer"
        q = d["questions"]
        q[-1]["prompt"] = " Ｐrivate   QUESTion ０? "
        q[1].update(kind="choice", options={"A": "Oslo", "B": " ＯＳＬＯ "}, correct_option="A")
        q[2].update(kind="choice", options={"A": "yes", "B": "no"}, correct_option="A")
        q[3].update(kind="choice", prompt=q[2]["prompt"], options={"B": "YES", "A": "no"}, correct_option="B")
        issues = gate.audit(bank)["blockers"]
        self.assertEqual(issues["duplicate_question"], 2)
        for reason in ("equivalent_options", "unknown_domain", "unknown_length_bin", "length_bin_mismatch"):
            self.assertIn(reason, issues)
        self.assertFalse(runner.bank_info("fixture", bank)["formal_eligible"])

    def test_shortcuts_block_a_structurally_complete_bank(self):
        bank = synthetic_bank()
        for article in bank["articles"]:
            questions = article["questions"]
            questions[0].update(kind="choice", options={"A": "Longest", "B": "b", "C": "c", "D": "d"},
                                correct_option="A")
            for q in questions[-2:]:
                q["prompt"] = "Abstain now: " + q["prompt"]
        issues = gate.audit(bank)["blockers"]
        for reason in ("shortcut_longest_choice", "shortcut_choice_position", "shortcut_answerability"):
            self.assertIn(reason, issues)
        with self.assertRaisesRegex(ValueError, "shortcut_answerability"):
            scorer.validate_bank(bank)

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
