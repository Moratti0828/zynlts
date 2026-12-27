"""Recover date evidence from archived bytes. Never infer first publication or approval."""
import argparse
from collections import Counter, defaultdict
from datetime import date
from html import unescape
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
from urllib.parse import urljoin

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.hidden_bank import DATA, digest, load, public_index, unique_fields
from scripts.audit_source_readiness import inspect

ROOT = DATA.parent
INDEX = {"nbs": ("li", "span"), "cas": ("li", "span"),
         "mct": ("tr", "td"), "mee": ("dt", "span")}
META = {"cas": "PubDate", "cas_health": "PubDate", "mct_local": "PubDate",
        "nbs": "PubDate", "mct": "PubDate", "mee": "PubDate",
        "loc": "dc.date", "census": "article:published_time"}
MONTH = "January February March April May June July August September October November December".split()


def day(value):
    """Keep the publisher's civil date, without converting time zones."""
    m = re.fullmatch(r"(\d{4})[-年/](\d\d)[-月/](\d\d)日?(?:[T ].*)?", value)
    if m:
        return date(*map(int, m.groups())).isoformat()
    m = re.fullmatch(r"(?:(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday), )?([A-Za-z]+) (\d{1,2}), (\d{4})", value)
    if not m or m[1] not in MONTH:
        raise ValueError("Unrecognized publisher date")
    return date(int(m[3]), MONTH.index(m[1]) + 1, int(m[2])).isoformat()


def snapshot(record, prefix="raw", optional=False):
    rel = record[prefix + "_path"]
    path = (ROOT / rel).resolve()
    if not path.is_relative_to((DATA / "candidates").resolve()) or path.relative_to(ROOT).as_posix() != rel:
        raise ValueError("Unexpected snapshot path")
    if optional and not path.exists():
        return None
    raw = path.read_bytes()
    if digest(raw) != record[prefix + "_sha256"]:
        raise ValueError("Snapshot hash mismatch")
    return raw.decode("utf-8-sig")


def location(record, field, line, value, prefix="raw"):
    return dict(path=record[prefix + "_path"], sha256=record[prefix + "_sha256"],
                line=line, field=field, day=day(value))


def visible_markup(text):
    # Preserve line numbers while ignoring copies of markup in comments and scripts.
    return re.sub(r"<!--.*?-->|<script\b.*?</script>", lambda m: "\n" * m[0].count("\n"),
                  text, flags=re.I | re.S)


def index_rows(page, text):
    """Require one distinct absolute link and one visible date in the same list entry."""
    text = visible_markup(text)
    tag, cell = INDEX[page["provider"]]
    for m in re.finditer(fr"<{tag}\b[^>]*>(.*?)</{tag}>", text, flags=re.I | re.S):
        if re.search(fr"<{tag}\b", m[1], re.I):
            continue
        links = {urljoin(page["url"], unescape(url)) for url in
                 re.findall(r"""<a\b[^>]*?\s+href\s*=\s*["']([^"']+)["']""", m[1], re.I)}
        times = list(re.finditer(fr"<{cell}\b[^>]*>\s*(20\d\d[年-]\d\d[月-]\d\d日?)\s*</{cell}>", m[1], re.I))
        if len(links) == len(times) == 1:
            line = 1 + text.count("\n", 0, m.start(1) + times[0].start(1))
            yield links.pop(), location(page, f"{tag} > {cell}", line, times[0][1])


class Dates(HTMLParser):
    def __init__(self):
        super().__init__()
        self.values = defaultdict(list)

    def handle_starttag(self, tag, attrs):
        if tag == "meta":
            attrs = dict(attrs)
            for name in {attrs.get("name"), attrs.get("property")} - {None}:
                self.values[name].append((self.getpos()[0], attrs.get("content", "")))


def article(record, text):
    provider = record["provider"]
    if provider in META:
        parser = Dates()
        parser.feed(re.split(r"</head\s*>", text, maxsplit=1, flags=re.I)[0])
        field = META[provider]
        (value,) = parser.values[field]
        published = location(record, field, *value)
        changes = [location(record, "article:modified_time", *v) for v in parser.values["article:modified_time"]]
        return published, changes
    if provider == "nih":
        field = "p.nih-pretitle"
        pattern = r'<p class="nih-pretitle">\s*([^<]+?)\s*</p>'
    elif provider in ("usgs", "usgs_release"):
        field = ".node-intro .owner-date span.date"
        pattern = (r'<div class="node-intro[^"]*">\s*<div class="owner-date">'
                   r'(?:(?!</div>).)*?<span class="date">\s*([^<]+?)\s*</span>')
    else:
        raise ValueError("Unrecognized provider")
    text = visible_markup(text)
    (found,) = re.finditer(pattern, text, re.S)
    return location(record, field, text.count("\n", 0, found.start(1)) + 1, found[1]), []


