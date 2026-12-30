'use strict';

// Pure projection of this run only. Match responses by the complete plan key,
// since different articles and different models reuse question identifiers.
window.renderLiveCharts = function (run, {esc, compact=false}) {
  if (!run?.results?.length && !(run?.plan?.length>=100)) return '';
  const bank=run.snapshots?.bank || {};
  const blind=run.config?.mode==='no_context';
  const proxy=bank.annotation_origin==='external_public_benchmark';
  const kinds={choice:'选择',numeric:'数值',short:'简答',unanswerable:'拒答'};
  const valid=n=>Number.isFinite(n) && n>=0;
  const percent=n=>valid(n)?`${Number((100*n).toFixed(2))}%`:'—';
  const seconds=n=>valid(n)?`${Number(n.toFixed(2))} 秒`:'—';
  const key=r=>JSON.stringify([r.model_id,r.article_id,r.question_id]);
  const questionKey=(a,q)=>JSON.stringify([a,q]);
  const named=new Map((run.snapshots?.models || []).map(m=>[m.id,m.name]));
  const questions=new Map(), languages=new Map();
  for (const a of bank.articles || []) {
    languages.set(a.id,a.language);
    for (const q of a.questions || []) questions.set(questionKey(a.id,q.id),q);
  }
  const results=new Map((run.results || []).map(r=>[key(r),r]));
  const tasks=run.plan?.length?run.plan:run.results;
  const groups=new Map();
  for (const task of tasks) {
    const row=results.get(key(task));
    const q=questions.get(questionKey(task.article_id,task.question_id));
    const kind=q?.kind || row?.kind || task.kind;
    const score=row?.metrics || {};
    const error=!!(row?.error || score.error || score.output_state==='error');
    const confidence=row?.confidence ?? row?.response?.confidence;
    const item={
      task,row,kind,score,error,lang:languages.get(task.article_id) || row?.language,
      confidence:!error && valid(confidence) && confidence<=1 ? confidence : null,
      correct:!error && score.answer_correct===1,
      citation:!error && score.evidence_exact===1,
      joint:!error && score.joint_success===1,
      refused:!error && score.correct_refusal===1,
      hasEvidence:!blind && !!kind && kind!=='unanswerable'
    };
    if (!groups.has(task.model_id)) groups.set(task.model_id,[]);
    groups.get(task.model_id).push(item);
  }
  const n=Math.max(tasks.length,run.progress?.total || 0);
  const pending=run.status!=='completed' || results.size<n;
  const peak=Math.max(0,...(run.results || []).map(r=>valid(r.latency_s)?r.latency_s:0));
  const ratio=(hit,total)=>`${hit} / ${total}`;
  function meter(value,tone='teal') {
    if (!valid(value)) return '<span aria-hidden="true"></span>';
    return `<span class="lc-track lc-${tone}" aria-hidden="true"><i style="width:${Math.min(100,value*100)}%"></i></span>`;
  }
  function stat(label,value) {
    return `<div><span>${label}</span><b>${value}</b></div>`;
  }
  function vitals(items) {
    // Provider counts, never the conservative preflight budget.
    const supplied=k=>items.map(x=>x.row?.[k]).filter(valid);
    const recorded=items.filter(x=>x.row).length;
    const total=k=>{
      const a=supplied(k);
      return a.length?`${a.reduce((s,v)=>s+v,0).toLocaleString('en-US')}${a.length<recorded?`<small>（${a.length} 条）</small>`:''}`:'—';
    };
    const durations=supplied('latency_s');
    const elapsed=durations.length ? durations.reduce((s,t)=>s+t,0)/durations.length : null;
    const notes=[stat(items.length===1?'耗时':'平均耗时',seconds(elapsed)),
      stat('输入 Tokens',total('input_tokens')),stat('输出 Tokens',total('output_tokens'))];
    if (items.length>=100) {
      durations.sort((a,b)=>a-b);
      const conf=items.map(x=>x.confidence).filter(valid);
      const mean=conf.length?conf.reduce((a,b)=>a+b,0)/conf.length:null;
      notes.push(stat('P95 耗时',seconds(durations[Math.ceil(.95*durations.length)-1])),
        stat('平均置信度',percent(mean)),stat('有效置信度',conf.length+' 条'));
    }
    return `<div class="lc-vitals">${notes.join('')}</div>`;
  }
  function gauge(title,value,caption,tone) {
    return `<div class="lc-gauge"><span>${title}</span>${meter(value,tone)}<b>${caption}</b></div>`;
  }
  function cell(title,verdict,positive) {
    const tone=positive==null?'idle':positive?'pass':'miss';
    const icon=positive==null?'−':positive?'✓':'×';
    return `<div class="lc-cell lc-${tone}"><span>${title}</span><b><i aria-hidden="true">${icon}</i>${verdict}</b></div>`;
  }
  function single(x) {
    const {score,error,correct,citation,joint,confidence,hasEvidence,kind,refused}=x;
    const answer=error?'响应错误':kind==='unanswerable'?(refused?'正确拒答':'未正确拒答'):(correct?'答对':'答错');
    const tiles=[cell('答案',answer,correct)];
    if (hasEvidence) {
      tiles.push(cell(proxy?'代理证据':'证据',citation?'匹配':'未匹配',citation));
      tiles.push(cell('联合',joint?'通过':'未通过',joint));
    }
    const bars=[];
    if (kind==='short') bars.push(gauge('短答 F1',score.short_token_f1,percent(score.short_token_f1),'teal'));
    if (hasEvidence) bars.push(gauge(proxy?'代理证据 F1':'证据 F1',score.evidence_f1,percent(score.evidence_f1),'teal'));
    bars.push(gauge('置信度',confidence,percent(confidence),'gold'));
    return `<div class="lc-cells">${tiles.join('')}</div><div class="lc-gauges">${bars.join('')}</div>`;
  }
  function distribution(items) {
    const parts=[
      ['答对','teal',items.filter(x=>x.correct).length],
      ['答错','gold',items.filter(x=>x.row && !x.error && !x.correct).length],
      ['响应错误','rust',items.filter(x=>x.error).length],
      ['未完成','idle',items.filter(x=>!x.row).length]
    ];
    const split=parts.map(([,tone,count])=>`<i class="lc-${tone}" style="width:${count/items.length*100}%"></i>`).join('');
    const legend=parts.map(([name,tone,count])=>`<span class="lc-${tone}"><i></i>${name} ${count}</span>`).join('');
    return `<div class="lc-distribution" aria-hidden="true">${split}</div><div class="lc-legend">${legend}</div>`;
  }
  function scores(items) {
    const usable=items.filter(x=>x.hasEvidence);
    const unknown=items.filter(x=>x.kind==='unanswerable');
    const chart=(name,subset,field)=>{
      const hit=subset.filter(x=>x[field]).length;
      return gauge(name,hit/subset.length,ratio(hit,subset.length));
    };
    const bars=[chart('答案正确',items,'correct')];
    if (usable.length) {
      bars.push(chart(proxy?'代理证据匹配':'证据匹配',usable,'citation'),chart('联合正确',usable,'joint'));
    }
    if (unknown.length) bars.push(chart('正确拒答',unknown,'refused'));
    return `${distribution(items)}<div class="lc-gauges">${bars.join('')}</div>`;
  }
  function grid(items) {
    const cited=items.some(x=>x.hasEvidence);
    const rows=items.map(x=>{
      const {task,row,kind,error,correct,citation,hasEvidence,confidence}=x;
      const verdict=!row?'未完成':error?'响应错误':correct?'答对':'答错';
      const tone=!row?'idle':error?'error':correct?'pass':'miss';
      const reference=!hasEvidence || !row?'—':citation?'匹配':'未匹配';
      const caption=[task.article_id,task.question_id,row?.presented_question||row?.prompt].filter(Boolean).join(' · ');
      return `<tr><th scope="row" title="${esc(caption)}">${esc(task.question_id)} ${esc(kinds[kind] || '')}</th>
        <td><span class="lc-tag lc-${tone}">${verdict}</span></td>
        ${cited?`<td>${reference}</td>`:''}<td>${percent(confidence)}</td>
        <td><div class="lc-speed">${meter(peak && valid(row?.latency_s)?row.latency_s/peak:null,'blue')}${seconds(row?.latency_s)}</div></td></tr>`;
    });
    return `<h3>逐题表现</h3><div class="lc-scroller" tabindex="0" role="region" aria-label="逐题表现与耗时对比">
      <table><thead><tr><th>题号</th><th>答案</th>${cited?`<th>${proxy?'代理证据':'证据'}</th>`:''}<th>置信度</th><th>耗时</th></tr></thead>
      <tbody>${rows.join('')}</tbody></table></div>`;
  }
  function batchProgress(items) {
    const done=items.filter(x=>x.row);
    const left=items.length-done.length;
    const times=done.map(x=>x.row.latency_s).filter(t=>valid(t) && t>0);
    let estimate='';
    if (run.status==='running' && left && times.length>=3) {
      const remaining=times.reduce((a,b)=>a+b,0)*left/times.length;
      const duration=remaining>=3600?`${(remaining/3600).toFixed(1)} 小时`:
        remaining>=60?`${Math.ceil(remaining/60)} 分钟`:`${Math.ceil(remaining)} 秒`;
      estimate=`<span>预计还需 ${duration}（按本模型平均耗时，不含排队）</span>`;
    }
    return `<div class="lc-progress"><strong>已记录 ${ratio(done.length,items.length)}</strong>
      <span>剩余 ${left} 题</span>${estimate}
      ${pending?'':'<b>答案正确率 '+percent(items.filter(x=>x.correct).length/items.length)+'</b>'}</div>`;
  }
  function matrix(items) {
    const cols=items.length>160?32:20;
    const cells=items.map((x,i)=>{
      const [tone,title]=!x.row?['idle','未完成']:x.error?['rust','响应错误']:x.correct?['teal','答对']:['gold','答错'];
      return `<rect x="${i%cols*10}" y="${Math.floor(i/cols)*10}" width="8" height="8" rx="1.5" class="lc-${tone}">
        <title>${i+1} · ${esc(x.task.article_id)} / ${esc(x.task.question_id)} · ${title} · ${seconds(x.row?.latency_s)}</title></rect>`;
    });
    return `<div class="lc-map-wrap">
      <h3>逐题表现</h3><p>按计划顺序，每行 ${cols} 题。悬停查看题号与耗时。</p>
      <svg class="lc-matrix" viewBox="0 0 ${cols*10} ${Math.ceil(items.length/cols)*10}"
        role="img" aria-label="${items.length} 题作答分布，颜色同上方答题统计">${cells.join('')}</svg></div>`;
  }
  function breakdown(items) {
    const section=(name,subset)=>{
      if (!subset.length) return '';
      const hit=subset.filter(x=>x.correct).length;
      const done=subset.filter(x=>x.row).length;
      return `<tr><th scope="row">${name}</th><td>${meter(hit/subset.length)}</td>
        <td>${ratio(hit,subset.length)}</td><td>${ratio(done,subset.length)}</td></tr>`;
    };
    const dimensions=Object.entries(kinds).map(([k,n])=>section(n,items.filter(x=>x.kind===k)));
    const languages=[['zh','中文'],['en','英文']].map(([k,n])=>section(n,items.filter(x=>x.lang===k)));
    return `<div class="lc-breakdown"><h3>题型与语言</h3><table>
      <thead><tr><th>分组</th><th></th><th>答对 / 计划</th><th>已记录 / 计划</th></tr></thead>
      <tbody>${dimensions.join('')}</tbody><tbody>${languages.join('')}</tbody></table></div>`;
  }
  function modelChart([id,items]) {
    const name=named.get(id) || items.find(x=>x.row?.model_name)?.row.model_name || id;
    const header=compact && groups.size===1?'':`<h3 class="lc-model">${esc(name)}</h3>`;
    const batch=items.length>=100;
    return `<article class="lc-model-chart">${header}${batch?batchProgress(items):''}
      ${items.length===1 && items[0].row?single(items[0]):scores(items)}
      ${vitals(items)}${batch?'<div class="lc-batch">'+matrix(items)+breakdown(items)+'</div>':items.length>1?grid(items):''}</article>`;
  }
  const caveat=blind?'无文章，不评证据。':proxy?'公开题库使用代理证据。':
    tasks.length===1 && run.results[0].kind==='unanswerable'?'信息不足题只检查拒答。':
    '证据与联合只看可答题。';
  return `<section class="lc-panel ${compact?'lc-compact':''}" aria-label="本轮结果图">
    <div class="lc-top"><h2>本轮结果图</h2><span>${pending?'暂计 · ':''}${ratio(results.size,n)} 已记录</span></div>
    <div class="lc-model-grid">${[...groups].map(modelChart).join('')}</div>
    <p class="lc-caption">${pending?'未完成和响应错误均按计划计零。':''}${caveat}置信度由模型自报，横线表示不适用或未提供。</p></section>`;
};
