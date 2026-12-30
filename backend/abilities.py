"""Compact, aligned views of the verified October runs. Never rerun the grader."""
import json
from pathlib import Path

from . import reading_history


DEFAULT_COHORT = "20261025:dev-expanded-20261020:160"


def _directory(root):
    groups, runs, controls = {}, {}, {}
    for day in reading_history.october(root)["rounds"]:
        for run in day["runs"]:
            key = f'{day["id"]}:{run["bank_id"]}:{run["calls"]}'
            if run["mode"] == "no_context":
                controls.setdefault(key, []).append(run)
                continue
            group = groups.setdefault(key, dict(id=key, day=day["id"], bank=run["bank_id"],
                                                n=run["calls"], models=0))
            runs.setdefault(key, []).append(run)
            group["models"] += 1

    # The expanded experiments sampled 4 of 8 questions per article for the
    # control. The 24-question public controls belong to the 24, never the 150.
    blind = {}
    for key, records in controls.items():
        day, bank, _ = key.split(":")
        candidates = [k for k, g in groups.items() if (g["day"], g["bank"]) == (day, bank)]
        if key in groups:
            candidates = [key]
        if len(candidates) != 1 or candidates[0] in blind:
            raise ValueError("无法确定无文章对照所属的实验组")
        target = candidates[0]
        blind[target] = {r["model_id"]: r for r in records}
        if len(blind[target]) != len(records):
            raise ValueError("同一模型存在重复的无文章对照")
    return groups, runs, blind


def _question(article, q):
    kind = q["kind"]
    if kind == "choice":
        gold = q["correct_option"]
    elif kind == "numeric":
        gold = f'{q["value"]} {q["unit"]}'.strip()
    elif kind == "short":
        gold = " / ".join(q["answers"])
    elif kind == "unanswerable":
        gold = "应拒答"
    else:
        raise ValueError("归档中包含未知题型")
    item = dict(article=article["id"], text_hash=article["presented_text_sha256"],
                id=q["id"], lang=article["language"], title=article["title"],
                prompt=q["prompt"], kind=kind, gold=gold, evidence=q["evidence_sets"])
    if kind == "choice":
        item["options"] = [f"{k}. {v}" for k, v in q["options"].items()]
    return item


def _answer(row, with_context):
    # Invalid responses have empty normalized fields. Show the original
    # contradictory values if parseable, but keep the recorded error and score.
    fields = row["response"]
    if row["error"]:
        try:
            fields = json.loads(row["raw_response"])
        except (json.JSONDecodeError, TypeError):
            fields = {}
    if not isinstance(fields, dict):
        fields = {}
    score = row["metrics"]
    evidence_applicable = with_context and row["kind"] != "unanswerable"
    answer = " ".join(v for v in (fields.get("answer"), fields.get("unit")) if v)
    return dict(attempt=row["attempt_id"], correct=score["answer_correct"],
                evidence_correct=score["evidence_exact"] if evidence_applicable else None,
                answer=answer, abstain=fields.get("abstain"), evidence=fields.get("evidence_ids", []),
                error=row["error"])


def _read(root, entry):
    run = reading_history.archived_run(root, entry["id"])
    cfg = run["config"]
    model, = run["snapshots"]["models"]
    if (model["id"] != entry["model_id"] or cfg["bank_id"] != entry["bank_id"]
            or cfg["question_limit"] != entry["calls"]
            or cfg["mode"] != entry["mode"] or run["id"] != entry["id"]):
        raise ValueError("对比运行与归档清单不一致")
    # Compare all other settings, including generation, prompt and grader versions.
    settings = {k: v for k, v in cfg.items() if k not in ("model_ids", "mode", "question_limit")}
    questions = {}
    for article in run["snapshots"]["bank"]["articles"]:
        for q in article["questions"]:
            key = article["id"], q["id"]
            if key in questions:
                raise ValueError("题库快照中存在重复题目")
            questions[key] = article["presented_text_sha256"], _question(article, q)

    rows = {}
    for row in run["results"]:
        key = row["article_id"], row["question_id"]
        if key not in questions or key in rows:
            raise ValueError("归档答卷题号无效或重复")
        digest, q = questions[key]
        if (digest != row["article_sha256"] or q["prompt"] != row["prompt"]
                or q["lang"] != row["language"] or q["kind"] != row["kind"]):
            raise ValueError("归档答卷与题库快照不一致")
        rows[key] = _answer(row, cfg["mode"] == "with_context")
    if rows.keys() != questions.keys() or len(rows) != entry["calls"]:
        raise ValueError("归档题目与答卷数量不一致")
    return settings, model, questions, rows


def _compare(root, runs, controls):
    models = []
    paired_keys = None
    seen = set()
    for entry in runs:
        settings, model, items, rows = _read(root, entry)
        if not models:
            expected, questions = settings, items
        if settings != expected or items != questions or model["id"] in seen:
            raise ValueError("实验条件或题目不一致，或模型配置重复")
        seen.add(model["id"])
        control = controls.get(model["id"])
        blind = {}
        if control:
            params, other, subset, blind = _read(root, control)
            if paired_keys is None:
                paired_keys = set(subset)
            if (params != expected or other != model or subset.keys() != paired_keys
                    or any(questions.get(k) != v for k, v in subset.items())):
                raise ValueError("无文章组与原实验无法按相同条件、同题配对")
        models.append(dict(id=model["id"], name=model["name"], run=entry["id"],
                           blind_run=control["id"] if control else None,
                           answers=[rows[k] for k in questions], blind=[blind.get(k) for k in questions]))
    if controls and seen != controls.keys():
        raise ValueError("无文章对照的模型配置不完整")
    return [item for _, item in questions.values()], models


def ability_data(root: Path, cohort: str = DEFAULT_COHORT) -> dict:
    """Only an exact, enumerated cohort may select runs from the frozen catalog."""
    try:
        groups, runs, controls = _directory(root)
        if isinstance(cohort, str) and cohort in groups:
            questions, models = _compare(root, runs[cohort], controls.get(cohort, {}))
            return dict(cohort=cohort, groups=list(groups.values()), questions=questions, models=models)
    except (KeyError, IndexError, TypeError) as exc:
        raise ValueError("对比所需的归档字段不完整") from exc
    raise KeyError("未找到匹配的同题实验组")
