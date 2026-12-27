"""Replay the received Reading Bench cases and local checks without model calls."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
RECEIPTS = ROOT / "review/receipts"
ROUND = ROOT / "review/round-2"
RECEIPT_SHA256 = "001fb8c8be1477af23b025f23a8ebbdf338356d9ebd9a0cdb79eab779daae11a"
SCRIPT_SHA256 = "b353e10ae7c41c8ea9888ce0e17078215db70afd5e925cd82993283d9f432885"


def frozen(path, digest):
    # Windows checkouts can translate LF to CRLF.
    data = path.read_bytes().replace(b"\r\n", b"\n")
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"{path.name}: received file SHA-256 mismatch")
    return data


def replay(script, fixture, count):
    expected = [json.loads(line) for line in fixture.read_bytes().splitlines()]
    result = subprocess.run(
        [sys.executable, "-B", str(script), str(ROOT)], cwd=ROOT, check=True,
        env=dict(os.environ, PYTHONIOENCODING="utf-8"), stdout=subprocess.PIPE,
        encoding="utf-8", timeout=60,
    )
    actual = [json.loads(line) for line in result.stdout.splitlines()]
    if len(actual) != count or len(expected) != count:
        raise ValueError(f"{script.name}: need {count} rows, got {len(actual)}, fixture {len(expected)}")
    for line, (old, new) in enumerate(zip(expected, actual), 1):
        # Keep live provenance in the report. Only the historical receipt is byte-pinned.
        if old.get("case") == "source" and re.fullmatch("[0-9a-f]{40}", new.get("blob", "")):
            old["blob"] = new["blob"]
        if "candidate_version" in old and isinstance(new.get("candidate_version"), str) and new["candidate_version"]:
            old["candidate_version"] = new["candidate_version"]
        # JSON distinguishes true/false from 1/0, unlike Python dictionary equality.
        if json.dumps(old, sort_keys=True) != json.dumps(new, sort_keys=True):
            raise ValueError(f"{script.name}:{line} expected {old!r}, got {new!r}")
    return actual


def main():
    original = RECEIPTS / "original.py"
    frozen(original, SCRIPT_SHA256)
    frozen(RECEIPTS / "readingbench-recheck.jsonl", RECEIPT_SHA256)
    frozen(ROUND / "after.jsonl", RECEIPT_SHA256)
    peer = replay(original, ROUND / "after.jsonl", 20)
    extra = replay(ROUND / "check.py", ROUND / "after-extra.jsonl", 10)
    archive, = replay(ROUND / "archive_check.py", ROUND / "archive.json", 1)
    print(json.dumps({"status": "PASS", "model_calls": 0, "receipt_sha256_lf": RECEIPT_SHA256,
                      "current_sources": peer[:4], "peer_cases": len(peer[4:]),
                      "additional_checks": len(extra), "archive": archive}, sort_keys=True))


if __name__ == "__main__":
    main()
