'use strict';
// The online view uses the same authenticated archive endpoint as the dashboard.
// The portable report embeds its verified data and viewer directly, without this loader.
(async () => {
  const main = document.querySelector('main'), footer = document.querySelector('footer');
  main.hidden = footer.hidden = true;
  document.getElementById('home').hidden = false;
  const info = document.getElementById('study');
  info.textContent = '正在核对归档与判分…';
  const fail = message => {
    info.textContent = '归档未打开';
    const notice = document.getElementById('load-error');
    notice.textContent = message+' ';
    const back = document.createElement('a');
    back.href = '/#experiment';
    back.textContent = '返回历史实验';
    notice.append(back);
    notice.hidden = false;
  };
  try {
    const study = new URLSearchParams(location.search).get('study');
    if (!['dev-pair-01','dev-id-02'].includes(study)) return fail('请从历史实验选择一个对照实验。');
    let token = '';
    try { token = sessionStorage.getItem('reading-bench-token') || ''; } catch { /* Optional. */ }
    const r = await fetch('/api/archive/paired/'+study, {
      headers:token ? {Authorization:'Bearer '+token} : {}, cache:'no-store'
    });
    if (!r.ok) return fail(r.status===401 ? '请先在工作台填写有效的访问令牌。' : '对照归档未通过核验，请检查版本和文件。');
    const data = await r.json();
    if (data.design.protocol.toLowerCase() !== study) return fail('归档版本不匹配。');
    document.getElementById('payload').textContent = JSON.stringify(data);
    const script = document.createElement('script');
    script.src = '/paired-view.js';
    script.onerror = () => fail('无法读取对照页面。');
    script.onload = () => { main.hidden = footer.hidden = false; };
    document.body.append(script);
  } catch { fail('无法读取本地服务。'); }
})();
