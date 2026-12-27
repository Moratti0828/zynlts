#!/usr/bin/env python3
"""Compare deterministic task-only rules on the public development bank."""
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if __package__ in (None, ""):
    sys.path.insert(0, str(ROOT))

from backend import shortcut_audit as audit


BANK = ROOT / "data/annotation/dev-collection40-20261025.json"


def previous_task(question):
    """Visible <question> in the GitHub main snapshot d29eac4."""
    task = question["prompt"]
    if question.get("options"):
        task += "\n" + "\n".join(k + ". " + v for k, v in question["options"].items())
    return task


def report():
    raw = BANK.read_bytes()
    articles = json.loads(raw)["articles"]
    return {
        "scope": "public development set, descriptive rules only, no passages, no model calls",
        "source": BANK.relative_to(ROOT).as_posix(),
        "source_sha256": hashlib.sha256(raw).hexdigest(),
        "articles": len(articles),
        "rules": {key: pattern.pattern for key, pattern in audit.RULES.items()},
        "previous_d29eac4": audit.measure(articles, render=previous_task, example_limit=3),
        "current": audit.measure(articles, example_limit=3),
        "current_blockers_by_scope_count": dict(audit.blockers(articles)),
    }


if __name__ == "__main__":
    print(json.dumps(report(), ensure_ascii=False, indent=2))
