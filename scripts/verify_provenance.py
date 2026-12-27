"""Trace archived SHA-256 claims through the original Git blobs. No fetch or checkout."""
import argparse
from collections import defaultdict
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path, PureWindowsPath
import subprocess
from zipfile import BadZipFile, ZipFile
from zlib import error as CompressionError

ROOT = Path(__file__).resolve().parents[1]
CUTOFF = "81d36b441e18eb4e1692519b812b5823b8f12ec7"
OCTOBER = {
    "output/delivery-manifest.json": "recorded_at_asia_shanghai",
    "output/platform-v2-verification-20261013.json": "as_of_client_date",
    "output/delivery-20261020.json": "date",
    "output/delivery-expansion-20261025.json": "client_date",
}
REPORTS = [*OCTOBER, *(f"evidence/{folder}/verification.json" for folder in (
    "course-20261117/verification", "rubric-20261117/verification",
    "selection-diagnostics-20261206", "peer-round2-20261223", "peer-round2-20261223-retest",
    "release-20261227-first", "release-20261227", "recheck-20261227"))]


def git(*args, stdin=b""):
    env = dict(os.environ, GIT_NO_LAZY_FETCH="1", GIT_NO_REPLACE_OBJECTS="1")
    return subprocess.run(["git", *args], input=stdin, cwd=ROOT, env=env, check=True,
                          capture_output=True, timeout=45).stdout


def blobs(ids):
    """Use object IDs, never a working-tree path supplied by a report."""
    ids = sorted(set(ids))
    for start in range(0, len(ids), 16):
        batch = ids[start:start + 16]
        stream = BytesIO(git("cat-file", "--batch", stdin="".join(x + "\n" for x in batch).encode()))
        for name in batch:
            oid, kind, size = stream.readline().decode().split()
            raw = stream.read(int(size))
            if oid != name or kind != "blob" or stream.read(1) != b"\n":
                raise ValueError("Unexpected Git object")
            yield oid, raw


def history():
    """Map first-parent path changes including deletions. Git object order beats wall time."""
    revisions, dates, versions = [], {}, defaultdict(list)
    raw = git("log", "--first-parent", "--reverse", "--raw", "--no-abbrev", "--no-renames",
              "--no-ext-diff", "--format=@%H %cI", CUTOFF)
    for line in raw.decode().splitlines():
        if line.startswith("@"):
            rev, stamp = line[1:].split()
            dates[rev] = stamp
            revisions.append(rev)
        elif line.startswith(":"):
            entry, path = line.split("\t", 1)
            _, mode, _, oid, _ = entry.split()
            versions[path].append((len(revisions) - 1, oid if mode.startswith("100") else None))
    return revisions, dates, versions


def relative(path):
    """The October expansion manifest recorded absolute machine paths."""
    if "\\" in path:
        parts = PureWindowsPath(path).parts
        path = "/".join(parts[parts.index("reading-bench") + 1:])
    if not path or path.startswith("/") or ".." in path.split("/"):
        raise ValueError("Expected a repository path")
    return path


def claims(path, doc):
    if path not in OCTOBER:
        return doc["source_sha256"]
    if "files" in doc:
        entries = doc["files"]
    elif "source_manifests" in doc:
        entries = [*doc["source_manifests"], doc["report"], doc["analysis_bundle"], doc["platform_state"]]
    else:
        entries = [*doc["source_artifacts"], *doc["supporting_artifacts"], doc["report"], doc["analysis_bundle"],
                   {"path": "output/final-platform-state-20261025.json", "sha256": doc["final_platform_state_sha256"]}]
    result = {relative(item["path"]): item["sha256"] for item in entries}
    if len(result) != len(entries):
        raise ValueError("Duplicate manifest path")
    return result


def compare(target, versions, hashes, index, revisions):
    """Only a byte-exact match at this path counts. A match elsewhere is not a full checkout."""
    other, gaps = {}, {}
    for path, expected in target.items():
        changes = versions.get(path, [])
        current = next((oid for i, oid in reversed(changes) if i <= index), None)
        if current and hashes[current] == expected:
            continue
        match = next((i for i, oid in changes if oid and hashes[oid] == expected), None)
        if match is not None:
            other[path] = revisions[match]
        else:
            gaps[path] = "different_bytes" if current else "absent_at_snapshot"
    return {"total": len(target), "exact": len(target) - len(other) - len(gaps),
            "first_exact_elsewhere": other, "unmatched_in_history": gaps}


