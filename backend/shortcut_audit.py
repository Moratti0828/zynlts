"""Deterministic checks on the visible task, without passages or model calls."""
from collections import Counter
import re

from .question_text import public_options, public_task


RULES = {
    "cue": re.compile(r"拒答|abstain", re.I),
    "cue_or_final_question_mark": re.compile(r"拒答|abstain|[?？]$", re.I),
}
MIN_CHOICES = 32
MIN_PER_CLASS = 16


def _measure(records, render, example_limit):
    """Use gold labels for evaluation only. Keep private identifiers out by default."""
    confusion = {name: dict(tp=0, tn=0, fp=0, fn=0) for name in RULES}
    choice = dict(total=0, longest_hits=0, unique_longest=0, unique_longest_hits=0,
                  correct_positions=[0] * 4, other_arities_excluded=0)
    counts = dict(answerable=0, unanswerable=0)
    errors = {name: [] for name in (*RULES, "longest")}

    for article in records:
        for q in article["questions"]:
            task = render(q).strip()
            abstain = q["kind"] == "unanswerable"
            counts["unanswerable" if abstain else "answerable"] += 1
            for name, pattern in RULES.items():
                predicts_refusal = bool(pattern.search(task))
                code = ("t" if predicts_refusal == abstain else "f") + ("p" if predicts_refusal else "n")
                confusion[name][code] += 1
                if code.startswith("f") and len(errors[name]) < example_limit:
                    errors[name].append([article["id"], q["id"], code])

            if q["kind"] != "choice":
                continue
            options = public_options(q) if render is public_task else q["options"]
            if len(options) != 4:
                choice["other_arities_excluded"] += 1
                continue
            lengths = [len(value) for value in options.values()]
            predicted = lengths.index(max(lengths))  # first in presentation order on ties
            target = list(options).index(q["correct_option"])
            choice["total"] += 1
            choice["correct_positions"][target] += 1
            choice["longest_hits"] += int(predicted == target)
            if lengths.count(lengths[predicted]) == 1:
                choice["unique_longest"] += 1
                choice["unique_longest_hits"] += int(predicted == target)
            if predicted != target and len(errors["longest"]) < example_limit:
                errors["longest"].append([article["id"], q["id"]])

    flags = []
    if min(counts.values()) >= MIN_PER_CLASS and any(
        row["fp"] + row["fn"] == 0 for row in confusion.values()
    ):
        flags.append("shortcut_answerability")
    if choice["total"] >= MIN_CHOICES:
        if 4 * choice["longest_hits"] >= 3 * choice["total"]:
            flags.append("shortcut_longest_choice")
        if 4 * max(choice["correct_positions"]) >= 3 * choice["total"]:
            flags.append("shortcut_choice_position")
    result = {"counts": counts, "refusal_predictions": confusion, "four_choice": choice, "flags": flags}
    if example_limit:
        result["first_errors"] = errors
    return result


def measure(records, render=public_task, example_limit=0):
    """Check pooled and per-language results so pooling cannot mask a defect."""
    groups = {"all": records}
    for lang in ("zh", "en"):
        groups[lang] = [a for a in records if a["language"] == lang]
    return {name: _measure(group, render, example_limit) for name, group in groups.items() if group}


def blockers(records):
    """Count failing scopes per rule, without emitting private questions or gold keys."""
    return Counter(flag for group in measure(records).values() for flag in group["flags"])
