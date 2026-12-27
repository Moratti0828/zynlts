#!/usr/bin/env python3
"""Render a single empty, blinded Reading Bench worksheet as a standalone local page."""
import argparse
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))

from scripts import human_review as hr


def require(condition):
    if not condition:
        raise ValueError("请输入 prepare 生成的单份空白审题表")


def validate(sheet):
    """Reject extra fields, typed answers and malformed nested objects before embedding."""
    require(isinstance(sheet, dict) and set(sheet) == {
        "version", "batch", "slot", "reviewer_id", "independent_human", "reviewed_at", "articles"})
    require(sheet["version"] in (hr.VERSION, hr.LEGACY_VERSION) and sheet["slot"] in ("A", "B")
            and sheet["reviewer_id"] == sheet["reviewed_at"] == "" and sheet["independent_human"] is False
            and re.fullmatch("[0-9a-f]{64}", sheet["batch"]) and isinstance(sheet["articles"], list)
            and sheet["articles"])
    seen = set()
    for article in sheet["articles"]:
        require(isinstance(article, dict) and set(article) == {"language", "paragraphs", "items"}
                and article["language"] in ("zh", "en") and isinstance(article["items"], list)
                and article["items"])
        ps = article["paragraphs"]
        require(isinstance(ps, dict) and ps and all(
            k == f"p{i}" and isinstance(v, str) and v.strip() for i, (k, v) in enumerate(ps.items(), 1)))
        for item in article["items"]:
            require(isinstance(item, dict) and set(item) == {"item", "prompt", "options", "review"}
                    and item["review"] == hr.EMPTY and re.fullmatch("[0-9a-f]{64}", item["item"])
                    and item["item"] not in seen and isinstance(item["prompt"], str) and item["prompt"].strip()
                    and isinstance(item["options"], dict) and all(k.strip() and isinstance(v, str)
                                                               for k, v in item["options"].items()))
            seen.add(item["item"])


def render(path):
    sheet = hr.read(path)
    validate(sheet)
    target = path.with_name(sheet["slot"] + ".html")
    template = (ROOT / "frontend/review-form.html").read_text(encoding="utf-8")
    payload = json.dumps(sheet, separators=(",", ":")).replace("<", r"\u003c")
    with target.open("x", encoding="utf-8") as output:
        output.write(template.replace("__BLIND_SHEET__", payload))
    return target


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("worksheet", type=Path)
    args = parser.parse_args(argv)
    try:
        result = render(args.worksheet)
    except FileExistsError:
        parser.error("已存在同名 HTML，未覆盖")
    except (OSError, ValueError, TypeError, RecursionError):
        parser.error("无法生成表单，请确认输入为单份空白审题表且目录可写")
    print(result.name)


if __name__ == "__main__":
    main()
