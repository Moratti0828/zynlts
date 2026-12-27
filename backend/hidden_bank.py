"""Shared checks for the full hidden corpus. Reports contain no questions or reviewer IDs."""
from collections import Counter, defaultdict
from datetime import date, datetime, timezone, timedelta
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

from .bank_fields import DIMENSIONS, exact_text, unique_fields
from .question_text import public_prompt
from .shortcut_audit import blockers

DATA = Path(__file__).resolve().parents[1] / "data"
ADMISSION_VERSION = "reading-hidden-bank-v1"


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
            hashes.add(digest(exact_text(text).encode()))
    url = urlsplit(article.get("source_url", ""))
    urls = {(url.hostname, url.path.rstrip("/"), url.query)} if url.hostname else set()
    return {"identity": {exact_text(x) for x in ids if x}, "url": urls,
            "text_or_source": {x.lower() for x in hashes if x}}


def public_index():
    # Explicit inputs make a partial checkout fail closed instead of silently shrinking the exclusions.
    paths = ["corpus.json", "diagnostics/dev-counterfactual-20261020.json",
             "annotation/development-selection-20261013.json", "annotation/dev-pilot-v2.json",
             "annotation/dev-expanded-20261020.json", "annotation/dev-collection40-20261025.json",
             "annotation/dev-recent-additions-20261024.json", "annotation/reference-cmrc2018-20261025.json",
             "annotation/reference-squad2-20261025.json"]
    banks = tuple(DATA / path for path in paths)
    references = tuple(DATA / "reference/sources-20261024" / name
                       for name in ("cmrc2018-dev.squad-style.json", "squad2-dev.original.json"))
    candidates = tuple(sorted(DATA.glob("candidates/*/source-discovery.json")))
    # Every progress update rechecks admission. Cache only public inputs and
    # invalidate on change or deletion, never retain the user's private bank.
    stats = [p.stat() for p in banks + references + candidates]
    signature = tuple((s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns) for s in stats)
    return _public_index(banks, references, candidates, signature)


@lru_cache(maxsize=1)
def _public_index(banks, references, candidates, signature):
    known = defaultdict(set)
    required = set()
    for path in banks:
        obj = load(path)
        for article in obj["records"] if "records" in obj else obj["articles"]:
            required.update(article.get("related_candidates_blocked_from_hidden_split", []))
            required.update(article.get("provisional_hidden_split_block_candidate_ids", []))
            for category, values in keys(article).items():
                known[category].update(values)
    for path in references:
        for topic in load(path)["data"]:
            for p in topic["paragraphs"]:
                known["text_or_source"].add(digest(exact_text(p["context"]).encode()))
    # A flagged candidate may be submitted under a new cluster or article ID.
    blocked = known["identity"].copy()
    for path in candidates:
        for row in load(path)["captures"]:
            required.discard(row["id"])
            if exact_text(row["id"]) in blocked:
                for category, values in keys(row).items():
                    known[category].update(values)
    if required:
        raise ValueError('Missing blocked candidate metadata')
    return {k: frozenset(values) for k, values in known.items()}


def check_questions(article, issues):
    seen = set()
    for q in article["questions"]:
        options = q.get("options") or {}
        values = tuple(sorted(exact_text(value) for value in options.values()))
        labels = {exact_text(label) for label in options}
        if len(labels) != len(options) or len(set(values)) != len(values):
            issues["equivalent_options"] += 1
        # Different IDs, answer keys and option ordering cannot make the same
        # visible question an independent measurement on this passage.
        key = (exact_text(public_prompt(q["prompt"])), values)
        if key in seen:
            issues["duplicate_question"] += 1
        seen.add(key)


