'use strict';

// Select by both identifiers in bank order, with a separate quota for each language.
window.largeStudyPlan = function (banks,count) {
  const bank=banks.find(b=>b.id==='dev-collection40-20261025');
  if (![100,160,320].includes(count) || !bank) throw new Error('未找到中英文开发题库或所选规模。');
  const left={zh:count/2,en:count/2}, pairs=[], articles=[];
  for (const article of bank.articles) {
    if (!left[article.language]) continue;
    articles.push(article.id);
    for (const q of article.questions.slice(0,left[article.language])) {
      pairs.push({article_id:article.id,question_id:q.id});
      left[article.language]--;
    }
  }
  if (left.zh || left.en || new Set(pairs.map(p=>JSON.stringify(p))).size!==count) {
    throw new Error('中英文独立题目不足，已停止建单。');
  }
  return {bank_id:bank.id, article_ids:articles, question_pairs:pairs, question_limit:count};
};

// Only send a run after the server has acknowledged this exact version and item order.
window.checkStudyPreview = function (preview,bank,pairs,explicit) {
  const total=bank.articles.reduce((n,a)=>n+a.questions.length,0);
  if (preview.version!=='reading-selection-v2' || preview.source_bank_sha256!==bank.bank_sha256 ||
      preview.rule!==(explicit?'question_pairs':'article_order') ||
      preview.selected_questions!==pairs.length || preview.source_bank_questions!==total ||
      !['prompt_version','runner_version','grader_version'].every(k=>
        typeof preview.versions?.[k]==='string' && preview.versions[k].trim()) ||
      !preview.selection_sha256 || !Array.isArray(preview.question_pairs) ||
      preview.question_pairs.length!==pairs.length || !pairs.every((p,i)=>
        p.article_id===preview.question_pairs[i].article_id && p.question_id===preview.question_pairs[i].question_id)) {
    throw new Error('服务器选题与页面清单不一致，请刷新题库后重新核对。');
  }
  return {expected_selection_sha256:preview.selection_sha256,expected_versions:preview.versions};
};

