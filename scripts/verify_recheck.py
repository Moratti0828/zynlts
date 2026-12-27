"""Verify the archived clean-clone report against its logs and Git blobs, without executing them."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
if __package__ in ("", None):
    sys.path.insert(0, str(ROOT))

from scripts.verify_course import test_count
from scripts.verify_provenance import blobs, git

FOLDER = ROOT / "evidence/recheck-20261228/verification"
COMMIT = "918290fcf8cc90cba4f4c9ccf6b432bc959ad864"
PIN = "56dfd9f496c2066798eb766d902602e57746a6dc5206457e3bdab34c4920d0b9"


def check_logs(folder):
    raw = (folder / "verification.json").read_bytes()
    if sha256(raw).hexdigest() != PIN:
        raise ValueError("Unexpected report")
    report = json.loads(raw)
    if (report["git_head"] != COMMIT or report["status"] != "PASS" or report["model_calls"] != 0
            or len(report["source_sha256"]) != 199 or len(report["checks"]) != 21):
        raise ValueError("Unexpected revision or scope")
    logged = {}
    for check in report["checks"]:
        key = check["name"]
        if key in logged or check["exit_code"] or check["log"] != key + ".log":
            raise ValueError("Unexpected check")
        path = folder / (key + ".log")
        if path.is_symlink() or not path.is_file():
            raise ValueError("Missing regular log file: " + key)
        data = path.read_bytes()
        if sha256(data).hexdigest() != check["log_sha256"]:
            raise ValueError("Log digest mismatch: " + key)
        logged[key] = data
    if test_count(logged["python-tests"].decode()) != report["python_tests_without_skips"]:
        raise ValueError("Incomplete unit tests")
    for key, count in (("demo-frontend", 14), ("reference-frontend", 18)):
        item = json.loads(logged[key])
        if item["offline_checks"] != count or item["status"] != "passed":
            raise ValueError("Incomplete frontend tests")
    return report


def check_inputs(expected):
    git("merge-base", "--is-ancestor", COMMIT, "HEAD")
    objects = {}
    for entry in git("ls-tree", "-r", "-z", COMMIT).split(b"\0"):
        if not entry:
            continue
        info, path = entry.split(b"\t", 1)
        mode, kind, oid = info.split()
        name = path.decode("utf-8")
        if name in expected and kind == b"blob" and mode in (b"100644", b"100755"):
            objects[name] = oid.decode("ascii")
    if objects.keys() != expected.keys():
        raise ValueError("Missing tracked input")
    sums = {oid: sha256(data).hexdigest() for oid, data in blobs(objects.values())}
    if any(sums[oid] != expected[name] for name, oid in objects.items()):
        raise ValueError("Input differs from the tested commit")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--history", action="store_true", help="Check source hashes in a full Git clone")
    args = parser.parse_args()
    try:
        report = check_logs(FOLDER)
        if args.history:
            check_inputs(report["source_sha256"])
        print(json.dumps(dict(status="PASS", commit=COMMIT, verified_logs=len(report["checks"]),
                              verified_git_inputs=len(report["source_sha256"]) if args.history else None,
                              python_tests=report["python_tests_without_skips"], model_calls=0)))
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        print("Check the archived report, its logs and Git history.", str(exc), file=sys.stderr)
        raise SystemExit(1)
