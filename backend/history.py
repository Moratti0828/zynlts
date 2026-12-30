"""Read-only experiment directory. Frozen runs never enter the live queue or SQLite."""
import json
from pathlib import Path

from .reading_history import october, archived_run
from .study_history import studies, archived_demo


# The V1 exports predate attempt IDs. Count their saved answers, not inferred requests.
_EARLY = {
    "run-b11c46521f83": ("run-b11c46521f83.json", "早期住房题调试"),
    "run-3933bc890c13": ("run-3933bc890c13.json", "早期住房题调试"),
    "run-46c73cfda526": ("run-46c73cfda526.json", "本机双模型联调"),
    "run-4eb8f88987fd": ("run-4eb8f88987fd.json", "本机双模型联调"),
    "run-6e0a37096c94": ("server-run-6e0a37096c94.json", "服务器联调"),
    "run-d71d5da646d6": ("server-run-d71d5da646d6.json", "服务器联调"),
    "run-b4ac767f3136": ("v2-qwen16-live-20261013.json", "分词与输入预算验证"),
    "run-53c7b3e6db17": ("v2-resume-live-20261013.json", "取消与续跑验证"),
}


def _early_run(root, identity):
    name, _ = _EARLY[identity]
    run = json.loads((root / "output" / name).read_bytes())
    if "final_run" in run:
        run = run["final_run"]
    count = len(run["results"])
    if (run["id"] != identity or run["status"] != "completed" or not count
            or count != run["progress"]["done"] or count != run["progress"]["total"]):
        raise ValueError("早期实测记录与进度不符")
    return run


def run_summary(run):
    config, results = run["config"], run.get("results", [])
    labels = {model["id"]: model.get("name") for model in run.get("snapshots", {}).get("models", [])}
    ids = config.get("model_ids", [])
    return {
        "id": run["id"], "created_at": run["created_at"], "status": run["status"],
        "model_name": "、".join(labels.get(key) or key for key in ids),
        "mode": config.get("mode"), "bank_id": config.get("bank_id", "v1"),
        "recorded": len(results), "planned": run["progress"]["total"],
        "errors": sum(bool(r.get("error") or r.get("metrics", {}).get("error")) for r in results),
        "correct": sum(r.get("metrics", {}).get("answer_correct", r.get("metrics", {}).get("em")) == 1
                       for r in results),
        "label": run.get("live_demo", {}).get("label") or ("自选实验" if config.get("bank_id") else "旧版实验"),
    }


def catalog(root: Path, live_runs):
    """Each published round owns its recorded attempts. Demos have their own scope."""
    oct_data = october(root)
    other = studies(root)
    early = []
    for identity, (name, label) in _EARLY.items():
        early.append({**run_summary(_early_run(root, identity)), "source": "output/" + name, "label": label})
    rounds, comparisons = oct_data["rounds"], other["comparisons"]
    measured = [r for group in rounds for r in group["runs"]]
    records = measured + other["demos"] + early
    archived = {record["id"] for record in records}
    if len(archived) != len(records):
        raise ValueError("发布归档中存在重复的运行编号")
    local = {r["id"]: run_summary(r) for r in live_runs if r["id"] not in archived}
    october_calls = sum(item["calls"] for item in rounds)
    december_calls = sum(item["calls"] for item in comparisons)
    return {
        **oct_data, **other, "early": early,
        "totals": {"studies": len(rounds) + len(comparisons), "matrix_runs": len(measured),
                   "october": october_calls, "december": december_calls,
                   "calls": october_calls + december_calls},
        "local": sorted(local.values(), key=lambda r: r["created_at"], reverse=True),
    }


def read_record(root: Path, identity: str):
    # Only identifiers in the frozen publisher indexes can pick files.
    if identity in _EARLY:
        return _early_run(root, identity)
    if identity in {r["id"] for r in studies(root)["demos"]}:
        return archived_demo(root, identity)
    if not any(r["id"] == identity for stage in october(root)["rounds"] for r in stage["runs"]):
        raise KeyError(identity)
    return archived_run(root, identity)
