'use strict';
/* Frozen experiments have a read-only viewer; no entry point here creates model requests. */
window.createReadingHistory = function ({api, esc, date, number, svg, renderAnswer, errorGroup, render, state}) {
  let data = null, record = null, error = '', pending = false, generation = 0;
  let model = '', mode = '', question = 0, outcome = 'all';
  let listSlug = '';
  const isHere = () => state.route === 'experiment' && state.routeId !== 'legacy';
  const path = slug => '#experiment' + (slug ? ':' + slug : '');
  const hint = title => `<span class="hist-note">${esc(title)}</span>`;
  const link = (slug, title) => `<a href="${path(slug)}">${esc(title)} ${svg('arrow')}</a>`;
  const add = (items, key) => items.reduce((sum,r) => sum + r[key],0);
  const sampleName = {
    'dev-pilot-v2':'试测题', 'dev-expanded-20261020':'近期开发题', 'dev-counterfactual-20261020':'合成改文',
    'dev-recent-additions-20261024':'新增开发题', 'reference-cmrc2018-20261025':'CMRC 2018', 'reference-squad2-20261025':'SQuAD 2.0'
  };
  const titleOf = r => r.label || (r.environment ? (r.environment.startsWith('local')?'本机演示':'服务器演示') : sampleName[r.bank_id] || r.bank_id);
  const modeOf = r => r.mode === 'no_context' ? '无文章' : '有文章';
  const measured = () => data.rounds.flatMap(group => group.runs);
  const groupFor = id => data.rounds.find(g => g.runs.some(row => row.id === id));
  const result = r => r.error || r.metrics?.error ? 'error' :
    (r.metrics?.answer_correct ?? r.metrics?.em) === 1 ? 'right' : 'wrong';
  const outcomeName = {all:'全部答卷',right:'答案正确',wrong:'答案未正确',error:'调用或格式错误'};
  async function load(refresh=false) {
    const version = ++generation;
    const slug = state.routeId;
    const [,rid,attempt] = /^record:(run-[a-f0-9]{12})(?::(attempt-[a-z0-9-]+))?$/.exec(slug) || [];
    record = null; error = ''; question = 0; outcome = 'all';
    if (!rid && listSlug !== slug) {
      listSlug = slug;
      model = ''; mode = '';
    }
    pending = true;
    if (refresh) data = null;
    try {
      if (slug.startsWith('record:') && !rid) throw new Error('归档地址有误，请从历史实验重新选择。');
      const directory = data || await api('/api/history');
      if (generation !== version || !isHere()) return;
      data = directory;
      if (rid) {
        const run = await api('/api/history/'+rid);
        if (version !== generation || !isHere()) return;
        if (run.id !== rid || !run.results?.length) throw new Error('未找到该运行的答卷。');
        if (attempt) {
          question = run.results.findIndex(row => row.attempt_id === attempt);
          if (question < 0) throw new Error('这次调用与所选运行不匹配。');
        }
        record = run;
      }
    } catch (e) {
      if (version === generation) error = e.message;
    } finally {
      if (version === generation) {
        pending = false;
        if (isHere()) render();
      }
    }
  }
  function enter(previous) {
    if (!isHere()) return;
    load(previous !== 'experiment' || state.routeId === 'local' || !state.routeId);
    window.scrollTo({top:0,behavior:'instant'});
  }
  function summary() {
    const {totals:t,base_models,configurations,recent_articles,recent_questions,reference_articles,reference_questions} = data;
    const candidates = state.workspace?.counts?.total;
    return `<section class="hist-head">
      <div class="hist-total"><div>${t.studies} 轮阅读测评 · 模型调用</div><strong>${number(t.calls)}</strong> 次
        <p>10 月 ${number(t.october)} 次　＋　12 月 ${number(t.december)} 次</p>
      </div>
      <dl class="hist-stats">
        <div><dt>候选文章</dt><dd>${candidates == null ? '待核对' : number(candidates)+' 篇'}</dd></div>
        <div><dt>模型覆盖</dt><dd>${base_models} 款 · ${configurations} 种配置</dd></div>
        <div><dt>近期开发题库</dt><dd>${recent_articles} 篇 · ${recent_questions} 题</dd></div>
        <div><dt>公开参考题库</dt><dd>${reference_articles} 篇 · ${reference_questions} 题</dd></div>
      </dl>
    </section><p class="hist-caption">同一道题由多个模型或多种条件作答时，每次调用分别记录。调用数包含响应错误。本机运行、联调演示和工程实验单列。</p>`;
  }
  function stages() {
    const {rounds,comparisons,totals} = data;
    return `<section class="hist-section"><div class="section-heading"><h2>10 月 · 两轮模型测评</h2>${link('matrix','全部 '+totals.matrix_runs+' 次运行')}</div>
      <div class="hist-stages">${rounds.map((g,i) => `<a class="panel hist-stage" href="${path(g.id)}">
        <span class="hist-meta">${i ? '2026.10.25':'2026.10.20'}　·　${g.runs.length} 次运行</span>
        <h3>${i ? '扩充模型与公开参考题' : '多模型阅读与无文章对照'}</h3>
        <p>${i ? '增加模型和近期文章，引入 CMRC 2018 与 SQuAD 2.0。' : '比较有文章和无文章的回答，另含合成改文及试测回归。'}</p>
        <div class="hist-measure"><b>${number(g.calls)} 次调用</b><span>${g.errors} 条响应错误</span></div>
        <span class="hist-action">查看逐次记录 ${svg('arrow')}</span></a>`).join('')}</div>
      <div class="section-heading"><h2>12 月 · 两组同题对照</h2>${hint('每组 4 篇文章 · 逐题比较 A 和 B')}</div>
      <div class="hist-stages">${comparisons.map(g => {
        const idStudy = g.id === 'dev-id-02';
        return `<a class="panel hist-stage" href="/comparisons?study=${esc(g.id)}">
          <span class="hist-meta">${esc(g.id.toUpperCase())}　·　${g.pairs} 对题 · ${g.calls} 次调用</span>
          <h3>${idStudy ? '限定段落编号，证据更准确吗？' : '改写题干和干扰项，答案更准确吗？'}</h3>
          <p>${idStudy ? '新增 4 道匹配中，3 道只改了编号写法，1 道改变了选段。':'两版答对的是同一批题。题干和干扰项同时变化，无法分开估计效果。'}</p>
          <div class="hist-measure"><b>答案 ${g.A.correct}/${g.pairs} → ${g.B.correct}/${g.pairs}</b><span>联合正确 ${g.A.joint_answerable}/${g.A.answerable} → ${g.B.joint_answerable}/${g.B.answerable}</span></div>
          <span class="hist-action">${idStudy ? '查看证据对照':'查看题面对照'} ${svg('arrow')}</span></a>`;
      }).join('')}</div>
      <p class="hist-caption">12 月两组材料不同，均为开发诊断。联合正确要求答案和证据同时正确，只统计可答题。</p>
      <div class="hist-jump">${link('local','本机已有 '+data.local.length+' 次运行，'+add(data.local,'recorded')+' 条答卷')}${link('errors','10 月 25 日错例诊断')}</div>
    </section>`;
  }

  function rows(list,local=false) {
    if (!list.length) return '<div class="panel hist-blank">没有匹配记录。</div>';
    return `<div class="panel hist-list">${list.map(r => {
      const n = r.recorded ?? r.calls;
      const target = local ? '#run:'+r.id : path('record:'+r.id);
      return `<a class="hist-row" href="${esc(target)}">
        <div><strong>${esc(r.model_name)}</strong><small>${esc(titleOf(r))} · ${modeOf(r)}</small></div>
        <div><span>${date(r.created_at,true)}</span><small class="mono">${esc(r.id)}</small></div>
        <div><strong>${local && r.status!=='completed' ? (r.status === 'running' ? '运行中' : r.status === 'queued' ? '排队中' : '未完成')+' · '+n+'/'+r.planned : '答对 '+r.correct+' / '+n}</strong><small>${r.errors} 条响应错误</small></div>${svg('arrow')}</a>`;
    }).join('')}</div>`;
  }
  function filtered(list) {
    return list.filter(r => (!model || r.model_name === model) && (!mode || r.mode === mode));
  }
  function listBlock(list) {
    const records = filtered(list);
    return `<div class="hist-caption">${records.length} 次运行 · ${number(add(records,'calls'))} 次调用 · ${add(records,'errors')} 条响应错误</div>${rows(records)}`;
  }
  function matrix(group) {
    const list = group?.runs || measured();
    return `<div class="hist-jump"><h2>${group ? (group.id === '20261020'?'10 月 20 日 · 首轮测评':'10 月 25 日 · 扩展测评'):'10 月 · 全部运行'}</h2>${link('','返回四轮测评')}</div>
      <div class="hist-filters">
        <label class="field">模型配置<select id="hist-model"><option value="">全部模型</option>${[...new Set(list.map(r=>r.model_name))].map(name=>`<option ${model===name?'selected':''}>${esc(name)}</option>`).join('')}</select></label>
        <label class="field">输入条件<select id="hist-mode"><option value="">全部条件</option><option value="with_context" ${mode==='with_context'?'selected':''}>有文章</option><option value="no_context" ${mode==='no_context'?'selected':''}>无文章</option></select></label>
      </div><div id="hist-results" aria-live="polite">${listBlock(list)}</div>`;
  }
  function engineer() {
    const g = data.engineering;
    return `<section class="panel hist-engineer"><span class="hist-meta">2026.11 · ${esc(g.id)} · 0 次模型调用</span><h2>短答 F1 评分耗时</h2>
      <p>同一预测与多份候选答案比较时，只统计一次预测词频。计时为原始实验的中位数。</p>
      ${[['循环内重复统计',g.baseline_ms],['循环外复用词频',g.candidate_ms]].map(([label,ms],i) =>
        `<div class="hist-timing"><span>${label}</span><meter min="0" max="${Math.max(g.baseline_ms,g.candidate_ms)}" value="${ms}" aria-label="${label}"></meter><b>${ms.toFixed(2)} ms</b></div>`).join('')}
      <p>${g.cases} 组输入 · ${g.rounds} 轮 · ${number(g.outputs)} 个输出逐项${g.identical?'一致':'存在差异'}。结论仅限评分函数，未衡量模型生成速度。</p>
      ${hint(g.source)}</section>`;
  }
  function directory() {
    const slug = state.routeId, group = data.rounds.find(g => g.id===slug);
    let content;
    if (slug === 'local') content = `<div class="hist-jump"><h2>本机运行 · ${add(data.local,'recorded')} 条已记录答卷</h2>${link('legacy','旧版 v1 测评')}</div>${rows(data.local,true)}`;
    else if (slug === 'demos') content = `<h2>10 月 26 日 · 现场演示验证</h2><p class="hist-caption">${data.demos.length} 次运行 · ${add(data.demos,'calls')} 次调用</p>${rows(data.demos)}
      <h2>10 月 10 日至 13 日 · 早期联调</h2><p class="hist-caption">${data.early.length} 份记录 · ${add(data.early,'recorded')} 条答卷。早期版本缺少逐次调用编号，按答卷计数。</p>${rows(data.early)}`;
    else if (slug==='engineering') content = engineer();
    else if (group || slug==='matrix') content = matrix(group);
    else content = stages();
    return summary() + content;
  }
  function selectedRows() {
    return record.results.filter(r => outcome==='all' || result(r)===outcome);
  }
  function answerView() {
    const answers=selectedRows();
    if (!answers.length) return '<p class="hist-blank">此类别暂无答卷。</p>';
    const r=answers[question];
    const diagnosis = groupFor(record.id)?.id === '20261025' && r.error && r.attempt_id
      ? `<div class="hist-jump hist-diagnose">${link('errors:'+errorGroup(r.error)+':'+encodeURIComponent(r.attempt_id),'查看这道题的错例诊断')}</div>` : '';
    return `<div class="hist-flip">
      <button type="button" class="button button-secondary button-small" data-hist="prev" ${question===0?'disabled':''}>上一题</button>
      <label class="field"><span class="sr-only">选择答卷</span><select id="hist-question">${answers.map((a,i) =>
        `<option value="${i}" ${i===question?'selected':''}>${i+1}/${answers.length}　${esc(a.question_id)} · ${esc(a.presented_question || a.prompt || a.question || a.article_title)}</option>`).join('')}</select></label>
      <button type="button" class="button button-secondary button-small" data-hist="next" ${question===answers.length-1?'disabled':''}>下一题</button>
    </div>${diagnosis}${renderAnswer(record,r,record.results.indexOf(r))}`;
  }
  function detail() {
    const group = groupFor(record.id);
    const r = [...(group?.runs || []),...data.early,...data.demos].find(item=>item.id===record.id);
    if (!r) return '<p role="alert">该记录不在归档目录中。</p>';
    const back = group && listSlug === 'matrix' ? 'matrix' : group?.id || 'demos';
    return `<div class="hist-jump">${link(back,'返回运行列表')}${hint('只读归档 · '+date(r.created_at,true))}</div>
      <div class="panel hist-detail"><span class="hist-meta">${esc(record.id)} · ${esc(titleOf(r))} · ${modeOf(r)}</span><h2>${esc(r.model_name)}</h2>
      <p>按当时评分规则，答对 ${r.correct} / ${record.results.length} 题，含 ${r.errors} 条响应错误。${r.mode==='no_context'?'本次未向模型提供原文。':''}</p>
      ${hint(r.source)}</div>
      <div class="hist-jump"><h2>逐题答卷</h2><select id="hist-outcome" aria-label="筛选答卷">${Object.entries(outcomeName).map(([k,v]) =>
        `<option value="${k}" ${outcome===k?'selected':''}>${v} (${k==='all'?record.results.length:record.results.filter(a=>result(a)===k).length})</option>`).join('')}</select></div>
      <div id="hist-answer">${answerView()}</div>`;
  }
  function frame(content, active, busy) {
    // Counts are optional. A bookmarked diagnostic must work with only the archive endpoint.
    const tabs = [['','四轮测评'], ['errors','错例诊断'], ['local','本机运行',data?.local.length],
      ['demos','联调与演示',data && data.demos.length + data.early.length], ['engineering','工程实验',data && 1]];
    const selected = tabs.some(([id])=>id===active) ? active : '';
    const refresh = active==='errors' ? 'data-action="archive-retry"' : 'data-hist="refresh"';
    return `<div class="hist-page"><div class="hist-jump hist-title"><h1>历史实验</h1><div class="actions">
      <button type="button" class="button button-small button-secondary" ${refresh} ${busy?'disabled':''}>${svg('refresh')}刷新</button>
      <a class="button button-small button-primary" href="#demo">现场演示 ${svg('arrow')}</a></div></div>
      <nav class="hist-tabs" aria-label="历史实验分类">${tabs.map(([id,text,count])=>
        `<a href="${path(id)}" ${selected===id?'aria-current="page"':''}>${text}${count==null?'':` <span>${count}</span>`}</a>`).join('')}</nav>
      ${content}</div>`;
  }
  function diagnostics(content, loading) {
    return frame(content, 'errors', loading);
  }
  function view() {
    let content;
    if (error) content = `<div class="notice error" role="alert">${esc(error)} ${link('','返回目录')}</div>`;
    else if (pending || !data) content = '<div class="loading-screen"><span class="spinner"></span>正在核对归档与运行记录…</div>';
    else content = record ? detail() : directory();
    const active = record && !groupFor(record.id) ? 'demos' : state.routeId;
    return frame(content, active, pending);
  }
  function clear() {
    generation++;
    data = record = null;
    pending = false;
    error = listSlug = model = mode = '';
  }
  function action(value) {
    if (!isHere()) return;
    if (value==='refresh') { load(true); render(); return; }
    if (!record) return;
    const i=question+(value==='next'?1:-1);
    if (i<0 || i>=selectedRows().length) return;
    question=i;
    document.querySelector('#hist-answer').innerHTML=answerView();
    document.querySelector('[data-hist="'+value+'"]:not(:disabled)')?.focus({preventScroll:true});
  }
  function change(el) {
    if (!data || !isHere()) return;
    if (el.id==='hist-mode' || el.id==='hist-model') {
      if (el.id==='hist-mode') mode=el.value;
      else model=el.value;
      const list = data.rounds.find(g=>g.id===state.routeId)?.runs || measured();
      document.querySelector('#hist-results').innerHTML=listBlock(list);
    } else if (record && (el.id==='hist-outcome' || el.id==='hist-question')) {
      if (el.id==='hist-outcome') { outcome=el.value; question=0; }
      else question=Number(el.value);
      document.querySelector('#hist-answer').innerHTML=answerView();
      if (el.id==='hist-question') document.querySelector('#hist-question').focus({preventScroll:true});
    }
  }
  return {enter,view,diagnostics,action,change,clear};
};