def audit():
    revisions, dates, versions = history()
    reports = {p: versions[p][0] for p in REPORTS}
    documents = {oid: json.loads(data) for oid, data in blobs(oid for _, oid in reports.values())}
    sources, logs = {}, {}
    for path, (_, oid) in reports.items():
        doc = documents[oid]
        sources[path] = claims(path, doc)
        logs[path] = {str(Path(path).with_name(c["log"]).as_posix()): c["log_sha256"]
                      for c in doc.get("checks", [])}
    paths = {key for group in (sources, logs) for records in group.values() for key in records}
    hashes = {oid: sha256(data).hexdigest() for oid, data in blobs(
        oid for p in paths for _, oid in versions.get(p, []) if oid)}
    rows = []
    for path, (index, oid) in reports.items():
        doc = documents[oid]
        recorded = doc.get("git_head")
        checkout = revisions.index(recorded) if recorded else index
        if checkout > index:
            raise ValueError("Report cites a commit after its introduction")
        checked = compare(sources[path], versions, hashes, checkout, revisions)
        log_checks = compare(logs[path], versions, hashes, index, revisions)
        if log_checks["unmatched_in_history"] or (recorded and checked["exact"] != checked["total"]):
            raise ValueError("Pinned source or receipt mismatch: " + path)
        rows.append({"report": path, "declared_date": doc[OCTOBER.get(path, "executed_at")],
                     "first_commit": revisions[index], "committer_date": dates[revisions[index]],
                     "report_blob": oid, "declared_git_head": recorded,
                     "recorded_status": doc.get("status"), "sources": checked,
                     "logs": log_checks})
    return {"status": "INVENTORIED", "cutoff": CUTOFF, "first_parent_commits": len(revisions),
            "first_commit": revisions[0], "first_committer_date": dates[revisions[0]], "reports": rows,
            "limits": "Same-path byte comparisons only. Dates are declarations, not independent push or run times."}


def archive_report(path, manifest):
    """Read only the 2026-10-11 package in place. Never print names, extract or execute members."""
    def digest(stream):
        h = sha256()
        for chunk in iter(lambda: stream.read(65536), b""):
            h.update(chunk)
        return h.hexdigest()

    with path.open("rb") as stream:
        archive_sha = digest(stream)
        with ZipFile(stream) as pack:
            root = "reading-bench/"
            index = root + "output/delivery-manifest.json"
            expected = {root + r["path"]: r for r in json.loads(manifest)["files"]}
            members = set(pack.namelist())
            if len(members) != len(pack.namelist()):
                raise ValueError("Duplicate archive member")
            if (index not in members or pack.getinfo(index).file_size != len(manifest)
                    or pack.read(index) != manifest):
                raise ValueError("Embedded manifest differs from Git")
            present = members.intersection(expected)
            exact = 0
            for name in present:
                entry = expected[name]
                if pack.getinfo(name).file_size == entry["bytes"]:
                    with pack.open(name) as handle:
                        exact += int(digest(handle) == entry["sha256"])
            extra = len(members - set(expected) - {index})
            return {"archive_sha256": archive_sha, "embedded_manifest_matches_git": True,
                    "listed": len(expected), "matched": exact, "missing": len(expected) - len(present),
                    "different": len(present) - exact, "unlisted": extra,
                    "status": "MATCH" if exact == len(expected) and not extra else "MISMATCH"}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--require-history", action="store_true", help="Fail when full local history is unavailable")
    parser.add_argument("--archive", type=Path, help="Also compare the private October 11 ZIP in place")
    args = parser.parse_args(argv)
    try:
        if not (ROOT / ".git").exists() or git("rev-parse", "--is-shallow-repository").strip() != b"false":
            raise FileNotFoundError
        git("merge-base", "--is-ancestor", CUTOFF, "HEAD")
    except (FileNotFoundError, subprocess.CalledProcessError):
        print(json.dumps({"status": "HISTORY_UNAVAILABLE", "required_ancestor": CUTOFF}))
        return 2 if args.require_history or args.archive else 0
    report = audit()
    status = 0
    if args.archive:
        oid = report["reports"][0]["report_blob"]
        manifest = git("cat-file", "blob", oid)
        try:
            private = archive_report(args.archive, manifest)
        except (BadZipFile, CompressionError, ValueError, OSError, RuntimeError, EOFError):
            private = {"status": "ARCHIVE_UNVERIFIED"}
        report["archive"] = private
        status = 0 if private["status"] == "MATCH" else 1
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return status


if __name__ == "__main__":
    raise SystemExit(main())
