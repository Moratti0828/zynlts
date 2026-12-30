/* Exercise the comparison UI with the same verified snapshots served by the API. */
'use strict';
const assert = require('node:assert/strict');
const {execFileSync} = require('node:child_process');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const root = path.resolve(__dirname, '..');
const windows = process.platform === 'win32';
const venv = path.join(root, '.venv', windows ? 'Scripts/python.exe' : 'bin/python');
const python = process.env.PYTHON || (fs.existsSync(venv) ? venv : windows ? 'python' : 'python3');
const fixtures = JSON.parse(execFileSync(python, ['-B', '-S', '-c', [
  'import json',
  'from pathlib import Path',
  'from backend.abilities import ability_data',
  'root = Path.cwd()',
  'print(json.dumps({g["id"]: ability_data(root, g["id"]) for g in ability_data(root)["groups"]}))',
].join('\n')], {cwd:root, encoding:'utf8', maxBuffer:8*1024*1024}));
const source = fs.readFileSync(path.join(root, 'frontend/abilities.js'), 'utf8');
const primary = '20261025:dev-expanded-20261020:160';
const sample = fixtures[primary];
const visible = html => html.replace(/<[^>]*>/g, ' ').replace(/\s+/g, ' ');
const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({
  '&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;',
})[c]);

function harness(load = id => fixtures[id]) {
  const sandbox = {window:{}, document:{querySelector:()=>null}};
  vm.runInNewContext(source, sandbox);
  const state = {route:'experiment',routeId:'abilities'}, requests = [];
  const app = sandbox.window.createAbilities({
    state, esc, svg:()=>'', render(){},
    api:async (url, options={}) => {
      const id = decodeURIComponent(url.split('=')[1]);
      requests.push([url, options.method || 'GET']);
      return load(id);
    }
  });
  return {app, state, requests};
}

function checkAnswer(html, model, index) {
  const row = model.answers[index];
  assert.ok(html.includes('#experiment:record:'+model.run+':'+row.attempt), row.attempt);
}

