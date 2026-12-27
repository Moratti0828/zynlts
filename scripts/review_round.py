"""Prepare one blind page per language pair and route a return by its complete batch ID."""
import argparse
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import human_review as hr, review_coverage as audit, review_form


def paired_articles(bank, exclude):
    groups = {lang: [a["id"] for a in bank["articles"] if a["language"] == lang and a["id"] not in exclude]
              for lang in ("zh", "en")}
    if len(groups["zh"]) != len(groups["en"]):
        raise ValueError("This preparation method requires equal language counts")
    return list(zip(groups["zh"], groups["en"]))


def prepare(bank, root, pilot=None):
    hr.scorer.validate_bank(bank, allow_draft=True)
    skip = set()
    if pilot:
        previous = audit.coverage(bank, [pilot])
        prior = hr.read(pilot / "private-plan.json")
        skip = set(prior["article_ids"])
        if (prior["version"] != hr.VERSION or len(skip) != 2
                or {a["language"] for a in bank["articles"] if a["id"] in skip} != {"zh", "en"}
                or previous["batches"][0]["reply_sha256"]):
            raise ValueError("Only an unused paired pilot can be continued")
    pairs = paired_articles(bank, skip)
    root.mkdir(mode=0o700, parents=True, exist_ok=False)
    for slot in "AB":
        (root / slot).mkdir(mode=0o700)
    paths = []
    if pilot:
        first = root / "private" / "01"
        first.mkdir(mode=0o700, parents=True)
        for item in ("private-plan.json", "A.json", "B.json"):
            shutil.copyfile(pilot / item, first / item)
        paths.append(first)
    for pair in pairs:
        folder = root / "private" / f"{len(paths)+1:02d}"
        hr.prepare(bank, folder, list(pair))
        paths.append(folder)
    report = audit.coverage(bank, paths)
    if report["summary"]["questions_by_stage"]["unassigned"]:
        raise ValueError("Unpaired articles remain")
    for folder in paths:
        for slot in "AB":
            source = folder / (slot+".json")
            page = review_form.render(source)
            page.rename(root / slot / (folder.name+"-"+slot+".html"))
    hr.save(root / "manifest.json", {"bank_sha256": hr.digest(bank),
                                    "batch_ids": [r["batch"] for r in report["batches"]]})
    return report["summary"]


def folders(bank, root):
    manifest = hr.read(root / "manifest.json")
    ids = manifest["batch_ids"]
    if manifest["bank_sha256"] != hr.digest(bank) or not isinstance(ids, list) or not ids:
        raise ValueError("Different bank")
    paths = [root / "private" / f"{i+1:02d}" for i in range(len(ids))]
    if ([hr.digest(hr.read(p / "private-plan.json")) for p in paths] != ids
            or set(paths) != set((root / "private").iterdir())):
        raise ValueError("Different batches")
    return paths


def receive(bank, root, path):
    """Validate from a temporary copy. Refuse duplicate returns even when filenames differ."""
    paths = folders(bank, root)
    prior = audit.coverage(bank, paths)
    if prior["summary"]["questions_by_stage"]["unassigned"]:
        raise ValueError("Incomplete round")
    if not path.is_file() or path.is_symlink() or path.stat().st_size > 8 * 1024 * 1024:
        raise ValueError("Not a regular reply file")
    raw = path.read_bytes()
    reply = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=hr.scorer.unique_fields)
    slot = reply["slot"]
    if slot not in ("A", "B"):
        raise ValueError("Invalid slot")
    target = paths[[b["batch"] for b in prior["batches"]].index(reply["batch"])]
    name = slot + "-reply.json"
    with tempfile.TemporaryDirectory(dir=root) as temp:
        staged = Path(temp) / target.name
        staged.mkdir()
        for key in ("private-plan.json", "A.json", "B.json", "A-reply.json", "B-reply.json"):
            if (target / key).exists():
                shutil.copyfile(target / key, staged / key)
        with (staged / name).open("xb") as out:
            out.write(raw)
        audit.coverage(bank, [staged])
        with os.fdopen(os.open(target / name, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "wb") as out:
            out.write(raw)
    return {"batch_number": target.name, "slot": slot, "status": "SAVED", "identity_verified": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="mode", required=True)
    for action in ("prepare", "receive", "status"):
        cmd = commands.add_parser(action)
        cmd.add_argument("bank", type=Path)
        cmd.add_argument("directory", type=Path)
        if action == "prepare":
            cmd.add_argument("--pilot", type=Path)
        if action == "receive":
            cmd.add_argument("reply", type=Path)
    args = parser.parse_args()
    try:
        bank = hr.read(args.bank)
        if args.mode == "prepare":
            result = prepare(bank, args.directory, args.pilot)
        elif args.mode == "receive":
            result = receive(bank, args.directory, args.reply)
        else:
            result = audit.coverage(bank, folders(bank, args.directory))["summary"]
        print(json.dumps(result))
        return int(args.mode == "status" and result["status"] != "DECISION_FIELDS_COMPLETE")
    except FileExistsError:
        parser.error("该目录或该批次的回执已经存在，未覆盖")
    except (OSError, ValueError, AttributeError, TypeError, KeyError, IndexError, RecursionError, OverflowError):
        parser.error("请检查题库、双语配额、试审批次或回执内容")


if __name__ == "__main__":
    raise SystemExit(main())
