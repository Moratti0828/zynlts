"""Replay identical offline probes on the pinned pre-fix implementation and this checkout."""
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

if __package__ in ("", None):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import verify_peer as gate
from scripts.verify_provenance import blobs, git

BASE = "435971757ea4c573ab1820ad0e0b73cf9ef762c5"
SOURCES = {
    "backend/__init__.py": "6e27416eb5a938b3b093beed36ade38d13bf5162362a6a532b9e3841d9fa1a89",
    "backend/experiment_v2.py": "4e68f73990fd98df7c1c91be27be9563731a8da4422762565fb7559bd7c63f18",
    "backend/benchmark_v2.py": "9d1893a8af4644139355ace9ca39bf4f03d56b6f82347cfcdeca5de2a1421b8c",
    "backend/token_budget.py": "20e5cdfbc812db7744517644008110dc444dc99d126d51eb9225f337f0253bae",
    "scripts/score_benchmark_v2.py": "839d6d399157db401f379f563379151d8fe02edeef87adbc66e1683b22b74c5d",
}
BANK = "data/annotation/dev-collection40-20261025.json"
RUN = re.compile(r"output/expansion-20261024/[a-zA-Z0-9_-]+/runs/[a-zA-Z0-9_-]+\.json")


def write(folder, path, data):
    dest = folder / path
    dest.parent.mkdir(exist_ok=True, parents=True)
    with dest.open("xb") as out:
        out.write(data)


def stage(folder):
    git("merge-base", "--is-ancestor", BASE, "HEAD")
    for path, fingerprint in SOURCES.items():
        raw = git("cat-file", "blob", BASE + ":" + path)
        if sha256(raw).hexdigest() != fingerprint:
            raise ValueError("Baseline source mismatch")
        write(folder, path, raw)
    # Only the bank and runs consumed by the supplementary check are needed.
    paths = {}
    for entry in git("ls-tree", "-rz", BASE, "--", BANK, "output/expansion-20261024").split(b"\0"):
        if entry:
            meta, path = entry.decode().split("\t", 1)
            if path == BANK or RUN.fullmatch(path):
                paths[path] = meta.split()[-1]
    if len(paths) != 24 or BANK not in paths:
        raise ValueError("Baseline requires one bank and 23 archived runs")
    data = dict(blobs(paths.values()))
    for path, oid in paths.items():
        if data[oid] != (gate.ROOT / path).read_bytes():
            raise ValueError("Historical inputs must be unchanged")
        write(folder, path, data[oid])


def differences(old, new, offset=0):
    if not old or len(old) != len(new):
        raise ValueError("Missing case")
    changes = []
    for line, (a, b) in enumerate(zip(old, new), 1 + offset):
        if a["case"] != b["case"]:
            raise ValueError("Different probes")
        if json.dumps(a, sort_keys=True) != json.dumps(b, sort_keys=True):
            changes.append(dict(line=line, case=a["case"], before=a, current=b))
    return changes


def old_supplement():
    # before-extra.jsonl was taken after the first selection fix, so its first
    # two rows are NOT the public 4359717 behavior. In that tree question_pairs
    # was ignored and all four combinations were selected, in article order.
    raw = gate.frozen(gate.ROUND / "before-extra.jsonl",
                      "1af921d4e18f7690990977f2c06930c670451e52cd6c80091f0c3f4849542f5a")
    rows = [json.loads(line) for line in raw.splitlines()]
    for row in rows[:2]:
        row.update(recorded=None, plan=[[a, q] for a in row["order"] for q in ("q1", "q2")])
    return rows


def compare(old, old_extra, current, current_extra):
    changes = differences(old[4:], current[4:], 4)
    local_changes = differences(old_extra, current_extra)
    if ([row["line"] for row in changes] != [5, 6, 7, 8, 9, 10, 11, 13, 15, 16, 18]
            or [row["line"] for row in local_changes] != [1, 2, 4, 6, 7]):
        raise ValueError("Expected pre-fix differences and stable controls")
    return dict(status="PASS", baseline=BASE, model_calls=0, independent_signoff=False,
                baseline_peer_rows_matched=len(old), peer_cases=len(old)-4, local_cases=len(old_extra),
                peer_changed=len(changes), local_changed=len(local_changes),
                peer_changes=changes, local_changes=local_changes)


def verify():
    gate.verify_inputs()
    original = gate.RECEIPTS / "original.py"
    extra = gate.ROUND / "check.py"
    expected = [json.loads(line) for line in gate.frozen(gate.ROUND / "4359717.jsonl",
        "a6c595f2a4d54bea19a70e2cc4b02ea9bde4c3b04bba231c550a112db65169fd").splitlines()]
    with tempfile.TemporaryDirectory(prefix="reading-old-") as tmp:
        stage(Path(tmp))
        old = gate.execute(original, Path(tmp))
        old_extra = gate.execute(extra, Path(tmp))
    if differences(old, expected):
        raise ValueError("Old checkout does not reproduce the peer observation")
    if differences(old_extra, old_supplement()):
        raise ValueError("Old checkout does not reproduce the supplementary controls")
    current = gate.replay(original, gate.ROUND / "after.jsonl", 20)
    current_extra = gate.replay(extra, gate.ROUND / "after-extra.jsonl", 10)
    return compare(old, old_extra, current, current_extra)


if __name__ == "__main__":
    try:
        print(json.dumps(verify(), ensure_ascii=False, indent=2))
    except (ValueError, OSError, KeyError, subprocess.SubprocessError) as exc:
        raise SystemExit(str(exc))
