"""Operator walkthrough on a temporary loopback server. Never create a model run."""
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def check():
    from backend import server
    from backend.development_variant import SOURCE, VARIANT

    server.seed()
    httpd = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    base = "http://127.0.0.1:" + str(httpd.server_port)
    client = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def call(path, payload=None, expected=200):
        request = urllib.request.Request(base + path,
            data=json.dumps(payload).encode() if payload is not None else None,
            headers={"Content-Type": "application/json"})
        try:
            result = client.open(request, timeout=10)
        except urllib.error.HTTPError as exc:
            result = exc
        with result:
            if result.status != expected:
                raise ValueError(f"{path}: {result.status} instead of {expected}")
            return json.load(result)

    try:
        banks = {b["id"]: b for b in call("/api/v2/banks")["banks"]}
        src, view = banks[SOURCE], call("/api/v2/banks/" + VARIANT)
        if (src["formal_eligible"] or view["formal_eligible"] or view["counts"]["questions"] != 320
                or view["bank_sha256"] == src["bank_sha256"] or view != banks[VARIANT]):
            raise ValueError("Expected separate diagnostic banks")
        article = view["articles"][0]
        pairs = [{"article_id": article["id"], "question_id": q["id"]} for q in article["questions"][:3]]
        body = {"bank_id": VARIANT, "question_pairs": pairs}
        api = "/api/v2/runs/preview"
        preview = call(api, body)
        rejected = call(api, dict(body, question_limit=2), 400)
        if (preview["question_pairs"] != pairs or preview["source_bank_sha256"] != view["bank_sha256"]
                or "超过上限" not in rejected["error"] or server.all_objects("run")):
            raise ValueError("Selection or isolation check failed")
        return {"status": "PASS", "model_calls": 0, "runs_created": 0, "bank": VARIANT,
                "bank_sha256": view["bank_sha256"], "formal_eligible": view["formal_eligible"],
                "selected": preview["selected_questions"], "versions": preview["versions"],
                "explicit_limit_2": rejected["error"]}
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=5)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as state:
        os.environ.update(READING_BENCH_DATA_DIR=state, READING_BENCH_TOKEN="")
        print(json.dumps(check(), ensure_ascii=False, indent=2))
