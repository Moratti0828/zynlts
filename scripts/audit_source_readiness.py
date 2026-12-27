"""Triage existing public captures before private sampling. Never builds gold data."""
import argparse
from collections import Counter
from datetime import date
import json
from pathlib import Path
import re
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.hidden_bank import DATA, digest, keys, load, public_index

AS_OF = date(2026, 12, 27)


def inspect(row, known, spec):
    """Use complete saved text. Recheck the exact presented version at admission."""
    lang, text = row["language"], row["text"]
    if lang not in ("zh", "en") or not text or digest(text.encode()) != row["sha256"]:
        raise ValueError("Unknown language, empty capture or different source hash")
    conflict = sorted(k for k, values in keys(row).items() if values & known[k])
    count = len(re.findall(r"[\u4e00-\u9fff]" if lang == "zh" else r"\b[\w'-]+\b", text))
    bins = [label for label, (lo, hi) in spec["length_targets"][lang].items() if lo <= count <= hi]
    floor = date.fromisoformat(spec["temporal_policy"]["article_first_publication_after"])
    try:
        dates = floor < date.fromisoformat(row["first_published_at"]) <= date.fromisoformat(row["published_at"]) <= AS_OF
    except (TypeError, ValueError, KeyError):
        dates = False
    return dict(candidate=row["id"], language=lang, provider=row["provider"], url=row["source_url"],
                public_overlap=conflict, length=count, possible_bins=bins,
                date_fields_present=dates and bool(row.get("date_evidence")),
                human_review_recorded=row.get("human_reviewed") is True)


def summarize(rows, spec):
    if not rows or len({r["candidate"] for r in rows}) != len(rows):
        raise ValueError("Empty inventory or repeated capture ID")
    target = spec["targets"]["test_per_language"]
    result = dict(as_of=AS_OF.isoformat(), scope="public source metadata only", total=len(rows),
                  target_per_language=target, languages={})
    for lang in ("zh", "en"):
        pool = [r for r in rows if r["language"] == lang]
        eligible = [r for r in pool if not r["public_overlap"]]
        lengths = [r for r in eligible if r["possible_bins"]]
        dated = [r for r in eligible if r["date_fields_present"]]
        intersection = [r for r in lengths if r["date_fields_present"]]
        result["languages"][lang] = dict(
            captured=len(pool), public_overlap=len(pool)-len(eligible), remaining=len(eligible),
            full_length=len(lengths), date_fields=len(dated), full_length_and_date=len(intersection),
            providers_at_intersection=dict(sorted(Counter(r["provider"] for r in intersection).items())),
            shortfall_before_quotas=max(0, target-len(intersection)),
            human_flags_among_all=sum(r["human_review_recorded"] for r in pool))
    return result


def inventory():
    spec = load(DATA / "benchmark-spec-v2.json")
    known = public_index()
    paths = sorted(DATA.glob("candidates/*/source-discovery.json"))
    rows = [inspect(r, known, spec) for p in paths for r in load(p)["captures"]]
    report = summarize(rows, spec)
    report["inputs"] = {p.parent.name: digest(p.read_bytes()) for p in paths}
    return rows, report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", type=Path, help="Compare a previously saved aggregate")
    parser.add_argument("--queue", type=Path, help="Create a fresh local source-review queue, excluding public overlaps")
    args = parser.parse_args()
    rows, report = inventory()
    if args.check and json.dumps(load(args.check), sort_keys=True) != json.dumps(report, sort_keys=True):
        parser.error("Inventory differs from the saved summary")
    if args.queue:
        queue = [r for r in rows if not r["public_overlap"]]
        queue.sort(key=lambda r: (not r["possible_bins"], not r["date_fields_present"], r["language"], r["candidate"]))
        with args.queue.open("x", encoding="utf-8", newline="\n") as f:
            json.dump(queue, f, ensure_ascii=False, indent=2)
            f.write("\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
