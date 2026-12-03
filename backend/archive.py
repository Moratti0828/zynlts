"""Read the sealed October 25 development results without opening a live run."""
import hashlib
import json
from pathlib import Path, PureWindowsPath

EVIDENCE_COMMIT = "d80c5f9b0571f6c61a81cbb989d2d53acfe9e47a"


def response_errors(root: Path) -> dict:
    bundle = root / "output" / "analysis-expansion-20261025"
    manifest = json.loads((bundle / "bundle-manifest.json").read_bytes())
    hashes = {entry["path"]: entry["sha256"] for entry in manifest["outputs"]}

    def read_verified(name):
        raw = (bundle / name).read_bytes()
        if hashlib.sha256(raw).hexdigest() != hashes[name]:
            raise ValueError(f"归档文件校验失败：{name}")
        return json.loads(raw)

    rows = [row for row in read_verified("wrong-cases.json") if "response_error" in row["case_reasons"]]
    counts = manifest["counts"]
    if len(rows) != counts["response_errors"] or len({row["attempt_id"] for row in rows}) != len(rows):
        raise ValueError("逐题错误记录与归档清单不一致")
    metadata = read_verified("metadata.json")
    # The archived producer recorded absolute Windows paths. Use repository paths for links.
    run_paths = {}
    for job in metadata["jobs"]:
        matrix = PureWindowsPath(job["matrix"]).name
        run_id = job["run_id"]
        run_paths[run_id] = f"output/expansion-20261024/{matrix}/runs/{run_id}.json"
    return {
        "archived_at": manifest["created_at"], "evidence_commit": EVIDENCE_COMMIT,
        "grader_version": metadata["versions"]["grader_version"], "counts": counts,
        "runs": {row["run_id"]: run_paths[row["run_id"]] for row in rows}, "cases": rows,
    }
