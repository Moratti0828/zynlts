/* Offline state/render contract checks; no browser, network or model calls. */
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const root = path.resolve(__dirname, '..');
const elements = new Map();
function element(key) {
  if (!elements.has(key)) elements.set(key, {
    innerHTML: '', textContent: '', value: '', disabled: false, listeners: {},
    options: [{value:'4096',disabled:false},{value:'8192',disabled:false}],
    addEventListener(type, fn) { this.listeners[type] = fn; },
    querySelector(selector) { return element(selector); },
    querySelectorAll(selector) { return selector === '.summary-row strong' ? [0,1,2,3,4].map((n) => element('summary-'+n)) : []; },
  });
  return elements.get(key);
}
const publicBank = JSON.parse(fs.readFileSync(path.join(root, 'data/annotation/reference-squad2-20261025.json'), 'utf8'));
publicBank.articles = publicBank.articles.slice(0,1);
publicBank.id = 'public-test';
publicBank.bank_sha256 = 'public-hash';
publicBank.formal_eligible = false;
const recentBank = {id:'recent-test',schema_version:'reading-bank-v2',bank_version:'recent-test',formal_eligible:false,
  articles:[{id:'recent-a',language:'zh',source_cluster_id:'recent-a',questions:[{id:'q01',prompt:'fixture'}]}]};
const formalBank = {...recentBank,id:'formal-test',formal_eligible:true,counts:{questions:1}};
const candidates = [
  {id:'sample-zh',language:'zh',provider:'nbs',title:'中文候选'},
  {id:'sample-en',language:'en',provider:'nasa',title:'英文候选'}
];
const requests = [];
let stalePreview = false;
let previewOverride = {};
const versions = {prompt_version:'p',runner_version:'r',grader_version:'g'};
const sandbox = {
  document: {querySelector: element,querySelectorAll:()=>[],addEventListener:()=>{},hidden:false},
  window: {addEventListener:()=>{},scrollTo:()=>{},scrollY:0},
  sessionStorage: {getItem:()=>null},location:{hash:'#test'},
  setTimeout:()=>1,clearTimeout:()=>{},URL,
  fetch: async (url, options = {}) => {
    requests.push({url,options});
    const candidate = candidates.find(row=>url==='/api/corpus-workspace/articles/'+row.id);
    if (candidate) return {ok:true,status:200,json:async()=>({...candidate,
      paragraphs:[{id:'p001',text:'正文 '+candidate.id}]})};
    if (url === '/api/v2/runs/preview') {
      const body = JSON.parse(options.body);
      const pairs = body.question_pairs || publicBank.articles.flatMap(a =>
        a.questions.map(q => ({article_id:a.id,question_id:q.id}))).slice(0,body.question_limit);
      return {ok:true,status:200,json:async()=>({question_pairs:pairs,source_bank_sha256:stalePreview ? 'changed' : publicBank.bank_sha256,
        selection_sha256:'preview-checksum',version:'reading-selection-v2',versions,
        rule:body.question_pairs ? 'question_pairs' : 'article_order', selected_questions:pairs.length,
        source_bank_questions:state.bank.articles.reduce((n,a)=>n+a.questions.length,0), ...previewOverride})};
    }
    const payload = url === '/api/v2/banks/public-test' ? {bank:publicBank} :
      url === '/api/v2/banks/recent-test' ? {bank:recentBank} :
      url === '/api/v2/banks/formal-test' ? {bank:formalBank} :
      url === '/api/v2/runs' && options.method === 'POST' ? {id:'offline-test-run'} : null;
    assert.notEqual(payload,null,'Unexpected mock URL; real network is prohibited');
    return {ok:true,status:200,json:async()=>JSON.parse(JSON.stringify(payload))};
  },
};
const source = fs.readFileSync(path.join(root, 'frontend/app.js'), 'utf8');
const bootstrap = '  readRoute(); loadData();';
assert.equal(source.split(bootstrap).length,2,'Expected one app bootstrap');
vm.runInNewContext(fs.readFileSync(path.join(root, 'frontend/live-charts.js'), 'utf8'), sandbox);
vm.runInNewContext(fs.readFileSync(path.join(root, 'frontend/large-study.js'), 'utf8'), sandbox);
vm.runInNewContext(fs.readFileSync(path.join(root, 'frontend/abilities.js'), 'utf8'), sandbox);
vm.runInNewContext(fs.readFileSync(path.join(root, 'frontend/history.js'), 'utf8'), sandbox);
vm.runInNewContext(source.replace(bootstrap,
  '  globalThis.__offline = {state,readRoute,loadBank,v2CanLaunch,constrainV2Context,v2ContextExplanation,refreshV2Models,renderV2Experiment,renderV2Run,renderV2Result,launchV2Run,archiveState,renderArchive,dateMatches,dateControls,dateDetail,dateCheck,filteredCandidates};'), sandbox);
