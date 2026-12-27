"""Offline preflight only. Never emit private rows, change a bank or certify reviewers."""
import argparse
import json
from pathlib import Path
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend import benchmark_v2 as scorer
from backend.hidden_bank import DATA, audit_records, digest, load


def audit(bank=None):
    if bank is None:
        return audit_records(None)
    records = scorer.validate_bank_records(bank, allow_draft=True)
    report = audit_records(records)
    try:
        scorer.validate_bank_records(bank, allow_draft=False)
    except ValueError:
        report["blockers"]["formal_bank_validation_failed"] = 1
        report["status"] = "BLOCKED"
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bank", type=Path)
    parser.add_argument("--require-ready", action="store_true")
    args = parser.parse_args(argv)
    try:
        raw = args.bank.read_bytes() if args.bank else None
        bank = json.loads(raw, object_pairs_hook=scorer.unique_fields) if raw is not None else None
        if raw is not None and not isinstance(bank, dict):
            raise ValueError("Bank must be an object")
        report = audit(bank)
        report["bank_sha256"] = digest(raw) if raw is not None else None
    except (OSError, ValueError, KeyError, TypeError, AttributeError, OverflowError, RecursionError):
        # A parser exception or traceback can contain private values, paths or reviewer identities.
        print(json.dumps({"status": "ERROR", "reason": "invalid_or_unreadable_bank_or_public_inputs"}))
        return 2
    print(json.dumps(report, sort_keys=True))
    return int(args.require_ready and bool(report["blockers"]))


if __name__ == "__main__":
    raise SystemExit(main())
