#!/usr/bin/env python3
"""Compare two validated returns privately. Never approve a person, change a bank or freeze it."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import human_review as hr


VERSION = "reading-adjudication-v1"
REFERENCE = ("kind", "dimension", "answers", "correct_option", "value", "unit", "absolute_tolerance",
             "operation", "reasoning_steps", "missing_information")
DECLARATION = {"adjudicator_id": "", "decided_at": "", "personally_reviewed": False}
ACTIONS = ("keep", "revise", "exclude")


class DecisionIssue(ValueError):
    """May contain only a position and instructions, never material or reviewer data."""


def worksheet(bank, directory):
    checked = hr.check(bank, directory)
    plan = hr.read(directory / "private-plan.json")
    if hr.digest(plan) != checked["batch"]:
        raise ValueError("Batch changed while reading")
    articles = hr.select_articles(bank, {"article_ids": plan["article_ids"]})
    reviewers, answers = {}, {}
    for slot in "AB":
        reply = hr.read(directory / f"{slot}-reply.json")
        if hr.digest(reply) != checked["reply_sha256"][slot]:
            raise ValueError("Return changed while reading")
        reviewers[slot] = {k: reply[k] for k in ("reviewer_id", "reviewed_at")}
        _, lookup = hr.worksheet(plan, articles, slot)
        for article in reply["articles"]:
            for item in article["items"]:
                aid, q, _ = lookup[item["item"]]
                row = answers.setdefault((aid, q["id"]), {
                    "question_id": q["id"], "prompt": item["prompt"], "options": item["options"],
                    "draft": {key: q[key] for key in REFERENCE if key in q}, "reviews": {},
                    "issues": {}, "decision": {"action": "", "reason": "", "evidence_ids": []}})
                row["reviews"][slot] = item["review"]
    for flagged in checked["queue"]:
        row = answers[flagged["article_id"], flagged["question_id"]]
        row["issues"] = {slot: flag["issues"] for slot, flag in flagged["flags"].items()}

    result = {"version": VERSION, "batch": checked["batch"], "bank_sha256": plan["bank_sha256"],
              "reply_sha256": checked["reply_sha256"], "grader": checked["grader"],
              "reviewers": reviewers, "intake": checked["summary"], "articles": [],
              "declaration": DECLARATION.copy()}
    for article in articles:
        aid = article["id"]
        labels = {p["id"]: f"p{i}" for i, p in enumerate(article["paragraphs"], 1)}
        group = {"article_id": aid, "language": article["language"],
                 "paragraphs": {labels[p["id"]]: p for p in article["paragraphs"]}, "items": []}
        for question in article["questions"]:
            item = answers[aid, question["id"]]
            item["draft"]["evidence_sets"] = [[labels[pid] for pid in chain] for chain in question["evidence_sets"]]
            group["items"].append(item)
        result["articles"].append(group)
    return result


def prepare(bank, directory, path):
    form = worksheet(bank, directory)
    # This file contains the original material, draft gold and both reviewers' statements.
    with os.fdopen(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w", encoding="utf-8") as stream:
        json.dump(form, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")
    return {**form["intake"], "status": "AWAITING_ADJUDICATION"}


def validate_declaration(declaration, reviewers):
    if (not isinstance(declaration, dict) or declaration.keys() != DECLARATION.keys()
            or declaration["personally_reviewed"] is not True):
        raise DecisionIssue("请由仲裁人亲自完成声明")
    who = declaration["adjudicator_id"]
    if (not isinstance(who, str) or not re.fullmatch(r"[A-Za-z0-9_-]{2,40}", who)
            or any(who.casefold() == r["reviewer_id"].casefold() for r in reviewers.values())):
        raise DecisionIssue("独立仲裁人代号无效或与审题人重复")
    decided = datetime.fromisoformat(declaration["decided_at"])
    latest = max(datetime.fromisoformat(r["reviewed_at"]) for r in reviewers.values())
    if not decided.tzinfo or not latest <= decided <= datetime.now(timezone.utc):
        raise DecisionIssue("请填写两份回执均到齐后的仲裁时间，须含时区且不能晚于现在")


def verified_decisions(bank, directory, path):
    """Bind private per-question actions to the same packet that passed validation."""
    expected = worksheet(bank, directory)
    if path.is_symlink():
        raise ValueError("Expected a file in the batch directory")
    actual = hr.read(path)
    validate_declaration(actual["declaration"], expected["reviewers"])
    packet_hash = hr.digest(actual)
    actions = {}
    actual["declaration"] = DECLARATION
    counts = Counter()
    for n, group in enumerate(actual["articles"], 1):
        for i, row in enumerate(group["items"], 1):
            location = f"第 {n} 篇第 {i} 题"
            decision = row["decision"]
            if (not isinstance(decision, dict) or set(decision) != {"action", "reason", "evidence_ids"}
                    or decision["action"] not in ACTIONS or not isinstance(decision["reason"], str)
                    or not decision["reason"].strip()):
                raise DecisionIssue(location + " 未填写有效裁决或理由")
            ids = decision["evidence_ids"]
            if (not isinstance(ids, list) or not all(isinstance(k, str) and k in group["paragraphs"] for k in ids)
                    or len(set(ids)) != len(ids)):
                raise DecisionIssue(location + " 的段落列表无效或含重复段落")
            if decision["action"] == "keep":
                if row["draft"]["kind"] == "unanswerable":
                    if ids:
                        raise DecisionIssue(location + " 保留信息不足判断时证据须留空")
                elif not any(set(ids) == set(chain) for chain in row["draft"]["evidence_sets"]):
                    raise DecisionIssue(location + " 保留可答题时须选择一条完整的草稿证据链")
            actions[group["article_id"], row["question_id"]] = decision["action"]
            counts[decision["action"]] += 1
            row["decision"] = {"action": "", "reason": "", "evidence_ids": []}
    if hr.digest(actual) != hr.digest(expected):
        raise DecisionIssue("清单与回执、题库或批次不一致，请核对原件")
    changed = counts["revise"] + counts["exclude"]
    summary = {**expected["intake"], "decisions": {k: counts[k] for k in ACTIONS},
               "status": "NEW_VERSION_NEEDED" if changed else "DECISION_FIELDS_CHECKED"}
    return summary, actions, {"batch": expected["batch"], "reply_sha256": expected["reply_sha256"],
                              "adjudication_sha256": packet_hash}


def check(bank, directory, path):
    return verified_decisions(bank, directory, path)[0]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "check"))
    parser.add_argument("bank", type=Path)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--file", default="adjudication.json", help="Filename inside the private batch folder")
    args = parser.parse_args(argv)
    if not re.fullmatch(r"adjudication(?:-[A-Za-z0-9_-]+)?\.json", args.file):
        parser.error("文件名须为 adjudication.json 或 adjudication-批次名.json")
    try:
        operation = prepare if args.action == "prepare" else check
        summary = operation(hr.read(args.bank), args.directory, args.directory / args.file)
    except DecisionIssue as exc:
        parser.error(str(exc))
    except FileExistsError:
        parser.error("仲裁文件已存在，请保留原件并指定新文件名")
    except (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError, OverflowError, RecursionError):
        parser.error("核验失败，请核对批次、两份回执、独立仲裁声明与逐题裁决，详见 docs/course/adjudication.md")
    print(json.dumps(summary, ensure_ascii=False))
    return int(summary["status"] == "NEW_VERSION_NEEDED")


if __name__ == "__main__":
    raise SystemExit(main())