const api = sandbox.__offline, state = api.state;

async function main() {
  let checks = 0;
  state.route = 'offline-test';
  state.bankId = 'public-test';
  await api.loadBank('public-test');
  assert.equal(state.v2Config.strict_time,false);
  assert.equal(state.v2DraftAccepted,false);
  checks++;

  state.models = [{id:'baseline',name:'Baseline',model:'baseline',available:true,native_context_tokens:8192},
    {id:'yi4k',name:'Yi 4K',model:'yi',available:true,native_context_tokens:4096}];
  state.v2Models = new Set(['baseline']);
  state.v2Config.num_ctx = 8192;
  element('#main').listeners.change({target:{dataset:{v2Model:'yi4k'},checked:true}});
  assert.equal(state.v2Config.num_ctx,4096);
  assert.equal(element('#v2-num-ctx').value,'4096');
  assert.equal(element('#v2-num-ctx').options.find((o)=>o.value==='8192').disabled,true);
  assert.match(element('#v2-context-note').textContent,/4096|4,096/);
  checks++;

  state.bankId = 'recent-test';
  await api.loadBank('recent-test');
  assert.equal(state.v2Config.strict_time,true);
  assert.equal(state.v2Exact,true);
  assert.equal(state.v2Pairs.size,0);
  assert.match(api.renderV2Experiment(),/data-v2-question=/);
  state.v2DraftAccepted = true;
  assert.equal(api.v2CanLaunch(),false,'Draft consent alone cannot launch an empty manual selection');
  checks++;
  state.bankId = 'formal-test';
  await api.loadBank('formal-test');
  assert.equal(state.v2Exact,false);
  assert.equal(state.v2DraftAccepted,false);
  assert.equal(state.v2Config.strict_budget,true);
  assert.equal(state.v2Config.strict_time,true);
  assert.equal(api.v2CanLaunch(),true,'A frozen bank with full coverage needs no draft consent');
  checks++;
  state.bankId = 'public-test';
  await api.loadBank('public-test');
  assert.equal(state.v2Config.strict_time,false);
  assert.equal(state.v2Exact,false,'Public references retain automatic selection');
  assert.equal(state.v2DraftAccepted,false);
  checks++;

  state.v2DraftAccepted = true;
  assert.equal(api.v2CanLaunch(),true);
  state.bankLoading = true;
  assert.equal(api.v2CanLaunch(),false);
  state.bankLoading = false;
  state.bankId = 'other-loading-bank';
  assert.equal(api.v2CanLaunch(),false);
  state.bankId = 'public-test';
  checks++;

  state.banks = [publicBank,recentBank];
  const setup = api.renderV2Experiment();
  assert.match(setup,/公开历史参考/);
  assert.match(setup,/源标题簇/);
  assert.match(setup,/原始公开参考答案/);
  assert.match(setup,/仅按原始答案 span 映射/);
  assert.doesNotMatch(setup,/AI 草稿参考答案/);
  checks++;

  const article = publicBank.articles[0], question = article.questions[0];
  const result = {model_id:'yi4k',article_id:article.id,question_id:question.id,kind:question.kind,language:'en',
    response:{answer:question.answers[0],unit:'',evidence_ids:[article.paragraphs[0].id],confidence:1,abstain:false},
    metrics:{answer_correct:1,evidence_exact:1,evidence_f1:1,joint_success:1,short_token_f1:1},latency_s:1};
  state.run = {id:'offline-run',protocol:'reading-experiment-v2',status:'completed',created_at:'2026-10-24T12:00:00Z',
    config:{allow_draft:true,model_ids:['yi4k'],bank_id:'public-test',mode:'with_context',num_ctx:4096,max_tokens:512,temperature:0},
    progress:{done:1,total:1},snapshots:{bank:publicBank,models:state.models},results:[result],
    evaluation:{formal:false,summaries:{yi4k:{en:{planned_questions:1,answerable_questions:1,unanswerable_questions:0,
      primary_metrics:{short_em:1,short_token_f1:1,evidence_exact_answerable:1,evidence_f1_answerable:1},by_question_kind:{short:{planned_questions:1,articles:1}}}}}}};
  const completed = api.renderV2Run();
  assert.match(completed,/公开历史参考成绩，本项目未独立复核/);
  assert.match(completed,/代理证据 EM/);
  assert.match(completed,/原始公开参考答案 · 项目未复核/);
  assert.match(completed,/仅按原始答案 span 映射/);
  assert.doesNotMatch(completed,/AI 草稿成绩|AI 草稿参考答案/);
  checks++;

  await api.launchV2Run();
  const submitted = JSON.parse(requests.findLast((r)=>r.url==='/api/v2/runs').options.body);
  assert.equal(submitted.num_ctx,4096);
  assert.equal(submitted.strict_time,false);
  assert.equal(submitted.allow_draft,true);
  assert.equal(submitted.expected_selection_sha256,'preview-checksum');
  assert.deepEqual(submitted.expected_versions,versions);
  assert.equal('question_pairs' in submitted,false);
  checks++;

  state.route = 'v2experiment';
  state.loaded = true;
  const change = (target) => element('#main').listeners.change({target:{dataset:{},...target}});
  change({id:'v2-exact',checked:true});
  assert.equal(api.v2CanLaunch(),false);
  const other = {...article,id:'another-article'};
  state.bank.articles.push(other);
  change({dataset:{v2Article:other.id},checked:true});
  const mainHTML = element('#main').innerHTML;
  change({id:'v2-picker-article',value:other.id});
  change({dataset:{v2Question:JSON.stringify([other.id,question.id])},checked:true});
  assert.match(api.renderV2Experiment(),/another-article \/ /);
  assert.match(element('#v2-choices').innerHTML,/another-article/);
  assert.match(element('#v2-picked-count').textContent,/已选 1 篇，共 1 题/);
  assert.match(api.renderV2Experiment(),/value="another-article" selected>已选 1\//);
  change({id:'v2-picker-article',value:article.id});
  assert.doesNotMatch(element('#v2-choices').innerHTML,/another-article/);
  assert.equal(element('#main').innerHTML,mainHTML,'Picker changes must not replace the focused select or the whole page');
  change({id:'v2-exact',checked:false});
  change({id:'v2-exact',checked:true});
  assert.equal(state.v2Pairs.size,1);
  checks++;
  await api.launchV2Run();
  const exact = JSON.parse(requests.findLast(r=>r.url==='/api/v2/runs').options.body);
  assert.deepEqual(exact.question_pairs,[{article_id:other.id,question_id:question.id}]);
  const posted = requests.filter(r=>r.url==='/api/v2/runs').length;
  const previews = requests.filter(r=>r.url==='/api/v2/runs/preview').length;
  const switching = api.launchV2Run();
  assert.equal(requests.filter(r=>r.url==='/api/v2/runs/preview').length,previews+1);
  state.route = 'demo';
  await switching;
  assert.equal(requests.filter(r=>r.url==='/api/v2/runs').length,posted,'Leaving custom mode must invalidate a pending preview');
  assert.equal(state.busy,false);
  state.route = 'v2experiment';
  checks++;
  for (previewOverride of [{versions:{}},{selected_questions:true},{source_bank_questions:0},{rule:'article_order'}]) {
    await api.launchV2Run();
    assert.equal(requests.filter(r=>r.url==='/api/v2/runs').length,posted);
  }
  previewOverride = {};
  checks++;
  state.bank.formal_eligible = true;
  state.bank.counts = {questions:state.bank.articles.reduce((n,a)=>n+a.questions.length,0)};
  assert.equal(api.v2CanLaunch(),false);
  assert.match(api.renderV2Experiment(),/正式评测须覆盖全库/);
  await api.launchV2Run();
  assert.equal(requests.filter(r=>r.url==='/api/v2/runs').length,posted);
  state.bank.formal_eligible = false;
  checks++;
  stalePreview = true;
  await api.launchV2Run();
  assert.equal(requests.filter(r=>r.url==='/api/v2/runs').length,posted);
  stalePreview = false;
  const withdrawal = api.launchV2Run();
  change({id:'v2-allow-draft',checked:false});
  await withdrawal;
  assert.equal(requests.filter(r=>r.url==='/api/v2/runs').length,posted);
  assert.match(element('.launch-footnote').textContent,/勾选公开参考说明/);
  change({id:'v2-allow-draft',checked:true});
  assert.doesNotMatch(element('.launch-footnote').textContent,/勾选公开参考说明/);
  const pending = api.launchV2Run();
  change({dataset:{v2Question:JSON.stringify([article.id,question.id])},checked:true});
  await pending;
  assert.equal(requests.filter(r=>r.url==='/api/v2/runs').length,posted);
  assert.match(element('#v2-picked-count').textContent,/已选 2 篇，共 2 题/);
  checks++;
  element('#main').listeners.input({target:{dataset:{v2Config:'question_limit'},value:'1'}});
  assert.equal(api.v2CanLaunch(),false);
  assert.match(element('#v2-selection-warning').textContent,/已选 2 道，超过上限 1/);
  await api.launchV2Run();
  assert.equal(requests.filter(r=>r.url==='/api/v2/runs').length,posted);
  change({dataset:{v2Article:other.id},checked:false});
  change({dataset:{v2Article:other.id},checked:true});
  assert.equal(state.v2Pairs.size,1);
  assert.equal(api.v2CanLaunch(),true);
  await api.loadBank('public-test');
  assert.equal(state.v2Pairs.size,1);
  assert.equal(state.v2DraftAccepted,true);
  publicBank.bank_sha256 = 'new-version';
  await api.loadBank('public-test');
  assert.equal(state.v2Pairs.size,0);
  assert.equal(state.v2DraftAccepted,false);
  assert.equal(api.v2CanLaunch(),false);
  checks++;
  change({id:'v2-exact',checked:true});
  change({dataset:{v2Question:JSON.stringify([article.id,question.id])},checked:true});
  state.bankId = 'recent-test';
  await api.loadBank('recent-test');
  assert.equal(state.v2Pairs.size,0);
  assert.equal(state.v2Exact,true);
  assert.equal(state.v2DraftAccepted,false);
  checks++;

  change({id:'v2-allow-draft',checked:true});
  assert.equal(api.v2CanLaunch(),false);
  change({id:'v2-exact',checked:false});
  assert.equal(api.v2CanLaunch(),true,'Automatic selection remains available when explicitly requested');
  checks++;

  change({id:'v2-exact',checked:true});
  change({dataset:{v2Question:JSON.stringify(['recent-a','q01'])},checked:true});
  assert.equal(api.v2CanLaunch(),true);
  api.refreshV2Models([{...state.models[0],available:false}]);
  assert.equal(state.v2Models.size,0);
  assert.equal(api.v2CanLaunch(),false);
  checks++;

  const page = {path:'data/candidates/demo/record.html',line:17,field:'article:published_time',day:'2026-09-19'};
  const datum = {candidate:'item',language:'zh',provider:'nbs',kind:'publication',public_overlap:[],
    possible_bins:['medium'],primary:page,listings:[],updates:[{...page,day:'2026-09-22'}],recorded_day:page.day};
  assert.equal(api.dateMatches(datum,'updated'),true);
  assert.equal(api.dateMatches(datum,'review'),true);
  assert.equal(api.dateMatches({...datum,public_overlap:['identity']},'review'),false);
  assert.equal(api.dateMatches({...datum,possible_bins:[]},'review'),false);
  assert.equal(api.dateMatches({...datum,updates:[page]},'updated'),false);
  assert.equal(api.dateMatches({...datum,kind:'listing_only'},'review'),false);
  checks++;
  state.workspace={articles:[{id:'item',provider:'nbs',language:'zh'}]};
  api.dateCheck.rows=new Map([['item',datum]]);
  api.dateCheck.filter='review';
  assert.equal(api.filteredCandidates().length,1);
  state.candidateLanguage='en';
  assert.equal(api.filteredCandidates().length,0);
  assert.match(api.dateControls(state.workspace.articles),/待核中文文章页（0）/);
  state.candidateLanguage='all';
  assert.match(api.dateDetail('item'),/record.html#L17/);
  assert.match(api.dateDetail('item'),/2026-09-22/);
  api.dateCheck.rows=null;api.dateCheck.filter='all';
  assert.equal(api.dateDetail('item'),'');
  checks++;

  const conflict = {run_id:'run-fixture',attempt_id:'attempt-fixture',model_id:'fixture',mode:'no_context',
    article_id:article.id,question_id:question.id,frozen_question:question,metrics:{answer_correct:0},
    error:'拒答的unit必须为空',raw_response:'{"abstain":true,"unit":"kg"}',
    diagnosis:{reference_answerable:true,declared_abstain:true,refusal_conflicts:['unit']}};
  api.archiveState.data = {archived_at:'2026-10-25',counts:{runs:1,models:1,attempts:1,response_errors:1},
    evidence_commit:'fixture',runs:{'run-fixture':'fixture.json'},cases:[conflict]};
  state.route = 'archive';
  state.routeId = 'errors';
  const studies = api.renderArchive();
  assert.match(studies,/href="\/comparisons\?study=dev-pair-01"/);
  assert.match(studies,/href="\/comparisons\?study=dev-id-02"/);
  checks++;
  state.routeId = 'answerable-conflicts:attempt-fixture';
  const diagnosis = api.renderArchive();
  assert.match(diagnosis,/拒答字段冲突 · 1 条/);
  assert.match(diagnosis,/题库标为可答/);
  assert.match(diagnosis,/声明拒答/);
  assert.match(diagnosis,/unit 非空，模型意图未定/);
  assert.match(diagnosis,/答案正确性得分 · 0/);
  assert.match(diagnosis,/无原文条件/);
  checks++;

  // Both library tabs share one destination in the sidebar, including old bookmarks.
  const beforeLibrary = requests.length;
  state.articles = [
    {id:'demo-a',title:'演示甲',text:'甲正文',questions:[]},
    {id:'demo-b',title:'演示乙',text:'乙正文',questions:[{prompt:'演示题干',answer:'参考文本'}]},
    {id:'workspace',title:'保留字同名文章',text:'同名文章正文',questions:[]}
  ];
  state.workspace = {articles:candidates,counts:{total:candidates.length}};
  const libraryPage = async (hash,route,id='') => {
    sandbox.location.hash=hash;
    api.readRoute();
    await new Promise(resolve=>setImmediate(resolve)); // Settle the mocked candidate preview.
    assert.equal(state.route,route);
    assert.equal(state.routeId,id);
    const nav=element('#navigation').innerHTML, body=element('#main').innerHTML;
    assert.equal((nav.match(/href="#library"/g)||[]).length,1);
    assert.doesNotMatch(nav,/href="#(?:workspace|library:workspace)"|演示题库|题库建设/);
    assert.match(nav,/<a\b(?=[^>]*href="#library")(?=[^>]*aria-current="page")[^>]*>/);
    assert.equal(element('#page-label').textContent,'题库');
    for (const [target,label,active] of [['#library','演示题库','library'],['#library:workspace','题库建设','workspace']]) {
      const link = (body.match(/<a\b[^>]*>[\s\S]*?<\/a>/g)||[]).find(a=>a.includes('href="'+target+'"') && a.includes(label));
      assert.ok(link,'Missing tab '+label);
      assert.equal(link.includes('aria-current="page"'),route===active);
    }
    return body;
  };
  assert.match(await libraryPage('#library','library'),/id="article-search"/);
  assert.match(await libraryPage('#library:article:workspace','library','workspace'),/同名文章正文/);
  const demoPage = await libraryPage('#library:demo-b','library','demo-b');
  assert.equal(state.selectedArticle,'demo-b');
  assert.match(demoPage,/演示题干/);
  assert.match(demoPage,/参考文本/);
  assert.match(demoPage,/data-action="import"/);
  checks++;

  for (const prefix of ['#workspace','#library:workspace']) {
    assert.match(await libraryPage(prefix,'workspace'),/id="candidate-language"/);
    for (const candidate of candidates) {
      const detail = await libraryPage(prefix+':'+candidate.id,'workspace',candidate.id);
      assert.equal(state.selectedCandidate,candidate.id);
      assert.ok(detail.includes('正文 '+candidate.id));
      assert.match(detail,/核对日期出处/);
    }
  }
  checks++;

  assert.match(await libraryPage('#library','library'),/演示题干/);
  assert.equal(state.selectedArticle,'demo-b');
  assert.equal(state.selectedCandidate,'sample-en');
  assert.ok(requests.slice(beforeLibrary).every(r=>(r.options.method||'GET')==='GET'
    && r.url.startsWith('/api/corpus-workspace/articles/')));
  checks++;
  state.candidateLanguage='zh';
  state.candidateDrafts=true;
  state.candidateQuery='不存在';
  const reopened=await libraryPage('#library:workspace:sample-en','workspace','sample-en');
  assert.match(reopened,/正文 sample-en/);
  assert.equal(state.candidateLanguage,'all');
  assert.equal(state.candidateDrafts,false);
  state.search='演示甲';
  assert.match(await libraryPage('#library:article:demo-b','library','demo-b'),/乙正文/);
  assert.equal(state.search,'');
  checks++;

  // Only expose the draft for a matching source version and escape its evidence.
  const relatedUrl='https://example.org/reading';
  state.articles[1].source_url=relatedUrl;
  candidates[1].source_url=relatedUrl;
  candidates[1].annotation_question_count=1;
  state.candidateDetail={...candidates[1],annotation_preview:[{
    source_hash_matches:true, source_cluster_id:'sample-en', paragraphs:[{id:'p001',text:'<draft>'}],
    human_review_count:0, questions:[{kind:'short',prompt:'草稿题干',answers:['甲'],evidence_sets:[['p001']]}]
  }]};
  const draftPage=await libraryPage('#library:workspace:sample-en','workspace','sample-en');
  assert.match(draftPage,/查看同源演示文章/);
  assert.match(draftPage,/草稿题干/);
  assert.match(draftPage,/&lt;draft&gt;/);
  state.candidateDetail.annotation_preview[0].source_hash_matches=false;
  assert.doesNotMatch(await libraryPage('#library:workspace','workspace'),/草稿题干/);
  assert.match(await libraryPage('#library','library'),/查看同源候选正文/);
  checks++;
  console.log(JSON.stringify({offline_checks:checks,network_calls:0,model_calls:0,status:'passed'}));
}
main().catch((error)=>{ console.error(error);process.exitCode=1; });
