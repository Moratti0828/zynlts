"""Check the complete October corpus delivery against two Git trees and the checkout."""
from collections import Counter
import json
from pathlib import Path
import stat
import subprocess
import sys

if __package__ in ("", None):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.trace_milestones import FIRST, blob, digest, unique
from scripts.verify_provenance import ROOT, blobs, git

MANIFEST = "output/server-v2-corpus-20261013.tar.manifest.json"
PIN = "cb57dc5f71b33926649fc0bf980634d1c35ad3db4ee170bc6cf6e8a6216abf96"
BEFORE = "4e661deef3ec3f3f69e27018d25b57843b11eacd"


def objects(commit, files):
    """Restrict reads to ordinary Git blobs matching the original size at each path."""
    found = {}
    for row in git("ls-tree", "-r", "-l", "-z", commit).split(b"\0"):
        if not row:
            continue
        header, path = row.split(b"\t", 1)
        path = path.decode("utf-8")
        if path not in files:
            continue
        mode, kind, oid, size = header.split()
        if (mode not in (b"100644", b"100755") or kind != b"blob"
                or int(size) != files[path]["bytes"] or path in found):
            raise ValueError("Different file type or size at " + path)
        found[path] = oid.decode("ascii")
    return found


def checkout(root, name, expected):
    path = root / name
    if path.resolve() != path or not stat.S_ISREG(path.lstat().st_mode):
        raise ValueError("Expected regular checkout file at " + name)
    if path.stat().st_size != expected["bytes"] or digest(path.read_bytes()) != expected["sha256"]:
        raise ValueError("Checkout mismatch at " + name)


def compare(files, before, current, root):
    missing = sorted(files.keys() - current.keys())
    if missing:
        raise ValueError(f"HEAD lacks {len(missing)} files, including {missing[0]}")
    sums = {oid: digest(raw) for oid, raw in blobs([*before.values(), *current.values()])}
    for name, item in files.items():
        for tree in (before, current):
            if name in tree and sums[tree[name]] != item["sha256"]:
                raise ValueError("Git bytes mismatch at " + name)
        checkout(root, name, item)
    recovered = files.keys() - before.keys()
    return dict(matched_before=len(before), matched_current=len(current), matched_checkout=len(files),
                total_bytes=sum(item["bytes"] for item in files.values()),
                restored_files=len(recovered), restored_bytes=sum(files[k]["bytes"] for k in recovered),
                restored_by_suffix=dict(Counter(".metadata.json" if k.endswith(".metadata.json") else Path(k).suffix
                                                for k in recovered)))


def check():
    head = git("rev-parse", "--verify", "HEAD").decode().strip()
    git("merge-base", "--is-ancestor", FIRST, BEFORE)
    git("merge-base", "--is-ancestor", BEFORE, head)
    raw = blob(MANIFEST)
    if digest(raw) != PIN or git("cat-file", "blob", head + ":" + MANIFEST) != raw:
        raise ValueError("Unrecognized October manifest")
    checkout(ROOT, MANIFEST, {"bytes": len(raw), "sha256": PIN})
    files = json.loads(raw, object_pairs_hook=unique)["files"]
    summary = compare(files, objects(BEFORE, files), objects(head, files), ROOT)
    if git("rev-parse", "--verify", "HEAD").decode().strip() != head:
        raise ValueError("HEAD changed during verification")
    return dict(status="PASS", manifest_commit=FIRST, manifest_sha256=PIN,
                before=BEFORE, current=head, **summary, model_calls=0)


if __name__ == "__main__":
    try:
        print(json.dumps(check(), sort_keys=True, indent=2))
    except (ValueError, KeyError, OSError, subprocess.SubprocessError) as exc:
        print("Check a complete Git clone and the original files.", str(exc), file=sys.stderr)
        raise SystemExit(1)
