"""Local Reading Bench checks on frozen snapshots and synthetic requests."""
import hashlib
import json
from collections import Counter
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest.mock import MagicMock, patch

root = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(root))
from backend import experiment_v2 as runner, benchmark_v2 as grader


def emit(case, **fields):
    print(json.dumps(dict(case=case, **fields), sort_keys=True, ensure_ascii=False))


def make_article(aid):
    paragraphs = [{"id": f"{aid}:p{i}", "text": f"Record {i}: Paris."} for i in range(1, 7)]
    text = "\n\n".join(p["text"] for p in paragraphs)
    return dict(id=aid, title=aid, language="en", source_cluster_id=aid, split="development",
                annotation_state="ai_checked", published_at="2025-01-01", paragraphs=paragraphs,
                presented_text_sha256=hashlib.sha256(text.encode()).hexdigest(),
                questions=[dict(id=q, dimension="D1", kind="short", prompt="Which city?",
                                answers=["Paris"], evidence_sets=[[aid + ":p1"]]) for q in ("q1", "q2")])


bank = dict(schema_version="reading-bank-v2", bank_version="draft", articles=[make_article(k) for k in "AB"])
pairs = [dict(article_id="A", question_id="q1"), dict(article_id="B", question_id="q2")]
for order in (["A", "B"], ["B", "A"]):
    bridge = MagicMock()
    bridge.ROOT = root
    bridge.iso_date.side_effect = lambda x: x
    bridge.os.environ = {}
    bridge.model_status.return_value = dict(id="m", name="mock", available=True)
    bridge.all_objects.return_value = []
    body = dict(bank_id="draft", model_ids=["m"], article_ids=order, question_pairs=pairs,
                allow_draft=True, strict_time=False, strict_budget=False, bootstrap_repetitions=0)
    with patch.object(runner, "banks", return_value={"draft": bank}), patch.object(
            runner, "prepare_budget", return_value={"allowed": True}):
        runner.create_run(body, bridge)
    run = bridge.put.call_args.args[2]
    emit("Q4-diagonal", order=order, requested=pairs,
         plan=[[r["article_id"],r["question_id"]] for r in run["plan"]],
         recorded=run["config"].get("question_pairs"))

valid = dict(answer="Paris", unit="", confidence=.9, abstain=False, evidence_ids=["A:p1", "A:p2"])
chains = [["A:p1"], ["A:p2", "A:p3", "A:p4", "A:p5", "A:p6"]]
for disjoint in [chains, chains[::-1]]:
    article = make_article("A")
    sentences = ["The final took place in Paris.", "The final and event B shared a host city.",
                 "Events B and C shared a host city.", "Events C and D shared a host city.",
                 "Events D and E shared a host city.", "Event E was in Paris."]
    for paragraph, text in zip(article["paragraphs"], sentences):
        paragraph["text"] = text
    article["presented_text_sha256"] = hashlib.sha256("\n\n".join(sentences).encode()).hexdigest()
    article["questions"] = [dict(article["questions"][0], evidence_sets=disjoint,
                                 prompt="Which city hosted the final?")]
    response = dict(valid, evidence_ids=["A:p1", "A:p2", "A:p3"])
    single = dict(bank, articles=[article])
    record = dict(model_id="m", article_id="A", question_id="q1", response=response)
    result = grader.evaluate(single, [record], ["m"], allow_draft=True, bootstrap_repetitions=0)
    v = result["summaries"]["m"]["en"]
    emit("Q5-nonnested", lengths=list(map(len, disjoint)), precision=v["evidence_precision_answerable"],
         recall=v["evidence_recall_answerable"], f1=v["evidence_f1_answerable"])

with tempfile.TemporaryDirectory() as temp:
    tmp = Path(temp)
    single = dict(bank, articles=[make_article("A")])
    single["articles"][0]["questions"] = single["articles"][0]["questions"][:1]
    (tmp / "bank.json").write_text(json.dumps(single), encoding="utf-8")
    for variant in ("ok", "missing", "extra", "error_forwarded"):
        response = dict(valid, evidence_ids=["A:p1"])
        if variant in ("missing", "error_forwarded"):
            del response["confidence"]
        if variant == "extra":
            response["extra"] = "note"
        row = dict(model_id="m", article_id="A", question_id="q1", response=response)
        if variant == "error_forwarded":
            row["error"] = "invalid_answer_contract"
        (tmp / "in.json").write_text(json.dumps([row]), encoding="utf-8")
        command = [sys.executable, "-B", str(root/"scripts/score_benchmark_v2.py"),
                   "--bank", str(tmp/"bank.json"), "--responses", str(tmp/"in.json"),
                   "--model-ids", "m", "--output", str(tmp/"out.json"), "--allow-draft", "--bootstrap", "0"]
        subprocess.run(command, check=True, capture_output=True)
        m = json.loads((tmp/"out.json").read_bytes())["summaries"]["m"]["en"]
        emit("Q6-CLI", variant=variant, em=m["primary_metrics"]["short_em"], errors=m["errors"],
             brier_n=m["brier_effective_n"], planned=m["planned_questions"])

development = json.loads((root/"data/annotation/dev-collection40-20261025.json").read_bytes())
sets = [q["evidence_sets"] for a in development["articles"] for q in a["questions"]]
emit("Q5-bank", questions=len(sets), alternatives=sum(len(v)>1 for v in sets),
     different_lengths=sum(len(set(map(len,v)))>1 for v in sets))

runs = sorted((root/"output/expansion-20261024").glob("*/runs/*.json"))
totals = Counter()
fields = ["answer_correct", "evidence_exact", "evidence_precision", "evidence_recall", "evidence_f1"]
for path in runs:
    run = json.loads(path.read_bytes())
    questions = {(a["id"], q["id"]): (a,q) for a in run["snapshots"]["bank"]["articles"] for q in a["questions"]}
    for row in run["results"]:
        totals["rows"] += 1
        if run["config"]["mode"] != "with_context":
            continue
        totals["with_context"] += 1
        a,q = questions[row["article_id"], row["question_id"]]
        chains = q["evidence_sets"]
        if len(chains) > 1:
            totals["multi_chain_rows"] += 1
        if len(set(map(len, chains))) > 1:
            totals["unequal_length_rows"] += 1
        original = grader.grade(q, row.get("response"), [p["id"] for p in a["paragraphs"]],
                                error=row.get("error"), language=a["language"])
        reverse = grader.grade(dict(q, evidence_sets=chains[::-1]), row.get("response"),
                               [p["id"] for p in a["paragraphs"]], error=row.get("error"), language=a["language"])
        totals["original_differs"] += int(any(original.get(k)!=row["metrics"].get(k) for k in fields))
        totals["ordering_changes"] += int(any(original.get(k)!=reverse.get(k) for k in fields))
emit("Q5-archive", runs=len(runs), **totals)
