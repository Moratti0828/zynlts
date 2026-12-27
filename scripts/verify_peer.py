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


LOCAL_PINS = {
    "check.py": "0fd40a5e5b6359c60432d0dd236fd76ebd128dece7f16155aef1bc51053b95da",
    "after-extra.jsonl": "f1d5ec7a931c03ec025f4c56e68ec38580851dddf47793c5c6ab29d9cf5e3dd4",
    "archive_check.py": "4deaa6f564a0faea8328288298eebdfe660e8076606b94bf637e9bea6669f31b",
    "archive.json": "560dc7e72b4acc0727825d2519d7a469d0704f6655ae0f6eab6f7b65bd95bf17",
}


def frozen(path, digest):
    # Windows checkouts can translate LF to CRLF.
    data = path.read_bytes().replace(b"\r\n", b"\n")
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"{path.name}: received file SHA-256 mismatch")
    return data


def execute(script, root):
    # The received scripts set sys.path from the supplied project root.
    # Keep ambient site packages and PYTHONPATH out of the comparison.
    env = {k: v for k, v in os.environ.items() if not k.startswith("PYTHON")}
    result = subprocess.run(
        [sys.executable, "-I", "-B", "-S", "-X", "utf8", str(script), str(root)], cwd=root, check=True,
        env=dict(env, PYTHONNOUSERSITE="1", PYTHONUTF8="1"), stdout=subprocess.PIPE,
        encoding="utf-8", timeout=60,
    )
    return [json.loads(line) for line in result.stdout.splitlines()]


def replay(script, fixture, count):
    expected = [json.loads(line) for line in fixture.read_bytes().splitlines()]
    actual = execute(script, ROOT)
    if len(actual) != count or len(expected) != count:
        raise ValueError(f"{script.name}: need {count} rows, got {len(actual)}, fixture {len(expected)}")
    for line, (old, new) in enumerate(zip(expected, actual), 1):
        # Keep live provenance in the report. Compare behavior independently of the source revision.
        if old.get("case") == "source" and re.fullmatch("[0-9a-f]{40}", new.get("blob", "")):
            old["blob"] = new["blob"]
        if "candidate_version" in old and isinstance(new.get("candidate_version"), str) and new["candidate_version"]:
            old["candidate_version"] = new["candidate_version"]
        # JSON distinguishes true/false from 1/0, unlike Python dictionary equality.
        if json.dumps(old, sort_keys=True) != json.dumps(new, sort_keys=True):
            raise ValueError(f"{script.name}:{line} expected {old!r}, got {new!r}")
    return actual


def verify_inputs():
    # Pin the local supplementary cases as well. Matching edits to a check
    # and its expected answers must not silently change this comparison.
    for name, digest in LOCAL_PINS.items():
        frozen(ROUND / name, digest)
    frozen(RECEIPTS / "original.py", SCRIPT_SHA256)
    frozen(RECEIPTS / "readingbench-recheck.jsonl", RECEIPT_SHA256)
    frozen(ROUND / "after.jsonl", RECEIPT_SHA256)


def main():
    verify_inputs()
    peer = replay(RECEIPTS / "original.py", ROUND / "after.jsonl", 20)
    extra = replay(ROUND / "check.py", ROUND / "after-extra.jsonl", 10)
    archive, = replay(ROUND / "archive_check.py", ROUND / "archive.json", 1)
    print(json.dumps({"status": "PASS", "model_calls": 0, "receipt_sha256_lf": RECEIPT_SHA256,
                      "current_sources": peer[:4], "peer_cases": len(peer[4:]),
                      "additional_checks": len(extra), "archive": archive}, sort_keys=True))


if __name__ == "__main__":
    main()
