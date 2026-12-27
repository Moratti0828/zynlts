"""No model calls. These temporary pilot records exercise the actual viewer and validator."""
import json
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

from scripts import paired_pilot as pilot, render_paired_pilot as view


class PairedViewTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        header, jobs = pilot.plan()
        pilot.write(self.folder / "plan.json", {"design": header, "started": "2026-12-27T10:00:00+00:00",
                                               "ollama": {"version": "test"},
                                               "dependencies": {"tokenizers": "test", "jinja2": "test"},
                                               "private_extra": "PRIVATE_METADATA"})
        self.output = self.folder / "out" / "paired.html"
        with (self.folder / "rows.jsonl").open("w", encoding="utf-8") as out:
            for identity, article, q, _ in jobs:
                # Both arms refuse except B on the first numeric task. A on the following
                # choice task emits a malformed string that must only ever be displayed.
                response = dict(answer="", unit="", evidence_ids=[], abstain=True, confidence=.75)
                if q["id"] == "q01" and identity["arm"] == "B" and identity["article_id"] == pilot.ARTICLES[0]:
                    response.update(answer=str(q["value"]), unit=q["unit"],
                                    evidence_ids=q["evidence_sets"][0], abstain=False)
                raw = json.dumps(response)
                if q["id"] == "q02" and identity["arm"] == "A" and identity["article_id"] == pilot.ARTICLES[0]:
                    raw = "</script><script>alert(1)</script>"
                row = dict(identity, raw=raw, score=pilot.score(article, q, raw), input_tokens=100,
                           planned_tokens=100, output_tokens=10, elapsed_s=.01,
                           endpoint="ollama_generate_raw", finish="stop", prompt_sha256="a" * 64,
                           private="PRIVATE_METADATA")
                print(json.dumps(row), file=out)
        pilot.verify(self.folder, finalize=True)

    def test_verify_before_render_and_preserve_output(self):
        view.render(self.folder, self.output)
        with self.assertRaises(FileExistsError):
            view.render(self.folder, self.output)
        for file in ["report.json", "rows.jsonl"]:
            path = self.folder / file
            original = path.read_bytes()
            path.write_bytes(original.replace(b'"correct": 0', b'"correct": 1', 1) if file.endswith("jsonl") else b'{}')
            other = self.folder / "bad.html"
            with self.assertRaises(ValueError):
                view.render(self.folder, other)
            self.assertFalse(other.exists())
            path.write_bytes(original)

    def test_offline_view_and_interactions(self):
        html = view.render(self.folder, self.output).read_text(encoding="utf-8")
        self.assertNotIn("PRIVATE_METADATA", html)
        self.assertNotIn("innerHTML", html)
        self.assertNotIn("<script>alert", html)
        self.assertIn("default-src 'none'", html)
        payload, script = re.findall(r"<script[^>]*>(.*?)</script>", html, re.S)
        data = json.loads(payload)
        self.assertEqual(len(data["articles"]), 4)
        self.assertEqual(len(data["pairs"]), 32)
        pair = data["pairs"][0]
        self.assertNotEqual(pair["A"]["task"], pair["B"]["task"])
        self.assertTrue(pair["B"]["evidence_exact"])
        # The list, actions, filters, zero state and text-only payload use shipped JS.
        self.exercise(payload, script, """
assert.equal(state.list.length,32);
assert.equal(outcome(state.list[0]),'B_only');
assert.equal($('arms').children.length,2);
assert.equal($('prev').disabled,true);
assert.equal($('text').children.some(p=>p.className==='para ref'),true);
$('next').onclick();assert.equal(state.i,1);
$('prev').onclick();assert.equal(state.i,0);
$('jump').value='31';$('jump').onchange();assert.equal($('next').disabled,true);
buttons.A_only.onclick();assert.equal($('empty').hidden,false);
buttons.B_only.onclick();assert.equal(state.list.length,1);
$('lang').value='en';$('lang').onchange();assert.equal($('pair').hidden,true);
$('reset').onclick();assert.equal(state.list.length,32);
$('scope').value='issue';$('scope').onchange();
assert.equal(state.list.length,1);
assert.equal($('arms').children[0].children[3].children[1].textContent,'</script><script>alert(1)</script>');
$('scope').value='unchanged';$('scope').onchange();
assert.ok(state.list.length>0 && state.list.every(p=>!changed(p)));
$('reset').onclick();$('kind').value='unanswerable';$('kind').onchange();
assert.equal(state.list.length,8);
assert.match($('reference').textContent,/应拒答/);
assert.equal($('passage').open,false);
$('metric').value='evidence';$('metric').onchange();
assert.equal(state.list.length,24);
assert.equal($('unknown-option').disabled,true);
assert.equal(state.list.every(p=>p.kind!=='unanswerable'),true);
buttons.B_only.onclick();assert.equal(state.list.length,1);
$('metric').value='joint';$('metric').onchange();
assert.equal(state.list.length,24);
$('metric').value='answer';$('metric').onchange();
assert.equal(state.list.length,32);
assert.equal($('unknown-option').disabled,false);
""")

    @staticmethod
    def exercise(payload, script, assertions):
        harness = """
const assert = require('node:assert/strict');
const nodes = new Map();
function element(tag) {
  return {tag,style:{},children:[],value:'',append(...children){this.children.push(...children)},
          replaceChildren(...children){this.children = children},setAttribute(key,v){this[key]=v}};
}
const document = {createElement:element,getElementById(id){
  if (!nodes.has(id)) nodes.set(id,element(id));
  return nodes.get(id);
}};
document.getElementById('payload').textContent = """ + json.dumps(payload) + ";\n"
        harness += script + assertions
        subprocess.run(["node"], input=harness, text=True, check=True, timeout=10)

    def test_saved_citation_trial_matches_all_view_modes(self):
        from scripts import citation_trial
        page = view.render(citation_trial.ARCHIVE, self.output).read_text(encoding="utf-8")
        payload, script = re.findall(r"<script[^>]*>(.*?)</script>", page, re.S)
        self.exercise(payload, script, """
assert.equal(constrained, true);
for (const [scope,n] of [['missing',4],['mismatch',14],['unsupported',10]]) {
  $('scope').value=scope; $('scope').onchange();
  assert.equal(state.list.length,n);
  assert.ok($('subset').textContent.includes('筛选后 '+n+' 题'));
}
$('reset').onclick();
assert.equal($('subset').textContent,'');
assert.ok(data.pairs.every(p => !changed(p) && p.A.format_sha256 !== p.B.format_sha256));
for (const [key, field, n] of [['answer','correct',32],['evidence','evidence_exact',24],['joint','joint_answerable',24]]) {
  $('metric').value=key;
  $('metric').onchange();
  assert.equal(state.list.length, n);
  for (const arm of ['A','B']) {
    assert.equal(Number($(arm.toLowerCase()+'-score').children[0].textContent), data.report.groups.all[arm][field]);
  }
  if (key === 'evidence') {
    for (const [group,count] of Object.entries(data.report.evidence_pairs)) {
      buttons[group].onclick();
      assert.equal(state.list.length,count);
    }
    $('reset').onclick();
  }
  for (let i=1; i<n; i++) { $('next').onclick(); assert.equal(state.i,i); }
}
$('metric').value='answer'; $('metric').onchange();
$('scope').value='invalid'; $('scope').onchange();
assert.equal(state.list.length, data.pairs.filter(p=>p.A.score.unknown_id || p.B.score.unknown_id).length);
""")

    def test_only_the_citation_schema_changes_in_constraint_mode(self):
        from scripts import citation_trial
        from unittest.mock import patch
        header, jobs = citation_trial.plan()
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp)
            pilot.write(dest / "plan.json", {"design": header, "started": "2026-12-27T10:00:00+00:00",
                        "dependencies":{"tokenizers":"test", "jinja2":"test"}, "ollama":{"version":"mock"}})
            with (dest / "rows.jsonl").open("w", encoding="utf-8") as out:
                for identity, a, q, _ in jobs:
                    row = dict(identity, raw="{}", score=citation_trial.score(a,q,"{}"), elapsed_s=0.1,
                               endpoint="ollama_generate_raw", planned_tokens=50, input_tokens=50,
                               output_tokens=2, finish="stop", prompt_sha256=identity["messages_sha256"])
                    print(json.dumps(row), file=out)
            pilot.verify(dest, finalize=True, trial=citation_trial.TRIAL)
            with patch.object(pilot, "Loopback", side_effect=AssertionError("No inference in the viewer")):
                data = view.build_data(dest)
            for pair in data["pairs"]:
                self.assertEqual(pair["A"]["messages_sha256"], pair["B"]["messages_sha256"])
                self.assertNotEqual(pair["A"]["format_sha256"], pair["B"]["format_sha256"])
