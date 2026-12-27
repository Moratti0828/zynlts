"""No production review records are read or written."""
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import tempfile
import unittest

from scripts import human_review as hr, review_round as rr


class ReviewRoundTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "session"
        self.pilot = Path(tmp.name) / "pilot"
        data = hr.read(rr.review_form.ROOT / "data/annotation/dev-collection40-20261025.json")
        articles = [a for lang in ("en","zh") for a in [x for x in data["articles"] if x["language"] == lang][:2]]
        for a in articles:
            a["questions"] = [next(q for q in a["questions"] if q["kind"] == "unanswerable")]
            a["questions"][0]["missing_information"] = "PRIVATE_REASON"
        self.bank = {**data, "articles": articles}
        hr.prepare(self.bank, self.pilot, [articles[1]["id"], articles[-1]["id"]])

    def reply(self, folder, slot, code):
        reply = hr.read(folder / (slot+".json"))
        reply.update(reviewer_id=code, reviewed_at=datetime.now(timezone.utc).isoformat(), independent_human=True)
        for a in reply["articles"]:
            for item in a["items"]:
                item["review"].update(dimension="D6", verdict="clear", reason="temporary test fixture")
        return reply

    def test_pages_are_isolated_and_the_existing_assignment_is_preserved(self):
        summary = rr.prepare(self.bank, self.root, self.pilot)
        self.assertEqual(summary["questions_by_stage"]["no_returns"], 4)
        self.assertFalse(summary["formal"])
        first, second = rr.folders(self.bank, self.root)
        for slot in "AB":
            self.assertEqual((first / (slot+".json")).read_bytes(), (self.pilot / (slot+".json")).read_bytes())
            self.assertEqual(len(list((self.root/slot).iterdir())), 2)
            for folder in (first, second):
                html = (self.root / slot / f"{folder.name}-{slot}.html").read_text()
                self.assertNotIn("PRIVATE_REASON", html)
                self.assertIn("sheet.batch.slice(0,12)", html)
                payload = re.findall(r"<script[^>]*>(.*?)</script>", html, re.S)[0]
                self.assertEqual(json.loads(payload), hr.read(folder/(slot+".json")))
        with self.assertRaises(FileExistsError):
            rr.prepare(self.bank, self.root)
        with self.assertRaises(ValueError):
            rr.folders(dict(self.bank, bank_version="later"), self.root)

    def test_wrong_filename_does_not_misroute_or_replace_returns(self):
        rr.prepare(self.bank, self.root)
        first, second = rr.folders(self.bank, self.root)
        p = self.root / "01-A-reply.json"
        def submit(reply):
            p.write_text(json.dumps(reply))
            return rr.receive(self.bank, self.root, p)
        with self.assertRaises(ValueError):
            submit(hr.read(second/"A.json"))
        with self.assertRaises(ValueError):
            submit(dict(self.reply(second,"B","demo"), batch="unrelated"))
        self.assertEqual(submit(self.reply(second,"B","demo"))["batch_number"],"02")
        self.assertFalse((first / "A-reply.json").exists())
        saved = (second / "B-reply.json").read_bytes()
        self.assertEqual(saved,p.read_bytes())
        with self.assertRaises(FileExistsError):
            submit(self.reply(second,"B","other"))
        with self.assertRaises(ValueError):
            submit(self.reply(second,"A","DEMO"))
        self.assertFalse((second/"A-reply.json").exists())
        self.assertEqual((second/"B-reply.json").read_bytes(),saved)
        submit(self.reply(second,"A","different"))
        stats = rr.audit.coverage(self.bank,[first,second])["summary"]
        self.assertEqual(stats["questions_by_stage"]["awaiting_adjudication"],2)
        self.assertEqual(stats["questions_by_stage"]["no_returns"],2)
        self.assertEqual(stats["questions_by_stage"]["keep"],0)

    def test_no_unbalanced_or_used_pilot_rebatching(self):
        with self.assertRaises(ValueError):
            rr.prepare({**self.bank,"articles":self.bank["articles"][1:]}, self.root)
        hr.save(self.pilot/"B-reply.json", self.reply(self.pilot,"B","demo"))
        with self.assertRaises(ValueError):
            rr.prepare(self.bank,self.root,self.pilot)
        self.assertFalse(self.root.exists())
