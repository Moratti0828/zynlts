"""Audit EXP-001's existing outputs and cost arithmetic, without timing a new experiment."""
import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
from statistics import median
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
if __package__ in (None, ""):
    sys.path.insert(0, str(ROOT))

from scripts import compare_short_f1 as protocol

COMMIT = "d80c5f9b0571f6c61a81cbb989d2d53acfe9e47a"
ARCHIVE = "evidence/EXP-001-20261117/result.json"
PIN = "7495d76dd7acc26846acf2ce3c943168cc6f2ef8bc73ae68fe1ce28a609d242a"


def verify(result):
    inputs = protocol.fixtures()
    if result["inputs"] != inputs or result["rounds_planned"] != 3 or result["passes_per_round"] != 20:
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
    if len(runs) != 6:
        raise ValueError("Incomplete rounds")
    times = {"baseline": [], "candidate": []}
    for i, record in enumerate(runs):
        name = "baseline" if i in (0, 3, 4) else "candidate"
        if (record["round"] != 1 + i // 2 or record["variant"] != name or record["error"] is not None
                or json.dumps(record["output"]) != json.dumps([outputs[name]] * 20)):
            raise ValueError(f"Run {i + 1} has a different order, error or output")
        seconds = record["elapsed_s"]
        if type(seconds) not in (int, float) or not math.isfinite(seconds) or seconds <= 0:
            raise ValueError("Missing or invalid recorded duration")
        times[name].append(seconds)
    medians = {name: median(values) for name, values in times.items()}
    decision = ("limited_adoption" if medians["candidate"] < medians["baseline"]
                else "retain_baseline_or_investigate")
    if (medians != result["median_s"] or decision != result["decision"]
            or result["status"] != "PASS" or result["outputs_identical"] is not True):
        raise ValueError("Recorded conclusion does not follow from the individual runs")
    return {"status": "PASS", "cases": len(inputs), "checked_values": len(inputs) * 20 * len(runs),
            "archived_median_s": medians, "archived_decision": decision, "retimed": False}


def check(history=False):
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
            blob = subprocess.check_output(["git", "cat-file", "blob", COMMIT + ":" + path], cwd=ROOT)
            if sha256(blob).hexdigest() != expected:
                raise ValueError(f"Archived source mismatch: {path}")
        report["git_blobs_checked"] = len(entries)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--history", action="store_true", help="Also verify originals from local Git history")
    print(json.dumps(check(parser.parse_args().history), indent=2))
