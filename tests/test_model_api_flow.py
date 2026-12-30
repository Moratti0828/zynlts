"""Exercise the custom experiment HTTP flow against a loopback-only API fixture."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import urllib.request

from backend import server


class LocalModel(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def reply(self, data):
        ok = self.headers.get("Authorization") == self.server.expected_header
        self.send_response(200 if ok else 401)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(data if ok else {}).encode())

    def do_GET(self):
        if self.path != "/v1/models":
            return self.send_error(404)
        self.reply({"data": [{"id": "fixture-model"}]})

    def do_POST(self):
        if self.path != "/v1/chat/completions":
            return self.send_error(404)
        self.server.prompts.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
        answer = dict(answer="blue", unit="", evidence_ids=["article:p001"], confidence=0.8, abstain=False)
        self.reply({"choices": [{"message": {"content": json.dumps(answer)}, "finish_reason": "stop"}],
                    "usage": {"prompt_tokens": 100, "completion_tokens": 28}})


class ModelAPIFlow(unittest.TestCase):
    def listen(self, handler):
        httpd = self.enterContext(ThreadingHTTPServer(("127.0.0.1", 0), handler))
        thread = threading.Thread(target=httpd.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 3)
        self.addCleanup(httpd.shutdown)
        return httpd

    def setUp(self):
        temp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(server, "DB", temp / "test.sqlite3"))
        self.enterContext(patch.object(server, "TOKEN", "test-app"))
        self.secret = "fixture-only-bearer"
        self.enterContext(patch.object(server, "os", SimpleNamespace(environ={"TEST_MODEL_KEY": self.secret})))
        local = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        self.enterContext(patch.object(urllib.request, "urlopen", local.open))
        with server.connect() as db:
            db.execute("CREATE TABLE objects(kind TEXT,id TEXT,value TEXT,PRIMARY KEY(kind,id))")
        self.model = self.listen(LocalModel)
        self.model.expected_header = None
        self.model.prompts = []
        self.app = self.listen(server.Handler)
        pool = self.enterContext(ThreadPoolExecutor(max_workers=1))
        self.enterContext(patch.object(server, "QUEUE", pool))
        self.form = dict(provider="openai", name="Test reader", model="fixture-model",
                         base_url=f"http://127.0.0.1:{self.model.server_port}/v1/",
                         release_date="2023-01-01", release_source="https://example.org/fixture",
                         expected_digest="fixture-model")
        text = "The door is blue."
        article = dict(id="article", title="Test", language="en", source_cluster_id="source",
                       split="development", annotation_state="ai_checked", published_at="2024-01-01",
                       paragraphs=[dict(id="article:p001", text=text)],
                       presented_text_sha256=hashlib.sha256(text.encode()).hexdigest(),
                       questions=[dict(id="q01", prompt="What color is the door?", dimension="D1",
                                       kind="short", answers=["blue", "private-alias"],
                                       evidence_sets=[["article:p001"]])])
        bank = dict(schema_version="reading-bank-v2", bank_version="draft", articles=[article])
        server.put("bank_v2", "test", dict(id="test", bank=bank))

    def api(self, path, body=None, expected=200):
        client = HTTPConnection(*self.app.server_address, timeout=10)
        try:
            client.request("GET" if body is None else "POST", path,
                           json.dumps(body) if body is not None else None,
                           {"Authorization": "Bearer test-app", "Content-Type": "application/json"})
            result = client.getresponse()
            raw = result.read()
            self.assertNotIn(self.secret.encode(), raw)
            self.assertEqual(result.status, expected, raw[:250])
            return json.loads(raw)
        finally:
            client.close()

    def exercise(self, form):
        model = self.api("/api/models", form, 201)
        status = next(m for m in self.api("/api/models")["models"] if m["id"] == model["id"])
        self.assertTrue(status["available"], status["status"])
        self.assertFalse(status["temporal_verified"])
        plan = dict(bank_id="test", model_ids=[model["id"]], article_ids=["article"], question_limit=1,
                    allow_draft=True, strict_time=False, strict_budget=False, bootstrap_repetitions=0)
        preview = self.api("/api/v2/runs/preview", plan)
        plan.update(expected_selection_sha256=preview["selection_sha256"], expected_versions=preview["versions"])
        for flag, reason in (("strict_time", "时间检查"), ("strict_budget", "输入预算")):
            self.assertIn(reason, self.api("/api/v2/runs", {**plan, flag: True}, 400)["error"])
        self.assertFalse(self.model.prompts)
        self.assertFalse(server.all_objects("run"))
        created = self.api("/api/v2/runs", plan, 201)
        # Wait behind this one task in the temporary queue, without polling the real platform.
        server.QUEUE.submit(lambda: None).result(timeout=10)
        run = self.api("/api/runs/" + created["id"])
        self.assertEqual(run, self.api("/api/v2/runs/" + created["id"]))
        self.assertEqual(run["status"], "completed", run.get("error"))
        self.assertFalse(run["formal"])
        row, = run["results"]
        self.assertEqual(row["request_endpoint"], "openai_chat_conservative")
        self.assertEqual(row["metrics"]["answer_correct"], 1)
        self.assertEqual(row["metrics"]["evidence_exact"], 1)
        prompt, = self.model.prompts
        self.assertEqual(prompt["model"], form["model"])
        self.assertEqual(prompt["response_format"], {"type": "json_object"})
        self.assertIn("The door is blue.", prompt["messages"][1]["content"])
        self.assertNotIn("private-alias", json.dumps(prompt))

    def test_unauthenticated_model_form(self):
        self.exercise(self.form)

    def test_authenticated_provider_uses_separate_server_key(self):
        self.model.expected_header = "Bearer " + self.secret
        self.api("/api/models", self.form, 201)
        self.assertFalse(self.api("/api/models")["models"][0]["available"])
        self.exercise({**self.form, "api_key_env": "TEST_MODEL_KEY"})
