"""Join October public deployment records and optionally check six original TARs in place."""
import argparse
import ast
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tarfile
import zlib
from zipfile import BadZipFile, ZipFile

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.verify_provenance import archive_report, git

FIRST = "d80c5f9b0571f6c61a81cbb989d2d53acfe9e47a"
DEPLOY = "output/server-v2-deployment-20261013.json"
DEMO = "output/live-demo-20261026/delivery.json"
CORE = ("backend/server.py", "frontend/app.js", "frontend/styles.css", "frontend/index.html")
MAX_BYTES = 100 * 1024 * 1024


def require(ok):
    if not ok:
        raise ValueError("Evidence mismatch")


def unique(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs))
    return result


def index(rows):
    return unique([(r["path"], r["sha256"]) for r in rows])


def digest(data):
    return sha256(data).hexdigest()


def blob(path):
    return git("cat-file", "blob", FIRST + ":" + path)


def load(path):
    return json.loads(blob(path), object_pairs_hook=unique)


def post_paths(raw):
    """Find only three known path equality checks in do_POST. Never import historical code."""
    selected = ("/api/runs", "/api/v2/runs", "/api/demo/runs")
    values = {node.comparators[0].value
              for fn in ast.walk(ast.parse(raw)) if isinstance(fn, ast.FunctionDef) and fn.name == "do_POST"
              for node in ast.walk(fn) if isinstance(node, ast.Compare) and len(node.ops) == 1
              and isinstance(node.ops[0], ast.Eq) and isinstance(node.left, ast.Name)
              and isinstance(node.comparators[0], ast.Constant)}
    return [p for p in selected if p in values]


def check_tar(path, expected, records, pin):
    """Read only a fixed member set. No extraction to disk or reporting of member names."""
    require(expected and not set(expected).intersection(records))
    seen = set()
    total = 0
    routes = {}
    with path.open("rb") as f:
        require(0 < f.seek(0, 2) <= MAX_BYTES)
        f.seek(0)
        checksum = digest(f.read())
        if pin is not None:
            require(checksum == pin)
        f.seek(0)
        with tarfile.open(fileobj=f, mode="r:gz") as bundle:
            for member in bundle:
                name = member.name
                total += member.size
                require(name not in seen and member.isfile() and not member.issparse())
                require(0 <= member.size <= 10 * 1024 * 1024 and total <= MAX_BYTES)
                require(name in expected or name in records)
                with bundle.extractfile(member) as src:
                    raw = src.read()
                require(len(raw) == member.size)
                if name in expected:
                    require(digest(raw) == expected[name])
                    if name == "backend/server.py":
                        routes["post_paths"] = post_paths(raw)
                else:
                    # The archive's own manifest can use different indentation from the Git copy.
                    parsed = json.loads(raw, object_pairs_hook=unique)
                    require(json.dumps(parsed, sort_keys=True) == json.dumps(records[name], sort_keys=True))
                seen.add(name)
    require(seen == set(expected).union(records))
    return dict(archive_sha256=checksum, pinned_by_public_record=pin is not None,
                file_digests_verified=len(expected), embedded_records_verified=len(records), **routes)


