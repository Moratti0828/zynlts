"""Build an optional, non-formal development view without duplicating source text."""
import hashlib
import json
import re

from .bank_fields import exact_text, unique_fields

SOURCE = "dev-collection40-20261025"
ORIGINAL_SHA256 = "0217b96c22154d239f617b342cce3f8bd0dd85c261a56e7bfec03fab50ac4437"
VARIANT = "dev-distractors-20261227"


def english_spacing(value):
    # Apply to every label in this view. Do not touch thousands separators or product names.
    value = re.sub(r"([,;:])(?=[A-Za-z]|\d{2}th|1967)", r"\1 ", value)
    return re.sub(r"\b(surpass|or|from|measured|retain)(?=2020|2021|2024|100%|IP\b)", r"\1 ", value)


def revise(articles, language, changes):
    """Only existing distractors can change. Mutate a private copy of the source."""
    by_id = {a["id"]: a for a in articles if a["language"] == language}
    changed = 0
    for aid, revisions in changes.items():
        if aid not in by_id:
            raise ValueError("Distractor has wrong article or language")
        questions = {q["id"]: q for q in by_id[aid]["questions"] if q["kind"] == "choice"}
        for qid, replacements in revisions.items():
            if qid not in questions or not replacements:
                raise ValueError("Expected an existing multiple-choice question and replacements")
            question = questions[qid]
            options = question["options"]
            for label, value in replacements.items():
                if label == question["correct_option"] or label not in options:
                    raise ValueError("Only an existing distractor may be replaced")
                if not isinstance(value, str) or not value.strip() or value.strip() != value or len(value.splitlines()) != 1:
                    raise ValueError("Expected one nonempty option line")
                if exact_text(value) == exact_text(options[label]):
                    raise ValueError("Redundant distractor edit")
                options[label] = value
            if len(set(map(exact_text, options.values()))) != len(options):
                raise ValueError("Duplicate choice after editing")
            question["distractor_revision"] = VARIANT
            changed += 1
    return changed


def build(data):
    raw = (data / "annotation" / (SOURCE + ".json")).read_bytes()
    if hashlib.sha256(raw).hexdigest() != ORIGINAL_SHA256:
        raise ValueError("Development source changed. Review edits before applying them.")
    bank = json.loads(raw, object_pairs_hook=unique_fields)
    if bank["formal"] is not False or bank["human_review_count"] != 0:
        raise ValueError("Expected the original unreviewed development collection")
    revisions = {}
    for language in ("zh", "en"):
        path = data / "diagnostics" / f"distractors-{language}-20261227.json"
        patch = path.read_bytes()
        changes = json.loads(patch, object_pairs_hook=unique_fields)
        count = revise(bank["articles"], language, changes)
        revisions[language] = {"file_sha256": hashlib.sha256(patch).hexdigest(),
                               "questions": count, "options": sum(len(v) for row in changes.values() for v in row.values())}
    for article in bank["articles"]:
        if article["language"] == "en":
            for question in article["questions"]:
                if question["kind"] == "choice":
                    options = question["options"]
                    options.update({key: english_spacing(value) for key, value in options.items()})
                    if len(set(map(exact_text, options.values()))) != len(options):
                        raise ValueError("Duplicate choice after spacing correction")
    n = sum(row["questions"] for row in revisions.values())
    bank.update(bank_version=VARIANT, parent_banks=[{"id": SOURCE, "file_sha256": ORIGINAL_SHA256}],
                annotation_origin="AI_distractor_revision_pending_review",
                distractor_revisions=revisions,
                note=f"干扰项试审版。沿用原 40 篇 320 题，AI 改写其中 {n} 道选择题的错误选项，"
                     "统一英文选项空格，保留正确项含义、原文和证据。独立人审 0。仅作开发对照，不与原版合并统计。")
    return bank
