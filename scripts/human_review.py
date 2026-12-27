#!/usr/bin/env python3
"""Prepare two blind worksheets and check their returns. Never freeze or edit a bank."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import secrets
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend import benchmark_v2 as scorer
from backend.experiment_v2 import digest
from backend.question_selection import select_articles
from backend.question_text import public_options, public_prompt


VERSION = "reading-blind-review-v2"
LEGACY_VERSION = "reading-blind-review-v1"
EMPTY = {"dimension": "", "answer": "", "unit": "", "evidence_ids": [], "verdict": "", "reason": ""}


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=scorer.unique_fields)


def save(path, value):
    with path.open("x", encoding="utf-8") as out:
        json.dump(value, out, indent=2, ensure_ascii=False, allow_nan=False)
        out.write("\n")


def worksheet(plan, articles, slot):
    # Use opaque, independently ordered item IDs so q07/q08 do not signal a refusal.
    version = plan.get("version", VERSION)
    if version not in (VERSION, LEGACY_VERSION):
        raise ValueError("审题版本无效")
    sheet = {"version": version, "batch": digest(plan), "slot": slot, "reviewer_id": "",
             "independent_human": False, "reviewed_at": "", "articles": []}
    lookup = {}
    for article in articles:
        paragraphs = {f"p{i}": p["text"] for i, p in enumerate(article["paragraphs"], 1)}
        ids = dict(zip(paragraphs, (p["id"] for p in article["paragraphs"])))
        items = []
        for q in article["questions"]:
            key = digest([plan["nonce"], slot, article["id"], q["id"]])
            lookup[key] = article["id"], q, ids
            options = {} if q.get("options") is None else q["options"]
            if not isinstance(options, dict) or any(not isinstance(x, str) for x in options.values()):
                raise ValueError("选项必须是纯文本")
            if version == VERSION:
                options = public_options(q)
            prompt = q["prompt"] if version == LEGACY_VERSION else public_prompt(q["prompt"])
            items.append({"item": key, "prompt": prompt, "options": options,
                          "review": {**EMPTY, "evidence_ids": []}})
        sheet["articles"].append({"language": article["language"], "paragraphs": paragraphs,
                                  "items": sorted(items, key=lambda item: item["item"])})
    return sheet, lookup


def prepare(bank, directory, article_ids=None):
    scorer.validate_bank(bank, allow_draft=True)
    articles = select_articles(bank, {} if article_ids is None else {"article_ids": article_ids})
    plan = {"version": VERSION, "bank_sha256": digest(bank), "nonce": secrets.token_hex(16),
            "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "article_ids": [a["id"] for a in articles]}
    directory.mkdir(mode=0o700, parents=True, exist_ok=False)
    save(directory / "private-plan.json", plan)
    for slot in "AB":
        form, lookup = worksheet(plan, articles, slot)
        save(directory / f"{slot}.json", form)
    return {"status": "AWAITING_RETURNS", "articles": len(articles), "questions": len(lookup),
            "bank_questions": sum(len(a["questions"]) for a in bank["articles"]), "formal": False}


def check_item(review, question, ids):
    if (not isinstance(review, dict) or review.keys() != EMPTY.keys()
            or review["dimension"] not in (*scorer.DIMENSIONS, "D6")
            or review["verdict"] not in ("clear", "revise")
            or not isinstance(review["reason"], str) or not review["reason"].strip()):
        raise ValueError("缺少维度、判断或说明")
    # Confidence is immaterial here. Reuse the runner's strict answer and evidence contract.
    response = {k: review[k] for k in ("answer", "unit", "evidence_ids")}
    response.update(abstain=review["dimension"] == "D6", confidence=0)
    scorer.validate_response(response)
    if (not set(response["evidence_ids"]) <= ids.keys()
            or not response["abstain"] and not response["evidence_ids"]):
        raise ValueError("引用的段落缺失或无效")
    response["evidence_ids"] = [ids[p] for p in response["evidence_ids"]]
    grade = scorer.grade(question, response, ids.values())
    issues = []
    if review["verdict"] == "revise":
        issues.append("revise")
    if review["dimension"] != question["dimension"]:
        issues.append("dimension")
    if not grade["answer_correct"] or (question["kind"] != "numeric" and response["unit"]):
        issues.append("answer")
    if question["kind"] != "unanswerable" and not grade["evidence_exact"]:
        issues.append("evidence")
    return issues


def read_return(directory, plan, articles, slot, reviewers):
    """Validate one slot, including every immutable field, even while the other is pending."""
    form, lookup = worksheet(plan, articles, slot)
    reply = read(directory / f"{slot}-reply.json")
    if not isinstance(reply, dict) or reply.keys() != form.keys():
        raise ValueError(f"{slot} 需要完整审题回执，不能提交草稿或其他文件")
    checksum = digest(reply)
    reviewer = reply["reviewer_id"]
    if (reply["independent_human"] is not True or not isinstance(reviewer, str)
            or not re.fullmatch(r"[A-Za-z0-9_-]{2,40}", reviewer)
            or reviewer.casefold() in reviewers):
        raise ValueError("须有两位不同的审题人及各自独立人工审题声明")
    reviewers.add(reviewer.casefold())
    try:
        reviewed = datetime.fromisoformat(reply["reviewed_at"])
    except (TypeError, ValueError):
        raise ValueError(f"{slot} 回执时间需为含时区的 ISO 8601 时间") from None
    if not reviewed.tzinfo or not datetime.fromisoformat(plan["created_at"]) <= reviewed <= datetime.now(timezone.utc):
        raise ValueError("回执时间缺时区、早于发放或晚于当前时间")
    for field in ("reviewer_id", "independent_human", "reviewed_at"):
        form[field] = reply[field]
    # Check every immutable field and the whole assignment before comparing responses.
    reviews = []
    for article in reply["articles"]:
        for item in article["items"]:
            reviews.append((item["item"], item["review"]))
            item["review"] = EMPTY
    if digest(form) != digest(reply):
        raise ValueError("批次、槽位、材料、题序或题目清单不符")
    validated = []
    for i, (key, review) in enumerate(reviews, 1):
        aid, question, ids = lookup[key]
        try:
            issues = check_item(review, question, ids)
            # A hand-edited JSON reply must pass the same option-key check as the offline page.
            if (plan["version"] == VERSION and review["dimension"] != "D6"
                    and question["kind"] == "choice" and review["answer"].strip() not in question["options"]):
                raise ValueError("选择题必须使用题面中的一个选项键")
            if plan["version"] == VERSION and review["dimension"] == "D6" and (
                    review["answer"] or review["unit"]):
                raise ValueError("信息不足时答案和单位须留空")
        except ValueError as exc:
            raise ValueError(f"{slot} 第 {i} 题填写不完整或格式不符") from exc
        validated.append((key, aid, question, review, issues))
    return checksum, validated


def check(bank, directory):
    scorer.validate_bank(bank, allow_draft=True)
    plan = read(directory / "private-plan.json")
    if plan["version"] not in (VERSION, LEGACY_VERSION) or plan["bank_sha256"] != digest(bank):
        raise ValueError("审题版本或题库已变更")
    articles = select_articles(bank, {"article_ids": plan["article_ids"]})
    queue, reviewers, hashes = {}, set(), {}
    first_reviews, identical = {}, 0
    for slot in "AB":
        hashes[slot], validated = read_return(directory, plan, articles, slot, reviewers)
        for key, aid, question, review, issues in validated:
            # Ignore worksheet order and case/spacing in a similarity warning.
            # Agreement can be legitimate and never establishes reviewer identity.
            signature = tuple(scorer.exact_text(review[k]) for k in ("dimension", "answer", "unit", "verdict", "reason"))
            signature += (tuple(sorted(review["evidence_ids"])),)
            if slot == "A":
                first_reviews[aid, question["id"]] = signature
            elif first_reviews[aid, question["id"]] == signature:
                identical += 1
            if issues:
                queue.setdefault((aid, question["id"]), {})[slot] = {"item": key, "issues": issues}
    summary = {"status": "NEEDS_ADJUDICATION" if queue else "RETURNS_MATCH_DRAFT",
               "articles": len(articles), "questions": len(validated), "flagged_questions": len(queue),
               "bank_questions": sum(len(a["questions"]) for a in bank["articles"]),
               "identical_reviews": identical,
               "independence_warning": "ALL_REVIEWS_AND_REASONS_MATCH" if identical == len(validated) else None,
               "identity_verified": False, "formal": False}
    return {"summary": summary, "batch": digest(plan), "reply_sha256": hashes,
            "grader": scorer.VERSION, "queue": [{"article_id": aid, "question_id": qid, "flags": flags}
                                               for (aid, qid), flags in queue.items()]}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for command in ("prepare", "check"):
        sub = commands.add_parser(command)
        sub.add_argument("bank", type=Path)
        sub.add_argument("directory", type=Path)
        if command == "prepare":
            sub.add_argument("--article", action="append", help="Repeat for a pilot. Default: whole bank.")
        else:
            sub.add_argument("--report", help="New private report filename within the batch directory.")
    args = parser.parse_args(argv)
    try:
        bank = read(args.bank)
        if args.command == "prepare":
            summary = prepare(bank, args.directory, args.article)
        else:
            report = check(bank, args.directory)
            if args.report is not None:
                if not re.fullmatch(r"[A-Za-z0-9_-]+\.json", args.report):
                    parser.error("--report 仅接受批次目录中的新 JSON 文件名")
                save(args.directory / args.report, report)
            summary = report["summary"]
    except FileExistsError:
        parser.error("目标已存在，请保留原件并选用新目录或新报告名")
    except OSError:
        parser.error("请核对题库、批次目录及 A-reply.json、B-reply.json 文件和读写权限")
    except (KeyError, AttributeError, TypeError, OverflowError, RecursionError):
        parser.error("题库或回执结构无效")
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps(summary))
    return int(bool(summary.get("flagged_questions")))


if __name__ == "__main__":
    raise SystemExit(main())
