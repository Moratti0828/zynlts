/* Offline chart contracts. Reuse pinned October rows, never the local demonstration database. */
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const root = path.resolve(__dirname, '..');
const sandbox = {window:{}};
vm.runInNewContext(fs.readFileSync(path.join(root,'frontend/live-charts.js'),'utf8'),sandbox);
const esc = value => String(value ?? '').replace(/[&<>"']/g,c=>({
  '&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'
})[c]);
const render = (run,compact=true) => {
  const html = sandbox.window.renderLiveCharts(run,{esc,compact});
  assert.doesNotMatch(html,/\b(?:NaN|Infinity|undefined)\b/);
  return html;
};
const visible = html => html.replace(/<[^>]*>/g,' ').replace(/\s+/g,' ').trim();
const archive = file => JSON.parse(fs.readFileSync(path.join(root,'output/expansion-20261024',file),'utf8'));
const qwen = archive('anchor-main/runs/run-4454c08f9bcf.json');
const gemma = archive('bridge-main/runs/run-e178cdbac048.json');
const blind = archive('anchor-control/runs/run-83a60bb85111.json');
const reference = archive('reference-cmrc2018/runs/run-b61997ff7700.json');

// Simulate a shorter plan, retaining the exact (model, article, question) keys and scores.
function subset(run,indices,done=indices.length) {
  return {
    id:run.id, protocol:run.protocol, snapshots:run.snapshots, config:run.config,
    status:done===indices.length?'completed':'running', progress:{done,total:indices.length},
    plan:indices.map(i=>run.plan[i]), results:indices.slice(0,done).map(i=>run.results[i])
  };
}

let checks=0;
assert.equal(render(subset(qwen,[0],0)),'');
checks++;

// A correct answer with the wrong evidence must not become a joint success.
const first=visible(render(subset(qwen,[0])));
for (const value of ['本轮结果图','答对','未匹配','未通过','置信度','100%','耗时','输入','输出','69']) {
  assert.ok(first.includes(value),value);
}
assert.match(first,/1,?577/);
assert.match(visible(render(subset(qwen,[4]))),/联合\s*✓?\s*通过/);
assert.match(visible(render(subset(qwen,[9]))),/答错/);
checks++;

const refused=visible(render(subset(qwen,[6])));
assert.match(refused,/正确拒答/);
assert.match(refused,/置信度\s*0%/);
assert.doesNotMatch(refused,/联合|未匹配/);
assert.match(visible(render(subset(gemma,[0]))),/响应错误/);
const noContext=visible(render(subset(blind,[2])));
assert.match(noContext,/无文章/);
assert.doesNotMatch(noContext,/未匹配|未通过/);
assert.match(visible(render(subset(reference,[0]),false)),/代理证据/);
checks++;

// One successful answer, one pending choice and one pending refusal.
const partial=visible(render(subset(qwen,[4,5,6],1)));
assert.match(partial,/暂计/);
assert.match(partial,/答案正确\s*1\s*\/\s*3/);
assert.match(partial,/1\s*\/\s*2/);
assert.match(partial,/0\s*\/\s*1/);
const three=visible(render(subset(qwen,[4,5,6])));
assert.match(three,/逐题表现/);
assert.match(three,/3\s*\/\s*3/);
assert.match(three,/2\s*\/\s*2/);
assert.match(three,/1\s*\/\s*1/);
checks++;

// Both eight-question presets include six answerable and two unanswerable tasks.
const zh=visible(render(subset(qwen,[24,25,26,27,28,29,30,31])));
const en=visible(render(subset(qwen,[88,89,90,91,92,93,94,95])));
assert.match(zh,/答案正确 7 \/ 8.*证据匹配 3 \/ 6.*联合正确 2 \/ 6.*正确拒答 2 \/ 2/);
assert.match(en,/响应错误 2.*答案正确 6 \/ 8.*证据匹配 4 \/ 6.*联合正确 4 \/ 6.*正确拒答 0 \/ 2/);
checks++;

