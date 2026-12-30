/* Offline browser contracts for the large-study launcher. All requests stay in this VM. */
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const root = path.resolve(__dirname,'..');
const read = file => fs.readFileSync(path.join(root,file),'utf8');
const bankId = 'dev-collection40-20261025';
const bank = {...JSON.parse(read(`data/annotation/${bankId}.json`)), id:bankId, bank_sha256:'fixed-bank'};
const langs = new Map(bank.articles.map(a=>[a.id,a.language]));
const version = {prompt_version:'prompt',runner_version:'runner',grader_version:'grader'};
const runId = 'run-012345abcdef';
const endpoint = '/api/v2/runs';
const esc = s=>String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');

function harness(externalOnly=false) {
  const location={hash:'#demo'}, window={};
  const sandbox=vm.createContext({location,window});
  for (const file of ['abilities','large-study']) vm.runInContext(read(`frontend/${file}.js`),sandbox);
  const models=[
    {id:'api',model:'external',provider:'openai',name:'API <remote>',available:true},
    {id:'tiny',model:'tiny:1.5b',provider:'ollama',name:'Small',available:true,digest:'d1'},
    {id:'other',model:'other:7b',provider:'ollama',name:'Large',available:true,digest:'d2'},
    {id:'short',provider:'ollama',name:'4K',available:true,native_context_tokens:4096},
    {id:'offline',provider:'ollama',name:'Unavailable',available:false}
  ];
  const state={route:'batch',loaded:true,busy:false,banks:[bank],models:externalOnly?models.slice(0,1):models,runs:[]};
  const control={revision:1};
  const requests=[];
  async function api(url,options={}) {
    const body=options.body && JSON.parse(options.body), method=options.method||'GET';
    requests.push({url,method,body});
    if (url==='/api/runs' && method==='GET') return {runs:[{id:runId,status:'completed'}]};
    if (url.startsWith('/api/history/abilities?cohort=') && method==='GET') {
      const cohort=decodeURIComponent(url.split('=')[1]);
      const questions=bank.articles.slice(0,20).flatMap(a=>a.questions.map(q=>({...q,lang:a.language})));
      const n=questions.length;
      return {cohort,questions,groups:[{id:cohort,n,bank:'dev-expanded-20261020',models:1}],
        models:[{id:'archived',name:'History fixture',answers:questions.map(()=>({correct:1,evidence_correct:1})),blind:Array(n).fill(null)}]};
    }
    if (url===endpoint+'/preview' && method==='POST') {
      await control.previewGate;
      return {version:'reading-selection-v2',versions:version,rule:'question_pairs',source_bank_questions:320,
        source_bank_sha256:control.stale?'old-bank':bank.bank_sha256,selected_questions:body.question_pairs.length,
        question_pairs:body.question_pairs,selection_sha256:'selected'};
    }
    if (url===endpoint && method==='POST') return {id:runId};
    throw new Error(`Unexpected request ${method} ${url}`);
  }
  const context={state,esc,svg:()=>'',api,render:()=>{},toast:()=>{},revision:()=>control.revision};
  const abilities=window.createAbilities(context);
  const page=window.createLargeStudy({...context,abilities:{
    home:()=>abilities.home(),
    load:home=>(control.archive=abilities.load(home))
  }});
  page.enter();
  page.view();
  return {page,state,location,requests,control,accept:()=>page.action('consent','',true),
    start:()=>page.action('start'),posts:()=>requests.filter(r=>r.method==='POST')};
}

