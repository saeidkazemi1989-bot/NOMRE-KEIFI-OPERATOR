/* ═══════════════ داشبورد نمره کیفی — فرانت‌اند (Vanilla JS + Chart.js) ═══════════════ */
'use strict';

/* HTML قدیمیِ کش‌شده در مرورگر → یک‌بار با cache-buster سخت رفرش کن */
if (!document.getElementById('login-root') || !document.getElementById('app-root')) {
  if (!/[?&]r=/.test(location.search))
    location.replace(location.pathname + '?r=' + Date.now());
}

/* ─────────── ابزارها ─────────── */
const $ = s => document.querySelector(s);
const $$ = s => [...document.querySelectorAll(s)];
const esc = s => String(s ?? '').replace(/[&<>"']/g, c =>
  ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const FA = new Intl.NumberFormat('fa-IR', {maximumFractionDigits: 1});
const fa = v => (v === null || v === undefined || v !== v || v === '') ? '—'
  : (typeof v === 'number' ? FA.format(v) : v);
const faInt = v => (v === null || v === undefined || v !== v) ? '—' : FA.format(Math.round(v));

async function api(url, opts) {
  const r = await fetch(url, opts);
  if (!r.ok) {
    let m = r.status;
    try { m = (await r.json()).detail || m; } catch (e) {}
    throw new Error(m);
  }
  return r.json();
}
function toast(msg, cls = '') {
  const t = document.createElement('div');
  t.className = 'toast ' + cls; t.textContent = msg;
  $('#toast-root').appendChild(t);
  setTimeout(() => t.remove(), 4200);
}
function ago(ts) {
  if (!ts) return '';
  const m = Math.round((Date.now() / 1000 - ts) / 60);
  if (m < 1) return 'همین حالا';
  if (m < 60) return `${FA.format(m)} دقیقه پیش`;
  return `${FA.format(Math.round(m / 60))} ساعت پیش`;
}

/* ─────────── رنگ‌ها و نمودار ─────────── */
const PAL = ['#008891', '#f0b429', '#5b8def', '#2e9e6b', '#d9534f', '#9b6bde',
             '#ef8354', '#2a9d8f', '#e76f51', '#6d6875'];
if (window.Chart) {
  Chart.defaults.font.family = 'Vazirmatn, Tahoma, sans-serif';
  Chart.defaults.font.size = 12;
  Chart.defaults.color = '#5c7080';
  Chart.defaults.plugins.legend.rtl = true;
  Chart.defaults.plugins.tooltip.rtl = true;
  Chart.defaults.plugins.legend.labels.boxWidth = 12;
}
const CHARTS = {};
function chart(id, cfg) {
  if (CHARTS[id]) CHARTS[id].destroy();
  const cv = document.getElementById(id);
  if (!cv) return;
  CHARTS[id] = new Chart(cv, cfg);
}
const baseOpts = extra => Object.assign({
  responsive: true, maintainAspectRatio: false,
  animation: {duration: 350},
  plugins: {legend: {position: 'bottom'}},
}, extra || {});

/* ─────────── وضعیت ─────────── */
let USER = null;                    // {username, role, is_admin}
let STATUS = {phase: 'idle', meta: null};
let OP = {search: '', zir: '', month: '', sort: 'نمره نهایی (از ۱۰۰)', dir: 'desc', page: 1, size: 25};
let DEF = {role: '', month: '', zir: '', agent: '', line: '', q: '', page: 1, size: 50};
let PPM_S = {month: 'کل دوره'};
let REP = {dataset: 'defects', by: 'ماه', value: 'جمع تعداد خطا'};
let PIV = {dataset: 'ppm', rows: 'زیر عملیات یونیک شده', cols: 'ماه', value: 'میانگین PPM'};
let TREND_ZIR = '';
let PAGE = 'dashboard';
let POLL = null;

/* ─────────── ناوبری ─────────── */
const TITLES = {dashboard: 'داشبورد', operators: 'اپراتورها', defects: 'ریز خطاها',
                ppm: 'میانگین PPM زیرعملیات', reports: 'گزارش‌ها', export: 'خروجی اکسل',
                fix: 'اصلاح داده', users: 'کاربران و دسترسی'};
const PAGES = {};
function nav(page) {
  PAGE = page;
  location.hash = '#/' + page;
  $$('#nav a').forEach(a => a.classList.toggle('active', a.dataset.page === page));
  $('#page-title').textContent = TITLES[page] || page;
  render();
}
function render() {
  (PAGES[PAGE] || PAGES.dashboard)();
  window.scrollTo(0, 0);
}
window.addEventListener('hashchange', () => {
  const p = (location.hash || '#/dashboard').replace('#/', '') || 'dashboard';
  if (PAGES[p] && p !== PAGE) nav(p);
});

/* ─────────── ستون‌های عددی جدول‌ها ─────────── */
const OP_NUM = new Set(['تولید سالم', 'تولید همسنگ', 'تعداد خطا', 'PPM',
  'امتیاز PPM (از ۵۰)', 'درصد امتیاز PPM', 'نمره نهایی (از ۱۰۰)', 'PPM کل',
  'تعداد رخداد خطا', 'سهم امتیاز PPM', 'میانگین PPM خط (مبنا)']);
const DEF_NUM = new Set(['تعداد خطا', 'ردیف']);
function cell(v, numSet, key) {
  if (v === null || v === undefined || v === '' || v !== v)
    return '<td class="null">—</td>';
  if (numSet && numSet.has(key) && typeof v === 'number')
    return `<td class="num" title="${esc(v)}">${fa(v)}</td>`;
  return `<td title="${esc(v)}">${esc(v)}</td>`;
}
function tbl(columns, rows, numSet, opts) {
  opts = opts || {};
  const th = columns.map(c => {
    const s = opts.sortKey === c ?
      ` <span class="arr">${OP.dir === 'asc' ? '▲' : '▼'}</span>` : '';
    return opts.sortable ? `<th class="sortable" data-sort="${esc(c)}">${esc(c)}${s}</th>`
                         : `<th>${esc(c)}</th>`;
  }).join('');
  const body = rows.map(r => {
    const tds = columns.map(c => cell(r[c], numSet, c)).join('');
    return opts.click ? `<tr class="clickable" data-code="${esc(r['کد پرسنلی'] ?? '')}" data-name="${esc(r['نام اپراتور'] ?? '')}">${tds}</tr>`
                      : `<tr>${tds}</tr>`;
  }).join('');
  return `<div class="tbl-wrap"><table class="tbl"><thead><tr>${th}</tr></thead><tbody>${body}</tbody></table></div>`;
}
function pager(total, page, size, fn) {
  const pages = Math.max(1, Math.ceil(total / size));
  if (pages <= 1 && total <= size) return `<div class="pager"><span class="info">‎${faInt(total)} ردیف</span></div>`;
  let btns = '';
  for (let p = 1; p <= pages; p++) {
    if (pages > 9 && Math.abs(p - page) > 3 && p !== 1 && p !== pages) {
      if (p === 2 || p === pages - 1) btns += '<span class="info">…</span>';
      continue;
    }
    btns += `<button ${p === page ? 'disabled' : ''} data-p="${p}">${FA.format(p)}</button>`;
  }
  return `<div class="pager"><span class="info">صفحه ${FA.format(page)} از ${FA.format(pages)} — ${faInt(total)} ردیف</span>${btns}</div>`;
}
function bindPager(container, fn) {
  container.querySelectorAll('.pager button[data-p]').forEach(b =>
    b.onclick = () => fn(parseInt(b.dataset.p)));
}

/* ─────────── صفحهٔ بدون نتیجه ─────────── */
function emptyHero() {
  const msg = USER && USER.is_admin
    ? 'پوشهٔ داده‌ها و ماه را در نوار کناری چک کنید و «▶ اجرای محاسبه» را بزنید.'
    : 'مدیر هنوز محاسبه را اجرا نکرده است؛ بعد از اجرا، نتیجه برای همه قابل مشاهده می‌شود.';
  return `<div class="hero"><div class="big">📊</div>
    <h2>هنوز محاسبه‌ای انجام نشده</h2><p>${msg}</p></div>`;
}
async function guard() {
  if (STATUS.phase !== 'ready') { $('#content').innerHTML = emptyHero(); return false; }
  return true;
}

/* ═══════════════ صفحه: داشبورد ═══════════════ */
PAGES.dashboard = async function () {
  if (!(await guard())) return;
  $('#content').innerHTML = '<div class="card"><h3><span class="spin">⏳</span> در حال دریافت ...</h3></div>';
  let D;
  try { D = await api('/api/dashboard'); } catch (e) {
    $('#content').innerHTML = `<div class="alert alert-bad">خطا: ${esc(e.message)}</div>`; return;
  }
  const k = D.kpis, un = D.show_unnamed;
  const kpi = (l, v, cls) => `<div class="kpi ${cls || ''}"><div class="v">${v}</div><div class="l">${l}</div></div>`;
  $('#content').innerHTML = `
    <div class="grid-kpi">
      ${kpi('👩‍🏭 اپراتورها', faInt(k.n_ops))}
      ${kpi('🗓 ماه‌ها', FA.format(k.months.length))}
      ${kpi('⚖️ تولید همسنگ', faInt(k.ham))}
      ${kpi('🐞 خطاهای منتسب', faInt(k.n_named), 'alt')}
      ${un ? kpi('👤 بدون اسم', faInt(k.n_unnamed), 'bad') : ''}
      ${kpi('🔍 خطاهای بازرس‌ها', faInt(k.n_insp), 'warn')}
      ${kpi('⭐ میانگین نمره', k.score_avg === null ? '—' : fa(k.score_avg), 'ok')}
    </div>
    <div class="card">
      <h3>📈 PPM میانگین هر زیرعملیات — کل دوره
        <span class="sub">(برای دیدن ریز خطاها روی میله‌ها کلیک کنید)</span></h3>
      <div class="chart-wrap tall"><canvas id="ch-ppm"></canvas></div>
      ${un ? `<div class="hint"><span class="legend-dot" style="background:#008891"></span>نام‌دار (مبنای امتیاز)
        &nbsp;|&nbsp; <span class="legend-dot" style="background:#f0b429"></span>با احتساب خطاهای بدون اسم</div>` : ''}
    </div>
    <div class="grid-2">
      <div class="card"><h3>📉 روند ماهانه PPM <select id="trend-zir" class="btn-light btn sm" style="float:left"></select></h3>
        <div class="chart-wrap short"><canvas id="ch-trend"></canvas></div></div>
      <div class="card"><h3>🏭 خطا به تفکیک خط <span class="sub">(فایل اسامی بازرس — کلیک = ریز خطاها)</span></h3>
        <div class="chart-wrap short"><canvas id="ch-line"></canvas></div></div>
    </div>
    <div class="grid-2" style="margin-top:18px">
      <div class="card"><h3>🥇 ۱۰ نفر برتر (نمره نهایی — کلیک = جستجوی نفر)</h3>
        <div class="chart-wrap"><canvas id="ch-top"></canvas></div></div>
      <div class="card"><h3>⚠️ ۱۰ نفر پایین (نمره نهایی — کلیک = جستجوی نفر)</h3>
        <div class="chart-wrap"><canvas id="ch-bot"></canvas></div></div>
    </div>
    <div class="grid-2" style="margin-top:18px">
      <div class="card"><h3>🎭 عامل مسبب خطا <span class="sub">(کلیک = ریز خطاها)</span></h3>
        <div class="chart-wrap"><canvas id="ch-agent"></canvas></div></div>
      <div class="card"><h3>🎓 توزیع نمرهٔ نهایی <span class="sub">(${faInt(k.n_ops_scored)} اپراتور دارای نمره)</span></h3>
        <div class="chart-wrap"><canvas id="ch-dist"></canvas></div></div>
    </div>`;

  const ds = [{label: 'نام‌دار (مبنای امتیاز)', data: D.ppm_chart.ppm,
               backgroundColor: '#008891cc', borderRadius: 4}];
  if (un) ds.unshift({label: 'با خطاهای بدون اسم', data: D.ppm_chart.ppm_all,
                      backgroundColor: '#f0b429cc', borderRadius: 4});
  chart('ch-ppm', {
    type: 'bar',
    data: {labels: D.ppm_chart.zirs, datasets: ds},
    options: baseOpts({indexAxis: 'y',
      scales: {x: {beginAtZero: true}, y: {position: 'right', ticks: {font: {size: 11}}}},
      onClick: (e, els) => { if (!els.length) return;
        DEF.zir = D.ppm_chart.zirs[els[0].index]; DEF.page = 1; nav('defects'); }}),
  });

  const zirSel = $('#trend-zir');
  const zirs = D.monthly.map(m => m.zir);
  TREND_ZIR = zirs.includes(TREND_ZIR) ? TREND_ZIR : (zirs[0] || '');
  zirSel.innerHTML = zirs.map(z => `<option ${z === TREND_ZIR ? 'selected' : ''}>${esc(z)}</option>`).join('');
  zirSel.onchange = () => { TREND_ZIR = zirSel.value; drawTrend(D); };
  drawTrend(D);

  if (D.by_line) chart('ch-line', {
    type: 'bar',
    data: {labels: D.by_line.labels, datasets: [
      {label: 'جمع خطا', data: D.by_line.values, backgroundColor: '#5b8defcc', borderRadius: 4}]},
    options: baseOpts({indexAxis: 'y', scales: {x: {beginAtZero: true}, y: {position: 'right'}},
      plugins: {legend: {display: false}},
      onClick: (e, els) => { if (!els.length) return;
        DEF.line = D.by_line.labels[els[0].index]; DEF.page = 1; nav('defects'); }}),
  });

  const nameClick = names => (e, els) => { if (!els.length) return;
    const n = names[els[0].index]; OP.search = n; OP.page = 1; nav('operators'); };
  chart('ch-top', {
    type: 'bar',
    data: {labels: D.top10.names, datasets: [
      {label: 'نمره', data: D.top10.values, backgroundColor: '#2e9e6bcc', borderRadius: 4}]},
    options: baseOpts({indexAxis: 'y', scales: {x: {beginAtZero: true}, y: {position: 'right'}},
      plugins: {legend: {display: false}}, onClick: nameClick(D.top10.names)}),
  });
  chart('ch-bot', {
    type: 'bar',
    data: {labels: D.bot10.names, datasets: [
      {label: 'نمره', data: D.bot10.values, backgroundColor: '#d9534fcc', borderRadius: 4}]},
    options: baseOpts({indexAxis: 'y', scales: {x: {beginAtZero: true}, y: {position: 'right'}},
      plugins: {legend: {display: false}}, onClick: nameClick(D.bot10.names)}),
  });

  if (D.by_agent) chart('ch-agent', {
    type: 'doughnut',
    data: {labels: D.by_agent.labels, datasets: [
      {data: D.by_agent.values, backgroundColor: PAL, borderWidth: 2, borderColor: '#fff'}]},
    options: baseOpts({cutout: '58%',
      onClick: (e, els) => { if (!els.length) return;
        DEF.agent = D.by_agent.labels[els[0].index]; DEF.page = 1; nav('defects'); }}),
  });

  chart('ch-dist', {
    type: 'bar',
    data: {labels: D.dist.labels, datasets: [
      {label: 'تعداد اپراتور', data: D.dist.values,
       backgroundColor: ['#d9534f', '#ef8354', '#f0b429', '#d4c25a', '#9bc53d', '#2e9e6b', '#1e7d4f'], borderRadius: 5}]},
    options: baseOpts({scales: {y: {beginAtZero: true}},
      plugins: {legend: {display: false}},
      onClick: () => { OP.search = ''; OP.page = 1; nav('operators'); }}),
  });
};
function drawTrend(D) {
  const m = (D.monthly || []).find(x => x.zir === TREND_ZIR);
  const ds = [{label: 'نام‌دار', data: m ? m.ppm : [], borderColor: '#008891',
               backgroundColor: '#00889122', tension: .35, pointRadius: 4, borderWidth: 3}];
  if (m && m.ppm_all) ds.push({label: 'با خطاهای بدون اسم', data: m.ppm_all,
    borderColor: '#f0b429', borderDash: [6, 4], tension: .35, pointRadius: 4, borderWidth: 2.5});
  chart('ch-trend', {
    type: 'line',
    data: {labels: m ? m.months : [], datasets: ds},
    options: baseOpts({scales: {y: {beginAtZero: true}}}),
  });
}

/* ═══════════════ صفحه: اپراتورها ═══════════════ */
PAGES.operators = async function () {
  if (!(await guard())) return;
  const c = $('#content');
  c.innerHTML = `<div class="card">
    <div class="toolbar">
      <div class="field search"><label>🔎 جستجوی نام</label>
        <input id="op-q" value="${esc(OP.search)}" placeholder="نام اپراتور ..."></div>
      <div class="field"><label>زیرعملیات</label><select id="op-zir"></select></div>
      <div class="field"><label>ماه</label><select id="op-month"></select></div>
      <div class="field"><label>تعداد در صفحه</label>
        <select id="op-size">${[25, 50, 100].map(s => `<option ${s === OP.size ? 'selected' : ''}>${s}</option>`).join('')}</select></div>
    </div>
    <div id="op-body">در حال بارگذاری ...</div></div>`;

  const qs = new URLSearchParams({search: OP.search, zir: OP.zir, month: OP.month,
    sort: OP.sort, dir: OP.dir, page: OP.page, size: OP.size});
  let D;
  try { D = await api('/api/operators?' + qs); } catch (e) {
    $('#op-body').innerHTML = `<div class="alert alert-bad">${esc(e.message)}</div>`; return;
  }
  const zirSel = $('#op-zir'), mSel = $('#op-month');
  zirSel.innerHTML = `<option value="">همه</option>` +
    D.zirs.map(z => `<option ${z === OP.zir ? 'selected' : ''}>${esc(z)}</option>`).join('');
  mSel.innerHTML = `<option value="">همهٔ ماه‌ها</option>` +
    D.months.map(m => `<option ${m === OP.month ? 'selected' : ''}>${esc(m)}</option>`).join('');

  const body = $('#op-body');
  body.innerHTML = tbl(D.columns, D.rows, OP_NUM, {sortable: true, sortKey: OP.sort, click: true}) +
    pager(D.total, D.page, D.size, p => { OP.page = p; PAGES.operators(); });
  bindPager(body, p => { OP.page = p; PAGES.operators(); });
  body.querySelectorAll('th.sortable').forEach(th => th.onclick = () => {
    const s = th.dataset.sort;
    if (OP.sort === s) OP.dir = OP.dir === 'asc' ? 'desc' : 'asc';
    else { OP.sort = s; OP.dir = 'desc'; }
    OP.page = 1; PAGES.operators();
  });
  body.querySelectorAll('tr.clickable').forEach(tr => tr.onclick = () =>
    operatorDetail(tr.dataset.code, tr.dataset.name));

  let deb;
  $('#op-q').oninput = e => { clearTimeout(deb); deb = setTimeout(() => {
    OP.search = e.target.value.trim(); OP.page = 1; PAGES.operators(); }, 350); };
  zirSel.onchange = () => { OP.zir = zirSel.value; OP.page = 1; PAGES.operators(); };
  mSel.onchange = () => { OP.month = mSel.value; OP.page = 1; PAGES.operators(); };
  $('#op-size').onchange = e => { OP.size = +e.target.value; OP.page = 1; PAGES.operators(); };
};

async function operatorDetail(code, name) {
  let D;
  try { D = await api(`/api/operators/detail?code=${encodeURIComponent(code)}&name=${encodeURIComponent(name)}`); }
  catch (e) { toast('خطا: ' + e.message, 'bad'); return; }
  const t = D.total[0] || {};
  const chip = (l, v) => `<div class="chip">${l}: <b>${v}</b></div>`;
  const mCols = ['ماه', 'تولید سالم', 'تولید همسنگ', 'تعداد خطا', 'PPM', 'امتیاز PPM (از ۵۰)',
                 'نمره نهایی (از ۱۰۰)', 'ملاحظات'];
  const zCols = ['ماه', 'زیرعملیات', 'تولید سالم', 'تولید همسنگ', 'تعداد خطا', 'PPM',
                 'امتیاز PPM (از ۵۰)', 'گروه جدول PPM'];
  const dCols = ['ماه', 'نقش در خطا', 'عامل مسبب', 'نام محصول', 'شرح عیب', 'تعداد خطا',
                 'زیر عملیات', 'خط (از فایل بازرس)'];
  $('#modal-root').innerHTML = `
    <div class="modal-back" id="mb">
      <div class="modal">
        <div class="modal-head">
          <h2>👤 ${esc(name)} ${code ? `<span class="badge info">کد ${esc(code)}</span>` : ''}</h2>
          <button class="modal-close" id="mclose">✕</button>
        </div>
        <div class="modal-body">
          <div class="chips">
            ${chip('نمرهٔ نهایی', fa(t['نمره نهایی (از ۱۰۰)']))}
            ${chip('PPM', fa(t['PPM']))}
            ${chip('تولید همسنگ', faInt(t['تولید همسنگ']))}
            ${chip('تولید سالم', faInt(t['تولید سالم']))}
            ${chip('تعداد خطا', faInt(t['تعداد خطا']))}
          </div>
          ${t['ملاحظات'] ? `<div class="alert alert-warn">📝 ${esc(t['ملاحظات'])}</div>` : ''}
          <h3 style="margin:8px 0 6px">📅 ماه به ماه</h3>
          ${tbl(mCols.filter(c => (D.monthly[0] || {})[c] !== undefined || c === 'ماه'),
                D.monthly, OP_NUM)}
          <h3 style="margin:16px 0 6px">🔧 به تفکیک زیرعملیات</h3>
          ${tbl(zCols.filter(c => (D.by_zir[0] || {})[c] !== undefined), D.by_zir, OP_NUM)}
          <h3 style="margin:16px 0 6px">🐞 خطاهای منتسب (${faInt(D.defects.length)} ردیف)</h3>
          ${tbl(dCols.filter(c => (D.defects[0] || {})[c] !== undefined), D.defects, DEF_NUM)}
        </div>
      </div>
    </div>`;
  const close = () => { $('#modal-root').innerHTML = ''; };
  $('#mclose').onclick = close;
  $('#mb').onclick = e => { if (e.target.id === 'mb') close(); };
  document.onkeydown = e => { if (e.key === 'Escape') close(); };
}

/* ═══════════════ صفحه: ریز خطاها ═══════════════ */
PAGES.defects = async function () {
  if (!(await guard())) return;
  let F, D;
  try {
    F = await api('/api/defects/facets');
    const qs = new URLSearchParams({role: DEF.role, month: DEF.month, zir: DEF.zir,
      agent: DEF.agent, line: DEF.line, q: DEF.q, page: DEF.page, size: DEF.size});
    D = await api('/api/defects?' + qs);
  } catch (e) {
    $('#content').innerHTML = `<div class="alert alert-bad">${esc(e.message)}</div>`; return;
  }
  const sel = (id, label, items, cur) => `<div class="field"><label>${label}</label>
    <select id="${id}"><option value="">همه</option>
    ${items.map(x => `<option ${x === cur ? 'selected' : ''}>${esc(x)}</option>`).join('')}</select></div>`;
  $('#content').innerHTML = `<div class="card">
    <div class="toolbar">
      ${sel('df-role', 'نقش در خطا', F.roles, DEF.role)}
      ${sel('df-month', 'ماه', F.months, DEF.month)}
      ${sel('df-zir', 'زیرعملیات', F.zirs, DEF.zir)}
      ${sel('df-agent', 'عامل مسبب', F.agents, DEF.agent)}
      ${sel('df-line', 'خط', F.lines, DEF.line)}
      <div class="field search"><label>🔎 جستجو</label>
        <input id="df-q" value="${esc(DEF.q)}" placeholder="نام / شرح عیب / محصول ..."></div>
      <button class="btn btn-light" id="df-csv">⬇️ CSV</button>
      <button class="btn btn-light" id="df-reset">پاک‌کردن فیلترها</button>
    </div>
    <div class="counters">
      <div class="counter">ردیف‌های فیلترشده: <b>${faInt(D.total)}</b></div>
      <div class="counter">جمع خطا: <b>${fa(D.sum_err)}</b></div>
    </div>
    <div id="df-body"></div></div>`;
  const body = $('#df-body');
  body.innerHTML = tbl(D.columns, D.rows, DEF_NUM) +
    pager(D.total, D.page, D.size, p => { DEF.page = p; PAGES.defects(); });
  bindPager(body, p => { DEF.page = p; PAGES.defects(); });

  const bind = (id, key) => { $(id).onchange = e => { DEF[key] = e.target.value; DEF.page = 1; PAGES.defects(); }; };
  bind('#df-role', 'role'); bind('#df-month', 'month'); bind('#df-zir', 'zir');
  bind('#df-agent', 'agent'); bind('#df-line', 'line');
  let deb;
  $('#df-q').oninput = e => { clearTimeout(deb); deb = setTimeout(() => {
    DEF.q = e.target.value.trim(); DEF.page = 1; PAGES.defects(); }, 350); };
  $('#df-reset').onclick = () => { DEF = {role: '', month: '', zir: '', agent: '', line: '', q: '', page: 1, size: DEF.size}; PAGES.defects(); };
  $('#df-csv').onclick = () => {
    const qs = new URLSearchParams({role: DEF.role, month: DEF.month, zir: DEF.zir,
      agent: DEF.agent, line: DEF.line, q: DEF.q, csv: 1});
    location.href = '/api/defects?' + qs;
  };
};

/* ═══════════════ صفحه: میانگین PPM ═══════════════ */
PAGES.ppm = async function () {
  if (!(await guard())) return;
  let D;
  try { D = await api('/api/ppm?month=' + encodeURIComponent(PPM_S.month)); }
  catch (e) { $('#content').innerHTML = `<div class="alert alert-bad">${esc(e.message)}</div>`; return;
  }
  const cols = ['ماه', 'زیر عملیات یونیک شده', 'تعداد_اپراتور', 'تولید_سالم', 'تولید_همسنگ',
                'تعداد_خطا', 'PPM میانگین', 'تعداد خطا (بدون اسم)', 'PPM میانگین (با خطاهای بدون اسم)'];
  $('#content').innerHTML = `<div class="card">
    <div class="toolbar">
      <div class="field"><label>ماه</label><select id="ppm-month">
        ${D.months.map(m => `<option ${m === PPM_S.month ? 'selected' : ''}>${esc(m)}</option>`).join('')}
      </select></div>
      <button class="btn btn-light" id="ppm-csv">⬇️ CSV</button>
    </div>
    <div class="hint" style="margin-bottom:8px">PPM میانگین = جمع خطاهای منتسب ÷ جمع تولید همسنگ همان زیرعملیات × ۱٫۰۰۰٫۰۰۰
      (میانگین وزنی با وزن تولید — نه میانگین سادهٔ اپراتورها)</div>
    <div id="ppm-body"></div></div>`;
  const PNUM = new Set(['تعداد_اپراتور', 'تولید_سالم', 'تولید_همسنگ', 'تعداد_خطا',
    'PPM میانگین', 'PPM میانگین (با خطاهای بدون اسم)', 'تعداد خطا (بدون اسم)']);
  const body = $('#ppm-body');
  body.innerHTML = tbl(cols.filter(c => (D.rows[0] || {}).hasOwnProperty(c)), D.rows, PNUM);
  $('#ppm-month').onchange = e => { PPM_S.month = e.target.value; PAGES.ppm(); };
  $('#ppm-csv').onclick = () => location.href = '/api/ppm?month=' +
    encodeURIComponent(PPM_S.month) + '&csv=1';
};

/* ═══════════════ صفحه: گزارش‌ها ═══════════════ */
PAGES.reports = async function () {
  if (!(await guard())) return;
  let OPT;
  try { OPT = await api('/api/report/options'); } catch (e) {
    $('#content').innerHTML = `<div class="alert alert-bad">${esc(e.message)}</div>`; return;
  }
  const ds = OPT.datasets;
  if (!REP.by || !ds[REP.dataset].fields.includes(REP.by))
    REP.by = ds[REP.dataset].fields[0];
  if (!PIV.rows || !ds[PIV.dataset].fields.includes(PIV.rows)) PIV.rows = ds[PIV.dataset].fields[0];
  if (!ds[PIV.dataset].fields.includes(PIV.cols)) PIV.cols = ds[PIV.dataset].fields[1] || ds[PIV.dataset].fields[0];

  const optHtml = (items, cur) => items.map(x =>
    `<option ${x === cur ? 'selected' : ''}>${esc(x)}</option>`).join('');
  $('#content').innerHTML = `
    <div class="card">
      <h3>📊 گزارش گروه‌بندی <span class="sub">— تعداد/جمع بر اساس هر فیلد با درصد</span></h3>
      <div class="toolbar">
        <div class="field"><label>مجموعهٔ داده</label><select id="rp-ds">
          ${Object.entries(ds).map(([k, v]) => `<option value="${k}" ${k === REP.dataset ? 'selected' : ''}>${esc(v.label)}</option>`).join('')}
        </select></div>
        <div class="field"><label>گروه‌بندی بر اساس</label><select id="rp-by">
          ${optHtml(ds[REP.dataset].fields, REP.by)}</select></div>
        <div class="field"><label>مقدار</label><select id="rp-val">
          ${optHtml(ds[REP.dataset].values, REP.value)}</select></div>
      </div>
      <div class="grid-2">
        <div class="chart-wrap"><canvas id="ch-report"></canvas></div>
        <div id="rp-table"></div>
      </div>
    </div>
    <div class="card">
      <h3>🔀 جدول متقاطع (Pivot) <span class="sub">— مثل «زیرعملیات × ماه» یا «خط × عامل مسبب»</span></h3>
      <div class="toolbar">
        <div class="field"><label>مجموعهٔ داده</label><select id="pv-ds">
          ${Object.entries(ds).map(([k, v]) => `<option value="${k}" ${k === PIV.dataset ? 'selected' : ''}>${esc(v.label)}</option>`).join('')}
        </select></div>
        <div class="field"><label>سطرها</label><select id="pv-rows">${optHtml(ds[PIV.dataset].fields, PIV.rows)}</select></div>
        <div class="field"><label>ستون‌ها</label><select id="pv-cols">${optHtml(ds[PIV.dataset].fields, PIV.cols)}</select></div>
        <div class="field"><label>مقدار</label><select id="pv-val">${optHtml(ds[PIV.dataset].values, PIV.value)}</select></div>
      </div>
      <div id="pv-table">در حال بارگذاری ...</div>
    </div>`;

  const rpDs = $('#rp-ds'), rpBy = $('#rp-by'), rpVal = $('#rp-val');
  rpDs.onchange = () => { REP.dataset = rpDs.value; REP.by = ds[REP.dataset].fields[0];
    REP.value = ds[REP.dataset].values[0]; PAGES.reports(); };
  rpBy.onchange = () => { REP.by = rpBy.value; drawGroup(); };
  rpVal.onchange = () => { REP.value = rpVal.value; drawGroup(); };

  const pvDs = $('#pv-ds'), pvR = $('#pv-rows'), pvC = $('#pv-cols'), pvV = $('#pv-val');
  pvDs.onchange = () => { PIV.dataset = pvDs.value; PIV.rows = ds[PIV.dataset].fields[0];
    PIV.cols = ds[PIV.dataset].fields[1] || PIV.rows; PIV.value = ds[PIV.dataset].values[0]; PAGES.reports(); };
  const pvGo = () => { PIV.rows = pvR.value; PIV.cols = pvC.value; PIV.value = pvV.value; drawPivot(); };
  pvR.onchange = pvC.onchange = pvV.onchange = pvGo;

  async function drawGroup() {
    let G;
    try { G = await api(`/api/report/group?dataset=${REP.dataset}&by=${encodeURIComponent(REP.by)}&value=${encodeURIComponent(REP.value)}`); }
    catch (e) { $('#rp-table').innerHTML = `<div class="alert alert-bad">${esc(e.message)}</div>`; return; }
    chart('ch-report', {
      type: 'bar',
      data: {labels: G.rows.map(r => r.key).reverse(), datasets: [{
        label: G.value, data: G.rows.map(r => r.value).reverse(),
        backgroundColor: '#008891cc', borderRadius: 4}]},
      options: baseOpts({indexAxis: 'y', scales: {x: {beginAtZero: true}, y: {position: 'right'}},
        plugins: {legend: {display: false}}}),
    });
    const total = G.total;
    $('#rp-table').innerHTML = `<div class="tbl-wrap" style="max-height:340px">
      <table class="tbl"><thead><tr><th>${esc(G.by)}</th><th>${esc(G.value)}</th><th>درصد</th></tr></thead>
      <tbody>${G.rows.map(r => `<tr><td>${esc(r.key)}</td><td class="num">${fa(r.value)}</td>
        <td>${r.pct === null ? '—' : fa(r.pct) + '٪'}</td></tr>`).join('')}
      ${total !== null ? `<tr class="lvl-total"><td>جمع کل</td><td class="num">${fa(total)}</td><td>۱۰۰٪</td></tr>` : ''}
      </tbody></table></div>`;
  }
  async function drawPivot() {
    let P;
    try { P = await api(`/api/report/pivot?dataset=${PIV.dataset}&rows=${encodeURIComponent(PIV.rows)}&cols=${encodeURIComponent(PIV.cols)}&value=${encodeURIComponent(PIV.value)}`); }
    catch (e) { $('#pv-table').innerHTML = `<div class="alert alert-bad">${esc(e.message)}</div>`; return; }
    const cols = P.columns;
    const thead = `<thead><tr><th>${esc(P.rows_field)} \\ ${esc(P.cols_field)}</th>
      ${cols.map(c => `<th>${esc(c)}</th>`).join('')}</tr></thead>`;
    const body = P.rows.map(r => `<tr><td><b>${esc(r.key)}</b></td>
      ${r.values.map(v => `<td class="num">${v === null ? '<span class="null">—</span>' : fa(v)}</td>`).join('')}</tr>`).join('');
    $('#pv-table').innerHTML = `<div class="tbl-wrap"><table class="tbl">${thead}<tbody>${body}</tbody></table></div>`;
  }
  drawGroup(); drawPivot();
};

/* ═══════════════ صفحه: خروجی ═══════════════ */
PAGES.export = async function () {
  if (!(await guard())) return;
  const csvCard = `
    <div class="card">
      <h3>⬇️ دانلودهای سریع CSV</h3>
      <button class="btn btn-light" id="ex-def">🐞 ریز خطاها (با فیلترهای فعلی)</button>
      <button class="btn btn-light" id="ex-ppm">📈 میانگین PPM زیرعملیات</button>
    </div>`;
  if (!USER.is_admin) {
    $('#content').innerHTML = csvCard +
      `<div class="alert alert-info">ساخت فایل اکسل جامع فقط برای مدیر فعال است؛
        شما می‌توانید جدول‌ها را به‌صورت CSV دانلود کنید.</div>`;
  } else {
    $('#content').innerHTML = `
    <div class="card">
      <h3>🧾 ساخت فایل اکسل جامع (۱۷ برگه)</h3>
      <p class="muted" style="margin-bottom:12px">همان خروجی استاندارد «نمره کیفی.xlsx» — همهٔ برگه‌ها:
        جامع اپراتورها، ریز خطاها، خلاصه‌ها، عیوب بازرس/خط، بدون‌نام‌ها و …<br>
        ساخت فایل حدود ۱ تا ۲ دقیقه طول می‌کشد؛ تا تمام شدن، فایل قبلی را در اکسل باز نکنید.</p>
      <button class="btn btn-primary" id="ex-go">🛠 ساخت فایل اکسل</button>
      <div id="ex-box" style="margin-top:14px"></div>
    </div>` + csvCard;
    $('#ex-go').onclick = async () => {
      $('#ex-go').disabled = true;
      try { await api('/api/export', {method: 'POST'}); } catch (e) { toast(e.message, 'bad'); return; }
      const box = $('#ex-box');
      const t = setInterval(async () => {
        let S;
        try { S = await api('/api/export/status'); } catch (e) { return; }
        if (S.status === 'running')
          box.innerHTML = `<div class="pbar" style="background:#e6ecf2"><div class="pbar-fill" style="width:${S.pct}%"></div></div>
            <div class="run-msg" style="color:#16324a">${esc(S.msg)} — ٪${FA.format(S.pct)}</div>`;
        else {
          clearInterval(t); $('#ex-go').disabled = false;
          if (S.status === 'ready')
            box.innerHTML = `<div class="alert alert-ok">فایل ساخته شد ✓ (${ago(S.finished_at)})</div>
              <a class="btn btn-ok" href="/api/export/download">⬇️ دانلود نمره کیفی.xlsx</a>`;
          else box.innerHTML = `<div class="alert alert-bad">خطا: ${esc(S.error)}</div>`;
        }
      }, 700);
    };
  }
  $('#ex-def').onclick = () => {
    const qs = new URLSearchParams({role: DEF.role, month: DEF.month, zir: DEF.zir,
      agent: DEF.agent, line: DEF.line, q: DEF.q, csv: 1});
    location.href = '/api/defects?' + qs;
  };
  $('#ex-ppm').onclick = () => location.href = '/api/ppm?csv=1';
};

/* ═══════════════ صفحه: اصلاح داده (فقط مدیر) ═══════════════ */
PAGES.fix = async function () {
  let D;
  try { D = await api('/api/corrections'); } catch (e) {
    $('#content').innerHTML = `<div class="alert alert-bad">${esc(e.message)}</div>`; return;
  }
  const CM = {zir: {...(D.corrections['زیرعملیات'] || {})},
              code: {...(D.corrections['کد پرسنلی'] || {})},
              name: {...(D.corrections['نام'] || {})}};
  const zirs = D.zirs;
  const opt = (list, cur) => `<option value="">— انتخاب —</option>` +
    list.map(z => `<option ${z === cur ? 'selected' : ''}>${esc(z)}</option>`).join('');

  const dupHtml = D.issues.dup_codes.length ? D.issues.dup_codes.map((d, i) => `
    <div class="dup-row">
      <b>${esc(d.name)}</b>
      ${d.codes.map(c => `<span class="badge gray">${esc(c)}</span>`).join('')}
      <button class="btn btn-light sm fix-code" data-name="${esc(d.name)}"
        data-codes="${esc(d.codes.join('|'))}">🔧 ادغام کدها</button>
    </div>`).join('') : '<div class="muted">موردی پیدا نشد ✓</div>';

  const simHtml = D.issues.similar_zirs.length ? D.issues.similar_zirs.map(g => `
    <div class="dup-row">${g.map(z => `<span class="badge info">${esc(z)}</span>`).join('')}
      <button class="btn btn-light sm fix-zir" data-a="${esc(g[0])}" data-b="${esc(g[1])}">🔧 ادغام</button>
    </div>`).join('') : '<div class="muted">زیرعملیات مشابهی پیدا نشد ✓</div>';

  $('#content').innerHTML = `
    <div class="alert alert-info">اصلاحات اینجا ذخیره می‌شوند و <b>در هر محاسبهٔ بعدی خودکار اعمال می‌شوند</b>
      (فایل config/corrections.json — بروزرسانی کد آن را پاک نمی‌کند). بعد از ذخیره، محاسبه را دوباره اجرا کنید.</div>
    <div class="card">
      <h3>⚠️ مشکلات پیدا شده</h3>
      <div class="muted" style="margin-bottom:6px">اپراتورهایی که بیش از یک کد پرسنلی دارند:</div>
      ${dupHtml}
      <div class="muted" style="margin:12px 0 6px">زیرعملیات‌هایی که احتمالاً یکی هستند:</div>
      ${simHtml}
    </div>
    <div class="card">
      <h3>🔀 ادغام زیرعملیات‌ها</h3>
      <div class="toolbar">
        <div class="field"><label>نام غلط / اضافی</label><select id="fz-a">${opt(zirs)}</select></div>
        <div class="field"><label>ادغام شود در</label><select id="fz-b">${opt(zirs)}</select></div>
        <button class="btn btn-light" id="fz-add">➕ افزودن</button>
      </div>
      <div id="fz-list"></div>
    </div>
    <div class="card">
      <h3>🆔 ادغام کد پرسنلی یک نفر</h3>
      <div class="toolbar">
        <div class="field"><label>کد غلط</label><input id="fc-a" placeholder="مثلاً 12345"></div>
        <div class="field"><label>کد درست</label><input id="fc-b" placeholder="مثلاً 67890"></div>
        <button class="btn btn-light" id="fc-add">➕ افزودن</button>
      </div>
      <div id="fc-list"></div>
    </div>
    <div class="card">
      <h3>📛 نام‌های غلط ثبت‌شده</h3>
      <div class="toolbar">
        <div class="field"><label>نام غلط</label><input id="fn-a" placeholder="مثلاً سمیه رحیمی کرد خوردی"></div>
        <div class="field"><label>نام درست</label><input id="fn-b" placeholder="مثلاً سمیه رحیمی"></div>
        <button class="btn btn-light" id="fn-add">➕ افزودن</button>
      </div>
      <div id="fn-list"></div>
    </div>
    <div class="card">
      <button class="btn btn-primary" id="fx-save">💾 ذخیرهٔ اصلاحات</button>
      <span id="fx-msg" class="muted" style="margin-right:10px"></span>
      <div id="fx-rerun"></div>
    </div>`;

  const chipList = (map, el, fmt) => {
    const keys = Object.keys(map);
    el.innerHTML = keys.length ? keys.map(k =>
      `<span class="chip">${fmt ? fmt(k, map[k]) : esc(k) + ' ← ' + esc(map[k])}
       <a class="chip-x" data-k="${esc(k)}">✕</a></span>`).join('')
      : '<span class="muted">فعلاً چیزی ثبت نشده</span>';
    el.querySelectorAll('.chip-x').forEach(x => x.onclick = () => {
      delete map[x.dataset.k]; chipList(map, el, fmt);
    });
  };
  const drawLists = () => {
    chipList(CM.zir, $('#fz-list'));
    chipList(CM.code, $('#fc-list'));
    chipList(CM.name, $('#fn-list'));
  };
  drawLists();

  $('#fz-add').onclick = () => {
    const a = $('#fz-a').value, b = $('#fz-b').value;
    if (!a || !b || a === b) { toast('هر دو نام را انتخاب کنید', 'bad'); return; }
    CM.zir[a] = b; drawLists();
  };
  $('#fc-add').onclick = () => {
    const a = $('#fc-a').value.trim(), b = $('#fc-b').value.trim();
    if (!a || !b || a === b) { toast('هر دو کد را وارد کنید', 'bad'); return; }
    CM.code[a] = b; $('#fc-a').value = ''; $('#fc-b').value = ''; drawLists();
  };
  $('#fn-add').onclick = () => {
    const a = $('#fn-a').value.trim(), b = $('#fn-b').value.trim();
    if (!a || !b || a === b) { toast('هر دو نام را وارد کنید', 'bad'); return; }
    CM.name[a] = b; $('#fn-a').value = ''; $('#fn-b').value = ''; drawLists();
  };

  $$('.fix-code').forEach(b => b.onclick = () => {
    const codes = b.dataset.codes.split('|');
    $('#fc-a').value = codes[0];
    $('#fc-b').value = codes[1];
    $('#fc-add').click();
    toast(`برای «${b.dataset.name}»: کد ${codes[0]} در ${codes[1]} ادغام می‌شود — ذخیره را بزنید`);
  });
  $$('.fix-zir').forEach(b => b.onclick = () => {
    $('#fz-a').value = b.dataset.a;
    $('#fz-b').value = b.dataset.b;
    $('#fz-add').click();
    toast(`«${b.dataset.a}» در «${b.dataset.b}» ادغام می‌شود — ذخیره را بزنید`);
  });

  $('#fx-save').onclick = async () => {
    try {
      const r = await api('/api/corrections', {method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({zir: CM.zir, code: CM.code, name: CM.name})});
      $('#fx-msg').textContent = r.msg;
      toast(r.msg, 'ok');
      $('#fx-rerun').innerHTML = `
        <div class="alert alert-warn" style="margin-top:12px">برای اعمال روی اعداد، محاسبه را دوباره اجرا کنید.
          <button class="btn btn-primary sm" id="fx-run" style="margin-right:10px">▶ اجرای مجدد محاسبه</button></div>`;
      $('#fx-run').onclick = async () => {
        const m = STATUS.meta || {};
        try { await api('/api/run', {method: 'POST',
          headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({folder: m.folder || '', month: m.month || ''})}); }
        catch (e) { toast(e.message, 'bad'); return; }
        toast('محاسبه شروع شد؛ پیشرفت در نوار کناری', 'ok');
        nav('dashboard'); pollRun();
      };
    } catch (e) { toast(e.message, 'bad'); }
  };
};

/* ═══════════════ صفحه: کاربران (فقط مدیر) ═══════════════ */
PAGES.users = async function () {
  let D;
  try { D = await api('/api/users'); } catch (e) {
    $('#content').innerHTML = `<div class="alert alert-bad">${esc(e.message)}</div>`; return;
  }
  $('#content').innerHTML = `
    <div class="alert alert-info">«بیننده» فقط داشبورد و جدول‌ها را می‌بیند (بدون داده‌های بدون اسم و بدون
      اجازهٔ اجرای محاسبه/ساخت اکسل). «مدیر» همه‌چیز + اصلاح داده + کاربران.</div>
    <div class="card">
      <h3>👤 کاربران (${FA.format(D.users.length)})</h3>
      <div class="tbl-wrap"><table class="tbl">
        <thead><tr><th>نام کاربری</th><th>نقش</th><th></th></tr></thead>
        <tbody>${D.users.map(u => `<tr>
          <td><b>${esc(u.username)}</b>${u.username === USER.username ? ' <span class="badge ok">شما</span>' : ''}</td>
          <td>${u.role === 'admin' ? '<span class="badge info">مدیر</span>' : '<span class="badge gray">بیننده</span>'}</td>
          <td>${u.username !== USER.username ? `<button class="btn btn-light sm u-del" data-u="${esc(u.username)}">🗑 حذف</button>` : ''}</td>
        </tr>`).join('')}</tbody></table></div>
    </div>
    <div class="card">
      <h3>➕ کاربر جدید</h3>
      <div class="toolbar">
        <div class="field"><label>نام کاربری</label><input id="nu-name"></div>
        <div class="field"><label>رمز (حداقل ۴ نویسه)</label><input id="nu-pass" type="password"></div>
        <div class="field"><label>نقش</label><select id="nu-role">
          <option value="viewer">بیننده (فقط مشاهده)</option>
          <option value="admin">مدیر</option></select></div>
        <button class="btn btn-primary" id="nu-add">➕ افزودن</button>
      </div>
      <p class="muted">رمز و نام کاربری را به همکار بدهید؛ هر کاربر می‌تواند از «🔑 تغییر رمز» رمزش را عوض کند.</p>
    </div>`;
  $('#nu-add').onclick = async () => {
    try {
      await api('/api/users', {method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({username: $('#nu-name').value,
                              password: $('#nu-pass').value,
                              role: $('#nu-role').value})});
      toast('کاربر اضافه شد ✓', 'ok'); PAGES.users();
    } catch (e) { toast(e.message, 'bad'); }
  };
  $$('.u-del').forEach(b => b.onclick = async () => {
    if (!confirm(`کاربر «${b.dataset.u}» حذف شود؟`)) return;
    try { await api('/api/users/' + encodeURIComponent(b.dataset.u), {method: 'DELETE'}); }
    catch (e) { toast(e.message, 'bad'); return; }
    toast('حذف شد', 'ok'); PAGES.users();
  });
};

/* ═══════════════ اجرای محاسبه (سایدبار) ═══════════════ */
function setStatusPill() {
  const p = $('#status-pill');
  if (STATUS.phase === 'running') {
    p.className = 'pill pill-running';
    p.textContent = `⏳ در حال محاسبه — ٪${FA.format(STATUS.pct || 0)}`;
  } else if (STATUS.phase === 'ready') {
    p.className = 'pill pill-ready';
    const m = STATUS.meta || {};
    p.textContent = `✓ ${FA.format(m.n_ops || 0)} اپراتور — ${faInt(m.n_defects || 0)} خطا` +
      (m.month ? ` — ماه ${m.month}` : ` — ${FA.format((m.months || []).length)} ماه`) +
      ` — ${ago(m.saved_at)}`;
  } else if (STATUS.phase === 'error') {
    p.className = 'pill pill-error'; p.textContent = '⚠️ خطا در محاسبه';
  } else { p.className = 'pill pill-idle'; p.textContent = 'بدون نتیجه'; }
}
async function pollRun() {
  clearInterval(POLL);
  POLL = setInterval(async () => {
    let S;
    try { S = await api('/api/run/status'); } catch (e) { return; }
    const was = STATUS.phase;
    STATUS = S;
    setStatusPill();
    if (S.phase === 'running') {
      $('#run-box').classList.remove('hidden');
      $('#run-pbar').style.width = (S.pct || 0) + '%';
      $('#run-msg').textContent = `${S.msg} — ٪${FA.format(S.pct || 0)}`;
      $('#run-log').textContent = (S.log || []).join('\n');
      $('#run-log').scrollTop = 1e6;
    } else if (S.phase === 'ready') {
      if (was === 'running') { toast('محاسبه تمام شد ✓', 'ok'); render(); }
      $('#run-box').classList.remove('hidden');
      $('#run-pbar').style.width = '100%';
      $('#run-msg').textContent = '✓ ' + S.msg;
      clearInterval(POLL);
    } else if (S.phase === 'error') {
      if (was === 'running') { toast('خطا در محاسبه: ' + S.error, 'bad'); render(); }
      $('#run-box').classList.remove('hidden');
      $('#run-pbar').style.width = '100%';
      $('#run-msg').textContent = '⚠️ ' + (S.error || 'خطا');
      $('#run-log').textContent = (S.log || []).join('\n');
      clearInterval(POLL);
    } else clearInterval(POLL);
  }, 1000);
}
$('#btn-run').onclick = async () => {
  const folder = $('#folder').value.trim(), month = $('#month').value.trim();
  try { await api('/api/run', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({folder, month})}); }
  catch (e) { toast(e.message, 'bad'); return; }
  $('#run-box').classList.remove('hidden');
  $('#run-msg').textContent = 'شروع محاسبه ...';
  pollRun();
};

/* بررسی فایل‌های پوشه */
let filesDeb;
async function checkFiles() {
  const folder = $('#folder').value.trim();
  let F;
  try { F = await api('/api/files?folder=' + encodeURIComponent(folder)); } catch (e) { return; }
  const box = $('#files-info');
  if (!F.exists) { box.innerHTML = '<div class="bad">مسیر پوشه پیدا نشد</div>'; return; }
  if (F.missing.length)
    box.innerHTML = `<div class="bad">✖ پیدا نشد:<br>${F.missing.map(m => '• ' + esc(m)).join('<br>')}</div>`;
  else {
    box.innerHTML = `<div class="ok">✔ همهٔ فایل‌های ورودی موجود است</div>` +
      F.files.map(f => `<div class="frow"><span>${esc(f.name)}</span><span>${FA.format(f.size_kb)} KB</span></div>`).join('');
  }
}
$('#folder').addEventListener('input', () => { clearTimeout(filesDeb); filesDeb = setTimeout(checkFiles, 500); });

/* بروزرسانی کد */
$('#btn-update').onclick = async () => {
  if (!confirm('کد از گیت‌هاب بروزرسانی شود؟ (داده‌ها، config و خروجی‌ها دست نمی‌خورند)')) return;
  let r;
  try { r = await api('/api/update', {method: 'POST'}); } catch (e) { toast(e.message, 'bad'); return; }
  $('#modal-root').innerHTML = `
    <div class="modal-back" id="mb"><div class="modal" style="width:min(560px,94vw)">
      <div class="modal-head"><h2>🔄 بروزرسانی کد</h2><button class="modal-close" id="mclose">✕</button></div>
      <div class="modal-body"><div id="up-body"><div class="run-msg">شروع ...</div></div></div>
    </div></div>`;
  $('#mclose').onclick = () => { $('#modal-root').innerHTML = ''; clearInterval(t); };
  const t = setInterval(async () => {
    let S;
    try { S = await api('/api/update/status'); } catch (e) { return; }
    if (S.status === 'running') {
      $('#up-body').innerHTML = `<div class="pbar" style="background:#e6ecf2">
        <div class="pbar-fill" style="width:${S.pct}%"></div></div>
        <div class="run-log" style="color:#16324a">${esc(S.log.join('\n'))}</div>`;
    } else {
      clearInterval(t);
      const d = S.done || {};
      $('#up-body').innerHTML = d.ok
        ? `<div class="alert alert-ok">کد بروز شد ✓<br><span class="muted">${esc(d.msg || '')}</span></div>
           <div class="alert alert-warn">برای اعمال، برنامه را ببندید و دوباره run_app.bat را اجرا کنید.</div>`
        : `<div class="alert alert-bad">بروزرسانی ناموفق:<br><span style="font-size:.78rem">${esc(d.err || '')}</span></div>`;
    }
  }, 800);
};

/* ─────────── ورود / خروج / تغییر رمز ─────────── */
function renderLogin() {
  $('#app-root').style.display = 'none';
  $('#login-root').innerHTML = `
    <div class="login-wrap">
      <form class="login-card" id="login-form">
        <div class="brand-logo" style="font-size:2.6rem;text-align:center">📊</div>
        <h2>داشبورد نمره کیفی</h2>
        <p class="muted" style="text-align:center;margin-bottom:14px">برای ورود، نام کاربری و رمز خود را وارد کنید</p>
        <label>نام کاربری</label>
        <input id="lg-user" autocomplete="username" autofocus>
        <label>رمز عبور</label>
        <input id="lg-pass" type="password" autocomplete="current-password">
        <div id="lg-err" class="lg-err"></div>
        <button class="btn btn-primary btn-block" type="submit">ورود</button>
      </form>
    </div>`;
  $('#login-form').onsubmit = async e => {
    e.preventDefault();
    $('#lg-err').textContent = '';
    try {
      const r = await api('/api/auth/login', {method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({username: $('#lg-user').value,
                              password: $('#lg-pass').value})});
      USER = {username: r.username, role: r.role, is_admin: r.role === 'admin'};
      if (r.must_change) { renderChangePw(true); return; }
      afterLogin();
    } catch (err) { $('#lg-err').textContent = err.message; }
  };
  setTimeout(() => $('#lg-user') && $('#lg-user').focus(), 50);
}

function renderChangePw(forced) {
  $('#login-root').innerHTML = `
    <div class="login-wrap">
      <form class="login-card" id="chpw-form">
        <h2>🔑 تغییر رمز عبور</h2>
        ${forced ? '<div class="alert alert-warn">در اولین ورود باید رمز را عوض کنید.</div>' : ''}
        <label>رمز فعلی</label>
        <input id="cp-old" type="password" autocomplete="current-password">
        <label>رمز جدید (حداقل ۴ نویسه)</label>
        <input id="cp-new" type="password" autocomplete="new-password">
        <label>تکرار رمز جدید</label>
        <input id="cp-new2" type="password" autocomplete="new-password">
        <div id="cp-err" class="lg-err"></div>
        <button class="btn btn-primary btn-block" type="submit">ذخیرهٔ رمز جدید</button>
      </form>
    </div>`;
  $('#chpw-form').onsubmit = async e => {
    e.preventDefault();
    const err = $('#cp-err');
    err.textContent = '';
    if ($('#cp-new').value !== $('#cp-new2').value) {
      err.textContent = 'تکرار رمز جدید یکسان نیست'; return; }
    try {
      await api('/api/auth/change-password', {method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({old_password: $('#cp-old').value,
                              new_password: $('#cp-new').value})});
      toast('رمز عوض شد ✓', 'ok');
      if (forced) afterLogin();
      else $('#modal-root').innerHTML = '';
    } catch (e2) { err.textContent = e2.message; }
  };
}

function afterLogin() {
  $('#login-root').innerHTML = '';
  $('#app-root').style.display = 'flex';
  boot();
}

$('#btn-logout').onclick = async () => {
  try { await api('/api/auth/logout', {method: 'POST'}); } catch (e) {}
  location.reload();
};
$('#btn-chpw').onclick = () => {
  $('#modal-root').innerHTML = `
    <div class="modal-back" id="mb"><div class="modal" style="width:min(430px,94vw)">
      <div class="modal-head"><h2>🔑 تغییر رمز</h2><button class="modal-close" id="mclose">✕</button></div>
      <div class="modal-body" id="chpw-slot"></div></div></div>`;
  $('#mclose').onclick = () => { $('#modal-root').innerHTML = ''; };
  $('#mb').onclick = e => { if (e.target.id === 'mb') $('#modal-root').innerHTML = ''; };
  const slot = $('#chpw-slot');
  slot.innerHTML = `
    <form id="chpw-form2">
      <label>رمز فعلی</label><input id="cp-old" type="password">
      <label>رمز جدید</label><input id="cp-new" type="password">
      <label>تکرار رمز جدید</label><input id="cp-new2" type="password">
      <div id="cp-err" class="lg-err"></div>
      <button class="btn btn-primary btn-block" type="submit">ذخیره</button>
    </form>`;
  $('#chpw-form2').onsubmit = async e => {
    e.preventDefault();
    const err = $('#cp-err');
    err.textContent = '';
    if ($('#cp-new').value !== $('#cp-new2').value) {
      err.textContent = 'تکرار رمز جدید یکسان نیست'; return; }
    try {
      await api('/api/auth/change-password', {method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({old_password: $('#cp-old').value,
                              new_password: $('#cp-new').value})});
      toast('رمز عوض شد ✓', 'ok');
      $('#modal-root').innerHTML = '';
    } catch (e2) { err.textContent = e2.message; }
  };
};

/* ─────────── شروع ─────────── */
function boot() {
  $$('#nav a').forEach(a => a.onclick = () => nav(a.dataset.page));
  // نقش‌ها: اصلاح/کاربران/اجرا/بروزرسانی فقط برای مدیر
  const admin = USER && USER.is_admin;
  $('#nav-fix').style.display = admin ? '' : 'none';
  $('#nav-users').style.display = admin ? '' : 'none';
  $('#run-side').style.display = admin ? '' : 'none';
  $('#btn-update').style.display = admin ? '' : 'none';
  $('#user-line').innerHTML = `👤 <b>${esc(USER.username)}</b>
    — ${admin ? 'مدیر' : 'بیننده'}`;

  (async function initStatus() {
    try {
      STATUS = await api('/api/run/status');
      if (STATUS.phase === 'running') pollRun();
      if (STATUS.meta && STATUS.meta.folder && admin)
        $('#folder').value = STATUS.meta.folder;
    } catch (e) {}
    if (admin) {
      if (!$('#folder').value) {
        try { const F = await api('/api/files'); $('#folder').value = F.folder; } catch (e) {}
      }
      if (STATUS.phase === 'running') $('#run-box').classList.remove('hidden');
      else if (STATUS.phase !== 'idle') {
        $('#run-box').classList.remove('hidden');
        $('#run-pbar').style.width = '100%';
        $('#run-msg').textContent = '✓ ' + (STATUS.msg || '');
      }
      checkFiles();
    }
    setStatusPill();
    const h = (location.hash || '').replace('#/', '');
    nav(PAGES[h] ? h : 'dashboard');
  })();
}

(async function init() {
  try { USER = await api('/api/auth/me'); }
  catch (e) { renderLogin(); return; }
  afterLogin();
})();
