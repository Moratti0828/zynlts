"""Offline differential checks. Argument: path to the Reading Bench checkout."""
import hashlib
import json
from pathlib import Path
import sys
from unittest.mock import MagicMock, patch

root = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(root))
from backend import benchmark_v2 as grader, experiment_v2 as runner


def emit(case, **fields):
    print(json.dumps(dict(case=case, **fields), sort_keys=True))


for name in ("__init__", "benchmark_v2", "experiment_v2", "token_budget"):
    data = (root / "backend" / (name + ".py")).read_bytes().replace(b"\r\n", b"\n")
    emit("source", module=name, blob=hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest())


def article(key, chains, questions=("q1",)):
    ps = [{"id": f"{key}:p{i}", "text": f"{key} record {i} reports Paris."} for i in range(1, 5)]
    text = "\n\n".join(p["text"] for p in ps)
    return dict(id=key, title=key, language="en", source_cluster_id=key,
                annotation_state="ai_checked", published_at="2025-01-01", split="development",
                presented_text_sha256=hashlib.sha256(text.encode()).hexdigest(), paragraphs=ps,
                questions=[dict(id=q, dimension="D1", kind="short", prompt="Which city?",
                                answers=["Paris"], evidence_sets=chains) for q in questions])


def bank(*articles):
    return dict(schema_version="reading-bank-v2", bank_version="draft", articles=list(articles))


def plan(label, articles, ids, **kwargs):
    bridge = MagicMock()
    bridge.ROOT = root
    bridge.iso_date.side_effect = lambda x: x
    bridge.os.environ = {}
    bridge.model_status.return_value = dict(id="m", name="mock", available=True)
    bridge.all_objects.return_value = []
    with patch.object(runner, "banks", return_value={"draft": bank(*articles)}), patch.object(
            runner, "prepare_budget", return_value={"allowed": True}):
        try:
            runner.create_run(dict(bank_id="draft", model_ids=["m"], question_ids=ids,
                                   allow_draft=True, strict_time=False, strict_budget=False,
                                   bootstrap_repetitions=0, **kwargs), bridge)
        except ValueError as exc:
            emit(label, rejected=str(exc), saved=bridge.put.called, queued=bridge.QUEUE.submit.called)
            return
    run = bridge.put.call_args.args[2]
    emit(label, selected=ids, plan=[[r["article_id"], r["question_id"]] for r in run["plan"]],
         recorded=run["config"].get("question_ids"))


a = article("A", [["A:p1"]])
b = article("B", [["B:p1"]])
for ids in (["q1", "q2", "q3"], ["q3", "q2", "q1"], ["q1", "q2"]):
    plan("R1", [article("A", [["A:p1"]], ["q1", "q2", "q3"])], ids, question_limit=2)
plan("Q4-single", [a, b], ["q1"], article_ids=["A"])
plan("Q4-both", [a, b], ["q1"], article_ids=["A", "B"])
plan("Q4-reversed", [a, b], ["q1"], article_ids=["B", "A"], question_limit=1)
plan("Q4-forward", [a, b], ["q1"], article_ids=["A", "B"], question_limit=1)


def score(item, response):
    record = dict(model_id="m", article_id="A", question_id="q1", response=response)
    return grader.evaluate(bank(item), [record], ["m"], allow_draft=True,
                           bootstrap_repetitions=0)["summaries"]["m"]["en"]


valid = dict(answer="Paris", unit="", confidence=0.9, abstain=False, evidence_ids=["A:p1"])
chains = [["A:p1"], ["A:p1", "A:p2", "A:p3", "A:p4"]]
for order in (chains, chains[::-1]):
    result = score(article("A", order), dict(valid, evidence_ids=["A:p1", "A:p2"]))
    emit("Q5", lengths=list(map(len, order)), precision=result["evidence_precision_answerable"],
         recall=result["evidence_recall_answerable"], f1=result["evidence_f1_answerable"])
for label, response in [("valid", valid), ("missing-confidence", {k: v for k, v in valid.items()
                                                               if k != "confidence"}),
                        ("extra", dict(valid, extra="note")), ("invalid-confidence", dict(valid, confidence=2))]:
    try:
        runner.parse_response(json.dumps(response))
        accepted = True
    except ValueError:
        accepted = False
    try:
        result = score(a, response)
        emit("Q6-" + label, parsed=accepted, errors=result["errors"], n=result["brier_effective_n"],
             planned=result["planned_questions"], em=result["primary_metrics"]["short_em"])
    except ValueError as exc:
        emit("Q6-" + label, parsed=accepted, rejected=str(exc))
plan("Q4-mixed", [article(k, [[k + ":p1"]], ["q1", "q2"]) for k in "AB"], ["q1", "q2"])
for order in (chains, chains[::-1]):
    result = score(article("A", order), valid)
    emit("Q5-control", lengths=list(map(len, order)), precision=result["evidence_precision_answerable"],
         recall=result["evidence_recall_answerable"], f1=result["evidence_f1_answerable"])
