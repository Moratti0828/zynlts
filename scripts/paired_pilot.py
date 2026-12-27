"""Reproduce a fixed, exploratory paired comparison. No inference in verify mode."""
import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path
import sys
import time
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
if __package__ in (None, ""):
    sys.path.insert(0, str(ROOT))

from backend import development_variant as dv
from backend import experiment_v2 as runner
from backend import benchmark_v2 as scorer
from scripts.audit_shortcuts import previous_task

ARTICLES = ("zh-nbs-02a36a9fc6f8-devpilot", "en-nasa-1992c310d7b6-devpilot",
            "zh-cas-5dc9ec97bf04-dev20261020", "en-census-8b06d9bbd7de-dev20261020")
CONFIG = dict(seed=42, temperature=0, max_tokens=512, num_ctx=8192, strict_budget=True, num_thread=4)
MODEL = "qwen2.5:1.5b-instruct-q4_K_M"
DIGEST = "65ec06548149b04c096a120e4a6da9d4017ea809c91734ea5631e89f96ddc57b"
TOKENIZER = "588f4da0689e48c2174d38b6919d7ba7e6118cd6d513a2a774082c36104abbbd"


def read(path):
    return json.loads(path.read_bytes(), object_pairs_hook=scorer.unique_fields)


def write(path, value):
    with path.open("x", encoding="utf-8", newline="\n") as f:
        json.dump(value, f, ensure_ascii=False, indent=2, allow_nan=False)
        f.write("\n")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def plan():
    source = read(ROOT / f"data/annotation/{dv.SOURCE}.json")
    trial = dv.build(ROOT / "data")
    arms = {"A": source, "B": trial}
    for bank in arms.values():
        scorer.validate_bank(bank, allow_draft=True)
    jobs = []
    for aid in ARTICLES:
        by_arm = {k: next(a for a in bank["articles"] if a["id"] == aid) for k, bank in arms.items()}
        for index in range(8):
            a, b = (by_arm[k]["questions"][index] for k in "AB")
            if (a["id"] != b["id"] or a["kind"] != b["kind"]
                    or by_arm["A"]["paragraphs"] != by_arm["B"]["paragraphs"]):
                raise ValueError("Unmatched task")
            for arm in ("AB" if index % 2 == 0 else "BA"):
                article = by_arm[arm]
                q = article["questions"][index]
                prompt = runner.messages(article, q, "with_context")
                if arm == "A":
                    prefix = prompt[1]["content"].rsplit("<question>\n", 1)[0]
                    prompt[1]["content"] = prefix + "<question>\n" + previous_task(q) + "\n</question>"
                identity = dict(arm=arm, article_id=aid, question_id=q["id"], language=article["language"],
                                kind=q["kind"], messages_sha256=runner.digest(prompt))
                jobs.append((identity, article, q, prompt))
    header = dict(protocol="DEV-PAIR-01", model=MODEL, digest=DIGEST, tokenizer=TOKENIZER, config=CONFIG,
                  grader=scorer.VERSION, versions={"A": runner.CITATION_PROMPT_VERSION, "B": runner.PROMPT_VERSION},
                  banks={k: runner.digest(v) for k, v in arms.items()}, schema_sha256=runner.digest(runner.SCHEMA),
                  protocol_sha256=sha(ROOT / "docs/experiments/DEV-PAIR-01.md"), formal=False)
    return header, jobs


def score(article, q, raw):
    try:
        answer = runner.parse_response(raw)
        grade = scorer.grade(q, answer, [p["id"] for p in article["paragraphs"]], language=article["language"])
    except ValueError:
        grade = scorer.grade(q, None, [], error="invalid_response", language=article["language"])
    return dict(correct=int(grade["answer_correct"]), joint=int(grade["joint_success"]),
                refused_correctly=int(grade["correct_refusal"]), error=bool(grade["error"]))


def summarize(rows):
    pairs = [{r["arm"]: r for r in rows[i:i + 2]} for i in range(0, len(rows), 2)]
    groups = {"all": pairs}
    for key in ("language", "kind"):
        for value in sorted({r[key] for r in rows}):
            groups[value] = [p for p in pairs if p["A"][key] == value]
    for flag in (True, False):
        groups["changed" if flag else "unchanged"] = [
            p for p in pairs if (p["A"]["messages_sha256"] != p["B"]["messages_sha256"]) == flag]
    output = {}
    for name, subset in groups.items():
        table = {k: 0 for k in ("both", "A_only", "B_only", "neither")}
        for pair in subset:
            a, b = (pair[k]["score"]["correct"] for k in "AB")
            table[("neither", "B_only", "A_only", "both")[2*a + b]] += 1
        output[name] = {"pairs": len(subset), **table}
        for arm in "AB":
            totals = {k: sum(p[arm]["score"][k] for p in subset) for k in ("correct", "error", "refused_correctly")}
            known = [p[arm] for p in subset if p[arm]["kind"] != "unanswerable"]
            totals.update(answerable=len(known), joint_answerable=sum(r["score"]["joint"] for r in known))
            output[name][arm] = totals
    t = output["all"]
    return {"pairs": len(pairs), "calls": len(rows), "formal": False, "groups": output,
            "result": f'严格答案原版 {t["A"]["correct"]}/32，试审版 {t["B"]["correct"]}/32。仅限四篇开发材料。'}


