"""Shared checks for the full hidden corpus. Reports contain no questions or reviewer IDs."""
from collections import Counter, defaultdict
from datetime import date, datetime, timezone, timedelta
from functools import lru_cache
import hashlib
import html
import json
from pathlib import Path
import re
from urllib.parse import parse_qsl, urlsplit

from .bank_fields import DIMENSIONS, exact_text, unique_fields
from .question_text import public_prompt
from .shortcut_audit import blockers

DATA = Path(__file__).resolve().parents[1] / "data"
ADMISSION_VERSION = "reading-hidden-bank-v2"


def load(path):
    return json.loads(path.read_bytes(), object_pairs_hook=unique_fields)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def source_urls(value):
    """Ignore navigation fragments and tracking tags, retain article identifiers."""
    if not isinstance(value, str) or re.search(r"[\s\\\x00-\x1f]", value):
        return set()
    try:
        url = urlsplit(value)
        host = (url.hostname or "").rstrip(".")
        if not host or url.scheme not in ("http", "https") or url.username is not None:
            return set()
        port = url.port
    except ValueError:
        return set()
    query = sorted((k, v) for k, v in parse_qsl(url.query, keep_blank_values=True)
                   if not k.casefold().startswith("utm_") and k.casefold() not in ("gclid", "fbclid"))
    return {(host, port if port not in (80, 443) else None, url.path.rstrip("/"), tuple(query))}


def bodies(article):
    presented = "\n\n".join(p if isinstance(p, str) else p["text"] for p in article.get("paragraphs", []))
    return {exact_text(text) for text in (article.get("text"), presented) if text}


def shingles(text, lang):
    """Same five-unit screen as audit_candidate_pool, after Unicode normalization."""
    units = re.findall(r"\b[\w'-]+\b", text) if lang == "en" else re.sub(r"\s+", "", html.unescape(text))
    if lang == "zh":
        return frozenset(units[i:i + 5] for i in range(len(units) - 4))
    return frozenset(" ".join(units[i:i + 5]) for i in range(len(units) - 4))


def overlaps(a, b):
    small, large = sorted((len(a), len(b)))
    if not small or 5 * small < 2 * large:
        return False
    common = len(a & b)
    return 100 * common >= 65 * (small + large - common) or 100 * common >= 85 * small


def keys(article):
    """Compare related IDs across roles, plus canonical URL and text even if relabelled."""
    ids = {article.get(k) for k in ("id", "source_cluster_id", "candidate_id",
                                    "proposed_source_cluster", "derived_from_article_id")}
    ids.update(article.get("related_candidates_blocked_from_hidden_split", []))
    ids.update(article.get("provisional_hidden_split_block_candidate_ids", []))
    hashes = {article.get(k) for k in ("sha256", "presented_text_sha256", "source_text_sha256",
                                       "source_raw_sha256", "raw_sha256")}
    # Raw source and model-visible paragraphs can differ (excerpts, older schemas).
    for text in bodies(article):
        hashes.add(digest(text.encode()))
    urls = source_urls(article.get("source_url"))
    return {"identity": {exact_text(x) for x in ids if x}, "url": urls,
            "text_or_source": {x.lower() for x in hashes if x}}


def public_index():
    return public_material()[0]


def public_material():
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
    texts = defaultdict(set)

    def register(article):
        for category, values in keys(article).items():
            known[category].update(values)
        if article.get("language") in ("zh", "en"):
            texts[article["language"]].update(bodies(article))

    required = set()
    for path in banks:
        obj = load(path)
        for article in obj["records"] if "records" in obj else obj["articles"]:
            required.update(article.get("related_candidates_blocked_from_hidden_split", []))
            required.update(article.get("provisional_hidden_split_block_candidate_ids", []))
            register(article)
    for path, lang in zip(references, ("zh", "en"), strict=True):
        for topic in load(path)["data"]:
            for p in topic["paragraphs"]:
                text = exact_text(p["context"])
                texts[lang].add(text)
                known["text_or_source"].add(digest(text.encode()))
    # A flagged candidate may be submitted under a new cluster or article ID.
    blocked = known["identity"].copy()
    for path in candidates:
        for row in load(path)["captures"]:
            required.discard(row["id"])
            if exact_text(row["id"]) in blocked:
                register(row)
    if required:
        raise ValueError('Missing blocked candidate metadata')
    return ({k: frozenset(values) for k, values in known.items()},
            {lang: frozenset(values) for lang, values in texts.items()})


_last_overlap = None


def check_overlap(records, texts, issues):
    """Retain only a digest and aggregate counts between progress updates."""
    global _last_overlap
    data = [(r["language"], sorted(bodies(r))) for r in records]
    stamp = digest(json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode())
    cached = _last_overlap
    if cached is not None and cached[0] is texts and cached[1] == stamp:
        issues.update(cached[2])
        return
    counts = Counter()
    for lang in ("zh", "en"):
        signatures = [(i, shingles(text, lang)) for i, (language, parts) in enumerate(data)
                      if language == lang for text in parts]
        reused, matched = set(), set()
        for index, (i, s) in enumerate(signatures):
            if any(i != j and overlaps(s, t) for j, t in signatures[:index]):
                reused.add(i)
        if signatures:
            for text in texts[lang]:
                other = shingles(text, lang)
                matched.update(i for i, s in signatures if i not in matched and overlaps(s, other))
        if matched:
            counts["public_similar_body"] += len(matched)
        if reused:
            counts["reused_similar_body"] += len(reused)
    _last_overlap = texts, stamp, counts
    issues.update(counts)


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
    # Can the hidden subset still be completed with ten development articles
    # per language? Each domain may assign its fourth slot to just one bin.
    for lang in spec["languages"]:
        forced = Counter()
        for d in domains:
            bins = [size for size in lengths[lang] if strata[lang, d, size] == 4]
            if len(bins) > 1:
                issues["stratum_allocation"] = 1
            forced.update(bins)
        if any(n > lengths["per_language_per_bin"] - 3 * len(domains) for n in forced.values()):
            issues["stratum_allocation"] = 1
    return {"observed": len(strata), "singletons": sum(n == 1 for n in strata.values())}


def nonempty(value):
    return isinstance(value, str) and bool(exact_text(value))


def first_evidence(article, first):
    # A release date and a last-updated timestamp are not first-publication evidence.
    evidence = article.get("date_evidence")
    if not isinstance(evidence, dict) or evidence.get("field") != "first_published_at":
        return False
    value = evidence.get("value")
    if not nonempty(evidence.get("kind")) or not nonempty(value):
        return False
    return datetime.fromisoformat(value).date() == first


def audit_records(records):
    raw = (DATA / "benchmark-spec-v2.json").read_bytes()
    spec = json.loads(raw, object_pairs_hook=unique_fields)
    targets = spec["targets"]
    known, texts = public_material()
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
        rights = article.get("rights")
        if isinstance(rights, dict):
            rights = rights.get("license") or rights.get("terms")
        if (not agency or not signatures["url"] or not nonempty(rights)
                or not nonempty(article.get("source_cluster_id"))):
            issues["incomplete_source"] += 1
        try:
            published = date.fromisoformat(article["published_at"])
            if published > today:
                issues["future_publication"] += 1
            first = date.fromisoformat(article["first_published_at"])
            floor = date.fromisoformat(spec["temporal_policy"]["article_first_publication_after"])
            if not floor < first <= published <= today or not first_evidence(article, first):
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
        check_overlap(records, texts, issues)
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
