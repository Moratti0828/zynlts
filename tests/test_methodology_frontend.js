/* Exercise the interactive scoring guide using its real, verified public archive. */
'use strict';
const assert = require('node:assert/strict');
const {execFileSync} = require('node:child_process');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const root = path.resolve(__dirname, '..');
const onWindows = process.platform === 'win32';
const venv = path.join(root, '.venv', onWindows ? 'Scripts/python.exe' : 'bin/python');
const python = process.env.PYTHON || (fs.existsSync(venv) ? venv : onWindows ? 'python' : 'python3');
const archive = JSON.parse(execFileSync(python, ['-B', '-S', '-c', [
  'import json',
  'from pathlib import Path',
  'from scripts.render_paired_pilot import build_data',
  'print(json.dumps(build_data(Path("evidence/dev-id-02")), ensure_ascii=True))',
].join('\n')], {cwd: root, encoding: 'utf8'}));
const source = fs.readFileSync(path.join(root, 'frontend/history.js'), 'utf8');
const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({
  '&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;',
})[c]);
const visible = html => html.replace(/<[^>]*>/g, ' ').replace(/\s+/g, ' ');

function harness(load) {
  const sandbox = {window:{scrollTo() {}}, document:{querySelector:()=>null}};
  vm.runInNewContext(source, sandbox);
  const requests = [];
  const view = sandbox.window.createMethodology({
    state:{route:'methodology', routeId:'', methodology:'文档示例', articles:[]},
    api: async (url, options={}) => {
      requests.push([url, options.method || 'GET']);
      return load();
    },
    esc, svg:()=>'', markdown:esc, render() {},
  });
  return {view, requests};
}

async function main() {
  let checks = 0;
  const {view, requests} = harness(()=>archive);
  await view.enter();
  const first = visible(view.view());
  assert.match(first, /\b6\s*\/\s*24\b/);
  assert.match(first, /\b16\s*\/\s*32\b/);
  assert.match(first, /文档示例/);
  checks++;

  view.action('arm:A');
  const armA = visible(view.view());
  assert.match(armA, /\b2\s*\/\s*24\b/);
  assert.notEqual(armA, first);
  view.action('arm:B');
  assert.match(visible(view.view()), /\b6\s*\/\s*24\b/);
  checks++;

  view.action('pair:9');
  const nasa = visible(view.view());
  assert.match(nasa, /standard wind-tunnel model/);
  assert.match(nasa, /Benchmark Supercritical Wing/);
  view.action('pair:6');
  const rice = visible(view.view());
  assert.match(rice, /哪个省播种面积更大/);
  assert.match(rice, /江西/);
  assert.notEqual(rice, nasa);
  assert.deepEqual(requests, [['/api/archive/paired/dev-id-02', 'GET']]);
  checks++;

  // Confirm that every cell selects its own saved task and uses the correct denominator.
  for (const arm of ['A','B']) {
    view.action('arm:'+arm);
    for (const pair of archive.pairs) {
      view.action('pair:'+pair.index);
      const html=view.view();
      assert.ok(html.includes(esc(pair[arm].task)));
      assert.match(html,/0\/8/);
      assert.equal((html.match(/data-method="pair:/g)||[]).length,32);
      if (pair[arm].score.error) assert.match(html,/本题计零/);
      if (pair.kind==='unanswerable') assert.doesNotMatch(html,/联合 <b>/);
    }
  }
  assert.equal(requests.length,1);
  checks++;

  const missing = harness(()=>{throw new Error('归档读取失败');});
  await missing.view.enter();
  assert.match(visible(missing.view.view()), /文档示例/);
  checks++;

  const copy = JSON.parse(JSON.stringify(archive));
  const row = copy.pairs.find(item=>item.index===6);
  row.A.task = row.B.task = '<img src=x onerror="fixture()"> 题干转义检查';
  const unsafe = harness(()=>copy);
  await unsafe.view.enter();
  unsafe.view.action('pair:6');
  const html = unsafe.view.view();
  assert.match(html, /&lt;img src=x/);
  assert.doesNotMatch(html, /<img src=x/);
  checks++;

  console.log(JSON.stringify({offline_checks:checks, network_calls:0, model_calls:0, status:'passed'}));
}
main().catch(error=>{console.error(error); process.exitCode=1;});