def history(directory=None, original=None):
    git("merge-base", "--is-ancestor", FIRST, "HEAD")
    october11 = index(load("output/delivery-manifest.json")["files"])
    acceptance = index(load("output/platform-v2-verification-20261013.json")["files"])
    deployment = load(DEPLOY)
    payload = load("output/server-v2-payload-20261013.tar.manifest.json")
    corpus = load("output/server-v2-corpus-20261013.tar.manifest.json")
    require(deployment["manifest"] == payload and deployment["corpus_sync"]["manifest"] == corpus)
    platform = {k: v["sha256"] for k, v in payload["files"].items()}
    materials = {k: v["sha256"] for k, v in corpus["files"].items()}
    require(acceptance[DEPLOY] == digest(blob(DEPLOY)))
    final = deployment["final_metadata_sync"]["files_sha256"]
    spec = "data/benchmark-spec-v2.json"
    require(platform[spec] != final[spec] == acceptance[spec])
    for mapping in (platform | final, materials):
        require(all(mapping[k] == acceptance[k] for k in mapping.keys() & acceptance.keys()))
    # A report in the original Git commit can identify an older blob without containing it.
    gaps = {p for p, h in acceptance.items() if digest(blob(p)) != h}
    require(len(acceptance) == 16 and len(gaps) == 5 and gaps <= platform.keys())
    update = deployment["post_corpus_report_sync"]
    docs = deployment["document_sync"]["files_sha256"]
    require(update["remote_sha256_verified"] is True and acceptance[update["path"]] == update["sha256"])
    require(docs[update["path"]] != update["sha256"])

    matrix = load("output/delivery-20261020.json")
    expansion = load("output/delivery-expansion-20261025.json")
    sync = load("output/delivery-sync-manifest-20261025.json")
    sync_files = index(sync["files"])
    require(sync_files["output/delivery-expansion-20261025.json"] ==
            digest(blob("output/delivery-expansion-20261025.json")))
    require(matrix["total_attempts"] == expansion["old_round_calls"])
    require(matrix["total_attempts"] + expansion["expansion_counts"]["attempts"] ==
            expansion["combined_two_round_calls"])
    demo = load(DEMO)
    server = demo["server_deployment"]
    shipped = index(demo["source_files"] + demo["artifacts"])
    deployed = server["deployed_files"]
    require(all(shipped[k] == v for k, v in deployed.items()))
    tracks = {p: [october11[p], platform[p], deployed[p], digest(blob(p))] for p in CORE}
    require(all(row[-1] == row[-2] for row in tracks.values()))

    runs = []
    for key in ("initial_full_passage_acceptance", "acceptance_run"):
        item = deployment[key]
        result, = item["results"]
        runs.append(dict(id=item["id"], bank=item["config"]["bank_id"], status=item["status"],
                         planned_input=result["budget"]["input_tokens"], seconds=result["latency_s"],
                         formal=item["formal"], error=bool(result["error"])))
    report = dict(first_git_commit=FIRST, snapshot_order=["Oct11", "Oct13", "Oct26", "Nov17"],
                  snapshot_sha256=tracks, october13_runs=runs,
                  october13=dict(items=len(acceptance), same_bytes_at_first_commit=len(acceptance)-len(gaps),
                                 git_gaps_linked_to_manifest=sorted(gaps),
                                 metadata_changes={spec: [platform[spec], final[spec]],
                                                   update["path"]: [docs[update["path"]], update["sha256"]]}),
                  october20_and_25_attempts=[matrix["total_attempts"], expansion["expansion_counts"]["attempts"]],
                  demo_deployed_files=len(deployed), six_tar_files_checked=False)
    if original is not None:
        manifest = blob("output/delivery-manifest.json")
        checked = archive_report(original, manifest)
        require(checked["status"] == "MATCH")
        with ZipFile(original) as archive:
            name = "reading-bench/backend/server.py"
            require(archive.getinfo(name).file_size < 1024 * 1024)
            server_bytes = archive.read(name)
        require(digest(server_bytes) == october11["backend/server.py"])
        report["october11_zip"] = dict(checked, post_paths=post_paths(server_bytes))
    if directory is not None:
        stage = "runtime/deployments/20261026/staged/"
        helper = "scripts/deploy_live_demo_20261026.py"
        staged = {stage + k: v for k, v in deployed.items()}
        staged[helper] = shipped[helper]
        receipts = {DEMO: demo, "runtime/deployments/20261026/deployment-server.json": server}
        receipts26 = blob("output/live-demo-delivery-20261026.sha256").decode().split()[0]
        bundles = {
            "server-v2-payload-20261013": (platform, {"deployment-manifest.json": payload},
                                            deployment["archive_sha256"]),
            "server-v2-corpus-20261013": (materials, {"corpus-sync-manifest.json": corpus},
                                           deployment["corpus_sync"]["archive_sha256"]),
            "server-v2-docs-20261013": (docs, {"document-manifest.json": docs}, None),
            "delivery-sync-20261025": (sync_files, {}, sync["archive_sha256"]),
            "live-demo-deploy-20261026": (staged, {stage + "manifest.json": deployed}, None),
            "live-demo-delivery-20261026": (shipped, receipts, receipts26),
        }
        report["archives"] = {name: check_tar(directory / (name + ".tar.gz"), *spec)
                              for name, spec in bundles.items()}
        report["six_tar_files_checked"] = True
        report["october13"]["bytes_verified_across_git_and_payload"] = len(acceptance)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archives", type=Path, help="Optional private directory of original TAR files")
    parser.add_argument("--zip", type=Path, help="Optional private October 11 ZIP")
    args = parser.parse_args()
    try:
        print(json.dumps(history(args.archives, args.zip), indent=2))
    except (subprocess.CalledProcessError, ValueError, KeyError, TypeError, IndexError, EOFError,
            OSError, tarfile.TarError, zlib.error, BadZipFile, RuntimeError, SyntaxError):
        print("Cannot reconcile evidence. Check Git history and any supplied archives.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
