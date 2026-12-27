"""Crash/restart tests with a real SQLite database and no external transport.

Only a child created in a fresh temporary directory can reach an abrupt exit.
The mock endpoint keeps its own receipt journal outside the run database.
"""
import copy
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
EXIT = 75


def fixture():
    text = "One. Two."
    article = {"id": "a", "title": "Count", "language": "en", "source_cluster_id": "a",
               "split": "development", "annotation_state": "ai_checked", "published_at": "2025-01-01",
               "paragraphs": [{"id": "a:p1", "text": text}],
               "presented_text_sha256": hashlib.sha256(text.encode()).hexdigest(),
               "questions": [
                   {"id": word, "prompt": f"Which word comes {position}?", "kind": "short",
                    "dimension": "D1", "answers": [word], "evidence_sets": [["a:p1"]]}
                   for word, position in (("One", "first"), ("Two", "second"))]}
    return {"schema_version": "reading-bank-v2", "bank_version": "fixture", "articles": [article]}


def worker(phase):
    state = Path(os.environ["READING_BENCH_DATA_DIR"])
    if state.parent != Path.cwd() or not (state.parent / "recovery.fixture").is_file():
        raise RuntimeError("Worker requires a private test directory")
    sys.path.insert(0, str(ROOT))
    from backend import experiment_v2 as runner, server

    model = dict(id="m", name="Fake", model="fixture", provider="ollama", digest="test",
                 available=True, temporal_verified=True, release_date="2024-01-01", base_url="mock://only")
    server.model_status = lambda value: value
    runner.banks = lambda bridge: {"fixture": fixture()}
    runner.prepare_budget = lambda *a: dict(allowed=True, input_tokens=80, exact=False)
    write = server.put

    def commit(kind, identity, run):
        write(kind, identity, run)
        # Exit after the real SQLite transaction closed and before the next task.
        if kind == "run" and run["status"] == "running":
            if (phase, len(run["results"])) in {("after_first", 1), ("after_last", 2)}:
                os._exit(EXIT)

    def simulated_transport(url, payload, timeout):
        if phase == "before_send":
            os._exit(EXIT)
        run, = server.all_objects("run")
        attempt = run["attempts"][-1]
        word = "One" if "first?" in payload["messages"][-1]["content"] else "Two"
        with (state / "receipts.jsonl").open("a", encoding="utf-8") as journal:
            journal.write(json.dumps([run["id"], attempt["id"], word]) + "\n")
        if phase == "after_receive":
            os._exit(EXIT)
        answer = dict(answer=word, unit="", evidence_ids=["a:p1"], abstain=False, confidence=1.0)
        return {"message": {"content": json.dumps(answer)}}

    server.put = commit
    server.request_json = simulated_transport
    server.seed()
    if phase == "seed_only":
        return
    if phase == "restart":
        run, = server.all_objects("run")
        if run["status"] == "interrupted":
            runner.resume_run(run["id"], server)
    else:
        server.put("model", "m", model)
        runner.create_run(dict(bank_id="fixture", allow_draft=True, model_ids=["m"],
                               strict_budget=False, bootstrap_repetitions=0), server)
    server.QUEUE.shutdown(wait=True)
    run, = server.all_objects("run")
    (state / "export.json").write_bytes(runner.export_run(run, "json")[0])


