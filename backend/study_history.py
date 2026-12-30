"""Read-only study summaries. Archived results never create live runs."""
from hashlib import sha256
import json
from pathlib import Path

from backend.bank_fields import unique_fields

# The October delivery names four receipts. Each pins the original JSON export.
DEMO_DIR = Path("output/live-demo-20261026")
DELIVERY = "3d9b1b121d0820aaaf7a6ea43fc939776d4b6841926eee538c51ba0238592457"
RECEIPTS = {
    "local-zh": "7921b4ce8360c5975592ab41dfa18b501748c6abcca7148e391df802fa22fa6a",
    "local-en": "e08e89b76e38c9fecdbdf098cbf94297c459587915888c71346e523cc55f2671",
    "server-zh": "c5d9935b98264805d7a4dc6b082a92cdc94fe681d108129172005b617aebf3b1",
    "browser-server": "2a266a6094d5716b116dcc33e6adcd59a47fc367b711ea8fe7d5e4dbf68e4aae",
}


def _verified(path, checksum):
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != checksum:
        raise ValueError(f"历史实验文件校验失败：{path.name}")
    return json.loads(raw, object_pairs_hook=unique_fields)


def _comparison(root, name, protocol):
    folder = Path("evidence") / name
    # The protocol checks every pair's identities, order, grades, hashes and completion.
    try:
        report = protocol.verify(root / folder)
    except (KeyError, TypeError, AttributeError, IndexError) as exc:
        raise ValueError(f"开发对照记录字段不完整：{name}") from exc
    group = report["groups"]["all"]
    if report["formal"] is not False or report["calls"] != 2 * report["pairs"]:
        raise ValueError("开发对照的计数或评分身份不一致")
    return {"id": name, "pairs": report["pairs"], "calls": report["calls"],
            "A": group["A"], "B": group["B"], "source": (folder / "report.json").as_posix()}


def _engineering(root):
    from scripts import verify_exp001

    archive = _verified(root / verify_exp001.ARCHIVE, verify_exp001.PIN)
    checked = verify_exp001.verify(archive)
    medians = checked["archived_median_s"]
    return {"id": archive["experiment"], "cases": checked["cases"],
            "rounds": archive["rounds_planned"], "outputs": checked["checked_values"],
            "baseline_ms": medians["baseline"] * 1000, "candidate_ms": medians["candidate"] * 1000,
            "identical": archive["outputs_identical"], "source": verify_exp001.ARCHIVE}


def _demos(root):
    delivery = _verified(root / DEMO_DIR / "delivery.json", DELIVERY)
    records, summaries, attempts = {}, [], set()
    for job in delivery["jobs"]:
        name, rid = job["environment"], job["run_id"]
        folder = DEMO_DIR / name
        receipt = _verified(root / folder / "verification.json", RECEIPTS[name])
        # The browser receipt uses a mapping, the command-line receipts use lists.
        files = receipt["artifacts"]
        artifacts = files.values() if isinstance(files, dict) else files
        source = folder / f"{rid}.json"
        hashes = [a["sha256"] for a in artifacts if a["path"] == source.name]
        if len(hashes) != 1 or rid in records:
            raise ValueError("现场归档缺少唯一运行记录")
        run = _verified(root / source, hashes[0])
        rows = run["results"]
        calls = len(run["attempts"])
        errors = sum(bool(r["error"] or r["metrics"]["error"]) for r in rows)
        if not (receipt["run_id"] == rid == run["id"]
                and job["status"] == receipt["status"] == run["status"] == "completed"
                and run["formal"] is False and run["protocol"] == "reading-experiment-v2"
                and receipt["progress"] == run["progress"] == {"done": calls, "total": calls}
                and job["attempts"] == receipt["actual_model_call_attempts"] == calls == len(rows)
                and job["response_errors"] == receipt["response_errors"] == errors):
            raise ValueError("现场归档与交付清单不一致")
        for attempt, row in zip(run["attempts"], rows, strict=True):
            if attempt["id"] != row["attempt_id"] or attempt["id"] in attempts:
                raise ValueError("现场归档的调用与作答未一一对应")
            attempts.add(attempt["id"])
        records[rid] = run
        summaries.append({"id": rid, "environment": name, "model_id": rows[0]["model_id"],
                          "model_name": rows[0]["model_name"], "bank_id": run["config"]["bank_id"],
                          "mode": run["config"]["mode"], "created_at": run["created_at"],
                          "calls": calls, "errors": errors, "correct": sum(r["metrics"]["answer_correct"] for r in rows),
                          "source": source.as_posix()})
    if (len(records) != delivery["completed_runs"] or len(attempts) != delivery["real_model_call_attempts"]
            or sum(r["errors"] for r in summaries) != delivery["response_errors"]):
        raise ValueError("现场归档与交付总数不一致")
    return summaries, records


def studies(root: Path) -> dict:
    """Replay existing evidence only. Timing runs and demos have separate counts."""
    from scripts import citation_trial, paired_pilot

    return {"comparisons": [_comparison(root, "dev-pair-01", paired_pilot),
                            _comparison(root, "dev-id-02", citation_trial)],
            "engineering": _engineering(root), "demos": _demos(root)[0]}


def archived_demo(root: Path, run_id: str) -> dict:
    """Only manifest IDs can resolve. Caller input is never interpreted as a filename."""
    if not isinstance(run_id, str):
        raise KeyError(run_id)
    return _demos(root)[1][run_id]
