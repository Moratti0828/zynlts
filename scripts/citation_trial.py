"""DEV-ID-02. Restrict decoded paragraph IDs without modifying the question or scoring."""
import argparse
import json
from pathlib import Path
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import paired_pilot as pilot
from backend import experiment_v2 as runner
from backend import benchmark_v2 as scorer

ARTICLES = ("zh-nbs-d8dd3b95e0c6-dev20261020", "en-nasa-2b3fb9c367c3-dev20261020",
            "zh-cas-1cf079b15eb7-dev20261020", "en-census-be20ba82c0cc-dev20261020")
ARCHIVE = pilot.ROOT / "evidence/dev-id-02"


def ids(article):
    return [p["id"] for p in article["paragraphs"]]


def plan():
    bank = pilot.dv.build(pilot.ROOT / "data")
    scorer.validate_bank(bank, allow_draft=True)
    jobs = []
    for aid in ARTICLES:
        article = next(a for a in bank["articles"] if a["id"] == aid)
        formats = {"A": runner.SCHEMA, "B": runner.citation_schema(ids(article))}
        if len(article["questions"]) != 8:
            raise ValueError("Expected eight tasks per article")
        for i, q in enumerate(article["questions"]):
            prompt = runner.messages(article, q, "with_context")
            for arm in ("AB" if i % 2 == 0 else "BA"):
                identity = dict(arm=arm, article_id=aid, question_id=q["id"], language=article["language"],
                                kind=q["kind"], messages_sha256=runner.digest(prompt),
                                format_sha256=runner.digest(formats[arm]))
                jobs.append((identity, article, q, prompt))
    header = dict(protocol="DEV-ID-02", model=pilot.MODEL, digest=pilot.DIGEST, tokenizer=pilot.TOKENIZER,
                  config=pilot.CONFIG, grader=scorer.VERSION, versions=dict.fromkeys("AB", runner.PROMPT_VERSION),
                  banks=dict.fromkeys("AB", runner.digest(bank)), formats={"A": "unrestricted", "B": "visible_ids"},
                  protocol_sha256=pilot.sha(pilot.ROOT / "docs/experiments/DEV-ID-02.md"), formal=False)
    return header, jobs


def generate(model, prompt, budget, api, identity, article):
    allowed = ids(article) if identity["arm"] == "B" else None
    raw, usage = runner.call_model(model, prompt, budget, pilot.CONFIG, api, allowed_evidence_ids=allowed)
    if runner.digest(usage["request_format"]) != identity["format_sha256"]:
        raise ValueError("Unexpected request format")
    return raw, usage


def score(article, q, raw):
    result = pilot.score(article, q, raw)
    if result["error"]:
        return dict(result, evidence_exact=0, unknown_id=0)
    answer = runner.parse_response(raw)
    known = ids(article)
    grade = scorer.grade(q, answer, known, language=article["language"])
    return dict(result, evidence_exact=int(grade["evidence_exact"] or 0),
                unknown_id=int(bool(set(answer["evidence_ids"]) - set(known))))


def summarize(rows):
    result = pilot.summarize(rows)
    groups = result["groups"]
    # In this protocol all messages are identical within a pair. Only the format differs.
    del groups["changed"], groups["unchanged"]
    for key, group in groups.items():
        for arm in "AB":
            subset = [x for x in rows if x["arm"] == arm and key in ("all", x["language"], x["kind"])]
            known = [x for x in subset if x["kind"] != "unanswerable"]
            group[arm].update(evidence_exact=sum(x["score"]["evidence_exact"] for x in known),
                              unknown_id=sum(x["score"]["unknown_id"] for x in subset),
                              elapsed_s=round(sum(x["elapsed_s"] for x in subset), 6))
    exact = dict(neither=0, B_only=0, A_only=0, both=0)
    for i in range(0, len(rows), 2):
        if rows[i]["kind"] == "unanswerable":
            continue
        pair = {r["arm"]: r["score"]["evidence_exact"] for r in rows[i:i+2]}
        exact[("neither", "B_only", "A_only", "both")[2*pair["A"] + pair["B"]]] += 1
    a, b = groups["all"]["A"], groups["all"]["B"]
    if sum(exact.values()) != 24:
        raise ValueError("Expected 24 answerable pairs")
    proceed = (b["evidence_exact"] > a["evidence_exact"] and b["joint_answerable"] > a["joint_answerable"]
               and b["correct"] >= a["correct"] and b["refused_correctly"] >= a["refused_correctly"]
               and b["error"] <= a["error"])
    return dict(result, evidence_pairs=exact, decision="continue_dev" if proceed else "keep_baseline",
                result=f'严格证据完全正确 {a["evidence_exact"]}/24 → {b["evidence_exact"]}/24，'
                       f'答案与证据同时正确 {a["joint_answerable"]}/24 → {b["joint_answerable"]}/24，'
                       f'严格答案 {a["correct"]}/32 → {b["correct"]}/32。仅限开发题。')


TRIAL = pilot.Trial(plan, score, summarize, generate)


def verify(folder):
    report = pilot.verify(folder, trial=TRIAL)
    if folder.resolve() == ARCHIVE.resolve():
        pilot.manifest()
        if runner.digest(pilot.read(folder / "native-check.json")) != runner.digest(pilot.native_receipt(folder, report)):
            raise ValueError("Native verification receipt mismatch")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    replay = commands.add_parser("verify")
    replay.add_argument("folder", type=Path)
    replay.add_argument("--tokenizer", type=Path)
    run = commands.add_parser("run")
    run.add_argument("--port", type=int, required=True)
    run.add_argument("--tokenizer", type=Path, required=True)
    run.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "run":
        result = pilot.run(args, trial=TRIAL)
    else:
        result = verify(args.folder)
        if args.tokenizer:
            result = pilot.verify_native(args.folder, args.tokenizer, trial=TRIAL)
    print(json.dumps(result, ensure_ascii=False, allow_nan=False))
