"""Synthetic returns only. These tests never claim any real review took place."""
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest

from scripts import human_review as hr, prepare_adjudication as adj, review_coverage as audit


class AdjudicationTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.directory = Path(folder.name) / "batch"
        self.path = self.directory / "adjudication.json"
        self.bank = {"schema_version": "reading-bank-v2", "formal": False, "articles": []}
        for aid in ("left", "right"):
            self.bank["articles"].append({
                "id": aid, "language": "en", "source_cluster_id": aid, "annotation_state": "ai_checked",
                "paragraphs": [{"id": aid + ":p7", "text": "North"}, {"id": aid + ":p9", "text": "South"}],
                "presented_text_sha256": hashlib.sha256(b"North\n\nSouth").hexdigest(),
                "questions": [
                    {"id": "q1", "dimension": "D1", "kind": "short", "prompt": "First? Give only its name.",
                     "answers": ["North"], "evidence_sets": [[aid + ":p7"]]},
                    {"id": "q2", "dimension": "D6", "kind": "unanswerable", "prompt": "Speed?",
                     "missing_information": "Speed not stated", "evidence_sets": []}]})
        self.source = Path(folder.name) / "bank.json"
        hr.save(self.source, self.bank)
        hr.prepare(self.bank, self.directory)

    def reply(self, slot, other=None):
        form = hr.read((other or self.directory) / f"{slot}.json")
        form.update(reviewer_id="TEST_" + slot, independent_human=True,
                    reviewed_at=datetime.now(timezone.utc).isoformat())
        for index, a in enumerate(form["articles"]):
            for item in a["items"]:
                decision = item["review"]
                decision.update(dimension="D6", verdict="clear", reason="synthetic " + slot)
                if item["prompt"] == "First?":
                    decision.update(dimension="D1", answer="North", evidence_ids=["p1"])
                    if slot == "B" and index == 1:
                        decision.update(answer="South", verdict="revise", evidence_ids=["p2"])
        hr.save(self.directory / f"{slot}-reply.json", form)

    def filled(self, identical=False):
        self.reply("A")
        self.reply("B")
        if identical:
            path = self.directory / "B-reply.json"
            reply = hr.read(path)
            for article in reply["articles"]:
                for item in article["items"]:
                    review = item["review"]
                    review["reason"] = "synthetic A"
                    if item["prompt"] == "First?":
                        review.update(answer="North", verdict="clear", evidence_ids=["p1"])
            path.write_text(json.dumps(reply))
        adj.prepare(self.bank, self.directory, self.path)
        form = hr.read(self.path)
        form["declaration"].update(adjudicator_id="TEST_C", personally_reviewed=True,
                                   decided_at=datetime.now(timezone.utc).isoformat())
        for group in form["articles"]:
            for item in group["items"]:
                item["decision"].update(action="keep", reason="synthetic basis",
                                        evidence_ids=["p1"] if item["question_id"] == "q1" else [])
        return form

    def check(self, value):
        self.path.write_text(json.dumps(value), encoding="utf-8")
        return adj.check(self.bank, self.directory, self.path)

    def test_comparison_matches_article_and_item_not_random_display_order(self):
        form = self.filled()
        self.assertRaises(FileExistsError, adj.prepare, self.bank, self.directory, self.path)
        blank = hr.read(self.path)
        self.assertIs(blank["declaration"]["personally_reviewed"], False)
        self.assertEqual(blank["articles"][0]["items"][0]["decision"]["action"], "")
        self.assertRaises(ValueError, adj.check, self.bank, self.directory, self.path)
        self.assertFalse(form["articles"][0]["items"][0]["issues"])
        row = form["articles"][1]["items"][0]
        self.assertEqual(row["prompt"], "First?")
        self.assertEqual(row["draft"]["evidence_sets"], [["p1"]])
        self.assertEqual(row["reviews"]["A"]["answer"], "North")
        self.assertEqual(row["reviews"]["B"]["reason"], "synthetic B")
        self.assertEqual(row["reviews"]["B"]["evidence_ids"], ["p2"])
        self.assertEqual(form["articles"][1]["paragraphs"]["p2"]["id"], "right:p9")
        self.assertEqual(row["issues"], {"B": ["revise", "answer", "evidence"]})
        result = self.check(form)
        self.assertEqual(result["decisions"], {"keep": 4, "revise": 0, "exclude": 0})
        self.assertFalse(result["identity_verified"])
        self.assertFalse(result["formal"])
        self.assertEqual(self.bank, hr.read(self.source))

    def test_no_disclosure_before_matching_returns(self):
        self.reply("A")
        self.assertRaises(FileNotFoundError, adj.prepare, self.bank, self.directory, self.path)
        other = self.directory / "other"
        hr.prepare(self.bank, other)
        self.reply("B", other)
        self.assertRaises(ValueError, adj.prepare, self.bank, self.directory, self.path)
        path = self.directory / "B-reply.json"
        path.unlink()
        self.reply("B")
        reply = hr.read(path)
        reply["reviewer_id"] = "test_a"
        path.write_text(json.dumps(reply))
        self.assertRaises(ValueError, adj.prepare, self.bank, self.directory, self.path)
        self.assertFalse(self.path.exists())

    def test_changed_reply_or_edited_packet_fails_even_if_decisions_look_valid(self):
        form = self.filled()
        for edit in (lambda f: f["articles"].reverse(),
                     lambda f: f["articles"][1]["items"].pop(),
                     lambda f: f.update(formal=True),
                     lambda f: f["articles"][1]["items"][0]["reviews"]["A"].update(reason="edited"),
                     lambda f: f["articles"][1]["items"][0]["draft"].update(answers=["South"])):
            modified = json.loads(json.dumps(form))
            edit(modified)
            self.assertRaises(ValueError, self.check, modified)
        path = self.directory / "A-reply.json"
        reply = hr.read(path)
        reply["articles"][0]["items"][0]["review"]["reason"] = "correction"
        path.write_text(json.dumps(reply))
        self.assertRaises(ValueError, self.check, form)

    def test_incomplete_or_inconsistent_decisions(self):
        form = self.filled()
        for field, value in (("action", ""), ("action", "automatic"), ("reason", " "),
                             ("evidence_ids", []), ("evidence_ids", ["p2"]), ("evidence_ids", ["p1", "p1"])):
            with self.subTest(field=field, value=value):
                edited = json.loads(json.dumps(form))
                edited["articles"][1]["items"][0]["decision"][field] = value
                self.assertRaises(ValueError, self.check, edited)
        form["articles"][0]["items"][1]["decision"]["evidence_ids"] = ["p1"]
        with self.assertRaisesRegex(adj.DecisionIssue, "第 1 篇第 2 题"):
            self.check(form)

    def test_personal_declaration_date_and_identifier_checked(self):
        form = self.filled()
        for change in (dict(adjudicator_id="test_A"), dict(adjudicator_id=""), dict(personally_reviewed=1),
                       dict(decided_at="2000-01-01T00:00:00Z"), dict(decided_at="2099-01-01T00:00:00Z"),
                       dict(decided_at="2026-01-01T00:00:00"), dict(role="approved")):
            with self.subTest(change=change):
                self.assertRaises(ValueError, self.check, dict(form, declaration={**form["declaration"], **change}))

    def test_cli_preserves_originals_and_keeps_content_out_of_stdout(self):
        form = self.filled()
        form["articles"][0]["items"][0]["decision"].update(action="exclude")
        form["articles"][1]["items"][1]["decision"].update(action="revise")
        self.assertEqual(self.check(form)["status"], "NEW_VERSION_NEEDED")
        args = ["check", str(self.source), str(self.directory)]
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(adj.main(args), 1)
        self.assertNotIn("North", out.getvalue())
        self.assertNotIn("TEST", out.getvalue())
        self.assertEqual(json.loads(out.getvalue())["decisions"]["keep"], 2)
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as exc:
            adj.main(args + ["--file", "../outside.json"])
        self.assertEqual(exc.exception.code, 2)

    def test_coverage_validates_one_return_and_detects_stale_or_duplicate_batches(self):
        empty = audit.coverage(self.bank, [self.directory])
        self.assertEqual(empty["summary"]["questions_by_stage"]["no_returns"], 4)
        self.reply("B")
        replies = audit.coverage(self.bank, [self.directory])
        self.assertEqual(replies["summary"]["questions_by_stage"]["one_return"], 4)
        self.assertNotIn("issues", json.dumps(replies))
        path = self.directory / "B-reply.json"
        raw = path.read_bytes()
        changed = hr.read(path)
        changed["articles"][0]["items"].pop()
        path.write_text(json.dumps(changed))
        with self.assertRaises(ValueError):
            audit.coverage(self.bank, [self.directory])
        path.write_bytes(raw)
        self.reply("A")
        paired = audit.coverage(self.bank, [self.directory])
        self.assertEqual(paired["summary"]["questions_by_stage"]["awaiting_adjudication"], 4)
        self.assertEqual(paired["summary"]["flagged_on_intake"], 1)
        with self.assertRaisesRegex(ValueError, "Overlapping"):
            audit.coverage(self.bank, [self.directory, self.directory])
        self.bank["articles"][0]["questions"][0]["answers"].append("changed")
        with self.assertRaisesRegex(ValueError, "mismatch"):
            audit.coverage(self.bank, [self.directory])

    def test_partial_assignments_combine_by_article_without_promoting_the_bank(self):
        folders = []
        for aid in ("left", "right"):
            self.directory = self.source.parent / aid
            self.path = self.directory / "adjudication.json"
            hr.prepare(self.bank, self.directory, [aid])
            form = self.filled()
            hr.save(self.directory / "adjudication-final.json", form)
            folders.append(self.directory)
        single = audit.coverage(self.bank, folders[:1])["summary"]
        self.assertEqual(single["status"], "INCOMPLETE")
        self.assertEqual(single["questions_by_stage"]["unassigned"], 2)
        self.assertEqual(single["questions_by_stage"]["keep"], 2)
        coverage = audit.coverage(self.bank, folders)
        self.assertEqual(coverage["summary"]["status"], "DECISION_FIELDS_COMPLETE")
        self.assertFalse(coverage["summary"]["formal"])
        self.assertFalse(coverage["summary"]["identity_verified"])
        self.assertEqual(coverage["batches"][1]["adjudication_sha256"], hr.digest(form))
        self.assertEqual(coverage["questions"][2]["batch"], form["batch"])
        self.assertEqual(coverage["questions"][2]["question_id"], "q1")
        self.assertNotIn("North", json.dumps(coverage))
        self.assertNotIn("TEST_A", json.dumps(coverage))
        self.assertEqual(hr.read(self.source), self.bank)
        final = self.directory / "adjudication-final.json"
        form["articles"][0]["items"][0]["decision"]["action"] = "revise"
        final.write_text(json.dumps(form))
        changed = audit.coverage(self.bank, folders)
        self.assertEqual(changed["summary"]["status"], "NEW_VERSION_NEEDED")
        self.assertEqual(changed["summary"]["questions_by_stage"]["revise"], 1)
        self.assertNotEqual(coverage["batches"][1]["adjudication_sha256"],
                            changed["batches"][1]["adjudication_sha256"])
        final.write_bytes((folders[0] / final.name).read_bytes())
        with self.assertRaises(ValueError):
            audit.coverage(self.bank, folders)

    def test_coverage_report_never_leaks_worksheet_contents_or_replaces_old_file(self):
        report = self.directory / "ledger.json"
        args = [str(self.source), str(self.directory), "--report", str(report)]
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(audit.main(args), 1)
        self.assertEqual(json.loads(out.getvalue()), hr.read(report)["summary"])
        self.assertNotIn("left", out.getvalue())
        original = report.read_bytes()
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as exc:
            audit.main(args)
        self.assertEqual(exc.exception.code, 2)
        self.assertEqual(original, report.read_bytes())
        (self.directory / "B.json").write_bytes((self.directory / "A.json").read_bytes())
        with self.assertRaisesRegex(ValueError, "Original worksheet"):
            audit.coverage(self.bank, [self.directory])

    def test_all_matching_reasons_require_followup_even_with_all_keep(self):
        form = self.filled(identical=True)
        hr.save(self.directory / "adjudication-final.json", form)
        result = audit.coverage(self.bank, [self.directory])["summary"]
        self.assertEqual(result["questions_by_stage"]["keep"], 4)
        self.assertEqual(result["status"], "INDEPENDENCE_CHECK_NEEDED")
        self.assertEqual(result["warning_questions"], 4)
        self.assertFalse(result["identity_verified"])
