"""Reproduce a fixed, exploratory paired comparison. No inference in verify mode."""
import argparse
import datetime as dt
from typing import Callable, NamedTuple
import hashlib
import json
import math
from pathlib import Path
import re
import sys
import tempfile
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


class Trial(NamedTuple):
    plan: Callable
    score: Callable
    summarize: Callable
    generate: Callable


def default_generate(model, prompt, budget, api, identity, article):
    return runner.call_model(model, prompt, budget, CONFIG, api)


DEFAULT = Trial(plan, score, summarize, default_generate)


def verify(folder, finalize=False, *, trial=DEFAULT):
    header, jobs = trial.plan()
    record = read(folder / "plan.json")
    if runner.digest(record["design"]) != runner.digest(header):
        raise ValueError("Different protocol, banks or model")
    stamp = record.get("started")
    if not isinstance(stamp, str) or dt.datetime.fromisoformat(stamp).tzinfo is None:
        raise ValueError("Start time must include timezone")
    for group, key in [("ollama", "version"), ("dependencies", "tokenizers"), ("dependencies", "jinja2")]:
        obj = record.get(group)
        if not isinstance(obj, dict) or not isinstance(obj.get(key), str) or not obj[key].strip():
            raise ValueError("Missing execution environment")
    rows = [json.loads(line, object_pairs_hook=scorer.unique_fields)
            for line in (folder / "rows.jsonl").read_bytes().splitlines()]
    if len(rows) != len(jobs):
        raise ValueError("Incomplete paired results")
    rendered = {}
    for row, (identity, article, q, _) in zip(rows, jobs):
        if not isinstance(row, dict) or any(row.get(k) != v for k, v in identity.items()):
            raise ValueError("Unexpected item, task or arm order")
        if not (isinstance(row.get("prompt_sha256"), str) and re.fullmatch("[0-9a-f]{64}", row["prompt_sha256"])
                and row.get("finish") in ("stop", "length") and isinstance(row.get("raw"), str)
                and type(row.get("planned_tokens")) is int and type(row.get("input_tokens")) is int
                and 0 < row["input_tokens"] == row["planned_tokens"]
                and row["input_tokens"] + CONFIG["max_tokens"] + 512 <= CONFIG["num_ctx"]
                and type(row.get("output_tokens")) is int and 0 < row["output_tokens"] <= CONFIG["max_tokens"]
                and type(row.get("elapsed_s")) in (int, float) and math.isfinite(row["elapsed_s"])
                and row["elapsed_s"] > 0 and row.get("endpoint") == "ollama_generate_raw"):
            raise ValueError("Input or runtime metadata mismatch")
        template = (row["prompt_sha256"], row["planned_tokens"])
        if rendered.setdefault(row["messages_sha256"], template) != template:
            raise ValueError("Identical messages have inconsistent template or token counts")
        if runner.digest(trial.score(article, q, row["raw"])) != runner.digest(row["score"]):
            raise ValueError("Scoring discrepancy")
    report = dict(trial.summarize(rows), plan_sha256=sha(folder / "plan.json"), rows_sha256=sha(folder / "rows.jsonl"))
    if finalize:
        write(folder / "report.json", report)
    if runner.digest(read(folder / "report.json")) != runner.digest(report):
        raise ValueError("Report mismatch")
    marker = dict(status="complete", report_sha256=sha(folder / "report.json"))
    if finalize:
        write(folder / "complete.json", marker)
    if marker != read(folder / "complete.json"):
        raise ValueError("Completion marker mismatch")
    if folder.resolve() == ARCHIVE.resolve():
        manifest()
        if runner.digest(read(folder / "native-check.json")) != runner.digest(native_receipt(folder, report)):
            raise ValueError("Native verification receipt mismatch")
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


def frozen_model(tokenizer):
    return dict(provider="ollama", model=MODEL, runtime_template_kind="raw_rendered_prompt",
                tokenizer_spec=dict(repo_id="Qwen/Qwen2.5-1.5B-Instruct", revision="989aa7980e4cf806f80c7fef2b1adb7bc71aa306",
                                    manifest_sha256=TOKENIZER, artifact_dir=str(tokenizer.resolve())))


ARCHIVE = ROOT / "evidence/dev-pair-01"


def manifest():
    path = ARCHIVE / "tokenizer-manifest.json"
    if sha(path) != TOKENIZER:
        raise ValueError("Changed tokenizer manifest")
    return path


