"""Read-only per-row comparison against the Oct 25 archive. No model calls."""
import json
from pathlib import Path
import sys

root = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(root))
from backend import benchmark_v2 as scorer
from backend.experiment_v2 import _no_evidence_view
from scripts.summarize_expansion_20261024 import inventory

directory = root / "output/expansion-20261024"
audit = inventory(directory)
if not audit["complete"] or audit["versions"]["grader_version"] != scorer.LEGACY_VERSION:
    raise ValueError("Expected the complete frozen v2.1 archive")
files = sorted(directory.glob("*/runs/*.json"))
count = errors = brier = 0
changed = []
for path in files:
    run = json.loads(path.read_bytes())
    articles = {a["id"]: a for a in run["snapshots"]["bank"]["articles"]}
    for row in run["results"]:
        a = articles[row["article_id"]]
        q = next(q for q in a["questions"] if q["id"] == row["question_id"])
        current = scorer.grade(q, row["response"], [p["id"] for p in a["paragraphs"]],
                               error=row.get("error"), language=a["language"])
        if run["config"]["mode"] == "no_context":
            current = _no_evidence_view(current)
        old = row["metrics"]
        differences = [key for key in old if key not in current or current[key] != old[key]]
        if differences:
            changed.append([run["id"], a["id"], q["id"], differences])
        count += 1
        errors += bool(current["error"])
        brier += current["brier_answer"] is not None
print(json.dumps(dict(frozen_version=scorer.LEGACY_VERSION, candidate_version=scorer.VERSION,
    runs=len(files), rows=count, errors=errors, brier_effective_n=brier,
    changed_on_existing_fields=changed, legacy_inventory_complete=audit["complete"]), sort_keys=True))
if changed or count != len(audit["rows"]) or (len(files), count) != (23, 1862):
    sys.exit(1)
