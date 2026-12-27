"""Audit EXP-001's existing outputs and cost arithmetic, without timing a new experiment."""
import argparse
from datetime import datetime
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import re
from statistics import median
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
if __package__ in (None, ""):
    sys.path.insert(0, str(ROOT))

from scripts import compare_short_f1 as protocol
from backend.bank_fields import unique_fields

COMMIT = "d80c5f9b0571f6c61a81cbb989d2d53acfe9e47a"
ARCHIVE = "evidence/EXP-001-20261117/result.json"
PIN = "7495d76dd7acc26846acf2ce3c943168cc6f2ef8bc73ae68fe1ce28a609d242a"


def canonical(value):
    # Python would otherwise accept True == 1 and nested [False] == [0].
    return json.dumps(value, sort_keys=True, allow_nan=False)


def git(*args):
    # Do not replace objects, download from a partial clone or run the compared code.
    return subprocess.check_output(["git", "--no-replace-objects", *args], cwd=ROOT,
                                   env=dict(os.environ, GIT_NO_LAZY_FETCH="1"), stderr=subprocess.PIPE)


def verify(result):
    inputs = protocol.fixtures()
    if canonical([result["inputs"], result["rounds_planned"], result["passes_per_round"]]) != canonical([inputs, 3, 20]):
        raise ValueError("EXP-001 inputs or schedule changed")
    outputs = {}
    for name in ("baseline", "candidate"):
        fn = getattr(protocol, name)
        if not protocol.known_cases(fn) or result["known_cases"][name] is not True:
            raise ValueError("Boundary case failed")
        outputs[name] = protocol.score_all(fn, inputs)
    if outputs["baseline"] != outputs["candidate"]:
        raise ValueError("Current F1 implementations disagree")
    runs = result["runs"]
    if not isinstance(runs, list) or len(runs) != 6:
        raise ValueError("Incomplete rounds")
    times = {"baseline": [], "candidate": []}
    for i, record in enumerate(runs):
        name = "baseline" if i in (0, 3, 4) else "candidate"
        if (set(record) != {"round", "variant", "error", "output", "elapsed_s"}
                or type(record["round"]) is not int or record["round"] != 1 + i // 2
                or record["variant"] != name or record["error"] is not None
                or canonical(record["output"]) != canonical([outputs[name]] * 20)):
            raise ValueError(f"Run {i + 1} has a different order, error or output")
        seconds = record["elapsed_s"]
        if type(seconds) not in (int, float) or not math.isfinite(seconds) or seconds <= 0:
            raise ValueError("Missing or invalid recorded duration")
        times[name].append(seconds)
    medians = {name: median(values) for name, values in times.items()}
    decision = ("limited_adoption" if medians["candidate"] < medians["baseline"]
                else "retain_baseline_or_investigate")
    if (canonical(medians) != canonical(result["median_s"]) or decision != result["decision"]
            or result["status"] != "PASS" or result["outputs_identical"] is not True):
        raise ValueError("Recorded conclusion does not follow from the individual runs")
    return {"status": "PASS", "cases": len(inputs), "checked_values": len(inputs) * 20 * len(runs),
            "archived_median_s": medians, "archived_decision": decision, "retimed": False}