async function main() {
  let checks = 0;
  const {app, state, requests} = harness();
  state.route='overview'; state.routeId='';
  await app.load(true);
  const home = app.home();
  assert.match(app.sampleLink(),/#experiment:record:run-e178cdbac048.*160 题历史实测图/);
  assert.ok(home.includes('href="#experiment:abilities"'));
  for (const score of ['86.25%', '81.25%', '60%']) assert.ok(visible(home).includes(score),score);
  checks++;

  state.route='experiment'; state.routeId='abilities';
  await app.load(false);
  const first = app.view();
  for (const label of ['答题正确率','能力雷达图','中英文表现','能力热力图','有无文章对照','同题答卷']) {
    assert.ok(visible(first).includes(label),label);
  }
  // All 160 scored, including errors. Evidence uses 120 answerable questions.
  // The Qwen control and its matching subset each contain only 80 questions.
  for (const score of ['86.25%','81.25%','60%','88.75%','93.75%','38.33%','23.75%','90%']) {
    assert.ok(visible(first).includes(score),score);
  }
  assert.match(first, /<polygon\b/);
  checks++;

  const before = requests.length;
  app.action('lang:zh');
  assert.match(visible(app.view()), /71\s*\/\s*80/);
  app.action('lang:en');
  assert.match(visible(app.view()), /59\s*\/\s*80/);
  app.action('lang:all');
  app.change({id:'ab-pick-1',value:'phi35-mini'});
  assert.match(app.view(), /<svg[^>]*aria-label="[^"]*Phi-3.5 Mini/);
  app.action('model:phi35-mini');
  assert.doesNotMatch(app.view(), /run-70bf30a6dd7a/);
  app.action('model:qwen25-7b');
  assert.ok(app.view().includes('run-4454c08f9bcf')); // Keep at least two configurations.
  app.action('model:phi35-mini');
  checks++;

  // Each q01 belongs to a different article. Verify exact deep links, not just prompt text.
  app.action('all');
  for (const i of [0, 8]) {
    await app.change({id:'ab-question',value:String(i)});
    const html = app.view();
    for (const m of sample.models) checkAnswer(html,m,i);
  }
  app.action('next');
  for (const m of sample.models) checkAnswer(app.view(),m,9);
  app.action('prev');
  for (const m of sample.models) checkAnswer(app.view(),m,8);
  assert.equal(requests.length,before);
  checks++;

  // Selecting a heatmap cell should lead to a failed example for that skill.
  const phi = sample.models.find(m=>m.id==='phi35-mini');
  app.action('heat:unanswerable:phi35-mini');
  checkAnswer(app.view(),phi,sample.questions.findIndex(q=>q.kind==='unanswerable'));
  app.action('open-paired');
  app.change({id:'ab-question',value:'0'});
  const paired = app.view();
  for (const m of sample.models) {
    checkAnswer(paired,m,0);
    assert.ok(paired.includes('#experiment:record:'+m.blind_run+':'+m.blind[0].attempt));
  }
  app.change({id:'ab-kind',value:'unanswerable'}); // No such questions among the 80 pairs.
  assert.doesNotMatch(app.view(),/#experiment:record:/);
  app.change({id:'ab-kind',value:'all'});
  app.action('diff');
  assert.match(visible(app.view()),/1 \/ 66 /);
  checks++;

  await app.change({id:'ab-round',value:'20261020'});
  assert.ok(app.view().includes('InternLM2.5 7B · GGUF'));
  assert.doesNotMatch(app.view(),/Gemma 2 9B/);
  for (const group of sample.groups) {
    await app.change({id:'ab-bank',value:group.id});
    const html = app.view();
    assert.doesNotMatch(html,/\b(?:NaN|Infinity|undefined)\b/,group.id);
    const models = fixtures[group.id].models;
    assert.ok(models.every(m=>html.includes(m.run)),group.id);
    if (group.bank==='dev-pilot-v2') assert.match(visible(html),/-12\.5 个百分点/);
    if (!models[0].blind_run) assert.doesNotMatch(html,/data-ab="open-paired"/);
    if (group.bank.startsWith('reference-')) assert.match(visible(html),/公开参考/);
  }
  assert.ok(requests.every(([url,method])=>method==='GET' && url.startsWith('/api/history/abilities?cohort=')));
  checks++;

  const copy = JSON.parse(JSON.stringify(sample));
  copy.questions[0].prompt = '<img src=x> sample';
  copy.models[0].answers[0].answer = '<b>untrusted</b>';
  const unsafe = harness(()=>copy).app;
  await unsafe.load(false);
  unsafe.action('all');
  await unsafe.change({id:'ab-question',value:'0'});
  const html = unsafe.view();
  assert.match(html,/&lt;img src=x&gt;/);
  assert.match(html,/&lt;b&gt;untrusted/);
  assert.doesNotMatch(html,/<img src=x>|<b>untrusted/);
  checks++;

  // Switching tokens clears cached snapshots and invalidates in-flight requests.
  let release;
  const gate = new Promise(resolve=>{release=resolve;});
  const delayed = harness(()=>gate).app;
  const old = delayed.load(false);
  delayed.clear();
  release(sample);
  await old;
  assert.doesNotMatch(delayed.view(),/86\.25%/);
  const missing = harness(()=>{ throw new Error('归档校验失败'); }).app;
  await missing.load(false);
  assert.match(missing.view(),/归档校验失败/);
  assert.doesNotMatch(missing.view(),/86\.25%/);
  const incomplete = harness(()=>({...sample,questions:sample.questions.slice(1)})).app;
  await incomplete.load(false);
  assert.match(incomplete.view(),/role="alert"/);
  assert.doesNotMatch(incomplete.view(),/86\.25%/);
  checks++;
  console.log(JSON.stringify({offline_checks:checks,network_calls:0,model_calls:0,status:'passed'}));
}
main().catch(error=>{console.error(error); process.exitCode=1;});