def verify(folder, finalize=False):
    header, jobs = plan()
    record = read(folder / "plan.json")
    if runner.digest(record["design"]) != runner.digest(header):
        raise ValueError("Different protocol, banks or model")
    rows = [json.loads(line, object_pairs_hook=scorer.unique_fields)
            for line in (folder / "rows.jsonl").read_bytes().splitlines()]
    if len(rows) != len(jobs):
        raise ValueError("Incomplete paired results")
    for row, (identity, article, q, _) in zip(rows, jobs):
        if any(row[k] != v for k, v in identity.items()):
            raise ValueError("Unexpected item, task or arm order")
        if not (type(row["input_tokens"]) is int and 0 < row["input_tokens"] == row["planned_tokens"]
                and row["input_tokens"] + CONFIG["max_tokens"] + 512 <= CONFIG["num_ctx"]
                and type(row["output_tokens"]) is int and 0 < row["output_tokens"] <= CONFIG["max_tokens"]
                and row["elapsed_s"] > 0 and row["endpoint"] == "ollama_generate_raw"):
            raise ValueError("Input or runtime metadata mismatch")
        if runner.digest(score(article, q, row["raw"])) != runner.digest(row["score"]):
            raise ValueError("Scoring discrepancy")
    report = dict(summarize(rows), plan_sha256=sha(folder / "plan.json"), rows_sha256=sha(folder / "rows.jsonl"))
    if finalize:
        write(folder / "report.json", report)
    if runner.digest(read(folder / "report.json")) != runner.digest(report):
        raise ValueError("Report mismatch")
    marker = dict(status="complete", report_sha256=sha(folder / "report.json"))
    if finalize:
        write(folder / "complete.json", marker)
    if marker != read(folder / "complete.json"):
        raise ValueError("Completion marker mismatch")
    return report


class Loopback:
    def __init__(self, port):
        self.url = f"http://127.0.0.1:{port}"
        self.client = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def request_json(self, url, payload=None, timeout=10):
        req = urllib.request.Request(url, data=json.dumps(payload).encode() if payload is not None else None,
                                     headers={"Content-Type": "application/json"})
        with self.client.open(req, timeout=timeout) as response:
            return json.load(response, object_pairs_hook=scorer.unique_fields)

    def check_identity(self):
        tags = self.request_json(self.url + "/api/tags")
        if [m["digest"] for m in tags["models"] if m["name"] == MODEL] != [DIGEST]:
            raise ValueError("Model digest mismatch")


def run(args):
    folder = args.output
    header, jobs = plan()
    api = Loopback(args.port)
    model = dict(provider="ollama", base_url=api.url, model=MODEL, runtime_template_kind="raw_rendered_prompt",
                 tokenizer_spec=dict(repo_id="Qwen/Qwen2.5-1.5B-Instruct", revision="989aa7980e4cf806f80c7fef2b1adb7bc71aa306",
                                     manifest_sha256=TOKENIZER, artifact_dir=str(args.tokenizer.resolve())))
    api.check_identity()
    budgets = [runner.budget(model, prompt, CONFIG) for _, _, _, prompt in jobs]
    folder.mkdir(parents=True, exist_ok=False)
    write(folder / "plan.json", {"design": header, "started": dt.datetime.now(dt.timezone.utc).isoformat(),
                               "ollama": api.request_json(api.url + "/api/version"), "dependencies": budgets[0]["dependency_versions"]})
    with (folder / "rows.jsonl").open("x", encoding="utf-8", newline="\n") as out:
        for (identity, article, q, prompt), budget in zip(jobs, budgets):
            api.check_identity()
            start = time.monotonic()
            raw, usage = runner.call_model(model, prompt, budget, CONFIG, api)
            row = dict(identity, raw=raw, score=score(article, q, raw), elapsed_s=time.monotonic()-start,
                       prompt_sha256=budget["prompt_sha256"], planned_tokens=budget["input_tokens"],
                       input_tokens=usage["input_tokens"], output_tokens=usage["output_tokens"],
                       finish=usage["finish_reason"], endpoint=usage["request_endpoint"])
            print(json.dumps(row, ensure_ascii=False, allow_nan=False), file=out, flush=True)
            if row["input_tokens"] != budget["input_tokens"]:
                raise ValueError("Runtime token mismatch")
    api.check_identity()
    return verify(folder, finalize=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    check = sub.add_parser("verify")
    check.add_argument("folder", type=Path)
    launch = sub.add_parser("run")
    launch.add_argument("--tokenizer", required=True, type=Path)
    launch.add_argument("--port", type=int, required=True)
    launch.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    print(json.dumps(verify(args.folder) if args.action == "verify" else run(args), ensure_ascii=False))