// At the 100-question boundary, render the entire plan before any answer arrives.
const hundred=Array.from({length:100},(_,i)=>i);
const cells=html=>(html.match(/<rect\b/g)||[]).length;
const matrices=html=>(html.match(/<svg class="lc-matrix"/g)||[]).length;
const initial=render(subset(qwen,hundred,0));
assert.equal(matrices(initial),1);
assert.equal(cells(initial),100);
assert.match(visible(initial),/暂计/);
assert.match(visible(initial),/剩余 100 题/);
assert.doesNotMatch(visible(initial),/预计还需/);
assert.equal(matrices(render(subset(qwen,hundred.slice(1),1))),0);
checks++;

// The time estimate is not available before three valid latency samples.
const early=subset(qwen,hundred,3);
assert.match(visible(render(early)),/预计还需 5 分钟/);
const missing={...early,results:early.results.map((r,i)=>i===2?{...r,latency_s:null}:r)};
assert.doesNotMatch(visible(render(missing)),/预计还需/);
const partialBatch=subset(qwen,hundred,8);
const interrupted=visible(render({...partialBatch,status:'cancelled'}));
assert.match(interrupted,/暂计/);
assert.doesNotMatch(interrupted,/预计还需/);
const inProgress=render(partialBatch);
assert.equal(cells(inProgress),100);
assert.equal((inProgress.match(/<rect\b[^>]*class="lc-idle"/g)||[]).length,92);
assert.equal((inProgress.match(/<rect\b[^>]*class="lc-rust"/g)||[]).length,1);
assert.match(visible(inProgress),/剩余 92 题/);
assert.match(visible(inProgress),/答对 6.*答错 1.*响应错误 1.*未完成 92/);
assert.match(visible(inProgress),/答案正确 6 \/ 100/);
checks++;

const batch=render(subset(qwen,hundred));
assert.equal(cells(batch),100);
assert.doesNotMatch(visible(batch),/暂计|预计还需/);
assert.match(visible(batch),/答对 86.*答错 7.*响应错误 7.*未完成 0/);
assert.match(visible(batch),/题型与语言/);
const breakdown=visible(batch).replace(/\s/g,'');
for (const ratio of ['中文71/80','英文15/20','数值11/16','简答15/16','选择44/44','拒答16/24']) {
  assert.ok(breakdown.includes(ratio),ratio);
}
checks++;

// Combine the two aligned archived plans in memory. Every article restarts at q01.
const multi={
  ...subset(qwen, qwen.plan.map((_,i)=>i)),
  config:{...qwen.config,model_ids:[...qwen.config.model_ids,...gemma.config.model_ids]},
  snapshots:{...qwen.snapshots,models:[...qwen.snapshots.models,...gemma.snapshots.models]},
  plan:[...qwen.plan,...gemma.plan],results:[...qwen.results,...gemma.results],progress:{done:320,total:320}
};
const reportHTML=render(multi,false);
const report=visible(reportHTML);
assert.equal(cells(reportHTML),320);
assert.equal(matrices(reportHTML),2);
assert.ok(report.includes('86.25%') && report.includes('81.25%'));
for (const model of multi.snapshots.models) assert.ok(report.includes(model.name));
for (const ratio of ['130/160','42/120','37/120','19/40','138/160','46/120','40/120','28/40']) {
  assert.ok(report.replace(/\s/g,'').includes(ratio),ratio);
}
checks++;

// The second model has not started yet. Its 160 tasks must still be visible.
const halfway=render({...multi,results:qwen.results,status:'running',progress:{done:160,total:320}},false);
assert.equal(cells(halfway),320);
assert.match(visible(halfway),/答案正确 130 \/ 160.*答案正确 0 \/ 160/);
assert.match(visible(halfway),/未完成 160/);
assert.doesNotMatch(visible(halfway),/预计还需/);
checks++;

const unusual=JSON.parse(JSON.stringify(subset(qwen,[0,4])));
const name='<img src=x onerror=alert(1)>';
unusual.snapshots.models[0].name=name;
for (const row of unusual.results) {
  Object.assign(row,{model_name:name,latency_s:null,confidence:null,input_tokens:null,output_tokens:null});
  row.response.confidence=null;
}
const safe=render(unusual,false);
assert.ok(safe.includes(esc(name)));
assert.doesNotMatch(safe,/<img/);
assert.match(visible(safe),/平均耗时 —.*输入 Tokens —.*输出 Tokens —/);
checks++;
console.log(JSON.stringify({offline_checks:checks,status:'passed',network_calls:0,model_calls:0}));
