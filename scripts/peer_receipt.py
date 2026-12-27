"""Create a minimal offline regression receipt, or check its claims against a local Git commit.

Run from a trusted checkout's root. Verification only reads fixed Git objects and the
receipt. A matching report cannot authenticate its author or attest to an actual run.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
import tempfile

SCHEMA = "reading-bench-receipt-v1"
MODULES = ("__init__", "benchmark_v2", "experiment_v2", "token_budget")
PEER = "scripts/verify_peer.py"
HISTORY = "scripts/verify_expansion_delivery_20261025.py"
RECOVERY = "tests/test_process_recovery.py"
RECEIPT = "review/receipts/readingbench-recheck.jsonl"
DELIVERY = "output/delivery-expansion-20261025.json"
ARCHIVE = "review/round-2/archive.json"
PINS = {
    RECEIPT: "001fb8c8be1477af23b025f23a8ebbdf338356d9ebd9a0cdb79eab779daae11a",
    "review/receipts/original.py": "b353e10ae7c41c8ea9888ce0e17078215db70afd5e925cd82993283d9f432885",
    "review/round-2/after-extra.jsonl": "f1d5ec7a931c03ec025f4c56e68ec38580851dddf47793c5c6ab29d9cf5e3dd4",
    DELIVERY: "20dfcee535130e900c971fb300d3163efc6ce9ae0ea9ca3b60db7aedd4dfd1ae",
    ARCHIVE: "560dc7e72b4acc0727825d2519d7a469d0704f6655ae0f6eab6f7b65bd95bf17",
}
FILES = (*PINS, PEER, HISTORY, RECOVERY, "backend/server.py", "backend/question_selection.py",
         "backend/question_text.py", "review/round-2/after.jsonl", "review/round-2/archive_check.py",
         "review/round-2/check.py", *(f"backend/{name}.py" for name in MODULES))


class InvalidReceipt(ValueError):
    """Only fixed, non-sensitive messages may be shown to the reviewer."""


def require(ok, message):
    if not ok:
        raise InvalidReceipt(message)


def unique(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "duplicate field")
    return obj


def canonical(obj):
    return json.dumps(obj, allow_nan=False, sort_keys=True, separators=(",", ":")).encode("ascii")


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def git(*args):
    return subprocess.run(["git", *args], check=True, capture_output=True, timeout=30,
                          env=dict(os.environ, GIT_NO_REPLACE_OBJECTS="1", GIT_NO_LAZY_FETCH="1")).stdout


def clean_head():
    require(not git("rev-parse", "--show-prefix").strip(), "run from repository root")
    require(not git("status", "--porcelain=v1", "--untracked-files=normal"), "dirty checkout")
    return git("rev-parse", "HEAD").decode().strip()


def reference(commit):
    """Only accept the caller's full SHA. Never execute code or paths given in a receipt."""
    require(re.fullmatch("[0-9a-f]{40}", commit), "full commit SHA required")
    require(git("cat-file", "-t", commit).strip() == b"commit", "not a commit")
    files = {p: git("cat-file", "blob", commit + ":" + p).replace(b"\r\n", b"\n") for p in FILES}
    hashes = {p: digest(raw) for p, raw in files.items()}
    require(all(hashes[p] == value for p, value in PINS.items())
            and hashes["review/round-2/after.jsonl"] == PINS[RECEIPT], "unknown evidence edition")
    sources = [{"case": "source", "module": name,
                "blob": git("rev-parse", f"{commit}:backend/{name}.py").decode().strip()}
               for name in MODULES]
    archive = json.loads(files[ARCHIVE])
    version = re.search(rb'^VERSION\s*=\s*"([^"]+)"', files["backend/benchmark_v2.py"], re.M)
    require(version, "grader version missing")
    archive["candidate_version"] = version.group(1).decode()
    peer = {"status": "PASS", "model_calls": 0, "receipt_sha256_lf": PINS[RECEIPT],
            "current_sources": sources, "peer_cases": 16, "additional_checks": 10, "archive": archive}
    history = {"status": "ok", "verified_unique_files": 103, "model_calls": 0,
               "counts": json.loads(files[DELIVERY])["expansion_counts"]}
    recovery = {}
    for phase, saved, unknown in [("before_send", 0, 1), ("after_receive", 0, 1),
                                   ("after_first", 1, 0), ("after_last", 2, 0)]:
        received = ["One", "One", "Two"] if phase == "after_receive" else ["One", "Two"]
        recovery[phase] = dict(recovery=phase, saved=saved, mock_receipts=received,
                               attempts=2 + unknown, unknown=unknown, planned=2, scored=2, real_model_calls=0)
    return hashes, {PEER: peer, HISTORY: history, RECOVERY: recovery}


