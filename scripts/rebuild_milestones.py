"""Reconstruct two October application snapshots in memory and check them against the first Git tree."""
import argparse
from difflib import unified_diff
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
if __package__ in ("", None):
    sys.path.insert(0, str(ROOT))

from scripts.trace_milestones import FIRST, blob, digest, git, index, load, post_paths, require, unique

DELTAS = ROOT / "evidence/milestones/source-deltas.json"
STAGES = ("20261013", "20261011")


def restore(base, edits):
    lines = base.decode("utf-8").splitlines(keepends=True)
    result, cursor = [], 0
    require(type(edits) is list)
    for start, end, replacement in edits:
        require(type(start) is int and type(end) is int and cursor <= start <= end <= len(lines))
        require(type(replacement) is list and all(type(s) is str for s in replacement))
        result.extend(lines[cursor:start])
        result.extend(replacement)
        cursor = end
    result.extend(lines[cursor:])
    return "".join(result).encode("utf-8")


def rebuild(deltas):
    git("merge-base", "--is-ancestor", FIRST, "HEAD")
    original = load("output/server-v2-payload-20261013.tar.manifest.json")["files"]
    manifests = {"20261013": {k: v["sha256"] for k, v in original.items()},
                 "20261011": index(load("output/delivery-manifest.json")["files"])}
    acceptance = index(load("output/platform-v2-verification-20261013.json")["files"])
    require(set(deltas) == set(STAGES))
    snapshots, report = {}, {}
    for stage in STAGES:
        expected = {k: h for k, h in manifests[stage].items() if k.startswith(("frontend/", "backend/"))}
        require(expected and deltas[stage].keys() == expected.keys())
        if not snapshots:
            snapshots["20261117"] = {p: blob(p) for p in expected}
        later = snapshots["20261117" if stage == "20261013" else "20261013"]
        snapshot = {}
        for name, sha in expected.items():
            base = later[name]
            # The first Git copy of app.js uses CRLF throughout. Two historical CRLFs
            # are represented literally in the October replacements.
            if stage == "20261013" and name == "frontend/app.js":
                base = base.replace(b"\r\n", b"\n")
            raw = restore(base, deltas[stage][name])
            require(digest(raw) == sha)
            snapshot[name] = raw
        snapshots[stage] = snapshot
        report[stage] = dict(verified_files=len(snapshot), paths=sorted(snapshot),
                             post_routes=post_paths(snapshot["backend/server.py"]))
    missing = []
    for name, sha in acceptance.items():
        if digest(blob(name)) != sha:
            require(digest(snapshots["20261013"][name]) == sha)
            missing.append(name)
    require(len(missing) == 5 and len(acceptance) == 16)
    return snapshots, dict(status="PASS", original=FIRST, application=report,
                           october13_acceptance=dict(verified=len(acceptance), unchanged=len(acceptance)-len(missing),
                                                     reconstructed=sorted(missing)), executed_archived_code=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--diff", metavar="FILE", help="Show changes for one verified application path")
    args = parser.parse_args()
    try:
        snapshots, report = rebuild(json.loads(DELTAS.read_bytes(), object_pairs_hook=unique))
        if args.diff:
            name = args.diff
            if name not in snapshots["20261117"]:
                parser.error("choose one of the application paths listed by this command")
            for earlier, later in (("20261011", "20261013"), ("20261013", "20261117")):
                old = snapshots[earlier].get(name, b"").decode().splitlines()
                new = snapshots[later][name].decode().splitlines()
                for line in unified_diff(old, new, earlier+"/"+name, later+"/"+name, lineterm=""):
                    print(line)
        else:
            print(json.dumps(report, indent=2))
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        raise SystemExit("Check the complete Git tree, changes and October digests.")


if __name__ == "__main__":
    main()