class ProcessRecovery(unittest.TestCase):
    def child(self, directory, phase, code):
        env = dict(os.environ, READING_BENCH_DATA_DIR=str(directory / "db"))
        completed = subprocess.run([sys.executable, "-I", "-B", "-S", str(Path(__file__).resolve()), "--worker", phase],
                                   cwd=directory, env=env, capture_output=True, timeout=20)
        self.assertEqual(completed.returncode, code, completed.stderr.decode(errors="replace"))

    def scenario(self, phase, saved, received):
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp).resolve()
            (directory / "recovery.fixture").touch()
            db = directory / "db"
            self.child(directory, phase, EXIT)
            connection = sqlite3.connect(db / "bench.sqlite3")
            try:
                (raw,), = connection.execute("SELECT value FROM objects WHERE kind='run'")
            finally:
                connection.close()
            prior = json.loads(raw)
            self.assertEqual((prior["status"], len(prior["results"])), ("running", saved))
            self.assertEqual(prior["evaluation"]["summaries"]["m"]["en"]["planned_questions"], 2)
            self.child(directory, "restart", 0)
            final = json.loads((db / "export.json").read_bytes())
            receipts = [json.loads(line) for line in (db / "receipts.jsonl").read_bytes().splitlines()]

        for name in ("id", "config", "snapshots", "plan", "selection"):
            self.assertEqual(prior[name], final[name], name)
        self.assertEqual(final["status"], "completed")
        self.assertEqual(final["results"][:saved], prior["results"])
        self.assertEqual(final["progress"], {"done": 2, "total": 2})
        self.assertEqual([row["question_id"] for row in final["results"]], ["One", "Two"])
        self.assertEqual([row["answer_correct"] for row in final["evaluation"]["rows"]], [1, 1])
        self.assertEqual(final["evaluation"]["summaries"]["m"]["en"]["planned_questions"], 2)
        self.assertEqual([r[2] for r in receipts], received)
        attempts = final["attempts"]
        self.assertEqual(len({a["id"] for a in attempts}), len(attempts))
        expected_receipts = attempts[1:] if phase == "before_send" else attempts
        self.assertEqual(receipts, [[final["id"], a["id"], a["question_id"]] for a in expected_receipts])
        self.assertEqual([a["id"] for a in attempts if a["status"] == "recorded_response"],
                         [r["attempt_id"] for r in final["results"]])
        unknown = int(saved == 0)
        self.assertEqual(len(attempts), 2 + unknown)
        if unknown:
            self.assertEqual(attempts[0]["status"], "unknown_outcome_after_interrupt")
            self.assertEqual(attempts[0]["id"], prior["attempts"][0]["id"])
            self.assertEqual(attempts[0]["prompt_sha256"], attempts[1]["prompt_sha256"])
        if saved == 2:
            self.assertTrue(final["finalized_after_restart"])
            self.assertNotIn("resume_events", final)
        else:
            event, = final["resume_events"]
            self.assertEqual((event["already_completed"], event["unknown_inflight_attempts"]), (saved, unknown))
        print(json.dumps(dict(recovery=phase, saved=saved, mock_receipts=received, attempts=len(attempts),
                              unknown=unknown, planned=2, scored=2, real_model_calls=0)))

    def test_before_request_after_intent_commit(self):
        self.scenario("before_send", 0, ["One", "Two"])

    def test_received_but_not_saved(self):
        self.scenario("after_receive", 0, ["One", "One", "Two"])

    def test_committed_first_row_is_skipped(self):
        self.scenario("after_first", 1, ["One", "Two"])

    def test_committed_last_row_needs_only_finalization(self):
        self.scenario("after_last", 2, ["One", "Two"])

    def test_bad_snapshots_do_not_block_other_runs_or_change_terminal_policy(self):
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp).resolve()
            (directory / "recovery.fixture").touch()
            self.child(directory, "after_last", EXIT)
            db = directory / "db" / "bench.sqlite3"
            connection = sqlite3.connect(db)
            try:
                (raw,), = connection.execute("SELECT value FROM objects WHERE kind='run'")
                original = json.loads(raw)
                for issue in ("cancel", "all_failed", "stale", "changed", "duplicate", "attempt"):
                    run = copy.deepcopy(original)
                    run["id"] = issue
                    if issue == "cancel":
                        run["cancel_requested"] = True
                    elif issue == "all_failed":
                        for row, attempt in zip(run["results"], run["attempts"]):
                            row.update(error="offline fixture", response=None)
                            attempt.update(status="recorded_error")
                    elif issue == "stale":
                        run["config"]["prompt_version"] = "another version"
                    elif issue == "changed":
                        run["snapshots"]["bank"]["bank_version"] = "changed"
                    elif issue == "duplicate":
                        run["results"][1] = run["results"][0]
                    else:
                        run["attempts"][0]["id"] = "unrelated"
                    connection.execute("INSERT INTO objects VALUES('run',?,?)", (issue, json.dumps(run)))
                connection.commit()
            finally:
                connection.close()
            self.child(directory, "seed_only", 0)
            connection = sqlite3.connect(db)
            try:
                runs = {k: json.loads(v) for k, v in connection.execute("SELECT id,value FROM objects WHERE kind='run'")}
            finally:
                connection.close()
            self.assertEqual(runs[original["id"]]["status"], "completed")
            self.assertEqual(runs["cancel"]["status"], "cancelled")
            self.assertEqual(runs["all_failed"]["status"], "failed")
            for issue in ("stale", "changed", "duplicate", "attempt"):
                self.assertEqual(runs[issue]["status"], "interrupted")
                self.assertNotIn("finalized_after_restart", runs[issue])


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--worker":
        worker(sys.argv[2])
    else:
        unittest.main()