// Use the published scores, without sending prompts or grading responses in the browser.
window.createMethodology = function ({api, esc, svg, markdown, state, render}) {
  const study = 'dev-id-02';
  const articleLabels = {
    'zh-nbs':'早稻产量', 'en-nasa':'机翼测试', 'zh-cas':'激子发射', 'en-census':'家庭收入'
  };
  const types = {choice:'选择题',short:'短答题',numeric:'数值题',unanswerable:'信息不足题'};
  const verdicts = {
    joint:['联合正确','✓'], answer:['仅答案正确','◐'], missed:['答案未命中','×'],
    refused:['正确拒答','✓'], unknown:['信息不足仍作答','–'], invalid:['响应错误','!']
  };
  const dimensions = [
    ['D1','事实定位','从原文找到人物、事件或已给出的数字。','<circle cx="10" cy="10" r="7"/><path d="m15 15 6 6M7 10h6M10 7v6"/>'],
    ['D2','语义与条件','识别指代、否定和条件，分清谁比谁高。','<path d="M3 5h18M3 10h8M15 10h6M3 16h18M3 20h14"/><rect x="2" y="8" width="10" height="5" rx="1"/>'],
    ['D3','跨段推理','组合至少两处依据，检验完整的推理链。','<circle cx="5" cy="6" r="3"/><circle cx="19" cy="6" r="3"/><circle cx="12" cy="19" r="3"/><path d="M6 9l5 7m7-7-5 7"/>'],
    ['D4','数量与时间','先找数据，再按题意计算、比较或排序。','<path d="M3 21h18M5 17v-5h3v5zm6 0V7h3v10zm6 0V3h3v14z"/>'],
    ['D5','主旨与论证','区分论点和论据，判断段落如何支撑主旨。','<rect x="8" y="2" width="8" height="6" rx="1"/><path d="M12 8v5M5 16v-3h14v3"/><rect x="2" y="16" width="6" height="5" rx="1"/><rect x="16" y="16" width="6" height="5" rx="1"/>'],
    ['D6','信息边界','缺关键条件时应拒答。原文能反驳错误前提时，应据文回答。','<path d="m12 2 8 3v6c0 5-3 8-8 11-5-3-8-6-8-11V5zM8 12h8"/>']
  ];
  let data=null, error='', loading=false, generation=0, arm='B', selected=9;
  const isUnknown = p => p.kind==='unanswerable';
  function verdict(p) {
    const score=p[arm].score;
    if (score.error) return 'invalid';
    if (isUnknown(p)) return score.refused_correctly ? 'refused' : 'unknown';
    return score.joint ? 'joint' : score.correct ? 'answer' : 'missed';
  }
  async function enter() {
    if (loading || data) return;
    const version=++generation;
    loading=true; error='';
    try {
      const archive=await api('/api/archive/paired/'+study);
      if (version!==generation) return;
      if (archive.design?.protocol!=='DEV-ID-02' || !archive.pairs?.length ||
          !archive.pairs.some(p=>p.index===selected)) throw new Error('对照归档版本不匹配。');
      data=archive;
    } catch (e) {
      if (version===generation) error=e.message;
    } finally {
      if (version===generation) {
        loading=false;
        if (state.route==='methodology') render();
      }
    }
  }
  function clear() {
    generation++; data=null; error=''; loading=false;
  }
  function ring(hits,total) {
    const pc=100*hits/total;
    return `<div class="score-ring">
      <svg viewBox="0 0 160 160" aria-hidden="true">
        <circle cx="80" cy="80" r="67" fill="none" stroke="#41615b" stroke-width="11"/>
        <circle cx="80" cy="80" r="67" fill="none" stroke="#bce5b9" stroke-width="11" pathLength="100"
          stroke-dasharray="${pc} 100" transform="rotate(-90 80 80)" />
        <circle cx="80" cy="80" r="67" fill="none" stroke="#1a413d" stroke-width="12" pathLength="${total}"
          stroke-dasharray=".035 .965" transform="rotate(-90 80 80)" />
      </svg><div><strong>${Number(pc.toFixed(1))}<small>%</small></strong><span>联合正确</span></div></div>`;
  }
  function marks() {
    const known=data.pairs.filter(p=>!isUnknown(p));
    const hits=known.filter(p=>p[arm].score.joint).length;
    const correct=data.pairs.filter(p=>p[arm].score.correct).length;
    const refused=data.pairs.filter(p=>isUnknown(p) && p[arm].score.refused_correctly).length;
    const label=arm==='B'?'限定原文编号':'自由填写编号';
    const articles=[...new Set(data.pairs.map(p=>p.article))];
    const item=p=>{
      const kind=verdict(p), [text,symbol]=verdicts[kind];
      const caption=`第 ${p.index} 题 · ${text} · ${p[arm].task}`;
      return `<button type="button" class="score-dot dot-${kind}" aria-label="${esc(caption)}" title="${esc(caption)}"
        aria-pressed="${selected===p.index}" data-method="pair:${p.index}">${symbol}</button>`;
    };
    const row=id=>{
      const name=articleLabels[id.split('-').slice(0,2).join('-')] || id;
      return `<div class="score-row"><span title="${esc(data.articles[id].title)}">${esc(name)}</span>
        ${data.pairs.filter(p=>p.article===id).map(item).join('')}</div>`;
    };
    const legend=Object.entries(verdicts).map(([k,[text,symbol]])=>{
      const n=data.pairs.filter(p=>verdict(p)===k).length;
      return n ? `<span><i class="dot-${k}">${symbol}</i>${text} ${n}</span>` : '';
    }).join('');
    return `<section class="score-board" aria-label="真实作答示例">
      <div class="score-overview">
        <span>${arm} 组 · ${label}</span>${ring(hits,known.length)}
        <dl><div><dt>严格答案</dt><dd>${correct}/${data.pairs.length}</dd></div>
          <div><dt>答案和证据都正确</dt><dd>${hits}/${known.length}</dd></div>
          <div><dt>正确拒答</dt><dd>${refused}/${data.pairs.length-known.length}</dd></div></dl>
      </div>
      <div class="score-matrix">
        <div class="score-controls"><h2>逐题判分</h2><div role="group" aria-label="选择对照条件">
          ${['A','B'].map(k=>`<button type="button" data-method="arm:${k}" aria-pressed="${arm===k}">${k} ${k==='A'?'自由填写':'限定编号'}</button>`).join('')}
        </div></div>
        <p>每格是一道题。点击方格查看答案、证据和得分。</p>
        <div class="score-grid">
          <div class="score-row score-heading"><span></span><b>可答题</b><b>信息不足</b></div>
          ${articles.map(row).join('')}
        </div>
        <div class="score-key">${legend}</div>
      </div></section>`;
  }
  function example() {
    const pair=data.pairs.find(p=>p.index===selected);
    const item=pair[arm], score=item.score, a=item.answer, source=data.articles[pair.article];
    const unanswerable=isUnknown(pair);
    const given=!a ? (item.issue || '响应不可解析') : a.abstain ? '拒答' : [a.answer,a.unit].filter(t=>t!=='' && t!=null).join(' ') || '未提供答案';
    const ids=a?.evidence_ids || [];
    const idsOf = chain=>chain.map(id=>`<code>${esc(id)}</code>`).join(' + ') || '无';
    const support=pair.chains.map(idsOf).join(' 或 ');
    const scorePill=(name,n)=>`<span class="mark-value ${n?'is-right':''}">${name} <b>${n ? 1 : 0}</b></span>`;
    const formula=unanswerable ? scorePill('正确拒答',score.refused_correctly)
      : scorePill('答案',score.correct)+' × '+scorePill('证据',item.evidence_exact)+' = '+scorePill('联合',score.joint);
    const note=score.error?'响应未通过格式检查，本题计零，仍计入分母。':unanswerable?
      '信息不足题单独评价拒答，不计入可答题的联合正确率。':
      !score.correct?'答案未满足严格判分要求。数值题还需核对单位与容差。':
      item.evidence_exact?'答案正确，引用的编号也与一组完整参考证据一致。':'答案正确，但段落编号没有完整匹配参考证据。';
    const refs=new Set([...pair.chains.flat(),...ids]);
    const text=source.paragraphs.filter(p=>refs.has(p.id)).map(p=>
      `<div class="score-passage"><code>${esc(p.id)}</code><p>${esc(p.text)}</p></div>`).join('');
    return `<section class="score-example" aria-live="polite">
      <div class="score-case-top"><span>第 ${pair.index} 题　·　${esc(types[pair.kind])}　·　${esc(source.title)}</span>
        <div class="score-formula">${formula}</div></div>
      <h3>${esc(item.task)}</h3>
      <div class="score-comparison">
        <div><h4>${arm} 组回答</h4><strong>${esc(given)}</strong><div>引用　${idsOf(ids)}</div></div>
        <div><h4>参考答案</h4><strong>${esc(pair.reference)}</strong><div>依据　${unanswerable?'信息不足':support}</div></div>
      </div>
      <p class="score-note">${note}</p>
      <details><summary>查看相关原文与模型原始输出</summary>${text}<pre>${esc(item.raw)}</pre></details>
    </section>`;
  }
  function rules() {
    const intro=state.methodology || '服务端方法文档暂未提供，请检查 /api/methodology。';
    const sections=intro.split(/^##\s+/m);
    return `<section class="method-dims"><h2>六个阅读维度</h2>
      <div class="method-icons">${dimensions.map(([id,name,note,shape])=>`<article>
        <svg viewBox="0 0 24 24" stroke="currentColor" fill="none" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${shape}</svg>
        <div><h3><small>${id}</small>${name}</h3><p>${note}</p></div></article>`).join('')}</div>
      <p class="method-footnote">D1–D5 分别按文章平均，再对五个维度等权平均得到补充指标 U。缺任一维度就不算 U。D6 单独报告。</p>
      </section>
      <section class="method-rules" id="method-rules">
        <h2>评分细则与适用范围</h2>
        <details><summary>答案、证据与联合正确率</summary>
          <p>选择题核对选项，短答题按允许的答案表达计算精确匹配（EM），数值题核对数值、单位和容差。答案词元 F1 描述部分重合，无法判断词序、关系或否定。</p>
          <p>v2 将模型引用的段落编号集与参考证据组逐一比较。完整匹配任一组时 E = 1，其余为 0。答案严格正确时 A = 1。可答题逐题计算联合成功 J = A × E，段落 F1 另报。引用正确也无法证明模型内部的推理过程。</p>
          <p>选择、短答、数值的任务指标分开报告，中英文也分开报告。联合成功与 U 均为本项目补充指标。历史 v1 按原评分版本复核，原文引用的词元重合与 v2 段落匹配分开解读。</p>
        </details>
        <details><summary>拒答、失败与置信度</summary>
          <p>信息不足题报告正确拒答率和实质误答率，可答题另报错误拒答与作答覆盖率。格式错误、请求失败和未完成项保留在计划分母里，不能当作正确拒答。</p>
          <p>Brier 分数取有效置信度与答案正确标记之差的平方均值，越低越好，同时报告有效样本数。用时、P95、调用失败率和词元用量分别观察，受语言、硬件和负载影响。</p>
        </details>
        <details><summary>材料审核、时间隔离与对照条件</summary>
          <p>正式设计含 20 篇开发材料和 100 篇隐藏测试材料。当前公开的 40 篇开发材料只作诊断，隐藏集尚未冻结。正式评测需要独立双人审题和冻结版本。</p>
          <p>固定模型版本并核验发布日期早于文章，结合无文章对照、首发核查、转载排查和实体记忆检查。无文章时答对，仍可能来自常识或猜测，不能单独据此断定训练污染。</p>
          <a href="#library:workspace">查看题库建设</a>
        </details>
        <details id="method-source"><summary>完整方法文档与参考资料</summary>
          <div class="markdown">${markdown(sections[0])}${sections.slice(1).map(block=>{
            const [title,...body]=block.split('\n');
            return `<details><summary>${esc(title)}</summary>${markdown(body.join('\n'))}</details>`;
          }).join('')}</div>
        </details>
      </section>`;
  }
  function content() {
    if (error) return `<div class="notice error" role="alert">示例读取失败。${esc(error)}
      <button type="button" class="button button-small button-secondary" data-method="retry">重新读取</button></div>`;
    if (!data) return '<div class="loading-screen" role="status">正在核对同题对照记录…</div>';
    return marks()+example()+`<div class="method-source"><span>DEV-ID-02 · ${esc(data.design.model)} · 4 篇开发材料，仅供诊断</span>
      <a href="/comparisons?study=dev-id-02">查看完整对照 ${svg('arrow')}</a></div>`;
  }
  function view() {
    return `<div class="method-page"><div class="bank-title"><h1>评价方法</h1>
      <button type="button" class="button button-small button-secondary" data-method="rules">${svg('methodology')}评分细则</button></div>
      <p class="method-lead">用 32 道开发题演示判分。可答题核对答案和证据，信息不足题单独看拒答。</p>
      <div id="method-study">${content()}</div>${rules()}</div>`;
  }
  function action(value) {
    if (value==='rules') {
      const section=document.querySelector('#method-rules');
      const first=section.querySelector('details');
      first.open=true;
      first.querySelector('summary').focus({preventScroll:true});
      section.scrollIntoView({block:'start'});
      return;
    }
    if (value==='retry') { enter(); render(); return; }
    if (!data) return;
    const [key,choice]=value.split(':');
    if (key==='arm' && ['A','B'].includes(choice)) arm=choice;
    else if (key==='pair' && data.pairs.some(p=>p.index===Number(choice))) selected=Number(choice);
    else return;
    const studyNode=document.querySelector('#method-study');
    if (studyNode) {
      studyNode.innerHTML=content();
      studyNode.querySelector('[data-method="'+value+'"]')?.focus({preventScroll:true});
    }
  }
  return {enter,view,action,clear};
};