def api(record, text, cache):
    doc = json.loads(text, object_pairs_hook=unique_fields)
    if record["provider"] == "govuk":
        if urljoin("https://www.gov.uk/", doc["base_path"]) != record["source_url"]:
            raise ValueError("API item URL mismatch")
        primary = location(record, "/first_published_at", 1, doc["first_published_at"])
        return primary, [location(record, "/public_updated_at", 1, doc["public_updated_at"])]
    # A NASA item is a serialization. Always also check its complete HTTP response.
    key = (record["discovery_raw_path"], record["discovery_raw_sha256"])
    if key not in cache:
        cache[key] = json.loads(snapshot(record, "discovery_raw"), object_pairs_hook=unique_fields)
    (index,) = [i for i, x in enumerate(cache[key]) if x["id"] == doc["id"]]
    if doc["link"] != record["source_url"] or cache[key][index] != doc:
        raise ValueError("NASA API item differs from HTTP response")
    primary = location(record, f"/{index}/date", 1, doc["date"], "discovery_raw")
    return primary, [location(record, f"/{index}/modified", 1, doc["modified"], "discovery_raw")]


def recover(row, listings, cache):
    if Path(row["raw_path"]).name not in {row["id"] + ".html", row["id"] + ".api.json"}:
        raise ValueError("Source file does not match the recorded item ID")
    raw = snapshot(row, optional=True)
    updates = []
    if raw is None:
        kind = "listing_only"
        primary = None
    elif row["provider"] in ("nasa", "govuk"):
        primary, updates = api(row, raw, cache)
        kind = "explicit_first_field" if row["provider"] == "govuk" else "publication"
    else:
        primary, updates = article(row, raw)
        kind = "publication"
    hits = ([primary] if primary else []) + listings
    if not hits or {h["day"] for h in hits} != {row["published_at"]}:
        raise ValueError("No corroboration or conflicting dates for " + row["id"])
    if row.get("first_published_at") != (primary["day"] if kind == "explicit_first_field" else None):
        raise ValueError("Unsupported first publication metadata")
    return dict(candidate=row["id"], provider=row["provider"], language=row["language"], kind=kind,
                recorded_day=row["published_at"], primary=primary, listings=listings, updates=updates)


def audit():
    rows, cache, files = [], {}, {}
    known, spec = public_index(), load(DATA / "benchmark-spec-v2.json")
    for path in sorted(DATA.glob("candidates/*/source-discovery.json")):
        manifest = load(path)
        files[path.parent.name] = digest(path.read_bytes())
        index = defaultdict(list)
        for page in manifest["discovery_pages"]:
            provider = page["provider"]
            if provider in INDEX and page.get("raw_path"):
                for url, where in index_rows(page, snapshot(page)):
                    index[provider, url].append(where)
        for row in manifest["captures"]:
            recovered = recover(row, index[row["provider"], row["source_url"]], cache)
            metadata = inspect(row, known, spec)
            rows.append(dict(recovered, public_overlap=metadata["public_overlap"], possible_bins=metadata["possible_bins"]))
    if not rows or len({r["candidate"] for r in rows}) != len(rows):
        raise ValueError("Missing inventory or repeated candidate ID")
    rows.sort(key=lambda r: r["candidate"])
    full = [r for r in rows if not r["public_overlap"] and r["possible_bins"]]
    report = dict(scope="public date evidence only", manifests=files, candidates=len(rows),
                  by_kind=dict(Counter(r["kind"] for r in rows)),
                  by_language={lang: dict(Counter(r["kind"] for r in rows if r["language"] == lang))
                               for lang in ("zh", "en")},
                  after_overlap_and_length={lang: dict(Counter(r["kind"] for r in full if r["language"] == lang))
                                            for lang in ("zh", "en")},
                  only_listing_by_provider=dict(Counter(r["provider"] for r in rows if not r["primary"])),
                  indexed_articles=sum(bool(r["listings"]) and bool(r["primary"]) for r in rows),
                  updates_separate=sum(bool(r["updates"]) for r in rows),
                  update_on_other_day=sum(any(u["day"] != r["recorded_day"] for u in r["updates"]) for r in rows),
                  locators_sha256=digest(serialize(rows).encode()))
    return report, rows


def serialize(payload):
    return json.dumps(payload, ensure_ascii=False, allow_nan=False, sort_keys=True, indent=2) + "\n"


def checked_rows():
    """Only display locations for the exact archived release and matching texts."""
    result, rows = audit()
    summary = ROOT / "evidence/source-dates/summary.json"
    if serialize(result) != serialize(load(summary)):
        raise ValueError("Cannot verify archived dates")
    texts = {}
    for name, expected in result["manifests"].items():
        raw = (DATA / "candidates" / name / "source-discovery.json").read_bytes()
        if digest(raw) != expected:
            raise ValueError("Inventory changed during verification")
        for item in json.loads(raw, object_pairs_hook=unique_fields)["captures"]:
            texts[item["id"]] = item["sha256"]
    return [dict(row, text_sha256=texts[row["candidate"]]) for row in rows]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", type=Path, help="Check a saved summary including the digest of all locators")
    parser.add_argument("--show", help="Show one candidate's evidence")
    parser.add_argument("--queue", type=Path, help="Write date locations to a new local file")
    args = parser.parse_args()
    try:
        result, rows = audit()
        if args.check and serialize(load(args.check)) != serialize(result):
            parser.error("Summary or recovered date locations differ")
        if args.show:
            result = next((r for r in rows if r["candidate"] == args.show), None)
            if result is None:
                parser.error("Unknown candidate ID")
        if args.queue:
            with args.queue.open("x", encoding="utf-8", newline="\n") as f:
                f.write(serialize(rows))
        print(serialize(result), end="")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.error(f"Date evidence unavailable or inconsistent ({type(exc).__name__})")


if __name__ == "__main__":
    main()
