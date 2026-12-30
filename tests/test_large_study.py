"""Exercise browser selection, V2 planning and charting without real model calls."""
from collections import Counter
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from backend import experiment_v2, server


def browser(code, **payload):
    script = """
const fs = require('node:fs'), vm = require('node:vm'), assert = require('node:assert/strict');
const window = {}, data = JSON.parse(fs.readFileSync(0, 'utf8'));
vm.runInNewContext(fs.readFileSync('frontend/large-study.js', 'utf8'), {window});
""" + code
    result = subprocess.run(["node", "-e", script], input=json.dumps(payload),
                            cwd=server.ROOT, encoding="utf-8", stdout=subprocess.PIPE,
                            check=True, timeout=15)
    return json.loads(result.stdout) if result.stdout else None


class LargeStudyContract(unittest.TestCase):
    def setUp(self):
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(server, "DB", tmp / "large-study.sqlite3"))
        with server.connect() as db:
            db.execute("CREATE TABLE objects(kind TEXT,id TEXT,value TEXT,PRIMARY KEY(kind,id))")
        self.queue = self.enterContext(patch.object(server, "QUEUE"))
        self.enterContext(patch.object(server, "request_json", side_effect=AssertionError))
        self.enterContext(patch.object(server, "model_status", side_effect=lambda model: {
            **model, "available": True, "temporal_verified": True, "digest": "fixture"
        }))
        for mid in ("model-a", "model-b"):
            server.put("model", mid, dict(id=mid, model=mid, name=mid, provider="ollama",
                                           release_date="2024-01-01", native_context_tokens=8192))
        self.bank_id = "dev-collection40-20261025"
        self.bank = experiment_v2.bank_info(self.bank_id, experiment_v2.banks(server)[self.bank_id])

    def test_balanced_preset_preview_and_full_plan_per_model(self):
        plans = browser("""
console.log(JSON.stringify([100,160,320].map(n=>window.largeStudyPlan([data.bank],n))));
""", bank=self.bank)
        languages = {a["id"]: a["language"] for a in self.bank["articles"]}
        for count, plan in zip((100, 160, 320), plans, strict=True):
            with self.subTest(count=count):
                self.assertEqual(plan["bank_id"], self.bank_id)
                self.assertEqual(plan["question_limit"], count)
                pairs = plan["question_pairs"]
                expected = [(p["article_id"], p["question_id"]) for p in pairs]
                self.assertEqual(len(expected), count)
                self.assertEqual(len(set(expected)), count)
                self.assertEqual(Counter(languages[a] for a, _ in expected),
                                 {"zh": count // 2, "en": count // 2})

                models = ["model-a"] if count == 100 else ["model-a", "model-b"]
                payload = dict(plan, model_ids=models, allow_draft=True, mode="with_context",
                               num_ctx=8192, max_tokens=512, strict_budget=False, bootstrap_repetitions=0)
                preview = experiment_v2.preview_selection(payload, server)
                pinned = browser("""
const check = p=>window.checkStudyPreview(p,data.bank,data.pairs,true);
assert.throws(()=>check({...data.preview,question_pairs:[...data.preview.question_pairs].reverse()}));
assert.throws(()=>check({...data.preview,source_bank_sha256:'stale'}));
console.log(JSON.stringify(check(data.preview)));
""", bank=self.bank, preview=preview, pairs=pairs)
                self.assertEqual(pinned["expected_selection_sha256"], preview["selection_sha256"])
                self.assertEqual(pinned["expected_versions"], preview["versions"])
                self.queue.reset_mock()
                created = experiment_v2.create_run({**payload, **pinned}, server)
                self.queue.submit.assert_called_once_with(experiment_v2.execute_run, created["id"], server)
                run = server.get("run", created["id"])
                self.assertEqual(run["progress"], {"done": 0, "total": count * len(models)})
                self.assertFalse(run["formal"])
                self.assertEqual(run["results"], [])
                self.assertTrue(all(task["budget"]["allowed"] for task in run["plan"]))
                for mid in models:
                    self.assertEqual([(t["article_id"], t["question_id"]) for t in run["plan"]
                                      if t["model_id"] == mid], expected)

    def test_hundred_question_run_from_first_result_to_rendered_report(self):
        plan = browser("console.log(JSON.stringify(window.largeStudyPlan([data.bank],100)));",
                       bank=self.bank)
        payload = dict(plan, model_ids=["model-a"], allow_draft=True, mode="with_context",
                       num_ctx=8192, max_tokens=512, strict_budget=False, bootstrap_repetitions=0)
        preview = experiment_v2.preview_selection(payload, server)
        created = experiment_v2.create_run(dict(payload, expected_versions=preview["versions"],
                                                expected_selection_sha256=preview["selection_sha256"]), server)
        snapshots = []

        def fixture(*_):
            if reader.call_count == 2:
                snapshots.append(server.get("run", created["id"]))
                raise ValueError("simulated provider failure")
            return json.dumps(dict(answer="", unit="", evidence_ids=[], confidence=0.5,
                                   abstain=True)), dict(input_tokens=100, output_tokens=15)

        with patch.object(experiment_v2, "call_model", side_effect=fixture) as reader:
            experiment_v2.execute_run(created["id"], server)
        run = server.get("run", created["id"])
        self.assertEqual(run["status"], "completed", run.get("error"))
        self.assertEqual(reader.call_count, 100)
        self.assertEqual(run["progress"], dict(done=100, total=100))
        self.assertEqual(sum(bool(r["error"]) for r in run["results"]), 1)
        self.assertEqual(len(snapshots[0]["results"]), 1)
        browser("""
vm.runInNewContext(fs.readFileSync('frontend/live-charts.js', 'utf8'), {window});
const render = r => window.renderLiveCharts(r, {esc:String});
const first = render(data.first), final = render(data.final);
assert.ok(first.includes('暂计 · 1 / 100 已记录') && first.includes('剩余 99 题'));
assert.ok(!first.includes('答案正确率'));
assert.ok(final.includes('100 / 100 已记录') && final.includes('答案正确率'));
assert.ok(final.includes('响应错误 1') && final.includes('未完成 0'));
assert.equal((final.match(/<rect /g)||[]).length,100);
assert.equal((final.match(/50 \\/ 50/g)||[]).length,2);
""", first=snapshots[0], final=run)

    def test_minimum_and_incomplete_or_duplicate_bank_rejected_before_queue(self):
        browser("""
const plan = (bank,n)=>window.largeStudyPlan([bank],n);
for (const n of [1, 8, 99, 321]) assert.throws(()=>plan(data.bank,n));
const articles = data.bank.articles;
assert.throws(()=>plan({...data.bank,articles:articles.filter(a=>a.language==='zh')},100));
const duplicated = {...data.bank,articles:[articles[0],...articles]};
assert.throws(()=>plan(duplicated,100));
""", bank=self.bank)
        self.queue.submit.assert_not_called()