def execute(script, state):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PYTHON", "READING_BENCH_"))}
    env.update(PYTHONNOUSERSITE="1", PYTHONUTF8="1", READING_BENCH_DATA_DIR=state)
    result = subprocess.run([sys.executable, "-I", "-B", "-S", "-X", "utf8", script],
                            env=env, capture_output=True, check=True, timeout=180)
    if script != RECOVERY:
        return json.loads(result.stdout, object_pairs_hook=unique)
    rows = [json.loads(line, object_pairs_hook=unique) for line in result.stdout.splitlines()]
    require(len(rows) == 4, "expected four recovery cases")
    return {row["recovery"]: row for row in rows}


def claims(commit, hashes, outputs):
    peer = outputs[PEER]
    return {"schema": SCHEMA, "commit": commit, "dirty": False, "identity_verified": False,
            "peer_signoff": None, "model_calls": 0, "file_sha256_lf": hashes,
            "output_sha256_json": {p: digest(canonical(value)) for p, value in outputs.items()},
            "peer_cases": peer["peer_cases"], "additional_checks": peer["additional_checks"],
            "archive": peer["archive"], "verified_files": outputs[HISTORY]["verified_unique_files"],
            "recovery_cases": len(outputs[RECOVERY])}


def run(target=None):
    head = clean_head()
    require(target is None or head == target, "wrong checkout")
    hashes, expected = reference(head)
    for name, value in hashes.items():
        require(digest(Path(name).read_bytes().replace(b"\r\n", b"\n")) == value, "working files differ")
    with tempfile.TemporaryDirectory(prefix="rb-check-") as state:
        outputs = {p: execute(p, state) for p in expected}
    require(canonical(outputs) == canonical(expected), "unexpected regression output")
    require(clean_head() == head, "checkout changed during run")
    document = claims(head, hashes, outputs)
    document.update(python=platform.python_version(), system=platform.system(),
                    completed_utc=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
    return {**document, "checksum": digest(canonical(document))}


def check(receipt, target):
    hashes, expected = reference(target)
    doc = dict(receipt)
    checksum = doc.pop("checksum")
    require(checksum == digest(canonical(doc)), "receipt checksum mismatch")
    require(doc.pop("system") in ("Linux", "Darwin", "Windows", "FreeBSD"), "unexpected OS")
    require(re.fullmatch(r"3\.(1[1-9]|[2-9]\d)\.\d+", doc.pop("python")), "unexpected Python version")
    stamp = datetime.strptime(doc.pop("completed_utc"), "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    require(stamp <= datetime.now(timezone.utc), "future completion time")
    require(canonical(doc) == canonical(claims(target, hashes, expected)), "receipt claims differ from target")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    cmds = parser.add_subparsers(dest="mode", required=True)
    produce = cmds.add_parser("run")
    produce.add_argument("--target", help="Optional full expected commit SHA")
    produce.add_argument("--output", required=True, type=Path)
    validate = cmds.add_parser("check")
    validate.add_argument("receipt", type=Path)
    validate.add_argument("--target", required=True, help="Full commit SHA agreed separately")
    args = parser.parse_args(argv)
    try:
        if args.mode == "run":
            require(not args.output.exists(), "choose a new output path")
            result = run(args.target)
            check(result, result["commit"])
            args.output.parent.mkdir(parents=True, exist_ok=True)
            with args.output.open("x", encoding="utf-8") as stream:
                json.dump(result, stream, indent=2, sort_keys=True, allow_nan=False)
                stream.write("\n")
            status = "LOCAL_CHECKS_PASSED"
        else:
            require(args.receipt.is_file(), "expected a JSON receipt")
            with args.receipt.open("rb") as stream:
                raw = stream.read(32769)
            require(len(raw) <= 32768, "receipt too large")
            result = json.loads(raw, object_pairs_hook=unique)
            require(isinstance(result, dict), "expected an object")
            check(result, args.target)
            status = "STATIC_MATCH"
        print(json.dumps(dict(status=status, commit=result["commit"], identity_verified=False, peer_signoff=None)))
        return 0
    except (OSError, subprocess.SubprocessError, ValueError, TypeError, KeyError, RecursionError) as exc:
        # Do not copy command logs, paths or arbitrary field contents into the public response.
        message = str(exc) if isinstance(exc, InvalidReceipt) else "check input, local Git objects and tests"
        print(json.dumps(dict(status="NOT_VERIFIED", reason=message)))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
