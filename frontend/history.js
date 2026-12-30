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
