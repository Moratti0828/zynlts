"""Read-only source-to-response trace for DEV-ID-02. Does not run the historical builders."""
import argparse
from decimal import Decimal
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
if __package__ in ("", None):
    sys.path.insert(0, str(ROOT))

from backend.corpus_workspace import _body
from scripts import build_dev_expanded_20261020 as initial, dev_expanded_additional_20261020 as extra
from scripts import citation_trial as trial

BANKS = ROOT / "data/annotation"
# Explicitly compare with the three pre-inference amendments in the 20261020 builder.
ALTERNATIVES = {(1, "q01"): 6, (11, "q02"): 2, (13, "q01"): 6}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(value):
    return hashlib.sha256(value).hexdigest()


class TextNodes(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.suppressed = False

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.suppressed = True

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.suppressed = False

    def handle_data(self, data):
        if not self.suppressed:
            self.parts.append(data)


def match_nodes(html, article):
    """Independent text check. Layout whitespace and inserted table delimiters are not content."""
    parser = TextNodes()
    parser.feed(html)
    parser.close()
    full = "".join("".join(parser.parts).split())
    cursor = 0
    for p in article["paragraphs"]:
        text = "".join(p["text"].split())
        if article["source_cluster_id"] == "zh-nbs-d8dd3b95e0c6" and p["id"].endswith(":p006"):
            text = text.replace("|", "")
        position = full.find(text, cursor)
        require(text and position >= 0, "Presented paragraph absent or out of order in raw source")
        cursor = position + len(text)


def segments(article, text, scope):
    source = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    start, end = scope.get("start", 1), scope.get("end", len(source))
    mapping = {}
    cursor = start
    for number, paragraph in enumerate(article["paragraphs"], 1):
        stop = scope["merge"][1] if scope.get("merge", (None,))[0] == cursor else cursor
        positions = list(range(cursor, stop + 1))
        require(stop <= end <= len(source) and paragraph["id"] == f'{article["id"]}:p{number:03d}'
                and positions == paragraph["source_paragraph_indexes_1_based"]
                and paragraph["text"] == "\n".join(source[cursor-1:stop]), "Source paragraph mismatch")
        mapping[paragraph["id"]] = positions
        cursor = stop + 1
    require(cursor == end + 1, "Incomplete presentation")
    return source, mapping


def verify_rice(source, q):
    # Read the production column of the original table, not the calculation on the draft.
    table = [row.split("|") for row in source[5:40]]
    values = {"".join(row[0].split()): row[-1].strip() for row in table if len(row) == 4}
    x, y = values["湖南"], values["江西"]
    require("万吨" in table[1][-1] and q["unit"] == "万吨" and q["operation"]["operands"] == [x, y]
            and Decimal(x) - Decimal(y) == Decimal(q["value"]), "Rice calculation mismatch")
    return f"{x} - {y} = {q['value']} {q['unit']}"


def provenance(article, record, index):
    stem = article["source_cluster_id"]
    require(stem == record["id"] and article["id"] == stem + "-dev20261020", "Bad selection")
    raw = ROOT / article["source_raw_path"]
    require(raw.resolve().is_relative_to((ROOT / "data/candidates").resolve())
            and raw.parent.name == "snapshots", "Unexpected capture location")
    manifest = raw.parents[1] / "source-discovery.json"
    capture, = [r for r in trial.pilot.read(manifest)["captures"] if r["id"] == stem]
    for key, target in (("source_url", "source_url"), ("raw_path", "source_raw_path"),
                        ("text_path", "source_text_path"), ("raw_sha256", "source_raw_sha256"),
                        ("sha256", "source_text_sha256")):
        require(capture[key] == record[key] == article[target], "Capture metadata mismatch")
    body = _body(capture, ROOT)
    require(body == capture["text"], "Embedded source mismatch")
    saved = raw.read_bytes()
    require(sha(saved) == capture["raw_sha256"], "Raw capture mismatch")
    html = json.loads(saved)["content"]["rendered"] if raw.suffix == ".json" else saved.decode("utf-8")
    match_nodes(html, article)
    builder = initial if index in initial.SCOPES else extra
    source, mapping = segments(article, body, builder.SCOPES[index])
    require(source == [p.strip() for p in capture["paragraphs"]], "Paragraph listing mismatch")
    record = dict(candidate=stem, selection_index=index, source_manifest=str(manifest.relative_to(ROOT)),
                  raw_path=capture["raw_path"], text_path=capture["text_path"], original_paragraphs=len(source),
                  presented_paragraphs=len(mapping), builder=builder.__name__, questions={})
    for n, (q, authored) in enumerate(zip(article["questions"], builder.QUESTIONS[index], strict=True), 1):
        original = dict(authored)
        support = original.pop("support")
        choices = [support] if support else []
        alternate = ALTERNATIVES.get((index, q["id"]))
        if alternate:
            choices.append([alternate])
        if (index, q["id"]) == (11, "q02"):
            original["answers"] = original["answers"] + ["Langley", "NASA Langley"]
        require(q["id"] == f"q{n:02d}" and all(q[k] == value for k, value in original.items())
                and q["evidence_sets"] == [[f'{article["id"]}:p{i:03d}' for i in group] for group in choices],
                "Question or reference mismatch")
        if (index, q["id"]) == (1, "q02"):
            record["table_check"] = verify_rice(source, q)
        record["questions"][q["id"]] = dict(kind=q["kind"], evidence_sets=q["evidence_sets"],
            source_sets=[[mapping[pid] for pid in group] for group in q["evidence_sets"]], rows={})
    return record


def trace():
    read = trial.pilot.read
    report = trial.verify(trial.ARCHIVE)
    selection = BANKS / "development-selection-20261013.json"
    expanded = BANKS / "dev-expanded-20261020.json"
    bank = read(expanded)
    collection = read(BANKS / (trial.pilot.dv.SOURCE + ".json"))
    require(bank["source_selection_sha256"] == sha(selection.read_bytes())
            and collection["parent_banks"][0]["file_sha256"] == sha(expanded.read_bytes()), "Wrong bank ancestry")
    records = read(selection)["records"]
    rows = (trial.ARCHIVE / "rows.jsonl").read_bytes()
    require(sha(rows) == report["rows_sha256"], "Changed run")
    articles = {}
    for line, (raw, job) in enumerate(zip(rows.splitlines(), trial.plan()[1], strict=True), 1):
        identity, article, question, _ = job
        aid = article["id"]
        if aid not in articles:
            n, = [i for i, r in enumerate(records) if r["id"] == article["source_cluster_id"]]
            draft, = [a for a in bank["articles"] if a["id"] == aid]
            merged, = [a for a in collection["articles"] if a["id"] == aid]
            require(merged == draft and draft["paragraphs"] == article["paragraphs"], "Changed article")
            for before, after in zip(draft["questions"], article["questions"], strict=True):
                omit = {"options", "distractor_revision"}
                require({k: v for k, v in before.items() if k not in omit}
                        == {k: v for k, v in after.items() if k not in omit}, "Changed reference")
            articles[aid] = provenance(draft, records[n], n)
        item = articles[aid]["questions"][question["id"]]
        row = json.loads(raw)
        arm = identity["arm"]
        require(arm not in item["rows"] and all(row[k] == v for k, v in identity.items()), "Invalid pairing")
        item["rows"][arm] = dict(line=line, score=row["score"], raw_sha256=sha(row["raw"].encode()))
    items = [q for a in articles.values() for q in a["questions"].values()]
    require(len(items) == 32 and all(set(q["rows"]) == {"A", "B"} for q in items), "Incomplete trace")
    return dict(status="PASS", formal=False, model_calls=0, articles=len(articles), pairs=len(items),
                responses=report["calls"], raw_files_verified=len({a["raw_path"] for a in articles.values()}),
                presented_paragraphs=sum(a["presented_paragraphs"] for a in articles.values()),
                evidence_chains=sum(len(q["source_sets"]) for q in items), details=articles)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--details", action="store_true", help="Include source indices and raw response line numbers")
    args = parser.parse_args()
    result = trace()
    if not args.details:
        del result["details"]
    print(json.dumps(result, ensure_ascii=False, indent=2))
