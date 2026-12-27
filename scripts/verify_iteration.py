"""Count first-parent changes in fixed public intervals, independently of the working tree."""
import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path, PurePosixPath
import subprocess
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.verify_provenance import git

FIRST = "d80c5f9b0571f6c61a81cbb989d2d53acfe9e47a"
REVIEWED = "435971757ea4c573ab1820ad0e0b73cf9ef762c5"
FROZEN = "601262a3c948cbcd6bdb947f87080df51c2d3ddf"
LOCAL = timezone(timedelta(hours=8))
FLAGS = ("--numstat", "--no-renames", "--no-ext-diff", "--no-textconv",
         "--ignore-space-at-eol", "--ignore-blank-lines")
PATHS = ("--", "backend", "frontend", "scripts", "tests")


def category(path):
    name = PurePosixPath(path)
    if (path.startswith("backend/") and name.suffix == ".py" or
            path.startswith("frontend/") and name.suffix in (".js", ".html", ".css")):
        return "app"
    if path.startswith("scripts/") and name.suffix == ".py":
        return "tools"
    if path.startswith("tests/") and name.name.startswith("test_") and name.suffix in (".py", ".js", ".ps1"):
        return "tests"
    return None


def classify(lines):
    grouped = {"app": [], "tools": [], "tests": []}
    for line in lines:
        if not line:
            continue
        added, removed, path = line.split("\t", 2)
        kind = category(path)
        if kind and added != "-" and removed != "-" and int(added) + int(removed) > 0:
            grouped[kind].append(path)
    return {key: sorted(values) for key, values in grouped.items() if values}


def stats(rows):
    app = [r for r in rows if r.get("app")]
    tools = [r for r in rows if not r.get("app") and r.get("tools")]
    tested = [r for r in rows if r.get("tests")]
    return dict(commits=len(rows), implementation=len(app) + len(tools),
                app=len(app), app_with_tests=sum("tests" in r for r in app),
                tools_only=len(tools), tools_only_with_tests=sum("tests" in r for r in tools),
                implementation_with_tests=sum(bool(r.get("tools") or r.get("app")) for r in tested),
                tests_only=sum(not r.get("tools") and not r.get("app") for r in tested),
                outside_scope=sum(not any(r.get(k) for k in ("app", "tools", "tests")) for r in rows),
                commit_dates=dict(sorted(Counter(r["committed_at"][:10] for r in rows).items())))


def changes(base, end):
    # Count all first-parent commits before filtering paths. Fix the endpoints by full object ID.
    span = f"{base}..{end}"
    all_rows = git("log", "--first-parent", "--reverse", "--format=%H %cI", span).decode().splitlines()
    commits = {}
    for line in all_rows:
        oid, stamp = line.split()
        commits[oid] = {"commit": oid, "committed_at": datetime.fromisoformat(stamp).astimezone(LOCAL).isoformat()}
    # Do not classify scripts archived in review/ or evidence/ as project implementations.
    raw = git("log", "--first-parent", "--reverse", "--diff-merges=first-parent",
              "--format=@%H", *FLAGS, span, *PATHS).decode()
    by_commit = {}
    for line in raw.splitlines():
        if line.startswith("@"):
            oid = line[1:]
            by_commit[oid] = []
        elif line:
            by_commit[oid].append(line)
    for oid, lines in by_commit.items():
        commits[oid].update(classify(lines))
    return list(commits.values())


def period(base, end, rows):
    net = git("diff", *FLAGS, base, end, *PATHS).decode().splitlines()
    return {"after": base, "through": end, **stats(rows), "net_paths": classify(net)}


def report(current=False):
    head = git("rev-parse", "--verify", "HEAD").decode().strip()
    chain = git("rev-list", "--first-parent", "--reverse", head).decode().splitlines()
    if chain[0] != FIRST or chain.index(REVIEWED) >= chain.index(FROZEN):
        raise ValueError("Expected the full original first-parent history")
    frozen = changes(FIRST, FROZEN)
    split = chain.index(REVIEWED)
    if [r["commit"] for r in frozen] != chain[1:chain.index(FROZEN) + 1]:
        raise ValueError("Incomplete history")
    result = {"initial_import_excluded": FIRST, "prior_review": REVIEWED, "frozen": FROZEN,
              "to_old_review": period(FIRST, REVIEWED, frozen[:split]),
              "after_old_review": period(REVIEWED, FROZEN, frozen[split:]),
              "since_import": period(FIRST, FROZEN, frozen), "commits": frozen}
    if current:
        later = changes(FROZEN, head)
        result["after_freeze"] = dict(period(FROZEN, head, later), changes=later)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--current", action="store_true", help="Separately include the extra changes through HEAD")
    parser.add_argument("--check", type=Path, help="Check the fixed report even when also displaying the latest changes")
    args = parser.parse_args()
    try:
        data = report(args.current)
        fixed = {k: v for k, v in data.items() if k != "after_freeze"}
        if args.check and args.check.read_text(encoding="utf-8") != json.dumps(fixed, indent=2) + "\n":
            raise ValueError("Report mismatch")
        print(json.dumps(data, indent=2))
    except (ValueError, KeyError, IndexError, OSError, subprocess.CalledProcessError):
        print("Check the fixed report and full Git history through 601262a.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