def restore_tokenizer(source, dest):
    """Use pinned bytes, retaining a fresh download's own receipt in its original directory."""
    path = manifest()
    files = read(path)["files"]
    if dest.exists() or dest.is_symlink():
        raise FileExistsError("Use a new destination for the tokenizer")
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as stage:
        for name in ("tokenizer.json", "tokenizer_config.json"):
            data = (source / name).read_bytes()
            if len(data) != files[name]["bytes"] or hashlib.sha256(data).hexdigest() != files[name]["sha256"]:
                raise ValueError(f"Different tokenizer bytes in {name}")
            (Path(stage) / name).write_bytes(data)
        (Path(stage) / "manifest.json").write_bytes(path.read_bytes())
        if dest.exists() or dest.is_symlink():
            raise FileExistsError("Destination changed during verification")
        Path(stage).rename(dest)
    return {"status": "RESTORED", "manifest_sha256": TOKENIZER, "model_calls": 0}


def native_receipt(folder, report):
    return {"status": "PASS", "templates_verified": report["calls"], "tokenizer_sha256": TOKENIZER,
            "report_sha256": sha(folder / "report.json"), "rows_sha256": report["rows_sha256"], "model_calls": 0}


def verify_native(folder, tokenizer, *, trial=DEFAULT):
    """Re-render the exact template on a host with the frozen tokenizer, never run inference."""
    report = verify(folder, trial=trial)
    model = frozen_model(tokenizer)
    rows = (folder / "rows.jsonl").read_bytes().splitlines()
    for row, (_, _, _, prompt) in zip(rows, trial.plan()[1], strict=True):
        budget = runner.budget(model, prompt, CONFIG)
        saved = json.loads(row)
        if (not budget["exact"] or budget["prompt_sha256"] != saved["prompt_sha256"]
                or budget["input_tokens"] != saved["input_tokens"]):
            raise ValueError("Native template or input token mismatch")
    return native_receipt(folder, report)


def run(args, *, trial=DEFAULT):
    folder = args.output
    header, jobs = trial.plan()
    api = Loopback(args.port)
    model = {**frozen_model(args.tokenizer), "base_url": api.url}
    api.check_identity()
    budgets = [runner.budget(model, prompt, CONFIG) for _, _, _, prompt in jobs]
    folder.mkdir(parents=True, exist_ok=False)
    write(folder / "plan.json", {"design": header, "started": dt.datetime.now(dt.timezone.utc).isoformat(),
                               "ollama": api.request_json(api.url + "/api/version"), "dependencies": budgets[0]["dependency_versions"]})
    with (folder / "rows.jsonl").open("x", encoding="utf-8", newline="\n") as out:
        for (identity, article, q, prompt), budget in zip(jobs, budgets):
            api.check_identity()
            start = time.monotonic()
            raw, usage = trial.generate(model, prompt, budget, api, identity, article)
            row = dict(identity, raw=raw, score=trial.score(article, q, raw), elapsed_s=time.monotonic()-start,
                       prompt_sha256=budget["prompt_sha256"], planned_tokens=budget["input_tokens"],
                       input_tokens=usage["input_tokens"], output_tokens=usage["output_tokens"],
                       finish=usage["finish_reason"], endpoint=usage["request_endpoint"])
            print(json.dumps(row, ensure_ascii=False, allow_nan=False), file=out, flush=True)
            if row["input_tokens"] != budget["input_tokens"]:
                raise ValueError("Runtime token mismatch")
    api.check_identity()
    return verify(folder, finalize=True, trial=trial)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    check = sub.add_parser("verify")
    check.add_argument("folder", type=Path)
    check.add_argument("--tokenizer", type=Path, help="Also check all native templates against this frozen tokenizer")
    restore = sub.add_parser("restore-tokenizer", help="Assemble a pinned copy from two existing local files")
    restore.add_argument("--source", type=Path, required=True)
    restore.add_argument("--dest", type=Path, required=True)
    launch = sub.add_parser("run")
    launch.add_argument("--tokenizer", required=True, type=Path)
    launch.add_argument("--port", type=int, required=True)
    launch.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if args.action == "verify":
        result = verify_native(args.folder, args.tokenizer) if args.tokenizer else verify(args.folder)
    elif args.action == "restore-tokenizer":
        result = restore_tokenizer(args.source, args.dest)
    else:
        result = run(args)
    print(json.dumps(result, ensure_ascii=False))
