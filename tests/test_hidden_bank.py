"""Constructed in-memory checks only. The fixture is never a reviewed corpus."""
from contextlib import redirect_stdout
from collections import Counter
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from backend import benchmark_v2 as scorer, experiment_v2 as runner, hidden_bank as hidden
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
        text = (f"测{n}" if lang == "zh" else f"Private{n} ") * length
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
                            date_evidence=dict(kind="fixture", field="first_published_at", value="2025-03-02"),
                            published_at="2025-03-02", first_published_at="2025-03-02",
                            annotation_state="frozen", paragraphs=[{"id": pid, "text": text}],
                            presented_text_sha256=gate.digest(text.encode()), questions=questions))
    return {"schema_version": "reading-bank-v2", "articles": articles}


class HiddenPreflightTests(unittest.TestCase):
    def test_source_aliases_and_empty_evidence_do_not_establish_a_new_publication(self):
        bank = synthetic_bank()
        a, b, c, d, e, f, g, h, i = bank["articles"][:9]
        public = gate.load(gate.DATA / "corpus.json")["articles"][0]["source_url"]
        a["source_url"] = public + "?UTM_source=class&fbclid=tracking#part"
        b["source_url"] = "ftp://example.org/news"
        c["rights"] = "  "
        d["date_evidence"] = " "
        e["date_evidence"]["field"] = "public_updated_at"
        f["date_evidence"]["value"] = "2025-03-01T23:55:00-05:00"
        g["date_evidence"]["value"] = "2025-03-02T00:30:00+08:00"  # publication's local date
        h["source_url"] = "https://Example.org./story?a=1&b=2"
        i["source_url"] = "https://example.org/story/?b=2&a=1&utm_content=example"
        issues = gate.audit(bank)["blockers"]
        self.assertEqual(issues, dict(public_url=1, reused_url=1, incomplete_source=2,
                                      publication_date_unverified=3))
        self.assertNotEqual(hidden.source_urls(public + "?id=1"), hidden.source_urls(public + "?id=2"))
        self.assertFalse(runner.bank_info("fixture", bank)["formal_eligible"])

    def test_body_reuse_after_small_edits_without_shared_hashes_or_source_ids(self):
        bank = synthetic_bank()
        public = gate.load(gate.DATA / "corpus.json")["articles"][0]["text"]
        private = " ".join(f"item{n}" for n in range(220))
        for n, text in ((0, public + "。修订版"), (50, private), (51, private.replace("item83 ", "updated "))):
            a = bank["articles"][n]
            a["paragraphs"][0]["text"] = text
            a["presented_text_sha256"] = gate.digest(text.encode())
        issues = gate.audit(bank)["blockers"]
        self.assertEqual(issues["public_similar_body"], 1)
        self.assertEqual(issues["reused_similar_body"], 1)
        for kind in ("public_text_or_source", "reused_text_or_source", "public_url", "reused_url"):
            self.assertNotIn(kind, issues)
        with self.assertRaisesRegex(ValueError, "public_similar_body"):
            scorer.validate_bank(bank)

    def test_five_unit_boundaries_preserve_existing_candidate_pool_rules(self):
        left = set(range(100))
        self.assertTrue(hidden.overlaps(left, set(range(15, 265))))  # 40% size ratio, 85% containment
        self.assertFalse(hidden.overlaps(left, set(range(16, 266))))
        self.assertFalse(hidden.overlaps(left, set(range(251))))
        self.assertTrue(hidden.overlaps(left, set(range(22, 120))))  # 78 / 120 = 65%
        self.assertFalse(hidden.overlaps(left, set(range(23, 120))))
        self.assertFalse(hidden.overlaps(set(), set()))

    def test_overlap_cache_invalidates_on_public_or_private_body_changes(self):
        body = "one two three four five six seven eight"
        records = [dict(language="en", text=body)]
        index = {"en": frozenset([body])}
        issues = Counter()
        hidden.check_overlap(records, index, issues)
        self.assertEqual(issues["public_similar_body"], 1)
        with patch.object(hidden, "shingles", side_effect=AssertionError("recomputed")):
            hidden.check_overlap(records, index, issues)
        self.assertEqual(issues["public_similar_body"], 2)
        hidden.check_overlap(records, {"en": frozenset()}, issues)
        records[0]["text"] = "a different private article with several unrelated tokens"
        hidden.check_overlap(records, index, issues)
        self.assertEqual(issues["public_similar_body"], 2)
        self.assertNotIn("a different private article", repr(hidden._last_overlap))

    def test_hidden_strata_must_leave_a_feasible_three_three_four_allocation(self):
        def resize(article, size):
            article["length_bin"] = size
            text = ("测" + article["id"]) * {"short": 310, "medium": 620, "longer": 1210}[size]
            article["paragraphs"][0]["text"] = text
            article["presented_text_sha256"] = gate.digest(text.encode())

        for moves in ([(12, "short"), (30, "medium")],
                      [(12, "short"), (13, "short"), (14, "short"), (3, "longer")]):
            bank = synthetic_bank()
            for n, size in moves:
                resize(bank["articles"][n], size)
            issues = gate.audit(bank)["blockers"]
            self.assertIn("stratum_allocation", issues)
            for reason in ("stratum_quota", "domain_quota", "length_quota", "length_bin_mismatch"):
                self.assertNotIn(reason, issues)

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

    def test_final_row_does_not_make_a_failed_or_cancelled_run_formal(self):
        # One model and 799 saved synthetic answers. Only simulate the last call.
        bank = synthetic_bank()
        model = dict(id="m", name="fixture", digest="fixed", available=True)
        answer = dict(answer="", unit="", evidence_ids=[], confidence=0.2, abstain=True)
        plan = [dict(model_id="m", article_id=a["id"], question_id=q["id"])
                for a in bank["articles"] for q in a["questions"]]
        for event, status in (("changed", "failed"), ("cancel", "cancelled"), ("normal", "completed")):
            with self.subTest(event=event):
                run = dict(status="queued", plan=plan, progress={"done": 799, "total": 800},
                           snapshots=dict(bank=bank, bank_sha256=runner.digest(bank), models=[model]),
                           config=dict(grader_version=scorer.VERSION, runner_version=runner.RUNNER_VERSION,
                                       prompt_version=runner.PROMPT_VERSION, mode="with_context",
                                       allow_draft=False, strict_budget=True, max_tokens=512, num_ctx=8192,
                                       bootstrap_repetitions=0),
                           results=[dict(p, response=answer) for p in plan[:-1]])
                bridge = MagicMock()
                bridge.VersionChanged = RuntimeError
                bridge.get.return_value = run
                after = dict(model, digest="other") if event == "changed" else model
                bridge.model_status.side_effect = [model, after]
                bridge.now.return_value = "fixture"
                writes = []
                bridge.put.side_effect = lambda _, __, r: writes.append((r["status"], r.get("formal", False)))

                def last_call(*args):
                    run["cancel_requested"] = event == "cancel"
                    return json.dumps(answer), {"input_tokens": 32}

                with patch.object(runner, "budget", return_value={"input_tokens": 32, "exact": True}), \
                     patch.object(runner, "call_model", side_effect=last_call) as call:
                    runner.execute_run("fixture", bridge)
                call.assert_called_once()
                self.assertEqual(run["status"], status)
                self.assertTrue(run["evaluation"]["execution_complete"])
                self.assertEqual(len(run["evaluation"]["rows"]), 800)
                self.assertEqual(run["formal"], status == "completed")
                self.assertEqual(run["evaluation"]["formal"], run["formal"])
                self.assertFalse(any(formal for state, formal in writes if state != "completed"))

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