const launchDisabled=page=>/<button[^>]*data-batch-launch[^>]*disabled/.test(page.view());
async function main(){
  let checks=0;
  const initial=harness();
  await initial.control.archive;
  const html=initial.page.view();
  assert.match(html,/History fixture/);
  assert.match(html,/&lt;remote&gt;/);
  assert.match(html,/data-size="160"[^>]+aria-pressed="true"/);
  assert.match(html,/data-batch-model="short"[^>]*disabled/);
  assert.match(html,/data-batch-model="offline"[^>]*disabled/);
  assert.doesNotMatch(html,/data-batch-model="api"[^>]*checked/);
  assert.ok(launchDisabled(initial.page));
  await initial.start();
  assert.equal(initial.requests.length,1);
  assert.equal(initial.requests[0].method,'GET');
  checks++;

  for(const n of [100,160,320]){
    const h=harness();
    h.page.action('count',String(n));
    h.page.action('model','other',true);
    assert.ok(h.page.view().includes(`中文 ${n/2} · 英文 ${n/2}`));
    assert.ok(h.page.view().includes(`${2*n} 次真实调用`));
    assert.ok(launchDisabled(h.page));
    h.accept();
    assert.ok(!launchDisabled(h.page));
    await Promise.all([h.start(),h.start()]);
    assert.deepEqual(h.posts().map(r=>r.url),[endpoint+'/preview',endpoint]);
    const payload=h.posts()[1].body;
    assert.deepEqual(payload.model_ids,['tiny','other']);
    assert.deepEqual(payload.expected_model_digests,{tiny:'d1',other:'d2'});
    assert.equal(payload.expected_selection_sha256,'selected');
    assert.deepEqual(payload.expected_versions,version);
    assert.equal(payload.question_pairs.length,n);
    for(const lang of ['zh','en'])
      assert.equal(payload.question_pairs.filter(q=>langs.get(q.article_id)===lang).length,n/2);
    assert.equal(h.location.hash,'run:'+runId);
    assert.ok(!h.state.busy);
  }
  checks++;

  const edit=harness();
  for(const action of [['count','320'],['model','other',true],['model','other',false]]){
    edit.accept();
    assert.ok(!launchDisabled(edit.page));
    edit.page.action(...action);
    assert.ok(launchDisabled(edit.page));
    await edit.start();
  }
  assert.equal(edit.posts().length,0);
  checks++;

  const disconnected=harness();
  disconnected.accept();
  disconnected.state.models.find(m=>m.id==='tiny').available=false;
  assert.ok(launchDisabled(disconnected.page));
  await disconnected.start();
  assert.equal(disconnected.posts().length,0);
  disconnected.state.models.find(m=>m.id==='tiny').available=true;
  assert.ok(launchDisabled(disconnected.page));
  await disconnected.start();
  assert.equal(disconnected.posts().length,0);
  const partial=harness();
  partial.page.action('model','other',true);
  partial.accept();
  partial.state.models.find(m=>m.id==='other').available=false;
  assert.ok(launchDisabled(partial.page));
  await partial.start();
  assert.equal(partial.posts().length,0);
  checks++;

  for (const status of ['queued','running']){
    const active=harness();
    active.accept();
    active.state.runs=[{id:runId,status}];
    await active.start();
    assert.equal(active.posts().length,0);
    assert.ok(launchDisabled(active.page));
    assert.match(active.page.view(),/href="#run:run-012345abcdef"/);
    await active.page.enter();
    assert.equal(active.state.runs[0].status,'completed');
    assert.ok(launchDisabled(active.page));
    active.accept();
    assert.ok(!launchDisabled(active.page));
  }
  checks++;

  const paid=harness(true);
  assert.ok(launchDisabled(paid.page));
  paid.accept();
  await paid.start();
  assert.equal(paid.posts().length,0);
  paid.page.action('model','api',true);
  assert.match(paid.page.view(),/可能产生费用/);
  assert.ok(launchDisabled(paid.page));
  paid.accept(); await paid.start();
  assert.deepEqual(paid.posts()[1].body.model_ids,['api']);
  checks++;

  const stale=harness();
  stale.control.stale=true;
  stale.accept(); await stale.start();
  assert.equal(stale.posts().length,1);
  assert.match(stale.page.view(),/role="alert"/);
  assert.ok(launchDisabled(stale.page));
  checks++;

  for(const invalidate of [
    h=>{h.state.route='overview';},
    h=>{h.control.revision++;},
    h=>{h.state.runs=[{id:runId,status:'running'}];},
    h=>{h.state.models.find(m=>m.id==='tiny').available=false;},
    h=>{h.state.models.find(m=>m.id==='tiny').digest='replacement-version';},
    h=>{h.state.banks=[{...bank,bank_sha256:'changed'}];}
  ]){
    const h=harness();
    let release;
    h.control.previewGate=new Promise(resolve=>{release=resolve;});
    h.accept();
    const pending=h.start();
    invalidate(h); release(); await pending;
    assert.deepEqual(h.posts().map(r=>r.url),[endpoint+'/preview']);
    assert.equal(h.location.hash,'#demo');
    assert.ok(!h.state.busy);
  }
  checks++;
  console.log(JSON.stringify({offline_checks:checks,network_calls:0,model_calls:0,status:'passed'}));
}
main().catch(error=>{console.error(error);process.exitCode=1;});
