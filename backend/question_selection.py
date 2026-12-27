"""Resolve v2 runs in article selection order, then source question order."""

from .question_text import ordered_question

SELECTION_VERSION = "reading-selection-v2"


def _id_list(values, label):
    if (not isinstance(values, list) or not values or
            not all(isinstance(value, str) and value for value in values) or
            len(values) != len(set(values))):
        raise ValueError(f"{label}必须是非空且无重复的 ID 清单")
    return set(values)


def select_articles(bank, request):
    by_id = {article["id"]: article for article in bank["articles"]}
    aids = request.get("article_ids", list(by_id))
    if _id_list(aids, "文章") - by_id.keys():
        raise ValueError("文章不属于所选新版题库")
    articles = [by_id[aid] for aid in aids]
    ids = pairs = None
    if "question_pairs" in request:
        if "question_ids" in request:
            raise ValueError("请选择一种选题方式：question_pairs 或 question_ids")
        values = request["question_pairs"]
        if not isinstance(values, list) or not values:
            raise ValueError("精确选题需要非空的文章与题目清单")
        pairs = set()
        for pair in values:
            if (not isinstance(pair, dict) or set(pair) != {"article_id", "question_id"} or
                    not all(isinstance(value, str) and value for value in pair.values())):
                raise ValueError("每项须包含有效的 article_id 与 question_id")
            key = (pair["article_id"], pair["question_id"])
            if key in pairs:
                raise ValueError(f"重复选题：{key[0]} / {key[1]}")
            pairs.add(key)
    elif "question_ids" in request:
        ids = _id_list(request["question_ids"], "题目")

    selected = []
    matched = set()
    for article in articles:
        questions = []
        for question in article["questions"]:
            key = (article["id"], question["id"])
            if (pairs is None or key in pairs) and (ids is None or key[1] in ids):
                questions.append(ordered_question(question))
                matched.add(key)
        if questions:
            selected.append({**article, "questions": questions})
    if pairs is not None and pairs - matched:
        aid, qid = min(pairs - matched)
        raise ValueError(f"所选文章范围内没有题目：{aid} / {qid}")
    if ids is not None and ids - {qid for _, qid in matched}:
        raise ValueError("所选文章范围内含未知题号")
    count = len(matched)
    limit = request.get("question_limit", count)
    if type(limit) is not int or not 1 <= limit <= 5000:
        raise ValueError("每模型题数上限须为 1–5000 的整数")
    if count <= limit:
        return selected
    if pairs is not None or ids is not None:
        raise ValueError(f"显式选题命中 {count} 道，超过上限 {limit} 道。请减少所选题目或提高上限。")
    limited = []
    remaining = limit
    for article in selected:
        questions = article["questions"][:remaining]
        limited.append({**article, "questions": questions})
        remaining -= len(questions)
        if not remaining:
            break
    return limited
