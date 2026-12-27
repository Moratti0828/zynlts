import copy
import hashlib
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch, Mock

from backend import server, experiment_v2 as runner


class ExperimentV2Contract(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.old_db = server.DB
        server.DB = Path(self.temp.name) / "test.sqlite3"
        with server.connect() as db:
            db.execute("CREATE TABLE objects(kind TEXT,id TEXT,value TEXT,PRIMARY KEY(kind,id))")
        text = "A report names the new result."
        self.article = {"id": "article", "title": "Development", "language": "en",
            "source_cluster_id": "source", "split": "development", "annotation_state": "ai_checked",
            "published_at": "2026-01-01", "paragraphs": [{"id": "article:p001", "text": text}],
            "presented_text_sha256": hashlib.sha256(text.encode()).hexdigest(),
            "questions": [{"id": "q1", "prompt": "What is the result?", "dimension": "D1", "kind": "short",
                "answers": ["SECRET_GOLD"], "evidence_sets": [["article:p001"]]},
                {"id": "q2", "prompt": "Who supplied the unpublished detail?", "dimension": "D6", "kind": "unanswerable",
                 "evidence_sets": [], "missing_information": "SECRET_MISSING_REASON"}]}
        self.bank = {"schema_version": "reading-bank-v2", "bank_version": "draft", "articles": [self.article]}
        self.model = {"id": "m", "name": "Model", "provider": "ollama", "model": "test",
            "base_url": "http://localhost:11434", "digest": "fixed", "expected_digest": "fixed",
            "release_date": "2024-01-01", "release_source": "https://example.org", "available": True, "temporal_verified": True}
        server.put("model", "m", self.model)
        self.preflight = {"allowed": True, "method": "test_budget", "input_tokens": 80,
            "reserved_margin_tokens": 512, "exact": False, "rendered_prompt": None}

    def tearDown(self):
        server.DB = self.old_db
        self.temp.cleanup()

    def create(self, **overrides):
        with patch.object(runner, "banks", return_value={"draft": copy.deepcopy(self.bank)}), \
             patch.object(server, "model_status", return_value=self.model), \
             patch.object(runner, "prepare_budget", return_value=self.preflight), \
             patch.object(server, "QUEUE", Mock()):
            return runner.create_run({"bank_id": "draft", "model_ids": ["m"], "allow_draft": True,
                "strict_time": True, "strict_budget": False, "bootstrap_repetitions": 0, **overrides}, server)["id"]

    def test_public_prompt_does_not_leak_gold_or_review_metadata(self):
        q = {**self.article["questions"][0], "operation": "SECRET_OPERATION", "human_reviews": [{"reviewer_id": "SECRET_REVIEW"}]}
        prompt = json.dumps(runner.messages(self.article, q, "with_context"))
        for secret in ["SECRET_GOLD", "SECRET_OPERATION", "SECRET_REVIEW"]:
            self.assertNotIn(secret, prompt)
        unknown = json.dumps(runner.messages(self.article, self.article["questions"][1], "with_context"))
        self.assertNotIn("SECRET_MISSING_REASON", unknown)
        self.assertIn("article:p001", prompt)

    def test_citation_and_abstention_rules_are_bilingual_and_do_not_reveal_answerability(self):
        q, unknown = self.article["questions"]
        for language in ("zh", "en"):
            article = dict(self.article, language=language)
            system = runner.messages(article, q, "with_context")[0]["content"]
            self.assertEqual(system, runner.messages(article, unknown, "with_context")[0]["content"])
            self.assertIn('["sample:p003"]', system)
            without = runner.messages(article, q, "no_context")
            self.assertNotIn("sample:p003", without[0]["content"])
            self.assertNotIn("article:p001", json.dumps(without))
            for prompt in (system, without[0]["content"]):
                for field in ('abstain=false', 'abstain=true', 'answer=""', 'unit=""', 'evidence_ids=[]'):
                    self.assertIn(field, prompt)
        run = server.get("run", self.create())
        self.assertNotEqual(run["config"]["prompt_version"], runner.LEGACY_PROMPT_VERSION)
        self.assertEqual(run["config"]["prompt_version"], runner.PROMPT_VERSION)

    def test_draft_cannot_run_as_formal_or_disable_formal_gates(self):
        with self.assertRaises(ValueError):
            self.create(allow_draft=False)
        with self.assertRaises(ValueError):
            self.create(allow_draft=False, strict_time=False, strict_budget=True)

    def test_declared_json_contract_rejects_missing_extra_and_invalid_confidence(self):
        valid = {"answer": "A", "unit": "", "evidence_ids": [], "confidence": .8, "abstain": False}
        self.assertEqual(runner.parse_response(json.dumps(valid)), valid)
        for missing in valid:
            with self.subTest(missing=missing), self.assertRaises(ValueError):
                runner.parse_response(json.dumps({k: v for k, v in valid.items() if k != missing}))
        with self.assertRaisesRegex(ValueError, "五个JSON字段"):
            runner.parse_response(json.dumps({**valid, "unexpected": "must not be silently dropped"}))
        for confidence in [None, True, -0.1, 1.1, float("inf")]:
            with self.subTest(confidence=confidence), self.assertRaises(ValueError):
                runner.parse_response(json.dumps({**valid, "confidence": confidence}))
        with self.assertRaisesRegex(ValueError, "unit"):
            runner.parse_response(json.dumps({**valid, "answer": "", "abstain": True, "unit": "%"}))

    def test_native_context_limit_is_explicit_and_oversized_run_is_not_saved(self):
        self.model["native_context_tokens"] = 4096
        with self.assertRaisesRegex(ValueError, "原生上限"):
            self.create()
        self.assertEqual(server.all_objects("run"), [])
        identity = self.create(num_ctx=4096)
        self.assertEqual(server.get("run", identity)["config"]["num_ctx"], 4096)
        for value in (True, 1000, 8193):
            with self.assertRaisesRegex(ValueError, "上下文窗口"):
                self.create(num_ctx=value)

    def test_public_historical_bank_requires_explicit_non_temporal_draft(self):
        self.bank["annotation_origin"] = "external_public_benchmark"
        with self.assertRaisesRegex(ValueError, "公开历史参考集"):
            self.create()
        self.assertEqual(server.all_objects("run"), [])
        identity = self.create(strict_time=False)
        run = server.get("run", identity)
        self.assertFalse(run["formal"])
        self.assertFalse(run["config"]["strict_time"])

    def test_future_publication_is_rejected_before_formal_run_is_persisted(self):
        self.article["published_at"] = "2099-01-01"
        self.article["annotation_state"] = "frozen"
        self.article["split"] = "hidden"
        for question in self.article["questions"]:
            question["human_reviews"] = [{"reviewer_id": "synthetic_fixture_" + str(i),
                "decision": "accepted", "reviewed_at": "2026-10-13"} for i in (1, 2)]
            question["adjudication_complete"] = True
        # Constructed review records belong only to this temporary regression fixture.
        with self.assertRaisesRegex(ValueError, "未来日期"):
            self.create(allow_draft=False, strict_budget=True)
        self.assertEqual(server.all_objects("run"), [])
        # Turning off the training-date comparison cannot legitimise a future article.
        with self.assertRaisesRegex(ValueError, "未来日期"):
            self.create(strict_time=False)

    def test_bank_discovery_ignores_non_dictionary_json_fixtures(self):
        annotation = Path(self.temp.name) / "data" / "annotation"
        annotation.mkdir(parents=True)
        for index, fixture in enumerate([[], ["response fixture"], None, 3, "fixture"]):
            (annotation / f"non_bank_{index}.json").write_text(json.dumps(fixture), encoding="utf-8")
        (annotation / "fixture_bank.json").write_text(json.dumps(self.bank), encoding="utf-8")
        bridge = SimpleNamespace(ROOT=Path(self.temp.name), all_objects=Mock(return_value=[]))
        found = runner.banks(bridge)
        self.assertEqual(found, {"fixture_bank": self.bank})

    def test_800_planned_questions_are_not_truncated_to_200(self):
        self.article["questions"] = [{**self.article["questions"][0], "id": "q" + str(i)} for i in range(800)]
        identity = self.create(question_limit=800)
        run = server.get("run", identity)
        self.assertEqual((len(run["plan"]), run["progress"]["total"]), (800, 800))
        self.assertEqual(run["evaluation"]["summaries"]["m"]["en"]["by_question_kind"]["short"]["planned_questions"], 800)
        self.assertEqual(run["evaluation"]["summaries"]["m"]["en"]["primary_metrics"]["short_em"], 0)

    def add_second_article(self):
        article = copy.deepcopy(self.article)
        article["id"] = "other"
        article["paragraphs"][0]["id"] = "other:p001"
        article["questions"][0]["evidence_sets"] = [["other:p001"]]
        self.bank["articles"].append(article)

    def test_explicit_question_conflict_is_atomic_in_both_orders(self):
        self.add_second_article()
        existing = self.create(question_limit=1)
        before = server.get("run", existing)
        with patch.object(runner, "banks", return_value={"draft": self.bank}), \
             patch.object(server, "model_status") as status, patch.object(server, "QUEUE") as queue:
            for ids in (["q1", "q2"], ["q2", "q1"]):
                with self.subTest(ids=ids), self.assertRaisesRegex(ValueError, "4.*2"):
                    runner.create_run({"bank_id": "draft", "allow_draft": True, "model_ids": ["m"],
                                       "question_ids": ids, "question_limit": 2}, server)
            status.assert_not_called()
            queue.submit.assert_not_called()
        self.assertEqual(server.all_objects("run"), [before])

    def test_stale_versions_and_model_digests_cannot_create_runs(self):
        for params in ({"expected_versions": {"prompt_version": "old"}},
                       {"expected_model_digests": {"m": "old"}}):
            with self.assertRaisesRegex(ValueError, "版本"):
                self.create(**params)
            self.assertEqual(server.all_objects("run"), [])

    def test_optional_title_falls_back_to_frozen_id_without_changing_the_bank(self):
        del self.article["title"]
        identity = self.create(question_limit=1)
        raw = '{"answer":"SECRET_GOLD","unit":"","evidence_ids":["article:p001"],"confidence":1,"abstain":false}'
        with patch.object(server, "model_status", return_value=self.model), \
             patch.object(runner, "prepare_budget", return_value=self.preflight), \
             patch.object(runner, "call_model", return_value=(raw, {})):
            runner.execute_run(identity, server)
        run = server.get("run", identity)
        self.assertEqual(run["status"], "completed")
        self.assertEqual(run["results"][0]["article_title"], "article")
        self.assertNotIn("title", run["snapshots"]["bank"]["articles"][0])

    def test_exact_pair_preview_execution_and_export_match(self):
        stem = self.article["questions"][0]["prompt"]
        self.article["questions"][0]["prompt"] += " Give only its name."
        self.add_second_article()
        pairs = [{"article_id": "other", "question_id": "q1"}]
        body = {"bank_id": "draft", "question_pairs": pairs, "question_limit": 1}
        with patch.object(runner, "banks", return_value={"draft": self.bank}):
            preview = runner.preview_selection(body, server)
        self.assertEqual(preview["question_pairs"], pairs)
        self.assertEqual(server.all_objects("run"), [])
        with self.assertRaisesRegex(ValueError, "预览"):
            self.create(**body, expected_selection_sha256="stale")
        identity = self.create(**body, expected_selection_sha256=preview["selection_sha256"])
        raw = '{"answer":"SECRET_GOLD","unit":"","evidence_ids":["other:p001"],"confidence":1,"abstain":false}'
        with patch.object(server, "model_status", return_value=self.model), \
             patch.object(runner, "prepare_budget", return_value=self.preflight), \
             patch.object(runner, "call_model", return_value=(raw, {})) as call:
            runner.execute_run(identity, server)
        run = server.get("run", identity)
        self.assertEqual(call.call_count, 1)
        self.assertEqual(run["status"], "completed")
        exported = json.loads(runner.export_run(run, "json")[0])
        row = exported["results"][0]
        self.assertEqual(row["question"], stem + " Give only its name.")
        self.assertEqual(row["presented_question"], stem)
        self.assertIn("<question>\n" + stem + "\n</question>", call.call_args.args[1][1]["content"])
        self.assertIn("question,presented_question,", runner.export_run(run, "csv")[0].decode())
        for version in (runner.LEGACY_PROMPT_VERSION, runner.CITATION_PROMPT_VERSION):
            old = {"config": {"prompt_version": version}, "results": []}
            self.assertIn("question,answer,", runner.export_run(old, "csv")[0].decode())
        self.assertEqual(exported["selection"], preview)
        self.assertEqual(exported["config"]["question_pairs"], pairs)
        for rows in (exported["results"], exported["plan"]):
            self.assertEqual([{k: row[k] for k in pairs[0]} for row in rows], pairs)

    def test_shared_question_ids_expand_within_scope_and_keep_article_order(self):
        self.add_second_article()
        run = server.get("run", self.create(article_ids=["other", "article"], question_ids=["q1"], question_limit=2))
        self.assertEqual([(p["article_id"], p["question_id"]) for p in run["plan"]], [("other", "q1"), ("article", "q1")])
        self.assertEqual(run["config"]["question_ids"], ["q1"])

    def test_invalid_pair_lists_never_fall_back_to_all_questions(self):
        pair = {"article_id": "article", "question_id": "q1"}
        self.add_second_article()
        bad = [{"question_pairs": value} for value in ([], None, [pair, pair], ["q1"], [{}],
            [{**pair, "question_id": "missing"}], [{**pair, "article_id": ["article"]}])]
        bad.extend([{"question_pairs": [pair], "question_ids": ["q1"]},
                    {"question_pairs": [pair], "article_ids": ["other"]},
                    {"question_pairs": [pair, {**pair, "article_id": "other"}], "question_limit": 1}])
        for options in bad:
            with self.subTest(options=options), self.assertRaises(ValueError):
                self.create(**options)
        self.assertEqual(server.all_objects("run"), [])

    def test_actual_development_bank_rejects_three_of_two_in_either_order(self):
        self.bank = json.loads((server.ROOT / "data/annotation/dev-collection40-20261025.json").read_bytes())
        articles = [a["id"] for a in self.bank["articles"][:2]]
        for ids in (["q01", "q02", "q03"], ["q03", "q02", "q01"]):
            with self.subTest(ids=ids), self.assertRaisesRegex(ValueError, "3.*2"):
                self.create(article_ids=articles[:1], question_ids=ids, question_limit=2)
        self.assertEqual(server.all_objects("run"), [])
        same_id = self.create(article_ids=articles, question_ids=["q01"], question_limit=2)
        self.assertEqual([p["article_id"] for p in server.get("run", same_id)["plan"]], articles)
        exact = self.create(question_pairs=[{"article_id": articles[1], "question_id": "q01"}])
        self.assertEqual([(p["article_id"], p["question_id"]) for p in server.get("run", exact)["plan"]],
                         [(articles[1], "q01")])

    def test_cancel_and_resume_only_unfinished_keep_failure_denominator(self):
        identity = self.create()
        first = '{"answer":"SECRET_GOLD","unit":"","evidence_ids":["article:p001"],"confidence":1,"abstain":false}'
        def interrupted_call(*args):
            run = server.get("run", identity)
            run["cancel_requested"] = True
            server.put("run", identity, run)
            return first, {}
        with patch.object(server, "model_status", return_value=self.model), \
             patch.object(runner, "prepare_budget", return_value=self.preflight), \
             patch.object(runner, "call_model", side_effect=interrupted_call):
            runner.execute_run(identity, server)
        stopped = server.get("run", identity)
        self.assertEqual(stopped["status"], "cancelled")
        self.assertEqual(len(stopped["results"]), 1)
        # Pre-selection-v2 runs contain only aggregate counts and the frozen plan.
        stopped["selection"] = {"source_bank_questions": 2, "selected_questions": 2}
        server.put("run", identity, stopped)
        with patch.object(server, "QUEUE", Mock()):
            self.assertEqual(runner.resume_run(identity, server)["remaining"], 1)
        refusal = '{"answer":"","unit":"","evidence_ids":[],"confidence":1,"abstain":true}'
        with patch.object(server, "model_status", return_value=self.model), \
             patch.object(runner, "prepare_budget", return_value=self.preflight), \
             patch.object(runner, "call_model", return_value=(refusal, {})) as call:
            runner.execute_run(identity, server)
        final = server.get("run", identity)
        self.assertEqual(call.call_count, 1)
        self.assertEqual((final["status"], len(final["results"])), ("completed", 2))
        self.assertEqual(len({r["question_id"] for r in final["results"]}), 2)

    def test_post_response_digest_change_is_zero_and_raw_is_preserved(self):
        identity = self.create()
        raw = '{"answer":"SECRET_GOLD","unit":"","evidence_ids":["article:p001"],"confidence":0.8,"abstain":false}'
        with patch.object(server, "model_status", side_effect=[self.model, {**self.model, "digest": "other"}]), \
             patch.object(runner, "prepare_budget", return_value=self.preflight), \
             patch.object(runner, "call_model", return_value=(raw, {})):
            runner.execute_run(identity, server)
        run = server.get("run", identity)
        self.assertEqual(run["status"], "failed")
        self.assertEqual(run["results"][0]["raw_response"], raw)
        self.assertEqual(run["results"][0]["metrics"]["answer_correct"], 0)
        self.assertEqual(run["evaluation"]["summaries"]["m"]["en"]["primary_metrics"]["short_em"], 0)

    def test_no_context_allows_prior_knowledge_and_omits_evidence_scores(self):
        identity = self.create(mode="no_context", question_limit=1)
        raw = '{"answer":"SECRET_GOLD","unit":"","evidence_ids":[],"confidence":0.8,"abstain":false}'
        prompt = runner.messages(self.article, self.article["questions"][0], "no_context")
        self.assertIn("may use existing knowledge", prompt[0]["content"])
        self.assertNotIn(self.article["paragraphs"][0]["text"], prompt[1]["content"])
        with patch.object(server, "model_status", return_value=self.model), \
             patch.object(runner, "prepare_budget", return_value=self.preflight), \
             patch.object(runner, "call_model", return_value=(raw, {})):
            runner.execute_run(identity, server)
        report = server.get("run", identity)["evaluation"]["summaries"]["m"]["en"]
        self.assertEqual(report["primary_metrics"]["short_em"], 1)
        self.assertIsNone(report["primary_metrics"]["evidence_exact_answerable"])
        self.assertIsNone(report["grounded_understanding"])

    def test_raw_native_prompt_and_budget_validation_are_preserved(self):
        identity = self.create(question_limit=1, strict_budget=True)
        exact = {**self.preflight, "exact": True, "rendered_prompt": "NATIVE_PROMPT", "prompt_sha256": "hash"}
        raw = '{"answer":"SECRET_GOLD","unit":"","evidence_ids":["article:p001"],"confidence":0.8,"abstain":false}'
        with patch.object(server, "model_status", return_value=self.model), \
             patch.object(runner, "prepare_budget", return_value=exact), \
             patch.object(runner, "call_model", return_value=(raw, {"input_tokens": 81})):
            runner.execute_run(identity, server)
        run = server.get("run", identity)
        self.assertEqual(run["status"], "failed")
        self.assertEqual(run["results"][0]["budget"]["runtime_count_delta"], 1)
        self.assertEqual(run["results"][0]["metrics"]["answer_correct"], 0)
        with patch.object(server, "request_json", return_value={"response": raw}) as request:
            runner.call_model(self.model, [{"role": "user", "content": "public"}], exact,
                run["config"], server)
        payload = request.call_args.args[1]
        self.assertTrue(payload["raw"])
        self.assertEqual(payload["prompt"], "NATIVE_PROMPT")
        self.assertNotIn("messages", payload)

    def test_resume_rejects_changed_version_and_bank_snapshot(self):
        identity = self.create()
        run = server.get("run", identity)
        run["status"] = "interrupted"
        saved_version = run["config"]["runner_version"]
        run["config"]["runner_version"] = "old-runner-fixture"
        server.put("run", identity, run)
        with self.assertRaisesRegex(ValueError, "版本"):
            runner.resume_run(identity, server)
        run["config"]["runner_version"] = saved_version
        run["snapshots"]["bank"]["articles"][0]["questions"][0]["answers"] = ["tampered"]
        server.put("run", identity, run)
        with self.assertRaisesRegex(ValueError, "快照"):
            runner.resume_run(identity, server)

    def test_unknown_inflight_attempt_survives_resume_and_new_result_is_linked(self):
        identity = self.create(question_limit=1)
        run = server.get("run", identity)
        run.update(status="interrupted", attempts=[{"id": "attempt-before-interrupt",
            "model_id": "m", "article_id": "article", "question_id": "q1",
            "status": "in_flight", "started_at": "2026-10-13T00:00:00+00:00"}])
        server.put("run", identity, run)
        with patch.object(server, "QUEUE", Mock()):
            self.assertEqual(runner.resume_run(identity, server)["remaining"], 1)
        resumed = server.get("run", identity)
        self.assertEqual(resumed["attempts"][0]["status"], "unknown_outcome_after_interrupt")
        self.assertEqual(resumed["resume_events"][-1]["unknown_inflight_attempts"], 1)
        self.assertIn("reconciled_at", resumed["attempts"][0])
        raw = '{"answer":"SECRET_GOLD","unit":"","evidence_ids":["article:p001"],"confidence":1,"abstain":false}'
        def inspect_then_reply(*args):
            pending = server.get("run", identity)
            self.assertEqual(len(pending["results"]), 0)
            self.assertEqual(pending["attempts"][-1]["status"], "in_flight")
            self.assertNotEqual(pending["attempts"][-1]["id"], "attempt-before-interrupt")
            return raw, {}
        with patch.object(server, "model_status", return_value=self.model), \
             patch.object(runner, "prepare_budget", return_value=self.preflight), \
             patch.object(runner, "call_model", side_effect=inspect_then_reply) as call:
            runner.execute_run(identity, server)
        final = server.get("run", identity)
        self.assertEqual(call.call_count, 1)
        self.assertEqual((final["status"], len(final["results"]), len(final["attempts"])), ("completed", 1, 2))
        self.assertEqual(final["attempts"][0]["status"], "unknown_outcome_after_interrupt")
        self.assertEqual(final["attempts"][1]["status"], "recorded_response")
        self.assertEqual(final["results"][0]["attempt_id"], final["attempts"][1]["id"])
        self.assertIn("finished_at", final["attempts"][1])
        self.assertEqual(final["evaluation"]["summaries"]["m"]["en"]["primary_metrics"]["short_em"], 1)


if __name__ == "__main__":
    unittest.main()
