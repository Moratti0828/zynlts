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

    def test_draft_round_trip_with_real_handlers_and_invalid_file_rollback(self):
        # Exercise the shipped click/file handlers and rendering in Node, offline.
        demo = self.folder / "trial"
        article = self.bank["articles"][1]
        hr.prepare(self.bank, demo, [article["id"]])
        page = review_form.render(demo / "A.json").read_text(encoding="utf-8")
        payload, js = re.findall(r"<script[^>]*>(.*?)</script>", page, re.S)
        harness = """
const assert = require('node:assert/strict');
const nodes = new Map();
function node(tag) {
  return {tag,children:[],options:[],dataset:{},value:'',checked:false,
    replaceChildren(...items){this.children = items},
    append(...items){this.children.push(...items)},
    get childElementCount(){return this.children.length},
    querySelectorAll(){return this.children.flatMap(n => n.children || []).filter(n => n.checked)},
    add(option){this.options.push(option)}, click(){this.clicked = true}};
}
const document = {createElement:node,getElementById(id){
  if (!nodes.has(id)) nodes.set(id,node(id));
  return nodes.get(id);
}};
function Option(){}
let allow = true, saved;
const window = {addEventListener(){},confirm(){return allow}};
const URL = {createObjectURL(file){saved = file;return 'blob:fixture'},revokeObjectURL(){}};
const setTimeout = fn => fn();
document.getElementById('payload').textContent = """ + json.dumps(payload) + ";\n"
        harness += js + """
(async () => {
  $('dimension').value = 'D1';
  $('answer').value = 'Partial answer';
  $('evidence').children[2].children[0].checked = true;
  $('reason').oninput();
  $('next').onclick();
  $('dimension').value = 'D6';
  $('answer').value = 'HIDDEN_ANSWER';
  $('reason').value = 'Draft note';
  $('verdict').value = 'revise';
  $('dimension').oninput();
  $('reviewer').value = 'TEST_Reviewer';
  $('declared').checked = true;
  $('save-draft').onclick();
  const serialized = await saved.text();
  assert(!serialized.includes('TEST_Reviewer') && !serialized.includes('HIDDEN_ANSWER'));
  assert(!serialized.includes('independent_human') && !serialized.includes('reviewed_at'));
  assert(!serialized.includes('paragraphs') && !serialized.includes('prompt'));
  const original = JSON.parse(serialized);
  const load = async value => {
    const file = new Blob([typeof value === 'string' ? value : JSON.stringify(value)]);
    await $('draft-file').onchange({target:{files:[file]}});
  };
  $('reason').value = 'Keep me';
  $('reason').oninput();
  $('declared').checked = true;
  for (const mutate of [
    a => a[1] = 'different version',
    a => a[2] = 'other batch',
    a => a[3] = 'B',
    a => a[4] = -1,
    a => a[5].pop(),
    a => a[5].reverse(),
    a => a[5][0][0] = 'unknown item',
    a => a[5][1][2] = 'unexpected D6 answer',
    a => a[5][0][6] = ['p1','p1'],
    a => a[5][0][6] = ['p99999'],
    a => a[5][0][4] = 1,
    a => a[5][0][5] = {invalid:true},
    a => a.push(true)
  ]) {
    const corrupt = structuredClone(original);
    mutate(corrupt);
    await load(corrupt);
    assert.equal($('draft-status').dataset.error,'true');
    assert.equal($('reason').value,'Keep me');
    assert.equal(rows[1].item.review.reason,'Keep me');
  }
  await load('invalid');
  assert.equal($('draft-status').dataset.error,'true');
  await load(sheet);
  assert.equal($('draft-status').dataset.error,'true');
  assert.equal($('reviewer').value,'TEST_Reviewer');
  assert.equal($('declared').checked,true);
  allow = false;
  await load(serialized);
  assert.equal($('reason').value,'Keep me');
  allow = true;
  await load(serialized);
  assert.equal($('draft-status').dataset.error,'false');
  assert.equal(current,1);
  assert.equal($('reason').value,'Draft note');
  assert.equal($('answer').value,'');
  assert.equal($('reviewer').value,'');
  assert.equal($('declared').checked,false);
  assert.equal($('bar').value,1);
  $('prev').onclick();
  assert.equal($('answer').value,'Partial answer');
  assert($('evidence').children[2].children[0].checked);
  assert.throws(() => receipt('test',true), /未填完整/);
})().catch(e => {console.error(e); process.exitCode = 1;});
"""
        run = subprocess.run(["node"], input=harness, text=True, capture_output=True, timeout=10)
        self.assertEqual(run.returncode, 0, run.stderr)
