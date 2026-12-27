"""Package either verified public paired run into one offline comparison page."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if __package__ in (None, ""):
    sys.path.insert(0, str(ROOT))

from scripts import paired_pilot as pilot


def reference(q):
    if q["kind"] == "choice":
        return "选项 " + q["correct_option"]
    if q["kind"] == "short":
        return " 或 ".join(q["answers"])
    if q["kind"] == "numeric":
        return f'{q["value"]} {q["unit"]}（绝对容差 {q.get("absolute_tolerance", "0")}）'
    return "应拒答。"+q["missing_information"]


def build_data(folder):
    if pilot.read(folder / "plan.json")["design"]["protocol"] == "DEV-ID-02":
        from scripts import citation_trial
        report = citation_trial.verify(folder)
        design, jobs = citation_trial.plan()
    else:
        report = pilot.verify(folder)
        design, jobs = pilot.plan()
    # Read only the checked byte sequence, even if the evidence is replaced mid-export.
    raw = (folder / "rows.jsonl").read_bytes()
    if hashlib.sha256(raw).hexdigest() != report["rows_sha256"]:
        raise ValueError("核验后逐题文件发生变化，请重新核对。")
    articles, pairs = {}, {}
    for line, (identity, article, q, prompt) in zip(raw.splitlines(), jobs, strict=True):
        row = json.loads(line, object_pairs_hook=pilot.scorer.unique_fields)
        aid, qid, arm = identity["article_id"], identity["question_id"], identity["arm"]
        if aid not in articles:
            articles[aid] = {"title": article.get("title") or aid, "language": article["language"],
                             "paragraphs": [{"id": p["id"], "text": p["text"]} for p in article["paragraphs"]]}
        if (aid, qid) not in pairs:
            pairs[aid, qid] = {"article": aid, "id": qid, "kind": q["kind"], "reference": reference(q),
                               "chains": q["evidence_sets"], "index": len(pairs) + 1}
        try:
            answer = pilot.runner.parse_response(row["raw"])
            grade = pilot.scorer.grade(q, answer, [p["id"] for p in article["paragraphs"]],
                                       language=article["language"])
            issue = grade["error"]
        except ValueError as exc:
            answer, grade, issue = None, {}, str(exc)
        task = prompt[-1]["content"].rsplit("<question>\n", 1)[1].removesuffix("\n</question>")
        pairs[aid, qid][arm] = dict(task=task, raw=row["raw"], answer=answer, issue=issue,
                                    evidence_exact=bool(grade.get("evidence_exact")), score=row["score"],
                                    input_tokens=row["input_tokens"], output_tokens=row["output_tokens"],
                                    messages_sha256=identity["messages_sha256"],
                                    format_sha256=identity.get("format_sha256", design.get("schema_sha256")))
    return {"design": design, "report": report, "articles": articles, "pairs": list(pairs.values())}


def render(folder, output):
    data = build_data(folder)
    template = (ROOT / "frontend/paired-pilot.html").read_text(encoding="utf-8")
    loader = '<script src="/paired-loader.js"></script>'
    if template.count("__PAIR_DATA__") != 1 or template.count(loader) != 1:
        raise ValueError("页面模板缺少唯一数据入口。")
    payload = json.dumps(data, ensure_ascii=True, allow_nan=False, separators=(",", ":")).replace("<", r"\u003c")
    logic = (ROOT / "frontend/paired-view.js").read_text(encoding="utf-8")
    template = template.replace("script-src 'self' 'unsafe-inline'; connect-src 'self'", "script-src 'unsafe-inline'")
    template = template.replace(loader, "<script>\n" + logic + "\n</script>")
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(template.replace("__PAIR_DATA__", payload))
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    try:
        print(render(args.folder, args.output).name)
    except FileExistsError:
        parser.error("输出文件已存在，请使用新文件名。")
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        parser.error("归档、模板或输出路径无效。请先用相应协议的 verify 命令核对材料。")
