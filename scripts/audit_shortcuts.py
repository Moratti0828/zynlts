#!/usr/bin/env python3
"""Compare deterministic task-only rules on the public development bank."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if __package__ in (None, ""):
    sys.path.insert(0, str(ROOT))

from backend import shortcut_audit as audit
from backend import development_variant as variant
from backend import experiment_v2 as runner


BANK = ROOT / "data/annotation/dev-collection40-20261025.json"


def previous_task(question):
    """Visible <question> in the GitHub main snapshot d29eac4."""
    task = question["prompt"]
    if question.get("options"):
        task += "\n" + "\n".join(k + ". " + v for k, v in question["options"].items())
    return task


def length_ranks(articles):
    """Number of correct choices by descending length, breaking ties in display order."""
    counts = {"zh": [0]*4, "en": [0]*4}
    for a in articles:
        for q in a["questions"]:
            if q["kind"] == "choice" and len(q["options"]) == 4:
                order = sorted(audit.public_options(q), key=lambda k: -len(q["options"][k]))
                counts[a["language"]][order.index(q["correct_option"])] += 1
    return counts


def report(revised=None):
    raw = BANK.read_bytes()
    articles = json.loads(raw)["articles"]
    if revised is None:
        revised = variant.build(ROOT / "data")
    after = revised["articles"]
    return {
        "scope": "public development set, descriptive rules only, no passages, no model calls",
        "source": BANK.relative_to(ROOT).as_posix(),
        "source_sha256": hashlib.sha256(raw).hexdigest(),
        "articles": len(articles),
        "rules": {key: pattern.pattern for key, pattern in audit.RULES.items()},
        "previous_d29eac4": audit.measure(articles, render=previous_task, example_limit=3),
        "current": audit.measure(articles, example_limit=3),
        "current_blockers_by_scope_count": dict(audit.blockers(articles)),
        "original_length_ranks": length_ranks(articles),
        "revision": {"id": variant.VARIANT, "formal": False, "human_review_count": 0,
                     "bank_sha256": runner.digest(revised), "changes": revised["distractor_revisions"],
                     "by_scope": audit.measure(after, example_limit=3),
                     "length_ranks": length_ranks(after), "blockers": dict(audit.blockers(after))},
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write-bank", type=Path, help="Write a fresh AI development view for blind review")
    args = parser.parse_args()
    bank = variant.build(ROOT / "data")
    runner.scorer.validate_bank(bank, allow_draft=True)
    if args.write_bank:
        args.write_bank.parent.mkdir(parents=True, exist_ok=True)
        with args.write_bank.open("x", encoding="utf-8") as stream:
            json.dump(bank, stream, ensure_ascii=False, indent=2, allow_nan=False)
            stream.write("\n")
    print(json.dumps(report(bank), ensure_ascii=False, indent=2))