window.createLargeStudy = function ({state,esc,svg,api,render,toast,revision,abilities}) {
  let count=160, acknowledged=false, chosen=null, lastCreated='', failure='';
  const allowed=m=>m.available && (!m.native_context_tokens || m.native_context_tokens>=8192);
  const current=()=>state.route==='batch';
  const draft=()=>window.largeStudyPlan(state.banks,count);
  const bankOf=plan=>state.banks.find(b=>b.id===plan.bank_id);
  function models() {
    return state.models.filter(m=>chosen?.has(m.id) && allowed(m));
  }
  const busyRun=()=>state.runs.find(r=>r.status==='running'||r.status==='queued');
  const signature=()=>JSON.stringify([count,models().map(m=>[m.id,m.model,m.provider,m.base_url,m.digest])]);
  function confirmed() {
    if (busyRun() || acknowledged!==signature()) acknowledged=false;
    return !!acknowledged;
  }
  function reset() {
    chosen=null; acknowledged=false; failure=''; lastCreated='';
  }
  async function enter() {
    acknowledged=false;
    abilities.load(true);
    // Polling stops when leaving a report. Recheck a cached active run on return.
    if (!busyRun() && !lastCreated) return;
    const entered=revision();
    try {
      const {runs}=await api('/api/runs');
      if (current() && entered===revision() && Array.isArray(runs)) {
        state.runs=runs;
        render();
      }
    } catch(e) {
      if (current() && entered===revision()) toast('未能刷新运行记录，请检查连接。',true);
    }
  }
  function view() {
    const archive=`<div class="bs-archive"><p>历史实测 · 10 月 25 日 · 每模型 160 题，与本轮独立统计</p>${abilities.home()}</div>`;
    if (!state.loaded) return `<p class="ab-wait">正在读取题库与模型…</p>${archive}`;
    let plan;
    try { plan=draft(); } catch(e) {
      return `<div class="notice error">${esc(e.message)} <button type="button" class="ab-link" data-action="refresh-banks">重新连接</button></div>${archive}`;
    }
    if (chosen===null) {
      const available=state.models.filter(m=>allowed(m) && m.provider==='ollama');
      const model=available.find(m=>m.model?.includes('1.5b')) || available[0];
      chosen=new Set(model?[model.id]:[]);
    }
    const ready=models(), total=ready.length*count, apiModel=ready.some(m=>m.provider!=='ollama');
    const active=busyRun();
    confirmed();
    const bank=bankOf(plan);
    const limits=new Map();
    for (const p of plan.question_pairs) limits.set(p.article_id,1+(limits.get(p.article_id)||0));
    const articles=bank.articles.filter(a=>limits.has(a.id));
    return `<div class="bs-grid">
      <section class="ab-panel bs-setup">
        <div class="ab-top"><h2>每个模型测多少题？</h2><span class="ab-note">中英文各半 · 同一份试卷</span></div>
        <div class="bs-counts">${[100,160,320].map(n=>`<button type="button" data-size="${n}" aria-pressed="${n===count}" ${state.busy?'disabled':''}><strong>${n}</strong> 题<small>中文 ${n/2} · 英文 ${n/2}</small></button>`).join('')}</div>
        <div class="ab-top"><h2>参与测评的模型</h2>
          <button type="button" class="ab-link" data-action="refresh-banks" ${state.busy?'disabled':''}>${svg('refresh')} 检查连接</button></div>
        <div class="bs-choices">${state.models.map(m=>`<label>
          <input type="checkbox" data-batch-model="${esc(m.id)}" ${chosen.has(m.id)&&allowed(m)?'checked':''}
          ${!allowed(m)||state.busy?'disabled':''}><span>${esc(m.name)}</span>
          <small>${allowed(m)?(m.provider==='ollama'?'已连接':'API · 可能计费'):m.available?'窗口不足 8K':'未连接'}</small>
        </label>`).join('')||'<a href="#models">添加模型连接</a>'}</div>
        <details class="bs-list"><summary>核对 ${articles.length} 篇文章与题量</summary>
          <p>按题库顺序分别选取中英文各 ${count/2} 题，每篇从第 1 题起，末篇取到配额为止。</p>
          ${articles.map(a=>`<div>${esc(a.title)} <b>${limits.get(a.id)} 题</b></div>`).join('')}
        </details>
      </section>
      <section class="ab-panel bs-plan"><h2>本轮调用计划</h2>
        <div class="bs-total"><strong>${total.toLocaleString('en-US')}</strong> 次模型调用
          <p>${ready.length} 个模型 × ${count} 道题 · ${articles.length} 篇文章</p></div>
        <p>逐题提交完整原文。第一条回答返回后开始出图，运行中可停止，保留已完成的记录。</p>
        <p>开发题库 · 8,192 上下文 · 输出上限 512 Tokens。使用预算预检，不作严格时间隔离。</p>
        ${apiModel?'<div class="notice">会将所选文章和问题发送至配置的兼容 API，可能产生费用。</div>':''}
        ${active?`<a class="ab-link" href="#run:${esc(active.id)}">查看进行中的实验 ${svg('arrow')}</a>`:''}
        ${!total?'<p class="ab-loss">请选择已连接、支持 8K 上下文的模型。</p>':''}
        ${failure?`<div role="alert" class="notice error">${esc(failure)}</div>`:''}
        <label class="bs-consent"><input id="batch-consent" type="checkbox" ${acknowledged?'checked':''} ${state.busy||!total||active?'disabled':''}>
          <span>使用未完成人审的开发题，确认本次 ${total} 次真实调用。</span></label>
        <button class="button button-primary" type="button" data-batch-launch ${state.busy||!acknowledged||!total||active?'disabled':''}>
          ${svg('play')}${state.busy?'正在核对题单…':'开始大规模测评'}</button>
        ${lastCreated?`<a class="ab-link" href="#run:${esc(lastCreated)}">打开最近提交的报告 ${svg('arrow')}</a>`:''}
      </section></div>${archive}`;
  }
  async function start() {
    const started=revision();
    if (!current() || state.busy || !confirmed() || !models().length) return;
    state.busy=true; failure='';
    render();
    try {
      const plan=draft(), bank=bankOf(plan);
      const payload={...plan,model_ids:models().map(m=>m.id),allow_draft:true,mode:'with_context',
        strict_time:false,strict_budget:false,num_ctx:8192,max_tokens:512,temperature:0,bootstrap_repetitions:0,
        expected_model_digests:Object.fromEntries(models().map(m=>[m.id,m.digest??null]))};
      const preview=await api('/api/v2/runs/preview',{method:'POST',body:JSON.stringify(payload)});
      if (!current() || started!==revision() || !confirmed() || bank!==bankOf(plan) ||
          JSON.stringify(models().map(m=>m.id))!==JSON.stringify(payload.model_ids)) {
        throw new Error('连接或题单已变化，请重新确认。');
      }
      const checked=window.checkStudyPreview(preview,bank,plan.question_pairs,true);
      const run=await api('/api/v2/runs',{method:'POST',body:JSON.stringify({...payload,...checked})});
      if (!/^run-[0-9a-f]{12}$/.test(run.id)) throw new Error('没有取得有效的运行编号，请先核对本机运行记录。');
      lastCreated=run.id;
      if (current() && started===revision()) location.hash='run:'+run.id;
      else toast('大规模测评已提交，可从本机运行查看。');
    } catch(e) {
      failure=e.message+' 请先核对本机运行记录，再决定是否重新提交。';
    } finally {
      state.busy=false; acknowledged=false;
      if (current()) render();
    }
  }
  function action(key,value,checked) {
    if (!current() || state.busy) return;
    if (key==='start') return start();
    if (key==='count') count=Number(value);
    if (key==='model') {
      if (checked) chosen.add(value);
      else chosen.delete(value);
    }
    failure='';
    acknowledged=key==='consent' && checked && models().length>0 && signature();
    render();
  }
  return {view,enter,action,reset};
};
