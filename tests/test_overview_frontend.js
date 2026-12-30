/* Reproduce the landing page with real local archive records, without model calls. */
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
const fixture = JSON.parse(execFileSync(python, ['-B', '-S', '-c', [
  'import json',
  'from pathlib import Path',
  'from unittest.mock import patch',
  'from backend import experiment_v2, server, history',
  'd=history.catalog(Path.cwd(),[])',
  'rows=d["rounds"][1]["runs"]',
  'synthetic=next(r for r in rows if r["bank_id"].startswith("dev-counterfactual-"))',
  'run=history.read_record(Path.cwd(),synthetic["id"])',
  'with patch.object(server,"all_objects",return_value=[]):',
  ' banks=[experiment_v2.bank_info(k,b) for k,b in experiment_v2.banks(server).items() if k in {r["bank_id"] for r in rows}]',
  'print(json.dumps(dict(d=d,run=run,banks=banks)))'
].join('\n')], {cwd:root,encoding:'utf8',maxBuffer:16*1024*1024}));
const source=fs.readFileSync(path.join(root,'frontend/history.js'),'utf8');
const nodes=new Map();
const document={querySelector:key=>{
  if (!nodes.has(key)) nodes.set(key,{innerHTML:'',querySelector:()=>null,focus(){},scrollIntoView(){}});
  return nodes.get(key);
}};
const sandbox={window:{},document};
vm.runInNewContext(source,sandbox);
const visible=html=>html.replace(/<[^>]*>/g,' ').replace(/\s+/g,' ');
const requests=[];
const state={route:'overview',banks:fixture.banks,loaded:true,models:[],articles:[],errors:[]};
let d=fixture.d, delayed;
const overview=sandbox.window.createReadingOverview({
  state,esc:v=>String(v).replace(/</g,'&lt;'),number:n=>Number(n).toLocaleString('en-US'),
  svg:()=>'',render(){},typeLabel:String,date:String,statusBadge:String,
  api:async(url,options={})=>{
    requests.push({url,method:options.method||'GET'});
    if(url==='/api/history')return delayed || d;
    if(url==='/api/history/'+fixture.run.id)return fixture.run;
    throw new Error('Unexpected URL: '+url);
  }
});
async function test(){
  let checks=0;
  await overview.enter();
  const home=overview.view();
  const summary=visible(home);
  for (const label of ['阅读测评 4 轮','基础模型 10 款','11 种模型配置','去重题目 630 道','中文 315 · 英文 315','模型调用 4,054 次','近期开发题 320','公开参考题 300','合成改文题 10','Qwen2.5 · 1.5B 378','InternLM2.5 · 7B 500']) assert.ok(summary.includes(label),label);
  assert.ok(home.includes('href="#experiment:20261020"') && home.includes('href="/comparisons?study=dev-id-02"'));
  checks++;
  overview.action('types');
  const kinds=visible(nodes.get('#ov-questions').innerHTML);
  for (const label of ['短答题 304','信息不足题 130','选择题 128','数值题 68']) assert.ok(kinds.includes(label),label);
  overview.action('questions');
  const rounds=visible(nodes.get('#ov-rounds').innerHTML);
  assert.match(rounds,/170 题.*630 题.*32 题.*32 题/);
  overview.action('calls');
  assert.match(visible(nodes.get('#ov-rounds').innerHTML),/2,064 次.*1,862 次.*64 次.*64 次/);
  checks++;
  d={...fixture.d,local:[{id:'run-local',recorded:1,planned:1,status:'completed',model_name:'<local>'}]};
  await overview.enter();
  assert.ok(overview.view().includes('&lt;local>'));
  assert.match(visible(overview.view()),/模型调用 4,054 次/);
  assert.equal(requests.filter(r=>r.url.startsWith('/api/history/')).length,1);
  checks++;
  let release;
  delayed=new Promise(resolve=>{release=resolve;});
  const old=overview.enter();
  delayed=null;
  d={...d,totals:{...d.totals,calls:99}};
  await overview.enter();
  release(fixture.d);await old;
  assert.match(overview.view(),/暂时无法核对历史实验/);
  assert.doesNotMatch(overview.view(),/4,054/);
  assert.ok(requests.every(r=>r.method==='GET'));
  checks++;
  console.log(JSON.stringify({offline_checks:checks,status:'passed',network_calls:0,model_calls:0}));
}
test().catch(e=>{console.error(e);process.exitCode=1;});
