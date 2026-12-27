"""Reconstruct the archived SV Q14 synthetic cases. No execution of reviewed code."""
from hashlib import sha256
import json
from pathlib import Path
import struct

ARCHIVE = Path(__file__).resolve().parents[1] / "review/sv-q14"
PINS = {
    "check_q14.py": "f125129b8658d9ead9e3bdfd7c7d16bb892d7a17f3bba2c6dd5b8fefba778f7c",
    "results.jsonl": "cfd5032211819c65ed8921b4d21454a7479eadb7b54583bde81443be27c0a553",
}
FIXED = "spatial_context_audit"
ADDITIVE = "spatial_context_additive_audit"
CASES = [(15, 25), (14, 25), (16, 25), (15, 0), (15, -1)]


def pinned(name):
    raw = (ARCHIVE / name).read_bytes().replace(b"\r\n", b"\n")
    if sha256(raw).hexdigest() != PINS[name]:
        raise ValueError(f"Archived bytes changed in {name}")
    return raw


def packed_digest(values):
    # The saved run hashed contiguous, little-endian signed 64-bit arrays.
    return sha256(struct.pack(f"<{len(values)}q", *values)).hexdigest()


def reconstruct(profile, recovered, gap, common_correct):
    n = 1519
    # Margins increase strictly with ID. The first 40% (round half up) were routed.
    count = (n * 40 + 50) // 100
    ids = list(range(count))
    labels = [i % 5 for i in ids]
    routed = []
    for fixed in (0, 44, 44 + recovered, 44 + gap):
        routed.extend((y + int(fixed <= i < 336)) % 5 for i, y in enumerate(labels))

    base = n - 336 - int(not common_correct)
    a = base + 44
    b, c = a + recovered, a + gap
    exact = c > a and 5 * (b - a) >= 3 * (c - a)
    # Reproduce the historical display calculation separately from the exact gate.
    x, y, z = (v / n * 100 for v in (a, b, c))
    fraction = (y - x) / (z - x) if c > a else None
    reported = fraction is not None and fraction >= .6
    decision = "ADDITIVE-CONTEXT-SUPPORTED"
    if profile == FIXED:
        decision = "SPATIAL-CONTEXT-PASS" if reported else "SPATIAL-CONTEXT-FAIL"
    return dict(case="Q14", synthetic=True, profile=profile, samples=n, routed_count=count,
                routed_id_sha256=packed_digest(ids), routed_prediction_sha256=packed_digest(routed),
                sample_1518_correct_for_all=common_correct, correct_224=base, correct_top196=a,
                correct_spatial=b, correct_dense=c, recovered=recovered, gap=gap,
                display_fraction=fraction, exact=exact, reported=reported,
                solution_sufficient=reported, part_of_final_gate=profile == FIXED, decision=decision,
                static_protocol="PASS", verify_exit=0, verify_error="", other_failed=[])


def check(rows):
    if len(rows) != 22 or rows[0].get("case") != "source":
        raise ValueError("Expected archived source header, 20 rows and summary")
    variants = ((profile, r, d, bit) for profile in (FIXED, ADDITIVE)
                for r, d in CASES for bit in (False, True))
    discrepancies = []
    for line, args in enumerate(variants, 2):
        row = reconstruct(*args)
        # JSON distinguishes false from 0 and true from 1.
        if json.dumps(rows[line - 1], sort_keys=True) != json.dumps(row, sort_keys=True):
            raise ValueError(f"Archived row {line} differs from reconstructed case")
        if row["exact"] != row["reported"]:
            discrepancies.append({"line": line, "profile": row["profile"],
                                  "affects_final_gate": row["part_of_final_gate"]})
    summary = dict(case="summary", total=20, inconsistent=len(discrepancies))
    if json.dumps(rows[-1], sort_keys=True) != json.dumps(summary, sort_keys=True):
        raise ValueError("Archived discrepancy count is not supported by individual rows")
    return dict(status="ARCHIVE_REPRODUCED", scope="2026-12-23 synthetic Q14 only",
                cases=20, inconsistent=len(discrepancies), discrepancies=discrepancies,
                final_gate_disagreements=sum(d["affects_final_gate"] for d in discrepancies),
                peer_code_executed=False, current_peer_version_verified=False)


def verify():
    pinned("check_q14.py")
    return check([json.loads(line) for line in pinned("results.jsonl").splitlines()])


if __name__ == "__main__":
    print(json.dumps(verify(), indent=2))