def compare(path, archive, source_commit=None, result_sha256=None):
    """Check a second result against the protocol, archive and a reviewer-selected source."""
    path = Path(path)
    if not path.is_file():
        raise ValueError("Expected a result.json file")
    with path.open("rb") as stream:
        raw = stream.read(1_000_001)
    if len(raw) > 1_000_000:
        raise ValueError("Result exceeds the EXP-001 file limit")
    checksum = sha256(raw).hexdigest()
    if result_sha256 is not None and checksum != result_sha256:
        raise ValueError("Replication file SHA-256 mismatch")
    second = json.loads(raw, object_pairs_hook=unique_fields)
    canonical(second)  # Reject non-finite numbers even outside the measured fields.
    if not isinstance(second, dict) or set(second) != set(archive):
        raise ValueError("Wrong EXP-001 result fields")
    for key in ("schema", "experiment", "execution", "known_cases", "cost"):
        if canonical(second[key]) != canonical(archive[key]):
            raise ValueError(f"Wrong EXP-001 field: {key}")
    env = second["environment"]
    if not isinstance(env, dict) or set(env) != set(archive["environment"]) or not all(
            isinstance(v, str) and v.strip() for v in env.values()):
        raise ValueError("Missing execution environment")
    when = datetime.fromisoformat(second["executed_at"])
    if when.tzinfo is None or when == datetime.fromisoformat(archive["executed_at"]):
        raise ValueError("Require a separate dated run, not the archived record")
    result = verify(second)
    if all(a["elapsed_s"] == b["elapsed_s"] for a, b in zip(archive["runs"], second["runs"])):
        raise ValueError("All six durations match the archive. Require a separate run.")
    if source_commit is not None:
        if not re.fullmatch("[0-9a-f]{7,40}", source_commit):
            raise ValueError("Use the source commit SHA, not a branch or a path")
        resolved = git("rev-parse", "--verify", source_commit + "^{commit}").decode().strip()
        if not resolved.startswith(source_commit):
            raise ValueError("Source commit resolved to a different object")
        source_commit = resolved
    # Only open paths from the pinned archive. Never follow filenames from the returned result.
    current = {p: sha256((ROOT / p).read_bytes()).hexdigest() for p in archive["source_sha256"]}
    expected = current if source_commit is None else {
        p: sha256(git("cat-file", "blob", source_commit + ":" + p)).hexdigest() for p in current}
    if second["source_sha256"] != expected:
        raise ValueError("Replication source SHA-256 does not match the selected sources")
    return {"result_sha256": checksum, "source_commit": source_commit, "source_sha256": expected,
            "changed_since_archive": [p for p, h in expected.items() if h != archive["source_sha256"][p]],
            "different_from_checkout": [p for p, h in expected.items() if h != current[p]],
            "executed_at": second["executed_at"], "environment": env,
            "checked_values": result["checked_values"], "outputs_match_archive": True,
            "elapsed_s_by_round": {name: [r["elapsed_s"] for r in second["runs"] if r["variant"] == name]
                                   for name in ("baseline", "candidate")},
            "median_s": second["median_s"], "decision": second["decision"],
            "same_decision": second["decision"] == archive["decision"], "independent_peer_verified": False}


def check(history=False, replicate=None, source_commit=None, result_sha256=None):
    raw = (ROOT / ARCHIVE).read_bytes()
    if sha256(raw).hexdigest() != PIN:
        raise ValueError("Wrong archived result")
    result = json.loads(raw)
    report = verify(result)
    report.update(archived_commit=COMMIT, archived_result_sha256=PIN, git_blobs_checked=None)
    if history:
        # Never import/execute the earlier sources. This option requires a full local clone.
        entries = {**result["source_sha256"], ARCHIVE: PIN}
        for path, expected in entries.items():
            blob = git("cat-file", "blob", COMMIT + ":" + path)
            if sha256(blob).hexdigest() != expected:
                raise ValueError(f"Archived source mismatch: {path}")
        report["git_blobs_checked"] = len(entries)
    if replicate is not None:
        report["replication"] = compare(replicate, result, source_commit, result_sha256)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--history", action="store_true", help="Also verify originals from local Git history")
    parser.add_argument("--replicate", type=Path, help="Compare a second compare_short_f1.py result.json")
    parser.add_argument("--source-commit", help="Exact commit SHA for that run, defaults to local files")
    parser.add_argument("--result-sha256", help="Optional independently recorded result.json file digest")
    args = parser.parse_args()
    if (args.source_commit is not None or args.result_sha256 is not None) and not args.replicate:
        parser.error("--source-commit and --result-sha256 require --replicate")
    try:
        print(json.dumps(check(**vars(args)), indent=2, allow_nan=False))
    except subprocess.CalledProcessError:
        parser.error("Requested Git objects unavailable. Use a complete clone and a valid commit.")
    except (OSError, KeyError, TypeError, AttributeError, OverflowError, RecursionError):
        parser.error("Missing files or malformed EXP-001 result")
    except ValueError as exc:
        parser.error(str(exc))
