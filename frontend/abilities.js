'use strict';

// One cohort uses identical questions, prompt settings and historical grading rules.
window.createAbilities = function ({api, state, esc, svg, render}) {
  const first='20261025:dev-expanded-20261020:160';
  const names={
    'qwen25-15b':'Qwen2.5 1.5B', 'qwen25-3b':'Qwen2.5 3B', 'qwen25-7b':'Qwen2.5 7B',
    'qwen25-14b':'Qwen2.5 14B', 'gemma2-9b':'Gemma 2 9B', 'phi35-mini':'Phi-3.5 Mini',
    'llama31-8b':'Llama 3.1 8B', 'yi15-6b':'Yi-1.5 6B', 'mistral03-7b':'Mistral 7B',
    'internlm25-7b':'InternLM2.5 7B', 'internlm25-7b-official2024':'InternLM2.5 7B · GGUF'
  };
  const banks={
    'dev-pilot-v2':'试测题', 'dev-expanded-20261020':'近期开发题', 'dev-recent-additions-20261024':'新增开发题',
    'dev-counterfactual-20261020':'同源改文题', 'reference-cmrc2018-20261025':'CMRC 2018',
    'reference-squad2-20261025':'SQuAD 2.0'
  };
  const skills={choice:'选择',short:'简答',numeric:'数值',evidence:'证据',unanswerable:'正确拒答',joint:'联合正确'};
  const languages={all:'全部',zh:'中文',en:'英文'};
  const kinds={all:'全部题型',choice:'选择题',short:'简答题',numeric:'数值题',unanswerable:'信息不足题',answerable:'全部可答题'};
  const ink=['#257b70','#bf7231','#6779b4','#a45b78','#558444','#4986a1','#907042','#8265ab'];
  const pct=x=>x==null?'—':`${Number(x.toFixed(2))}%`;
  const fraction=s=>s.n?`${s.hit} / ${s.n}`:'无样本';
  const dot=m=>`<i class="ab-dot" style="--tone:${m.color}" aria-hidden="true"></i>`;
  const label=m=>`<span class="ab-name" title="${esc(m.name)}">${dot(m)}${esc(m.label)}</span>`;
  const option=(id,text,selected)=>`<option value="${esc(id)}"${selected===id?' selected':''}>${esc(text)}</option>`;
  const pill=(value,text,pressed,disabled=false)=>
    `<button type="button" data-ab="${esc(value)}" aria-pressed="${pressed}"${disabled?' disabled':''}>${text}</button>`;
  let generation=0, data=null, cohort=first, error='', preview=false;
  let lang='all', selected=new Set(), radar=[], page=0, filter='all', kind='all';
  const active=home=>home ? ['overview','batch'].includes(state.route) : state.route==='experiment' && state.routeId==='abilities';
  const group=()=>data.groups.find(g=>g.id===data.cohort);
  const reference=()=>group().bank.startsWith('reference-');
  const indices=(language='all')=>data.questions.flatMap((q,i)=>language==='all'||q.lang===language?[i]:[]);
  const applicable=(q,key)=>key==='all' || q.kind===key ||
    (['answerable','evidence','joint'].includes(key) && q.kind!=='unanswerable');
  function measure(m,rows,key='all',blind=false) {
    const used=rows.filter(i=>applicable(data.questions[i],key));
    const hit=used.reduce((n,i)=>{
      const a=(blind?m.blind:m.answers)[i];
      if (a.error) return n;
      if (key==='evidence') return n+a.evidence_correct;
      if (key==='joint') return n+a.correct*a.evidence_correct;
      return n+a.correct;
    },0);
    return {hit,n:used.length,rate:used.length ? 100*hit/used.length : null};
  }
  function summaries() {
    const rows=indices(lang), zh=indices('zh'), en=indices('en');
    const models=data.models.filter(m=>selected.has(m.id)).map(m=>{
      const bySkill={};
      for (const key of Object.keys(skills)) bySkill[key]=measure(m,rows,key);
      return {...m,bySkill,score:measure(m,rows),errors:rows.filter(i=>m.answers[i].error).length,
        zh:measure(m,zh),en:measure(m,en)};
    }).sort((a,b)=>b.score.hit-a.score.hit);
    return {rows,models};
  }
  function resetView() {
    selected=new Set(data.models.map(m=>m.id));
    lang=filter=kind='all';
    radar=summaries().models.slice(0,2).map(m=>m.id);
    chooseExample();
  }
  function clear() {
    generation++;
    data=null; error=''; cohort=first; preview=false;
    selected.clear();
  }
  async function load(home=false, key=home?first:cohort) {
    const ticket=++generation;
    data=null; error=''; preview=home; cohort=key;
    try {
      const d=await api('/api/history/abilities?cohort='+encodeURIComponent(key));
      if (ticket!==generation || !active(home)) return;
      const g=d.groups.find(x=>x.id===key);
      if (d.cohort!==key || !g || !g.n || g.n!==d.questions.length || g.models!==d.models.length ||
          d.models.some(m=>m.answers.length!==g.n || m.blind.length!==g.n)) throw new Error('题目和模型记录未能对齐。');
      d.models.forEach((m,i)=>{
        m.label=names[m.id] || m.name;
        m.color=ink[i%ink.length];
      });
      data=d;
      resetView();
    } catch(e) {
      if (ticket===generation) { error=e.message; data=null; }
    } finally {
      if (ticket===generation && active(home)) render();
    }
  }
  function notice() {
    return error ? `<div class="notice error" role="alert">无法读取同题成绩。${esc(error)}
        <button type="button" class="button button-secondary button-small" data-ab="retry">重新读取</button></div>` :
      '<div role="status" class="ab-wait">正在核对同题答卷…</div>';
  }
  function bar(score) {
    return `<span class="ab-track" aria-hidden="true"><i style="width:${score.rate||0}%"></i></span>`;
  }
  function sampleLink() {
    if (!data || !preview) return '';
    const model=summaries().models[0];
    if (!model?.run) return '';
    return `<a href="#experiment:record:${esc(model.run)}">查看 ${group().n} 题历史实测图 ${svg('arrow')}</a>`;
  }
  function home() {
    const head=`<div class="ov-panel-head"><h2>模型能力对比</h2><a href="#experiment:abilities">完整能力对比 ${svg('arrow')}</a></div>`;
    if (!data || !preview) return `<section class="ov-panel ab-home">${head}${notice()}</section>`;
    const {models}=summaries(), g=group();
    const columns=m=>[m.zh,m.en,m.bySkill.unanswerable];
    const best=columns(models[0]).map((_,i)=>Math.max(...models.map(m=>columns(m)[i].rate)));
    return `<section class="ov-panel ab-home" aria-label="同题模型表现">${head}
      <div class="ab-homegrid">
        <div class="ab-hrow ab-hlabels"><span>10.25 · ${esc(banks[g.bank])}</span><span>整体正确率</span><span>中文</span><span>英文</span><span>正确拒答</span></div>
        ${models.map(m=>`<div class="ab-hrow" style="--tone:${m.color}">
          <a class="ab-plot" href="#experiment:record:${esc(m.run)}" aria-label="查看${esc(m.label)} 的 ${g.n} 题结果图">${label(m)}</a><div class="ab-hbar">${bar(m.score)}<b>${pct(m.score.rate)}</b></div>
          ${columns(m).map((s,i)=>`<strong class="ab-hscore${s.rate===best[i]?' ab-best':''}" title="${fraction(s)}">${pct(s.rate)}</strong>`).join('')}
        </div>`).join('')}
      </div>
      <p class="ab-caption">同一套 ${g.n} 道题，中文 ${models[0].zh.n} 道、英文 ${models[0].en.n} 道。正确拒答只看 ${models[0].bySkill.unanswerable.n} 道信息不足题。响应错误计零。点模型名看逐题图。</p>
    </section>`;
  }
  function controls(models,rows) {
    const g=group(), days=[...new Set(data.groups.map(x=>x.day))];
    const tabs=Object.entries(languages).map(([id,title])=>
      pill('lang:'+id,title,lang===id,!indices(id).length)).join('');
    const note=reference()?'公开参考 · 证据由答案位置推算，不等同于人工支持链。':
      '开发诊断 · 参考答案待独立复核，不作正式排名。';
    return `<section class="ab-panel ab-controls" aria-label="选择对比范围">
      <div class="ab-selects">
        <label>轮次<select id="ab-round">${days.map(d=>option(d,`10 月 ${d.slice(-2)} 日`,g.day)).join('')}</select></label>
        <label>题库<select id="ab-bank">${data.groups.filter(x=>x.day===g.day).map(x=>
          option(x.id,`${banks[x.bank]} · ${x.n} 题`,g.id)).join('')}</select></label>
        <div class="ab-switch" role="group" aria-label="题目语言">${tabs}</div>
      </div>
      <div class="ab-models" role="group" aria-label="选择同题模型，至少保留两项">
        ${data.models.map(m=>pill('model:'+m.id,label(m),selected.has(m.id),selected.size===2 && selected.has(m.id))).join('')}
        ${selected.size<data.models.length?'<button data-ab="reset-models" type="button">全选</button>':''}
      </div>
      <div class="ab-context"><span><b>${models.length} 种配置 · ${rows.length} 道同题</b>　${note}</span>
        <button type="button" class="ab-link" data-ab="see">看同题答卷 ${svg('arrow')}</button></div>
    </section>`;
  }
  function scores(models) {
    return `<section class="ab-panel ab-scores"><h2>答题正确率</h2>
      <p class="ab-note">提供原文，按归档时的评分规则计分</p>
      <div class="ab-ranks">${models.map(m=>`<div class="ab-rank" style="--tone:${m.color}">
        <div>${label(m)}<b>${pct(m.score.rate)}</b></div>${bar(m.score)}
        <div><span>答对 ${fraction(m.score)} 题</span><span>${m.errors} 次响应错误</span></div>
      </div>`).join('')}</div>
      <p class="ab-caption">条长按 0–100% 绘制，响应错误计零并保留在分母中。</p>
    </section>`;
  }
  function radarChart(models) {
    const pair=radar.map(id=>models.find(m=>m.id===id));
    const axes=Object.keys(skills).filter(k=>k!=='joint' && models[0].bySkill[k].n);
    const title='<h2>能力雷达图</h2>';
    if (axes.length<3) return `<section class="ab-panel">${title}<p class="ab-wait">当前题目不足三个维度，已保留热力图中的有效成绩。</p></section>`;
    const angle=i=>Math.PI*2*i/axes.length;
    const point=(i,r)=>[179+r*Math.sin(angle(i)),131-r*Math.cos(angle(i))].map(v=>Number(v.toFixed(2)));
    const ring=rate=>axes.map((k,i)=>point(i,rate(k))).join(' ');
    const pick=pair.map((m,i)=>`<label>${dot(m)}<select id="ab-pick-${i}" aria-label="雷达图模型 ${i+1}">
      ${models.map(x=>option(x.id,x.label,m.id)).join('')}</select></label>`).join('');
    const desc=pair.map(m=>m.label+' '+axes.map(k=>skills[k]+pct(m.bySkill[k].rate)).join('、')).join('。');
    return `<section class="ab-panel ab-radar">${title}
      <div class="ab-keys">${pick}</div>
      <svg viewBox="0 0 358 258" class="ab-web" role="img" aria-label="${esc(desc)}">
        ${[100,75,50,25].map(n=>`<polygon points="${ring(()=>n)}" fill="${n===100?'#f6f8f2':'none'}" stroke="#cddbd3"/>`).join('')}
        ${axes.map((k,i)=>{
          const [x,y]=point(i,100),[tx,ty]=point(i,122);
          return `<path d="M179 131 L${x} ${y}" stroke="#d4dfd9"/>
          <text x="${tx}" y="${ty+5}" text-anchor="middle">${skills[k]}</text>`;
        }).join('')}
        ${pair.map((m,j)=>`<polygon points="${ring(k=>m.bySkill[k].rate)}" stroke="${m.color}" stroke-width="2.5"
          fill="${m.color}" fill-opacity=".12" ${j?'stroke-dasharray="6 3"':''}/>
          ${axes.map((k,i)=>{
            const [x,y]=point(i,m.bySkill[k].rate);
            return j?`<circle cx="${x}" cy="${y}" r="3.3" fill="${m.color}" stroke="white"/>`:
              `<rect x="${x-4}" y="${y-4}" width="8" height="8" fill="${m.color}" stroke="white"/>`;
          }).join('')}`).join('')}
        <text x="172" y="85" text-anchor="end" class="ab-grid-text">50%</text>
      </svg>
      <p class="ab-caption">中心 0%，外圈 100%。${axes.length<5?'已略去无适用题的维度。':''}各项分值见下方热力图。</p>
    </section>`;
  }
  function heatmap(models) {
    const keys=Object.keys(skills);
    function cell(m,k) {
      const s=m.bySkill[k];
      if (!s.n) return '<td class="ab-missing" title="没有适用的题目">—</td>';
      const bin=Math.min(4,Math.floor(s.rate/20));
      return `<td><button type="button" data-ab="heat:${k}:${m.id}" class="ab-level-${bin}"
        aria-label="${esc(m.label)} ${skills[k]} ${pct(s.rate)}，查看同题作答">${pct(s.rate)}<small>${fraction(s)}</small></button></td>`;
    }
    return `<section class="ab-panel ab-heat">
      <div class="ab-top"><h2>能力热力图</h2>
        <span class="ab-key">0% ${[0,1,2,3,4].map(i=>`<i class="ab-level-${i}"></i>`).join('')} 100%</span></div>
      <p class="ab-note">点任一色块查看对应题目和原始回答。横线表示没有适用题。</p>
      <div class="ab-scroll" role="region" tabindex="0" aria-label="各模型分项正确率">
        <table><thead><tr><th scope="col">模型配置</th>${keys.map(k=>`<th scope="col">${skills[k]}</th>`).join('')}</tr></thead>
        <tbody>${models.map(m=>`<tr><th scope="row">${label(m)}</th>${keys.map(k=>cell(m,k)).join('')}</tr>`).join('')}</tbody></table>
      </div>
      <p class="ab-caption">证据按整组段落编号完全匹配计分。联合正确要求答案和证据都对，两项都只看可答题。${reference()?'本组证据由公开答案位置推算，只作辅助。':''}</p>
    </section>`;
  }
  function pairBar(title,score,tone) {
    return `<div class="ab-pair-row" style="--tone:${tone}"><span>${title}</span>${bar(score)}<b>${pct(score.rate)}</b>
      <span>${fraction(score)}</span></div>`;
  }
  function bilingual(models) {
    return `<section class="ab-panel"><h2>中英文表现</h2>
      <p class="ab-note">同一题库的两种语言分别统计，保留全组题目。</p>
      <div class="ab-pairs">${models.map(m=>`<div>${label(m)}
        ${pairBar('中文',m.zh,'#317c70')}${pairBar('英文',m.en,'#c48a47')}</div>`).join('')}</div></section>`;
  }
  function paired(models,rows) {
    const common=rows.filter(i=>models.every(m=>m.blind[i]));
    const title='<h2>有无文章对照</h2>';
    if (!common.length) return `<section class="ab-panel">${title}
      <p class="ab-wait">这组没有同题的无文章记录。选择「近期开发题 · 160 题」查看配对结果。</p>
      <button type="button" data-ab="default" class="ab-link">查看 10 月 25 日的对照 ${svg('arrow')}</button></section>`;
    return `<section class="ab-panel">${title}
      <p class="ab-note">只比较两次都测过的 ${common.length} 题。差值为有文章减去无文章。</p>
      <div class="ab-pairs">${models.map(m=>{
        const withText=measure(m,common), blind=measure(m,common,'all',true);
        const diff=Number(((withText.hit-blind.hit)*100/common.length).toFixed(2));
        return `<div><div class="ab-top">${label(m)}
          <strong class="${diff<0?'ab-loss':'ab-gain'}">${diff>0?'+':''}${diff} 个百分点</strong></div>
          ${pairBar('有文章',withText,'#317c70')}${pairBar('无文章',blind,'#98aba3')}</div>`;
      }).join('')}</div>
      <button type="button" data-ab="open-paired" class="ab-link">查看配对答卷 ${svg('arrow')}</button>
    </section>`;
  }
  function questionList() {
    const {models,rows}=summaries();
    return rows.filter(i=>applicable(data.questions[i],kind) && (
      filter==='diff'?new Set(models.map(m=>m.answers[i].correct)).size>1:
      filter==='paired'?models.every(m=>m.blind[i]):true));
  }
  function chooseExample() {
    const {models}=summaries(), list=questionList();
    // Prefer a disagreement with valid responses over a formatting error.
    page=list.find(i=>models.every(m=>!m.answers[i].error) && new Set(models.map(m=>m.answers[i].correct)).size>1)
      ?? list[0] ?? -1;
  }
  function citation(ids) {
    return ids?.length ? ids.map(id=>`<code>${esc(id)}</code>`).join(' ') : '未引用';
  }
  function answer(m,i,blind=false) {
    const a=(blind?m.blind:m.answers)[i];
    const url=`#experiment:record:${blind?m.blind_run:m.run}:${a.attempt}`;
    const verdict=a.error?'响应错误':a.correct?'答对':'答错';
    const content=a.abstain ? '拒答'+(a.answer?' · '+a.answer:'') : a.answer||'未返回答案';
    return `<div class="ab-reply">
      <div class="ab-top"><b>${blind?'无文章':'有文章'}</b>
        <span class="${a.correct?'ab-gain':'ab-loss'}">${verdict}</span></div>
      <p>${esc(content)}</p>
      ${a.error?`<small class="ab-loss">${esc(a.error)}</small>`:''}
      ${blind?'':`<div class="ab-cites">${a.evidence_correct==null?'引用记录':a.evidence_correct?'证据匹配':'证据未匹配'} · ${citation(a.evidence)}</div>`}
      <a class="ab-link" href="${esc(url)}" target="_blank" rel="noopener">原始答卷与评分 ↗</a></div>`;
  }
  function answers(models,rows) {
    const list=questionList(), index=list.indexOf(page), q=data.questions[page];
    const match=rows.some(i=>models.every(m=>m.blind[i]));
    const options=Object.entries(kinds).filter(([k])=>rows.some(i=>applicable(data.questions[i],k)));
    return `<section class="ab-panel ab-reader" id="ab-reader" tabindex="-1">
      <div class="ab-top"><h2>同题答卷</h2><div class="ab-switch" role="group" aria-label="对照方式">
        ${pill('all','全部',filter==='all')}${pill('diff','答案得分不同',filter==='diff')}${pill('paired','有无文章',filter==='paired',!match)}</div></div>
      <div class="ab-browse"><select id="ab-kind" aria-label="筛选题型">${options.map(([k,v])=>option(k,v,kind)).join('')}</select>
      <select id="ab-question" aria-label="选择同一道题" ${list.length?'':'disabled'}>${list.map((i,j)=>{
        const item=data.questions[i];
        return option(i,`${j+1} / ${list.length}　${item.id} · ${item.prompt.slice(0,85)}　${item.title}`,page);
      }).join('')}</select>
      <button type="button" data-ab="prev" ${index<1?'disabled':''}>上一题</button>
      <button type="button" data-ab="next" ${index>=list.length-1?'disabled':''}>下一题</button></div>
      ${!q?'<p class="ab-wait">没有符合条件的答卷。试试其他题型或切换到「全部」。</p>':`
        <div class="ab-prompt"><div class="ab-note">${languages[q.lang]} · ${esc(q.title)} · ${esc(q.id)}</div>
          <h3>${esc(q.prompt)}</h3>
          ${q.options?`<ul>${q.options.map(o=>`<li>${esc(o)}</li>`).join('')}</ul>`:''}
          <div>参考答案　<b>${esc(q.gold)}</b></div>
          ${q.evidence?.length?`<div class="ab-cites">参考证据　${q.evidence.map(citation).join(' 或 ')}</div>`:''}</div>
        <div class="ab-replies" style="--cols:${models.length===3?3:2}">${models.map(m=>
          `<article>${label(m)}${answer(m,page)}${filter==='paired'?answer(m,page,true):''}</article>`).join('')}</div>`}
      </section>`;
  }
  function panels() {
    const {models,rows}=summaries();
    return `${controls(models,rows)}
      <div class="ab-columns">${scores(models)}${radarChart(models)}</div>
      ${heatmap(models)}
      <div class="ab-columns">${bilingual(models)}${paired(models,rows)}</div>
      ${answers(models,rows)}`;
  }
  function view() {
    return `<div id="ab-root" class="ab-page">${!data || preview ? notice() : panels()}</div>`;
  }
  function repaint(focus,jump=false) {
    const root=document.querySelector('#ab-root');
    if (!root) return;
    root.innerHTML=panels();
    const target=root.querySelector(jump?'#ab-reader':focus);
    target?.focus({preventScroll:true});
    if (jump) target?.scrollIntoView({block:'start'});
  }
  function switchGroup(key) {
    const result=load(false,key);
    render();
    return result;
  }
  function action(value) {
    if (value==='retry') return load(preview);
    if (!data || preview || !active(false)) return;
    const [cmd,id,model]=value.split(':');
    let jump=false;
    if (cmd==='default') return switchGroup(first);
    if (cmd==='see') jump=true;
    else if (cmd==='lang' && languages[id] && indices(id).length) {
      lang=id; filter=kind='all'; chooseExample();
    } else if (cmd==='model' || cmd==='reset-models') {
      if (cmd==='reset-models') selected=new Set(data.models.map(m=>m.id));
      else if (selected.has(id)) {
        if (selected.size<=2) return;
        selected.delete(id);
      } else selected.add(id);
      radar=[...new Set([...radar.filter(k=>selected.has(k)),...summaries().models.map(m=>m.id)])].slice(0,2);
      chooseExample();
    } else if (cmd==='heat') {
      kind=['joint','evidence'].includes(id)?'answerable':id;
      filter='all';
      const m=data.models.find(x=>x.id===model);
      // Open a relevant unsuccessful answer if there is one, including evidence-only errors.
      const list=questionList();
      page=list.find(i=>measure(m,[i],id).hit===0) ?? list[0];
      jump=true;
    } else if (cmd==='open-paired') {
      filter='paired'; kind='all'; chooseExample(); jump=true;
    } else if (['all','diff','paired'].includes(cmd)) {
      filter=cmd; chooseExample();
    } else if (cmd==='next' || cmd==='prev') {
      const list=questionList();
      page=list[list.indexOf(page)+(cmd==='next'?1:-1)] ?? page;
    }
    repaint(`[data-ab="${value}"]`,jump);
  }
  function change({id,value}) {
    if (!data || preview || !active(false)) return;
    if (id==='ab-round') {
      const groups=data.groups.filter(x=>x.day===value);
      const match=groups.find(x=>x.bank===group().bank && x.n===group().n) ||
        groups.find(x=>x.bank==='dev-expanded-20261020');
      return switchGroup(match.id);
    }
    if (id==='ab-bank') return switchGroup(value);
    if (id==='ab-kind') {
      kind=value; chooseExample();
    } else if (id==='ab-question') {
      if (questionList().includes(Number(value))) page=Number(value);
    } else if (id==='ab-pick-0' || id==='ab-pick-1') {
      const index=Number(id.slice(-1));
      if (radar[1-index]===value) radar.reverse();
      else radar[index]=value;
    } else return;
    repaint('#'+id);
  }
  return {load,home,sampleLink,view,action,change,clear};
};
