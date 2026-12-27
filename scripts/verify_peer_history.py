"""Rebuild the original patch from two immutable commits and check the peer's public Git blobs."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys

if __package__ in ("", None):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.verify_provenance import git

BEFORE = "435971757ea4c573ab1820ad0e0b73cf9ef762c5"
PATCH = "52695efb532a2a6a712d75299587eb5b77935a6a"
REMOTE = "ce27d808b500dd8b0674e4e7fef980009d937e76"
EXPECTED = "b5b0610050274218a9619490c07b3b026fb6f31ff332a13690ab74860c3cc204"
# Read directly from the indicated GitHub blobs. These two receipts have the same content.
PEER = (
    ("round-2/check.py", "review/receipts/original.py", "cf14b7f4c4f69ca760e2a3c2d7aceb53b1fbdc3e"),
    ("round-2/results.jsonl", "review/round-2/4359717.jsonl", "9a17b60d8aeee343b5cca6e9c5923659c7654183"),
    ("response-round-3/peer-local.jsonl", "review/receipts/readingbench-recheck.jsonl", "d401630b717d60aeedc2634cb4d6f469123af724"),
    ("response-round-3/peer-after.jsonl", "review/round-2/after.jsonl", "d401630b717d60aeedc2634cb4d6f469123af724"),
)


def verify():
    git("merge-base", "--is-ancestor", PATCH, "HEAD")
    if git("rev-parse", PATCH + "^").decode().strip() != BEFORE:
        raise ValueError("Unexpected patch parent")
    options = ("diff", "--no-color", "--no-ext-diff", "--no-textconv", "--abbrev=7",
               "--src-prefix=a/", "--dst-prefix=b/", "--diff-algorithm=myers", "--unified=3",
               "--no-renames", BEFORE, PATCH, "--")
    extra = "backend/question_selection.py"
    raw = git(*options, ".", ":!" + extra) + git(*options, extra)
    changes = git("diff", "--no-renames", "--name-only", "-z", BEFORE, PATCH).split(b"\0")[:-1]
    if len(changes) != 18 or len(raw) != 112764 or hashlib.sha256(raw).hexdigest() != EXPECTED:
        raise ValueError("Patch bytes differ from the reviewed copy")
    rows = []
    for remote, local, expected in PEER:
        if git("rev-parse", "HEAD:" + local).decode().strip() != expected:
            raise ValueError("Historical source or receipt mismatch")
        rows.append({"origin": "peer-review/" + remote, "path": local, "git_blob": expected})
    return dict(base=BEFORE, applied=PATCH, patch_bytes=len(raw), paths=len(changes), patch_sha256=EXPECTED,
                peer_commit=REMOTE, matched_files=rows, independent_current_signoff=False)


if __name__ == "__main__":
    try:
        print(json.dumps(verify(), indent=2))
    except (ValueError, OSError, subprocess.CalledProcessError):
        print("Check the full Git history, patch bytes and fixed peer case files.", file=sys.stderr)
        raise SystemExit(1)
