"""Verified, read-only index of the two October evaluation deliveries."""
from copy import deepcopy
from functools import lru_cache
import hashlib
import json
from pathlib import Path, PureWindowsPath
import re

# Pin the two indexes as well as checking each run against the index that shipped it.
_DELIVERIES = {
    "output/delivery-20261020.json": "f3cda541bc20a4e4f377cbdea69e3711053f4c9df6e2c59f013a367a502624f0",
    "output/delivery-expansion-20261025.json": "9341862d1f4ff8a8eade296d98e1f96f5878cc610680a86fbe5ea6a0c65ff206",
}


def _stamp(path):
    # The root has already been resolved. Reject links even in the matrix directories.
    if path.resolve(strict=True) != path or not path.is_file():
        raise ValueError("归档路径无效")
    s = path.stat()
    return s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns


def _read(path, expected):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f"归档校验失败：{path.name}")
    return json.loads(data)


@lru_cache(maxsize=2)
def _catalog(root, delivery_stamps):
    first, second = (_read(root / p, sha) for p, sha in _DELIVERIES.items())
    hashes = {a["path"]: a["sha256"] for a in second["source_artifacts"] if a["kind"] == "run_json"}
    items = {}
    for date, jobs in (("20261020", first["runs"]), ("20261025", second["jobs"])):
        for job in jobs:
            rid = job["run_id"]
            if not re.fullmatch(r"run-[0-9a-f]{12}", rid) or rid in items:
                raise ValueError("历史运行编号无效或重复")
            if date == "20261020":
                source, sha = job["json"], job["sha256"]
                if not re.fullmatch(r"output/model-matrix-20261020-[a-z0-9-]+/runs/" + rid + r"\.json", source):
                    raise ValueError("首轮归档路径无效")
            else:
                # The second delivery records absolute Windows names. Only use its matrix label.
                matrix = PureWindowsPath(job["matrix"]).name
                if not re.fullmatch(r"[a-z0-9_-]+", matrix):
                    raise ValueError("扩展归档路径无效")
                source = f"output/expansion-20261024/{matrix}/runs/{rid}.json"
                sha = hashes[job["json"]]
            items[rid] = (date, source, sha, job)
    if len(items) != 51:
        raise ValueError("历史运行清单不完整")
    return first, second, items


def _summarize(run, source, job, seen):
    rid, model = job["run_id"], job["model_id"]
    attempts, rows, n = run["attempts"], run["results"], job["attempts"]
    cfg = run["config"]
    if (run["id"] != rid or run["status"] != "completed" or run["formal"]
            or cfg["model_ids"] != [model] or cfg["mode"] != job["mode"]
            or cfg["bank_id"] != job.get("bank_id", cfg["bank_id"])
            or not (len(rows) == len(attempts) == len(run["plan"]) == n)
            or run["progress"] != {"done": n, "total": n}):
        raise ValueError(f"历史运行与交付清单不一致：{rid}")
    errors = correct = 0
    for attempt, row in zip(attempts, rows, strict=True):
        aid = attempt["id"]
        error = bool(row["error"])
        if (not aid or aid in seen or aid != row["attempt_id"]
                or row["model_id"] != model or any(attempt[k] != row[k] for k in ("model_id", "article_id", "question_id"))
                or attempt["status"] != ("recorded_error" if error else "recorded_response")):
            raise ValueError(f"历史调用重复或与答卷不一致：{rid}")
        seen.add(aid)
        errors += error
        correct += row["metrics"]["answer_correct"]
    if errors != run["summary"][0]["errors"] or errors != job.get("errors", errors):
        raise ValueError(f"历史响应错误数不一致：{rid}")
    return dict(id=rid, model_id=model, model_name=run["snapshots"]["models"][0]["name"],
                bank_id=cfg["bank_id"], mode=cfg["mode"], created_at=run["created_at"],
                calls=n, errors=errors, correct=correct, source=source)


@lru_cache(maxsize=2)
def _summary(root, delivery_stamps, run_stamps):
    first, second, items = _catalog(root, delivery_stamps)
    rounds = {day: dict(id=day, calls=0, errors=0, runs=[]) for day in ("20261020", "20261025")}
    seen, models = set(), set()
    for day, source, sha, job in items.values():
        info = _summarize(_read(root / source, sha), source, job, seen)
        group = rounds[day]
        group["runs"].append(info)
        group["calls"] += info["calls"]
        group["errors"] += info["errors"]
        models.add(info["model_id"])
    expansion = second["expansion_counts"]
    if (rounds["20261020"]["calls"] != first["total_attempts"]
            or rounds["20261020"]["errors"] != first["response_errors"]
            or rounds["20261025"]["calls"] != expansion["attempts"]
            or rounds["20261025"]["errors"] != expansion["response_errors"]
            or len(seen) != second["combined_two_round_calls"]
            or len(models) != second["model_configurations_installed"]):
        raise ValueError("历史归档合计与交付清单不一致")
    return dict(base_models=second["base_models_installed"], configurations=len(models),
                recent_articles=second["unique_recent_articles"], recent_questions=second["recent_questions"],
                reference_articles=second["reference_contexts"], reference_questions=second["reference_questions"],
                rounds=list(rounds.values()))


def _index(root):
    try:
        root = Path(root).resolve(strict=True)
        manifests = tuple(_stamp(root / p) for p in _DELIVERIES)
        _, _, items = _catalog(root, manifests)
        stamps = tuple(_stamp(root / source) for _, source, _, _ in items.values())
        return _summary(root, manifests, stamps), items, root
    except FileNotFoundError:
        raise FileNotFoundError("十月实验归档缺少文件") from None
    except (OSError, RuntimeError, KeyError, IndexError, TypeError) as exc:
        raise ValueError("十月实验归档不可用") from exc


def october(root: Path) -> dict:
    """Return detached summaries only. Raw prompts and answers are never cached."""
    return deepcopy(_index(root)[0])


def archived_run(root: Path, run_id: str) -> dict:
    """Only serve an exact ID from the verified index, never a caller-provided path."""
    if not isinstance(run_id, str) or not re.fullmatch(r"run-[0-9a-f]{12}", run_id):
        raise ValueError("无效的历史运行编号")
    _, items, base = _index(root)
    if run_id not in items:
        raise FileNotFoundError("没有这条历史运行记录")
    _, source, sha, _ = items[run_id]
    try:
        return _read(base / source, sha)
    except OSError as exc:
        raise ValueError("无法读取历史运行文件") from exc
