"""Offline preflight only. Never emit private rows, change a bank or certify reviewers."""
import argparse
from collections import Counter, defaultdict
from datetime import date, datetime, timezone, timedelta
import hashlib
import json
from pathlib import Path
import sys
from urllib.parse import urlsplit

DATA = Path(__file__).resolve().parents[1] / "data"
if __name__ == "__main__":
    sys.path.insert(0, str(DATA.parent))

from backend import benchmark_v2 as scorer


def unique_fields(items):
    obj = dict(items)
    if len(items) != len(obj):
        raise ValueError("Duplicate JSON fields")
    return obj


def load(path):
    return json.loads(path.read_bytes(), object_pairs_hook=unique_fields)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def keys(article):
    """Compare related IDs across roles, plus canonical URL and text even if relabelled."""
    ids = {article.get(k) for k in ("id", "source_cluster_id", "candidate_id",
                                    "proposed_source_cluster", "derived_from_article_id")}
    ids.update(article.get("related_candidates_blocked_from_hidden_split", []))
    ids.update(article.get("provisional_hidden_split_block_candidate_ids", []))
    hashes = {article.get(k) for k in ("sha256", "presented_text_sha256", "source_text_sha256",
                                       "source_raw_sha256", "raw_sha256")}
    # Raw source and model-visible paragraphs can differ (excerpts, older schemas).
    presented = "\n\n".join(p if isinstance(p, str) else p["text"] for p in article.get("paragraphs", []))
    for text in (article.get("text"), presented):
        if text:
            hashes.add(digest(scorer.exact_text(text).encode()))
    url = urlsplit(article.get("source_url", ""))
    urls = {(url.hostname, url.path.rstrip("/"), url.query)} if url.hostname else set()
    return {"identity": {scorer.exact_text(x) for x in ids if x}, "url": urls,
            "text_or_source": {x.lower() for x in hashes if x}}


def public_index():
    # Explicit inputs make a partial checkout fail closed instead of silently shrinking the exclusions.
    known = defaultdict(set)
    required = set()
    paths = ["corpus.json", "diagnostics/dev-counterfactual-20261020.json",
             "annotation/development-selection-20261013.json", "annotation/dev-pilot-v2.json",
             "annotation/dev-expanded-20261020.json", "annotation/dev-collection40-20261025.json",
             "annotation/dev-recent-additions-20261024.json", "annotation/reference-cmrc2018-20261025.json",
             "annotation/reference-squad2-20261025.json"]
    for path in paths:
        obj = load(DATA / path)
        for article in obj["records"] if "records" in obj else obj["articles"]:
            required.update(article.get("related_candidates_blocked_from_hidden_split", []))
            required.update(article.get("provisional_hidden_split_block_candidate_ids", []))
            for category, values in keys(article).items():
                known[category].update(values)
    for name in ("cmrc2018-dev.squad-style.json", "squad2-dev.original.json"):
        for topic in load(DATA / "reference/sources-20261024" / name)["data"]:
            for p in topic["paragraphs"]:
                known["text_or_source"].add(digest(scorer.exact_text(p["context"]).encode()))
    # A flagged candidate may be submitted under a new cluster or article ID.
    blocked = known["identity"].copy()
    for path in sorted(DATA.glob("candidates/*/source-discovery.json")):
        for row in load(path)["captures"]:
            required.discard(row["id"])
            if scorer.exact_text(row["id"]) in blocked:
                for category, values in keys(row).items():
                    known[category].update(values)
    if required:
        raise ValueError('Missing blocked candidate metadata')
    return known


def audit(bank=None):
    spec = load(DATA / "benchmark-spec-v2.json")
    targets = spec["targets"]
    known = public_index()
    issues = Counter()
    records = []
    if bank is None:
        issues["no_private_bank_supplied"] = 1
    else:
        records = scorer.validate_bank(bank, allow_draft=True)
        try:
            scorer.validate_bank(bank, allow_draft=False)
        except ValueError:
            issues["formal_bank_validation_failed"] = 1

    languages, agencies, dimensions, coverage = Counter(), Counter(), Counter(), Counter()
    seen = defaultdict(set)
    today = datetime.now(timezone(timedelta(hours=8))).date()
    for article in records:
        lang = article["language"]
        languages[lang] += 1
        if article.get("split") not in ("hidden", "hidden_test"):
            issues["wrong_split"] += 1
        if article.get("synthetic") or article.get("derived_from_article_id"):
            issues["derived_or_synthetic"] += 1
        signatures = keys(article)
        for kind, values in signatures.items():
            if values & known[kind]:
                issues["public_" + kind] += 1
            if values & seen[kind]:
                issues["reused_" + kind] += 1
            seen[kind].update(values)
        agency = scorer.exact_text(article.get("agency_group") or article.get("source_name") or "")
        if agency:
            agencies[agency] += 1
        if not agency or not signatures["url"] or not article.get("rights"):
            issues["incomplete_source"] += 1
        try:
            first = date.fromisoformat(article["first_published_at"])
            published = date.fromisoformat(article["published_at"])
            floor = date.fromisoformat(spec["temporal_policy"]["article_first_publication_after"])
            if not floor < first <= published <= today or not article.get("date_evidence"):
                issues["publication_date_unverified"] += 1
        except (KeyError, TypeError, ValueError):
            issues["publication_date_unverified"] += 1

        counts = Counter(q["dimension"] for q in article["questions"])
        dimensions.update({(lang, d): n for d, n in counts.items()})
        if (counts.pop("D6", 0) != targets["unanswerable_per_article"]
                or counts.total() != targets["answerable_per_article"]):
            issues["wrong_answerability_mix"] += 1
        if (len(counts) < targets["minimum_answerable_dimensions_per_article"]
                or max(counts.values()) > targets["maximum_questions_same_dimension_per_article"]):
            issues["wrong_article_dimensions"] += 1
        coverage.update(counts.keys())

    if records:
        if any(languages[l] != targets["test_per_language"] for l in spec["languages"]):
            issues["language_quota"] = 1
        if any(dimensions[l, d] != targets["test_answerable_per_dimension_per_language"]
               for l in spec["languages"] for d in scorer.DIMENSIONS):
            issues["dimension_quota"] = 1
        if any(coverage[d] < targets["test_articles_per_dimension_minimum"] for d in scorer.DIMENSIONS):
            issues["dimension_coverage"] = 1
        if len(agencies) < 8 or max(agencies.values()) > targets["maximum_source_share"] * len(records):
            issues["source_concentration"] = 1

    return {"status": "BLOCKED" if issues else "CHECKS_PASSED", "blockers": dict(issues),
            "scope": "offline preflight only; no certification, freeze or inference",
            "target": {"articles": targets["test_articles"], "questions": targets["test_questions"],
                       "each_language": targets["test_per_language"]},
            "supplied": {"articles": len(records), "questions": dimensions.total(),
                         "languages": dict(languages), "agencies": len(agencies),
                         "dimensions": {l: {d: dimensions[l, d] for d in (*scorer.DIMENSIONS, "D6")}
                                        for l in spec["languages"]}},
            "public_exclusion_keys": {k: len(v) for k, v in known.items()},
            "spec_sha256": digest((DATA / "benchmark-spec-v2.json").read_bytes())}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bank", type=Path)
    parser.add_argument("--require-ready", action="store_true")
    args = parser.parse_args(argv)
    try:
        raw = args.bank.read_bytes() if args.bank else None
        bank = json.loads(raw, object_pairs_hook=unique_fields) if raw is not None else None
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
