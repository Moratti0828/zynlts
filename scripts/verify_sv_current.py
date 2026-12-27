"""Compare three pinned Q14 source files and replay the threshold without executing partner code."""
import argparse
import ast
from hashlib import sha1, sha256
import json
from pathlib import Path
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import verify_sv_review as archive

COMMIT = "ce27d808b500dd8b0674e4e7fef980009d937e76"
# GitHub blob IDs at this commit, independent of the archived test header.
BLOBS = {
    "scripts/eval_attention_sparse512.py": ("4cd3aff50f4122271de6770ef17ed66807d7ff5f", "_summarize"),
    "sparsevision/verify.py": ("5ad3a3dc54e9cdcc013af7121763f14e6519b5d7", "_verify_gates_and_decision"),
    "sparsevision/budget.py": ("998e5806bc5f80dd216fed328e364eb2071015ec", "meets_retention"),
}


def compare_source(raw, oid, expected, function):
    # Check the Git object identity and raw bytes before parsing any supplied file.
    blob = b"blob %d\0" % len(raw) + raw
    if sha1(blob, usedforsecurity=False).hexdigest() != oid or sha256(raw).hexdigest() != expected:
        raise ValueError("Source differs from the public blob or the Q14 archive")
    nodes = [node for node in ast.parse(raw).body
             if isinstance(node, ast.FunctionDef) and node.name == function]
    if len(nodes) != 1:
        raise ValueError("Expected one top-level function")
    first, last = nodes[0].lineno, nodes[0].end_lineno
    body = b"".join(raw.splitlines(keepends=True)[first - 1:last])
    return dict(git_blob=oid, file_sha256=expected, function=function, lines=[first, last],
                function_sha256=sha256(body).hexdigest())


def check_sources(root, header):
    if set(header) != set(BLOBS):
        raise ValueError("Unexpected source list")
    files = {}
    for name, (oid, fn) in BLOBS.items():
        with (root / name).open("rb") as f:
            raw = f.read(128 * 1024)
        files[name] = compare_source(raw, oid, header[name], fn)
    return files


def exact(a, b, c):
    return c > a and 100 * (b - a) >= 60 * (c - a)


def sweep(recovered, gap):
    # Of 608 routed images the base missed 336, then Top196 rescued 44.
    # Vary only the common correct count on the other 911 images.
    n, routed, missed, rescued = 1519, 608, 336, 44
    observed, reference = [], []
    for common in range(n - routed + 1):
        a = routed - missed + rescued + common
        b, c = a + recovered, a + gap
        x, y, z = (v / n * 100 for v in (a, b, c))
        observed.append(z > x and (y - x) / (z - x) >= .60)
        reference.append(exact(a, b, c))
    return dict(recovered=recovered, gap=gap, offsets=len(reference),
                percent_pass=sum(observed), integer_pass=sum(reference),
                disagreements=sum(i != j for i, j in zip(observed, reference)),
                adjacent_percent_flips=sum(i != j for i, j in zip(observed, observed[1:])),
                adjacent_integer_flips=sum(i != j for i, j in zip(reference, reference[1:])))


def replay(rows):
    archive.check(rows)
    differences = []
    for line, row in enumerate(rows[1:-1], 2):
        value = exact(row["correct_top196"], row["correct_spatial"], row["correct_dense"])
        if value != row["exact"]:
            raise ValueError("Integer comparator disagrees with the independent archive reference")
        if value != row["reported"]:
            differences.append(dict(line=line, profile=row["profile"], reported=row["reported"],
                                    recomputed=value, affects_final_gate=row["part_of_final_gate"]))
    return dict(archived_cases=len(rows) - 2, discrepancies=differences,
                synthetic_offset_sweeps=[sweep(*case) for case in archive.CASES])


def verify(tree=None):
    archive.pinned("check_q14.py")
    rows = [json.loads(line) for line in archive.pinned("results.jsonl").splitlines()]
    files = None if tree is None else check_sources(tree, rows[0]["sha256"])
    report = dict(reference_commit=COMMIT, peer_code_executed=False, third_party_confirmation=False,
                  files_read_from_supplied_tree=files, **replay(rows))
    # Offline mode verifies the deterministic arithmetic, never claims to have read remote files.
    raw = (archive.ARCHIVE / "current/comparison.json").read_bytes().replace(b"\r\n", b"\n")
    if sha256(raw).hexdigest() != "3af4b5026a8504d2e3bee441215c4ecac030ed95d7a87e77675415611411f0a6":
        raise ValueError("Q14 source record changed")
    snapshot = json.loads(raw)
    source = snapshot["files_read_from_supplied_tree"]
    for name, (oid, fn) in BLOBS.items():
        if (source[name]["git_blob"] != oid or source[name]["function"] != fn
                or source[name]["file_sha256"] != rows[0]["sha256"][name]):
            raise ValueError("Public file identities do not match the archive")
    if tree is None:
        snapshot["files_read_from_supplied_tree"] = None
    if json.dumps(snapshot, sort_keys=True) != json.dumps(report, sort_keys=True):
        raise ValueError("Q14 comparison changed")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--public-tree", type=Path, help="Compare the three exact files in a local ce27d80 tree")
    args = parser.parse_args()
    try:
        print(json.dumps(verify(args.public_tree), indent=2))
    except (OSError, ValueError, KeyError, TypeError, SyntaxError):
        parser.error("Q14 source or evidence mismatch. Check the pinned version and original LF bytes.")
