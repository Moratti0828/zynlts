'use strict';
const $ = id => document.getElementById(id);
const data = JSON.parse($('payload').textContent);
const constrained = data.design.protocol === 'DEV-ID-02';
const names = constrained ? {A:'A　自由填写编号', B:'B　限定原文编号'} : {A:'A　原版',B:'B　试审版'};
$('study').textContent = data.design.protocol+'　/　开发集试跑';
if (constrained) {
  document.title = 'Reading Bench · 段落编号约束对比';
  $('heading').textContent = '段落编号约束对比';
  $('limits').textContent = '两版消息完全相同。B 只把可填编号限制在文章的全部段落中，仍允许不引用。编号合法不能证明段落选对。四篇材料均为公开开发题，未独立人审。';
  $('scope').replaceChildren(...[['','所有输入'],['invalid','任一版引用未知编号'],
    ['missing','B 未引用段落'],['mismatch','B 编号合法但证据不符'],
    ['unsupported','B 答对但证据不符'],['issue','任一版响应错误']].map(([v,t])=>{
    const o=el('option',t);o.value=v;return o;
  }));
}
for (const k of ['A','B']) $(k.toLowerCase()+'-label').textContent = names[k];
const kinds = {choice:'选择题',numeric:'数值题',short:'短答题',unanswerable:'信息不足'};
let labels;
const descriptions = {
  answer: ['仅 A 答对','仅 B 答对','都答错','都答对'],
  evidence: ['仅 A 匹配','仅 B 匹配','都未匹配','都匹配'],
  joint: ['仅 A 达标','仅 B 达标','都未达标','都达标']
};
const colors = {A_only:'#4d629f',B_only:'#087c69',neither:'#ce8e4c',both:'#9aaca7'};
function el(tag, value, cls) {
  const node = document.createElement(tag);
  if (value !== undefined) node.textContent = value;
  if (cls) node.className = cls;
  return node;
}
function outcome(p) {
  return ['neither','B_only','A_only','both'][2*hit(p.A) + hit(p.B)];
}
function hit(v) {
  return state.metric==='answer' ? v.score.correct : state.metric==='joint' ? v.score.joint : Number(v.evidence_exact);
}
function badId(p, k) {
  const known = new Set(data.articles[p.article].paragraphs.map(p=>p.id));
  return p[k].answer?.evidence_ids.some(id=>!known.has(id)) || false;
}
function changed(p) {return p.A.messages_sha256 !== p.B.messages_sha256;}
function matchesScope(p, scope) {
  if (!scope) return true;
  if (scope==='issue') return p.A.score.error || p.B.score.error;
  if (scope==='invalid') return badId(p,'A') || badId(p,'B');
  if (scope==='changed' || scope==='unchanged') return changed(p) === (scope==='changed');
  if (p.kind==='unanswerable' || p.B.score.error || p.B.evidence_exact) return false;
  if (scope==='unsupported') return p.B.score.correct === 1;
  if (scope==='missing') return p.B.answer.evidence_ids.length === 0;
  return scope==='mismatch' && p.B.answer.evidence_ids.length > 0 && !badId(p,'B');
}
function matches(p) {
  const lang = $('lang').value, kind = $('kind').value, scope = $('scope').value;
  return (!lang || data.articles[p.article].language === lang) && (!kind || p.kind === kind)
    && (state.result === 'all' || outcome(p) === state.result)
    && matchesScope(p,scope);
}
function renderArm(p, key) {
  const v = p[key], a = v.answer, issue = v.score.error, ok = v.score.correct;
  const arm = el('article',undefined,'arm'), bar = el('div',undefined,'spread');
  bar.append(el('h3',names[key],key.toLowerCase()),
             el('span',issue ? '响应错误' : ok ? '回答正确' : '回答错误','tag '+(issue ? 'error' : ok ? 'pass' : 'miss')));
  const result = el('div',undefined,'result');
  result.append(el('small','模型作答'),el('p',issue ? '未通过格式检查' :
    a.abstain ? '拒答' : a.answer + (a.unit ? ' '+a.unit : ''), 'answer'));
  if (issue) result.append(el('p',v.issue || '响应不符合评分要求'));
  else {
    result.append(el('p','引用段落　'+(a.evidence_ids.join('、') || '无'),'muted'));
    if (badId(p,key)) result.append(el('span','有编号未与原文匹配','tag miss'));
    if (p.kind !== 'unanswerable') result.append(el('p',
      '证据完全匹配　'+(v.evidence_exact ? '是' : '否')+'　·　答案与证据同时正确　'+(v.score.joint ? '是' : '否'),'muted'));
    result.append(el('p','置信度　'+a.confidence,'muted'));
  }
  const more = el('details');
  more.append(el('summary','原始响应与令牌用量'),el('pre',v.raw),
              el('small','输入 '+v.input_tokens+' · 输出 '+v.output_tokens+' tokens'),
              el('pre','消息 SHA-256　'+v.messages_sha256+'\n输出格式 SHA-256　'+v.format_sha256));
  arm.append(bar,el('p',v.task,'task'),result,more);
  return arm;
}
function draw() {
  const p = state.list[state.i], n = state.list.length;
  $('pair').hidden = !p;
  $('empty').hidden = !!p;
  $('prev').disabled = !p || state.i === 0;
  $('next').disabled = !p || state.i === n-1;
  $('jump').disabled = !p;
  $('count').textContent = p ? '第 '+(state.i+1)+' / '+n+' 题' : '0 题';
  if (!p) return;
  $('jump').value = String(state.i);
  const doc = data.articles[p.article];
  $('title').textContent = doc.title;
  $('question-meta').textContent = [p.article+' / '+p.id,kinds[p.kind],changed(p) ? '题面有改动' : '题面相同',labels[outcome(p)]].join('　·　');
  $('arms').replaceChildren(renderArm(p,'A'),renderArm(p,'B'));
  $('reference').textContent = p.reference;
  $('chains').textContent = p.chains.length ? '可接受的完整段落组合　'+p.chains.map(c=>c.join(' + ')).join(' 或 ') :
    '原文信息不足。拒答时证据列表应为空。';
  $('passage').open = false;
  const gold = new Set(p.chains.flat());
  $('text').replaceChildren(...doc.paragraphs.map(para=>{
    const row = el('div',undefined,gold.has(para.id) ? 'para ref' : 'para');
    const tags = [para.id];
    if (gold.has(para.id)) tags.push('参考证据');
    for (const k of ['A','B']) if (p[k].answer?.evidence_ids.includes(para.id)) tags.push(k+' 引用');
    row.append(el('small',tags.join('　·　')),el('p',para.text));
    return row;
  }));
  $('text').scrollTop = 0;
}
function filter() {
  state.i = 0;
  state.list = ordered.filter(matches);
  for (const [result,button] of Object.entries(buttons)) button.setAttribute('aria-pressed',String(state.result===result));
  $('jump').replaceChildren(...state.list.map((p,i)=>{
    const option = el('option', String(p.index).padStart(2,'0')+'　'+p.id+' · '+labels[outcome(p)]+'　'+p.A.task.split('\n')[0]);
    option.value = String(i);
    return option;
  }));
  const matched = state.list.length;
  const score = k => state.list.reduce((n,p)=>n+hit(p[k]),0);
  $('subset').textContent = !matched || matched === ordered.length ? '' :
    '筛选后 '+matched+' 题中，当前指标达标数为 A '+score('A')+' 题，B '+score('B')+' 题。';
  draw();
}
const state = {result:'all',i:0,list:[],metric:constrained ? 'evidence' : 'answer'};
let ordered = [], buttons = {};
function setMetric(metric) {
  state.metric=metric;
  const [A_only, B_only, neither, both] = descriptions[metric];
  labels = {all:'全部', A_only, B_only, neither, both};
  $('outcomes').setAttribute('aria-label', '按'+({answer:'答案', evidence:'证据',joint:'联合'}[metric])+'判分筛选');
  state.result='all';
  $('metric').value=metric;
  const answer = metric==='answer';
  $('unknown-option').disabled=!answer;
  if (!answer && $('kind').value==='unanswerable') $('kind').value='';
  const label = {answer:'严格答案',evidence:'证据完全匹配',joint:'答案与证据同时正确'}[metric];
  $('metric-note').textContent='中英文各两篇 · 64 次作答 · '+label;
  $('metric-hint').textContent=answer ? '全组 32 题，含 8 道信息不足题' : '仅统计 24 道可答题，漏引和错误保留在分母中';
  $('track').replaceChildren();$('outcomes').replaceChildren();
  const rank = {A_only:0,B_only:0,neither:1,both:2};
  ordered = data.pairs.filter(p=>answer || p.kind!=='unanswerable').sort((a,b)=>rank[outcome(a)]-rank[outcome(b)] || a.index-b.index);
  const total={pairs:ordered.length,both:0,neither:0,A_only:0,B_only:0};
  for (const p of ordered) total[outcome(p)]++;
  for (const k of ['A','B']) {
    $(k.toLowerCase()+'-score').replaceChildren(el('span',ordered.reduce((n,p)=>n+hit(p[k]),0)),el('small',' / '+total.pairs));
  }
  for (const [key, label] of Object.entries(labels)) {
    const n = key === 'all' ? total.pairs : total[key];
    const button = el('button');
    if (key !== 'all') {
      const dot = el('i', undefined, 'dot');
      dot.style.backgroundColor = colors[key];
      button.append(dot);
      if (n) {
        const piece = el('div');
        piece.style.flexGrow = n;
        piece.style.backgroundColor = colors[key];
        $('track').append(piece);
      }
    }
    button.append(el('span',label),el('b',n));
    button.onclick = ()=>{state.result=key; filter();};
    buttons[key]=button;
    $('outcomes').append(button);
  }
  filter();
}
$('metric').onchange = ()=>setMetric($('metric').value);
$('meta').textContent = JSON.stringify({model:data.design.model, protocol:data.design.protocol,
  versions:data.design.versions, formats:data.design.formats, grader:data.design.grader, parameters:data.design.config,
  rows_sha256:data.report.rows_sha256, model_sha256:data.design.digest, banks:data.design.banks},null,2);
for (const id of ['lang','kind','scope']) $(id).onchange = filter;
$('reset').onclick = ()=>{for (const id of ['lang','kind','scope']) $(id).value='';state.result='all';filter();};
$('prev').onclick = ()=>{if (state.i > 0) {state.i--; draw();}};
$('next').onclick = ()=>{if (state.i+1 < state.list.length) {state.i++; draw();}};
$('jump').onchange = ()=>{state.i = Number($('jump').value);draw();};
setMetric(state.metric);
