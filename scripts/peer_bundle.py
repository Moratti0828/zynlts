"""Pair a trusted checkout's regression receipt with a pinned, isolated EXP-001 replay."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import platform
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
if __package__ in (None, ""):
    sys.path.insert(0, str(ROOT))

from scripts import peer_receipt as peer, verify_exp001 as exp

SOURCES = ("scripts/compare_short_f1.py", "backend/benchmark_v2.py",
           "scripts/baselines/short_f1_v1.py", "docs/experiments/EXP-001-protocol.md")
FILES = {"receipt.json", "result.json", "manifest.json"}
MACHINES = {"arm64", "aarch64", "x86_64", "amd64", "i386", "i686", "other"}


def stage(directory):
    """Only the version and paths below can become executable. Verify before writing."""
    raw = peer.git("cat-file", "blob", exp.COMMIT + ":" + exp.ARCHIVE)
    peer.require(peer.digest(raw) == exp.PIN, "wrong timing archive")
    pins = json.loads(raw)["source_sha256"]
    peer.require(set(pins) == set(SOURCES), "unexpected timing sources")
    for name in SOURCES:
        data = peer.git("cat-file", "blob", exp.COMMIT + ":" + name)
        peer.require(peer.digest(data) == pins[name], "wrong timing source")
        path = directory / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as stream:
            stream.write(data)


def save(path, data):
    with path.open("xb") as stream:
        stream.write(peer.canonical(data) + b"\n")


def read(path, limit):
    peer.require(path.is_file() and not path.is_symlink(), "expected a regular file")
    with path.open("rb") as stream:
        raw = stream.read(limit + 1)
    peer.require(len(raw) <= limit, "file too large")
    value = json.loads(raw, object_pairs_hook=peer.unique)
    peer.require(isinstance(value, dict), "expected an object")
    return value, peer.digest(raw)


def manifest(target, receipt_sha, result_sha):
    return dict(schema="reading-peer-bundle-v1", target=target, experiment_commit=exp.COMMIT,
                receipt_sha256=receipt_sha, result_sha256=result_sha, identity_verified=False, peer_signoff=None)


def check(folder, target):
    """Static validation never imports or runs anything from the received folder."""
    peer.require(re.fullmatch("[a-f0-9]{40}", target), "full commit SHA required")
    peer.require(not folder.is_symlink() and {p.name for p in folder.iterdir()} == FILES, "incomplete or extra files")
    header, _ = read(folder / "manifest.json", 4096)
    receipt, receipt_sha = read(folder / "receipt.json", 32768)
    result, result_sha = read(folder / "result.json", 1_000_000)
    peer.require(peer.canonical(header) == peer.canonical(manifest(target, receipt_sha, result_sha)), "bundle mismatch")
    peer.check(receipt, target)
    replica = exp.check(history=True, replicate=folder / "result.json", source_commit=exp.COMMIT,
                        result_sha256=result_sha)["replication"]
    env = replica["environment"]
    peer.require(env["platform"] == receipt["system"] and env["python"] == receipt["python"]
                 and env["machine"] in MACHINES, "environment mismatch")
    start = datetime.fromisoformat(receipt["completed_utc"])
    peer.require(start <= datetime.fromisoformat(replica["executed_at"]) <= datetime.now(timezone.utc),
                 "timing predates receipt or is in the future")
    return dict(checked_values=replica["checked_values"], median_s=replica["median_s"],
                decision=replica["decision"], same_decision=replica["same_decision"])


def save_result(path, result):
    # Avoid sending build strings, host-specific annotations or exception text.
    env = result["environment"]
    machine = env["machine"].lower()
    env.update(platform=platform.system(), machine=machine if machine in MACHINES else "other")
    for entry in result["runs"]:
        if entry["error"] is not None:
            entry["error"] = "timing_error"
    save(path, result)


def run(folder, target):
    peer.require(Path.cwd() == ROOT and peer.clean_head() == target, "use the agreed clean checkout")
    peer.require(folder.parent == Path("var") and folder.name not in {".", ".."}
                 and not folder.parent.is_symlink(), "choose a new var/name directory")
    folder.mkdir(mode=0o700, parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory(prefix="rb-exp001-") as tmp:
        work = Path(tmp).resolve()
        stage(work)
        receipt = peer.run(target)
        save(folder / "receipt.json", receipt)
        proc = subprocess.run([sys.executable, "-I", "-B", "-S", "-X", "utf8", SOURCES[0], "--output", "out"],
                              cwd=work, capture_output=True, timeout=120)
        result, _ = read(work / "out/result.json", 1_000_000)
        save_result(folder / "result.json", result)
        peer.require(proc.returncode == 0, "timing failed, inspect retained records")
    peer.require(peer.clean_head() == target, "checkout changed during run")
    save(folder / "manifest.json", manifest(target, peer.digest((folder / "receipt.json").read_bytes()),
                                            peer.digest((folder / "result.json").read_bytes())))
    return check(folder, target)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    launch = modes.add_parser("run")
    launch.add_argument("--output", type=Path, default=Path("var/peer-bundle"))
    inspect = modes.add_parser("check")
    inspect.add_argument("folder", type=Path)
    for mode in (launch, inspect):
        mode.add_argument("--target", required=True, help="Full commit SHA agreed separately")
    args = parser.parse_args(argv)
    try:
        peer.require(re.fullmatch("[a-f0-9]{40}", args.target), "full commit SHA required")
        if args.mode == "run":
            result = run(args.output, args.target)
            status = "LOCAL_CHECKS_PASSED"
        else:
            result = check(args.folder, args.target)
            status = "STATIC_MATCH"
        print(json.dumps(dict(status=status, target=args.target, identity_verified=False, peer_signoff=None, **result)))
        return 0
    except (OSError, subprocess.SubprocessError, ValueError, TypeError, KeyError, RecursionError, OverflowError) as exc:
        reason = str(exc) if isinstance(exc, peer.InvalidReceipt) else "check Git history, target and files"
        print(json.dumps(dict(status="NOT_VERIFIED", reason=reason)))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
