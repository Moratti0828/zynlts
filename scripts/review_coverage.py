"""Account for every bank question across distinct blind batches. No signatures or bank edits."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import re
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import human_review as hr, prepare_adjudication as adj


STAGES = ("unassigned", "no_returns", "one_return", "awaiting_adjudication", *adj.ACTIONS)


def coverage(bank, folders, filename="adjudication-final.json"):
    """Only explicit final packets count. Repeated articles across batches are ambiguous."""
    hr.scorer.validate_bank(bank, allow_draft=True)
    if not re.fullmatch(r"adjudication(?:-[A-Za-z0-9_-]+)?\.json", filename):
        raise ValueError("Invalid decision filename")
    checksum = hr.digest(bank)
    ledger = {(a["id"], q["id"]): {"stage": "unassigned", "batch": None}
              for a in bank["articles"] for q in a["questions"]}
    batches = []
    warnings = flagged = 0
    versions = set()
    for folder in folders:
        plan = hr.read(folder / "private-plan.json")
        versions.add(plan["version"])
        if (plan["bank_sha256"] != checksum or plan["version"] not in (hr.VERSION, hr.LEGACY_VERSION)
                or len(versions) > 1):
            raise ValueError("Bank or worksheet version mismatch")
        articles = hr.select_articles(bank, {"article_ids": plan["article_ids"]})
        keys = {(a["id"], q["id"]) for a in articles for q in a["questions"]}
        if any(ledger[k]["batch"] for k in keys):
            raise ValueError("Overlapping assignments")
        batch = {"batch": hr.digest(plan), "reply_sha256": {}, "adjudication_sha256": None,
                 "questions": len(keys), "independence_warning": None}
        slots = []
        for slot in "AB":
            original, _ = hr.worksheet(plan, articles, slot)
            if hr.digest(hr.read(folder / f"{slot}.json")) != hr.digest(original):
                raise ValueError("Original worksheet mismatch")
            if (folder / f"{slot}-reply.json").exists():
                slots.append(slot)
        packet = folder / filename
        actions = {}
        if packet.exists() or packet.is_symlink():
            if len(slots) != 2:
                raise ValueError("Missing returns for adjudication")
            summary, actions, binding = adj.verified_decisions(bank, folder, packet)
            if binding["batch"] != batch["batch"] or actions.keys() != keys:
                raise ValueError("Different assignment in final packet")
            batch.update(binding)
        elif len(slots) == 2:
            checked = hr.check(bank, folder)
            if checked["batch"] != batch["batch"]:
                raise ValueError("Different assignment in returns")
            summary = checked["summary"]
            batch["reply_sha256"] = checked["reply_sha256"]
        elif slots:
            slot = slots[0]
            # Check the only return without publishing its disagreements before the second arrives.
            batch["reply_sha256"][slot], _ = hr.read_return(folder, plan, articles, slot, set())
        if len(slots) == 2:
            batch["flagged_questions"] = summary["flagged_questions"]
            flagged += batch["flagged_questions"]
            batch["independence_warning"] = summary["independence_warning"]
            if batch["independence_warning"]:
                warnings += len(keys)
        stage = ("no_returns", "one_return", "awaiting_adjudication")[len(slots)]
        for key in keys:
            ledger[key].update(stage=actions.get(key, stage), batch=batch["batch"])
        batches.append(batch)
    counts = Counter(row["stage"] for row in ledger.values())
    status = "INCOMPLETE"
    if counts["revise"] or counts["exclude"]:
        status = "NEW_VERSION_NEEDED"
    elif counts["keep"] == len(ledger):
        status = "INDEPENDENCE_CHECK_NEEDED" if warnings else "DECISION_FIELDS_COMPLETE"
    summary = {"status": status, "bank_questions": len(ledger), "batches": len(batches),
               "questions_by_stage": {s: counts[s] for s in STAGES},
               "flagged_on_intake": flagged, "warning_questions": warnings,
               "identity_verified": False, "formal": False}
    return {"summary": summary, "bank_sha256": checksum, "batches": batches,
            "questions": [{"article_id": aid, "question_id": qid, **row}
                          for (aid, qid), row in ledger.items()]}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bank", type=Path)
    parser.add_argument("batches", nargs="+", type=Path)
    parser.add_argument("--file", default="adjudication-final.json", help="Final filename in each batch")
    parser.add_argument("--report", type=Path, help="Create a new private aggregate report")
    args = parser.parse_args(argv)
    try:
        report = coverage(hr.read(args.bank), args.batches, args.file)
        if args.report:
            with os.fdopen(os.open(args.report, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600),
                           "w", encoding="utf-8") as out:
                json.dump(report, out, ensure_ascii=False, indent=2, allow_nan=False)
                out.write("\n")
    except FileExistsError:
        parser.error("报告已存在，请使用新的文件名")
    except (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError, OverflowError, RecursionError):
        parser.error("请核对题库、盲表版本、重复批次、回执、裁决文件和输出目录")
    print(json.dumps(report["summary"]))
    return int(report["summary"]["status"] != "DECISION_FIELDS_COMPLETE")


if __name__ == "__main__":
    raise SystemExit(main())