def check_strata(records, spec, issues):
    """Use the presented body and the candidate-pool counting conventions."""
    domains = {d["id"]: d for d in spec["domain_targets"]}
    lengths = spec["length_targets"]
    totals, by_domain, by_length, strata = Counter(), Counter(), Counter(), Counter()
    for article in records:
        lang = article["language"]
        domain, size = article.get("domain"), article.get("length_bin")
        if isinstance(domain, str) and isinstance(size, str):
            strata[lang, domain, size] += 1
        if not isinstance(domain, str) or domain not in domains:
            issues["unknown_domain"] += 1
        else:
            totals[domain] += 1
            by_domain[lang, domain] += 1
        if not isinstance(size, str) or size not in lengths[lang]:
            issues["unknown_length_bin"] += 1
            continue
        body = "\n\n".join(p["text"] for p in article["paragraphs"])
        pattern = r"[\u4e00-\u9fff]" if lang == "zh" else r"\b[\w'-]+\b"
        lo, hi = lengths[lang][size]
        if not lo <= len(re.findall(pattern, body)) <= hi:
            issues["length_bin_mismatch"] += 1
        by_length[lang, size] += 1

    # The 120-article design has 10 articles per language/domain, 20 per
    # language/length and a 3/3/4 allocation. Hidden articles are a subset.
    minimum, extra = divmod(spec["targets"]["test_articles"], len(domains))
    if (any(not minimum <= totals[d] <= minimum + bool(extra) for d in domains)
            or any(n > domains[d][lang] for (lang, d), n in by_domain.items())):
        issues["domain_quota"] = 1
    if any(n > lengths["per_language_per_bin"] for n in by_length.values()):
        issues["length_quota"] = 1
    if any(n > 4 for n in strata.values()):
        issues["stratum_quota"] = 1
    return {"observed": len(strata), "singletons": sum(n == 1 for n in strata.values())}


def audit_records(records):
    raw = (DATA / "benchmark-spec-v2.json").read_bytes()
    spec = json.loads(raw, object_pairs_hook=unique_fields)
    targets = spec["targets"]
    known = public_index()
    issues = Counter()
    if records is None:
        issues["no_private_bank_supplied"] = 1
        records = []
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
        check_questions(article, issues)
        signatures = keys(article)
        for kind, values in signatures.items():
            if values & known[kind]:
                issues["public_" + kind] += 1
            if values & seen[kind]:
                issues["reused_" + kind] += 1
            seen[kind].update(values)
        agency = exact_text(article.get("agency_group") or article.get("source_name") or "")
        if agency:
            agencies[agency] += 1
        if not agency or not signatures["url"] or not article.get("rights"):
            issues["incomplete_source"] += 1
        try:
            published = date.fromisoformat(article["published_at"])
            if published > today:
                issues["future_publication"] += 1
            first = date.fromisoformat(article["first_published_at"])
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

    strata = None
    if records:
        strata = check_strata(records, spec, issues)
        issues.update(blockers(records))
        if any(languages[l] != targets["test_per_language"] for l in spec["languages"]):
            issues["language_quota"] = 1
        if any(dimensions[l, d] != targets["test_answerable_per_dimension_per_language"]
               for l in spec["languages"] for d in DIMENSIONS):
            issues["dimension_quota"] = 1
        if any(coverage[d] < targets["test_articles_per_dimension_minimum"] for d in DIMENSIONS):
            issues["dimension_coverage"] = 1
        if len(agencies) < 8 or max(agencies.values()) > targets["maximum_source_share"] * len(records):
            issues["source_concentration"] = 1

    return {"status": "BLOCKED" if issues else "CHECKS_PASSED", "blockers": dict(issues),
            "admission_version": ADMISSION_VERSION,
            "scope": "offline preflight only; no certification, freeze or inference",
            "target": {"articles": targets["test_articles"], "questions": targets["test_questions"],
                       "each_language": targets["test_per_language"]},
            "supplied": {"articles": len(records), "questions": dimensions.total(),
                         "languages": dict(languages), "agencies": len(agencies), "strata": strata,
                         "dimensions": {l: {d: dimensions[l, d] for d in (*DIMENSIONS, "D6")}
                                        for l in spec["languages"]}},
            "public_exclusion_keys": {k: len(v) for k, v in known.items()},
            "spec_sha256": digest(raw)}
