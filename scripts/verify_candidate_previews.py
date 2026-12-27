"""Verify all public candidate detail endpoints via a temporary loopback server, no model calls."""
from collections import Counter
from hashlib import sha256
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import sys
import threading
from urllib.parse import quote

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend import server


def request(port, path):
    client = HTTPConnection("127.0.0.1", port, timeout=30)
    try:
        client.request("GET", "/api/corpus-workspace" + path, headers={"Authorization":"Bearer "+server.TOKEN})
        response = client.getresponse()
        if response.status != 200:
            raise ValueError(f"Read failed at {path} (HTTP {response.status})")
        return json.loads(response.read())
    finally:
        client.close()


def verify(port):
    summary = request(port, "")
    sources = request(port, "/date-checks")
    by_id = {a["candidate"]:a for a in sources}
    from_files, missing_pages, seen = Counter(), Counter(), set()
    for item in summary["articles"]:
        key = item["id"]
        article = request(port, "/articles/" + quote(key, safe=""))
        row = by_id[key]
        if (key in seen or article["id"] != key or not article["paragraphs"] or item["runnable"] or
                article["runnable"] or item["body_source"] != article["body_source"] or
                not (sha256(article["text"].encode()).hexdigest() == article["sha256"] ==
                     item["sha256"] == row["text_sha256"])):
            raise ValueError("Preview disagrees with archived text or state")
        seen.add(key)
        from_files[article["body_source"]] += 1
        if article["body_source"] == "manifest":
            missing_pages[row["kind"]] += 1
    if seen != by_id.keys() or len(seen) != len(sources) or not seen:
        raise ValueError("Mismatched candidate populations")
    return dict(status="PASS", checked=len(seen), sources=dict(from_files),
                manifest_previews_by_date_evidence=dict(missing_pages), runnable=0, model_calls=0)


def main():
    with ThreadingHTTPServer(("127.0.0.1", 0), server.Handler) as http:
        worker = threading.Thread(target=http.serve_forever, daemon=True)
        worker.start()
        try:
            print(json.dumps(verify(http.server_port), indent=2, sort_keys=True))
        finally:
            http.shutdown()
            worker.join()


if __name__ == "__main__":
    main()
