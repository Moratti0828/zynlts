"""Standalone blind worksheet tests. All replies here are ephemeral test fixtures."""
import copy
import json
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

from scripts import human_review as hr, review_form


class OfflineFormTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name) / "review"
        self.bank = hr.read(review_form.ROOT / "data/annotation/dev-collection40-20261025.json")
        article = self.bank["articles"][0]
        article["questions"] = [copy.deepcopy(next(q for q in article["questions"] if q["kind"] == "unanswerable"))]
        article["questions"][0]["prompt"] = "</script><script>alert(1)</script>"
        article["questions"][0]["missing_information"] = "SECRET_GOLD"
        hr.prepare(self.bank, self.folder, [article["id"]])

    def test_only_empty_blind_sheet_allowed(self):
        valid = hr.read(self.folder / "A.json")
        for change in (lambda f: f.update(answers=[]), lambda f: f.update(independent_human=True),
                       lambda f: f["articles"][0]["items"][0].update(evidence_sets=[]),
                       lambda f: f["articles"][0]["items"][0]["review"].update(reason="prior work"),
                       lambda f: f["articles"][0]["paragraphs"].update(p1={"gold": "x"})):
            sheet = copy.deepcopy(valid)
            change(sheet)
            with self.assertRaises(ValueError):
                review_form.validate(sheet)
        for obj in (self.bank, [valid, valid], hr.read(self.folder / "private-plan.json")):
            with self.assertRaises(ValueError):
                review_form.validate(obj)
        review_form.render(self.folder / "A.json")
        with self.assertRaises(FileExistsError):
            review_form.render(self.folder / "A.json")

    def test_javascript_export_round_trips_without_leaking_or_executing_input(self):
        for slot in "AB":
            page = review_form.render(self.folder / f"{slot}.json").read_text(encoding="utf-8")
            self.assertNotIn("SECRET_GOLD", page)
            self.assertNotIn("<script>alert", page)
            self.assertNotIn("innerHTML", page)
            self.assertIn("default-src 'none'", page)
            payload, js = re.findall(r"<script[^>]*>(.*?)</script>", page, re.S)
            self.assertEqual(json.loads(payload), hr.read(self.folder / f"{slot}.json"))
            subprocess.run(["node", "--check"], input=js, text=True, check=True, timeout=10)
            # Run the real receipt validation and serialization functions without a browser.
            harness = "const document={getElementById:()=>({textContent:" + json.dumps(payload) + "})};\n"
            harness += js.split("$('download').onclick", 1)[0] + """
const assert = require('node:assert/strict');
assert.throws(() => receipt('test',true), /未填完整/);
Object.assign(rows[0].item.review, {dimension:'D6',reason:'synthetic',verdict:'clear',answer:'discard'});
assert.throws(() => receipt('test',false), /本人确认/);
assert.throws(() => receipt('',true), /代号/);
console.log(JSON.stringify(receipt('test_' + sheet.slot,true)));
"""
            stdout = subprocess.run(["node"], input=harness, text=True, capture_output=True,
                                    check=True, timeout=10).stdout
            reply = json.loads(stdout)
            self.assertEqual(reply["articles"][0]["items"][0]["review"]["answer"], "")
            hr.save(self.folder / f"{slot}-reply.json", reply)
        self.assertEqual(hr.check(self.bank, self.folder)["queue"], [])
