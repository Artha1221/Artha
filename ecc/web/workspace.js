import { PriceChart } from './chart.js';
import { sma, ema, bollinger, rsi, macd } from './indicators.js';
import { renderCompanyResearch, mountCompanyResearch } from './company-research.js';
import { renderStatementGraphic, mountStatementGraphic } from './visual-statements.js';

const $ = (s,root=document) => root.querySelector(s);
const $$ = (s,root=document) => [...root.querySelectorAll(s)];
const esc = x => String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const money = x => '₹'+Number(x).toLocaleString('en-IN',{maximumFractionDigits:2});
const num = x => Number(x).toLocaleString('en-IN',{maximumFractionDigits:0});
const pct = x => (x*100).toFixed(1)+'%';
const date = t => new Date(typeof t==='number'?t*1000:t).toLocaleDateString('en-IN',{day:'numeric',month:'short',year:'numeric',timeZone:'UTC'});
const fy = p => (p.endsWith('-12')?'CY':'FY')+p.slice(2,4);
const main=$('#main');
const path=decodeURIComponent(location.pathname).replace(/\/+$/,'')||'/';
let registry=[], toastTimer, searchTimer;
const keys={watch:'artha-watch-v1',compare:'artha-compare-v1',};
function stored(k, fallback){try{const x=JSON.parse(localStorage.getItem(keys[k]));return Array.isArray(fallback)?(Array.isArray(x)?x:fallback):(x&&typeof x==='object'&&!Array.isArray(x)?x:fallback);}catch{return fallback;}}
function save(k,x){try{localStorage.setItem(keys[k],JSON.stringify(x));}catch{toast('Browser storage is unavailable. This change could not be saved.');return false;}return true;}
const selection=()=>stored('compare',[]).filter(s=>registry.some(c=>c.symbol===s));
const watched=()=>stored('watch',[]).filter(s=>registry.some(c=>c.symbol===s));
function toast(text){const t=$('#toast');t.textContent=text;t.hidden=false;clearTimeout(toastTimer);toastTimer=setTimeout(()=>t.hidden=true,4500);}
function updateComparisonButtons(){ $$('[data-compare]').forEach(b=>{const on=selection().includes(b.dataset.compare);b.setAttribute('aria-pressed',on);b.setAttribute('aria-label',`Compare ${b.dataset.compare}; ${on?'remove from':'add to'} comparison`);if(b.querySelector('.compare-label'))b.querySelector('span').textContent=on?'\u2713':'+';else b.textContent=on?'\u2713 In comparison':'+ Compare';}); }
function count(){ $('#compare-count').textContent=selection().length?`(${selection().length})`:''; }
function updateSave(){ $$('[data-watch]').forEach(b=>{const on=watched().includes(b.dataset.watch);b.classList.toggle('saved',on);b.setAttribute('aria-pressed',on);b.setAttribute('aria-label',b.classList.contains('icon-btn')?`${on?'Remove':'Save'} ${b.dataset.watch} ${on?'from':'to'} watchlist`:`${on?'Saved on this device':'Watch company'} ${b.dataset.watch}; ${on?'remove from':'save to'} watchlist`);b.innerHTML=b.classList.contains('icon-btn')?(on?'★':'☆'):(on?'★ Saved on this device':'☆ Watch company');}); }
const badge=c=>`<span class="tag ${c.coverage?'':'partial'}">${c.coverage?'● Research available':c.forwardAvailable?'Forward estimates only':'Core listing only'}</span>`;
const loadHTML=()=>'<div class="loading" role="status">Loading the saved research snapshot…</div>';
const errorHTML=(text,retry='/companies')=>`<div class="error-state" role="alert"><h2>We couldn’t load this view</h2><p>${esc(text)}</p><a class="btn primary" href="${retry}">Try again</a> <a class="btn" href="/companies">Company directory</a></div>`;
async function api(path,body){const r=await fetch(path,body===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});const d=await r.json();if(!r.ok)throw new Error(d.error||'Research is unavailable.');return d;}
function heading(title,description,side=''){return `<div class="page-heading"><div><h1>${title}</h1><p>${description}</p></div>${side}</div>`;}
function tableWrap(root){$$('table',root).forEach(t=>{if(!t.parentElement.classList.contains('table-wrap')){const w=document.createElement('div');w.className='table-wrap';w.tabIndex=0;w.setAttribute('role','region');w.setAttribute('aria-label','Research table; scroll horizontally for more columns');t.before(w);w.append(t);}$$('thead th',t).forEach(th=>th.scope='col');
 const source=$$('thead th',t).findIndex(th=>/\bsources?\b/i.test(th.textContent));
 if(source>=0){t.classList.add('source-table');[...t.rows].forEach(r=>r.cells[source]?.classList.add('source-cell'));t.parentElement.insertAdjacentHTML('afterend','<p class="table-scroll-note">Scroll across the table for definitions and sources.</p>');}
});}

function companyRows(rows){return `<div class="table-wrap directory-table" tabindex="0" role="region" aria-label="Company results"><table><thead><tr><th scope="col">Company</th><th scope="col">Sector</th><th scope="col" class="type">Business type</th><th scope="col">Coverage</th><th scope="col"><span class="small">Actions</span></th></tr></thead><tbody>${rows.map(c=>`<tr><td><a class="company-link" href="/companies/${encodeURIComponent(c.symbol)}"><span class="monogram" aria-hidden="true">${esc(c.symbol.slice(0,2))}</span><span><b>${esc(c.name)}</b><small>NSE: ${esc(c.symbol)}</small></span></a></td><td class="sector-text">${esc(c.sector)}</td><td class="type">${esc(c.typeName)}</td><td>${badge(c)}</td><td><div class="row-actions"><button class="icon-btn" data-watch="${esc(c.symbol)}" aria-label="Save ${esc(c.symbol)} to watchlist">☆</button><button data-compare="${esc(c.symbol)}" aria-label="Compare ${esc(c.symbol)}; ${selection().includes(c.symbol)?'remove from':'add to'} comparison"><span aria-hidden="true">${selection().includes(c.symbol)?'✓':'+'}</span><span class="compare-label">Compare</span></button></div></td></tr>`).join('')}</tbody></table></div>`;}

function directory(){
 const params=new URLSearchParams(location.search), watch=path==='/watchlist';
 if(params.get('state')==='error'){main.innerHTML=errorHTML('Demonstration: the research snapshot request failed. Retry restores the directory.');return;}
 if(params.get('state')==='loading'){main.innerHTML=loadHTML()+'<a class="btn" href="/companies">Finish loading demonstration</a>';return;}
 const intro=heading(watch?'Keep a closer watch.':'Find your next question.',watch?'Your reading list, saved on this device. No alerts or account sync.':'Company research, with the context that matters. Start with a business, then follow the evidence.',`<div class="heading-side"><strong>${watch?watched().length:registry.filter(c=>c.coverage).length}</strong>${watch?'saved on this device':'research views'}<br>Published research snapshot</div>`);
 main.innerHTML=intro+
 (watch?`<div class="banner">Your selections are saved on this device. <button class="text-btn" id="clear-watch">Clear watchlist</button></div>`:'')+
 `<section class="directory-panel" aria-labelledby="directory-title"><div class="panel-title"><div><h2 id="directory-title">${watch?'Your watchlist':'Company directory'}</h2><p>Search by company, NSE symbol, or business type.</p></div><a class="btn" href="/compare">Compare ${selection().length?`(${selection().length})`:'companies'} ↗</a></div>
 <form class="filter-bar" id="filters"><label class="search-field">Search companies<span aria-hidden="true">⌕</span><input id="company-search" name="q" type="search" placeholder="Try HDFC Bank or pharma" autocomplete="off" value="${esc(params.get('q')||'')}"></label>
 <label>Sector<select id="sector"><option value="">All sectors</option>${[...new Set(registry.map(c=>c.sector))].sort().map(s=>`<option>${esc(s)}</option>`).join('')}</select></label>
 <label>Business type<select id="business"><option value="">All types</option></select></label>
 </form>
 <div class="results-bar"><span id="result-count" role="status" aria-live="polite"></span><button id="clear-filters">Reset filters</button></div><div id="company-list"></div><div class="pagination"><span id="page-count"></span><div><button id="prev">← Previous</button><button id="next">Next →</button></div></div></section>`;
 let page=0; const size=12;
 function types(){const sector=$('#sector').value;const types=[...new Map(registry.filter(c=>!sector||c.sector===sector).map(c=>[c.subtype,c.typeName])).entries()].sort((a,b)=>a[1].localeCompare(b[1]));$('#business').innerHTML='<option value="">All types</option>'+types.map(([k,v])=>`<option value="${k}">${esc(v)}</option>`).join('');}
 function render(){const q=$('#company-search').value.trim().toLowerCase(),sector=$('#sector').value,business=$('#business').value;
 const rows=registry.filter(c=>(!watch||watched().includes(c.symbol))&&(!sector||c.sector===sector)&&(!business||c.subtype===business)&&`${c.name} ${c.symbol} ${c.sector} ${c.typeName}`.toLowerCase().includes(q)).sort((a,b)=>Number(b.coverage)-Number(a.coverage)||a.name.localeCompare(b.name));
 page=Math.max(0,Math.min(page,Math.ceil(rows.length/size)-1));
 $('#result-count').textContent=`${rows.length} ${rows.length===1?'company':'companies'}${q?' matching “'+$('#company-search').value+'”':''}`;
 $('#company-list').innerHTML=rows.length?companyRows(rows.slice(page*size,page*size+size)):`<div class="empty"><h2>${watch&&!watched().length?'Your watchlist is empty.':'No companies match these filters.'}</h2><p>${watch&&!watched().length?'Save a company with the star, or browse the directory.':'Try a broader search or reset your filters.'}</p><a class="btn" href="/companies">Browse all companies</a></div>`;
 $('#page-count').textContent=rows.length?`${page*size+1}–${Math.min((page+1)*size,rows.length)} of ${rows.length}`:'0 results';$('#prev').disabled=page===0;$('#next').disabled=(page+1)*size>=rows.length;
 updateSave();updateComparisonButtons(); }
 $('#sector').value=params.get('sector')||'';types();render();if($('.lead-grid'))main.append($('.lead-grid'));$('#filters').onsubmit=e=>{e.preventDefault();render();};
 $('#company-search').oninput=()=>{clearTimeout(searchTimer);page=0;searchTimer=setTimeout(render,100);};
 $('#sector').onchange=()=>{types();page=0;render();};$('#business').onchange=()=>{page=0;render();};
 $('#clear-filters').onclick=()=>{clearTimeout(searchTimer);$('#filters').reset();$('#company-search').value='';types();page=0;render();$('#company-search').focus();};
 $('#prev').onclick=()=>{page--;render();};$('#next').onclick=()=>{page++;render();};
 if(watch)$('#clear-watch').onclick=()=>{if(save('watch',[])){render();toast('Watchlist cleared.');}};
}

const GROUPS = [
  ['Read the business', ['Summary', 'Observations', 'Prospects and risks', 'Reading guide']],
  ['Financial statements', ['Annual', 'Quarterly', 'Balance sheet', 'Cash flow', 'Ratios', 'Peer screen', 'Birlasoft', 'Zensar', 'eClerx']],
  ['Valuation & scenarios', ['Forecast', 'Valuation', 'Scenarios', 'Scenario lab', 'Model assumptions']],
  ['Evidence & sources', ['Research', 'News', 'Reconciliation', 'Sources', 'Fields', 'Regulation and policy', 'Policy and trade', 'Company documents']],
];

async function companyView(symbol) {
  main.innerHTML = loadHTML();
  const company = await api('/api/research/company/' + encodeURIComponent(symbol));
  const config = company.scenarioAvailable
    ? await api('/api/research/scenario/' + encodeURIComponent(symbol)).catch(() => null)
    : null;
  document.title = company.name + ' · Artha';
  main.classList.add('cr-page');
  main.classList.toggle('cr-market-theme', ['HDFCBANK', 'TATASTEEL', 'HINDZINC'].includes(company.symbol));
  const companyPath = '/companies/' + encodeURIComponent(company.symbol);
  const last = company.bars.at(-1);
  const previous = company.bars.at(-2);
  const change = last && previous?.[4] > 0 ? last[4] / previous[4] - 1 : null;
  const quote = last ? `<strong>${money(last[4])}</strong>
    ${change === null ? '' : `<span class="${change < 0 ? 'risk-text' : 'good-text'}">${change >= 0 ? '+' : ''}${pct(change)}</span>`}
    <small>NSE close · ${date(last[0])} · historical snapshot</small>` : '<p>Saved price unavailable</p>';
  const known = new Set(GROUPS.flatMap(([, names]) => names));
  const sectorSections = company.sections.map(item => item.name).filter(name => !known.has(name));
  const groups = [GROUPS[0], ['Sector research', sectorSections], ...GROUPS.slice(1)];
  const title = name => company.sections.find(item => item.name === name)?.title || name;
  const available = groups.map(([group, names]) => [group, names.filter(name =>
    name === 'News' || name === 'Scenario lab' || company.sections.some(item => item.name === name)
  )]).filter(([, names]) => names.length);
  const sections = new Set(available.flatMap(([, names]) => names));
  const defaultSection = sections.has('Summary') ? 'Summary' : available[0][1][0];
  const navigation = [
    ['valuation-overview', 'Valuation'], ['market-overview', 'Price history'],
    ['financial-overview', 'Financials'], ['forward-overview', 'Forward view'], ['business-overview', 'The business'],
  ];
  main.innerHTML = `<div class="cr-crumb"><a href="/companies">Company directory</a> / ${esc(company.sector)} / ${esc(company.symbol)}</div>
    <div class="cr-identity"><div class="cr-company"><div class="cr-monogram" aria-hidden="true">${company.symbol === 'SUNPHARMA' ? '☼' : esc(company.symbol.slice(0, 2))}</div>
      <div><span class="cr-eyebrow">NSE · ${esc(company.symbol)}</span><h1>${esc(company.name)}</h1>
      <p>${esc(company.sector)} · ${esc(registry.find(row => row.symbol === company.symbol)?.typeName || company.subtype)}</p></div></div>
      <div class="cr-quote">${quote}</div></div>
    <div class="cr-actions">${badge(company)}<button data-watch="${esc(company.symbol)}">Watch company</button>
      <button data-compare="${esc(company.symbol)}">+ Compare</button><a class="cr-link" href="/search">Find another company ↗</a>
      <div class="cr-motion"><button type="button" data-cr-pause aria-pressed="false">Pause motion</button><button type="button" data-cr-replay>↻ Replay</button></div></div>
    <nav class="cr-nav" aria-label="Company research navigation"><div class="cr-nav-links">${navigation.map(([id, label], index) =>
      `<a href="${companyPath}#${id}" ${index === 0 ? 'aria-current="location"' : ''}>${label}</a>`).join('')}</div>
      <button type="button" data-open-research="${esc(defaultSection)}">All research ↗</button></nav>
    ${company.coverage ? '' : '<p class="cr-coverage">Core listing. Available estimates and sources are shown where captured.</p>'}
    ${renderCompanyResearch(company, config, pricePanel(company))}
    <dialog class="cr-library" aria-labelledby="research-library-title">
      <header class="cr-library-head"><div><span class="cr-eyebrow">ARTHA RESEARCH LIBRARY</span>
        <h2 id="research-library-title">${esc(company.name)}</h2></div>
        <form method="dialog"><button aria-label="Close research library">✕</button></form></header>
      <div class="cr-library-grid">
        <label class="cr-library-select">Research section<select id="research-section">${available.map(([group, names]) =>
          `<optgroup label="${esc(group)}">${names.map(name => `<option value="${esc(name)}">${esc(title(name))}</option>`).join('')}</optgroup>`).join('')}</select></label>
        <nav class="cr-library-nav" aria-label="Research sections">${available.map(([group, names]) =>
          `<details><summary>${esc(group)}</summary>${names.map(name => `<button data-section="${esc(name)}">${esc(title(name))}</button>`).join('')}</details>`).join('')}</nav>
        <div id="company-content" tabindex="-1"></div>
      </div>
    </dialog>`;
  updateSave();
  updateComparisonButtons();
  mountCompanyResearch(main, company, config);
  const masthead = $('.masthead');
  if (masthead) new ResizeObserver(() => {
    main.style.setProperty('--masthead-height', masthead.offsetHeight + 'px');
  }).observe(masthead);
  const priceTools = $('.cr-price-tools');
  if (priceTools) priceTools.addEventListener('toggle', function loadChart() {
    if (!priceTools.open) return;
    drawChart(company);
    priceTools.removeEventListener('toggle', loadChart);
  });

  const dialog = $('.cr-library');
  const content = $('#company-content');
  const hashName = () => {
    try { return decodeURIComponent(location.hash.slice(1)); } catch { return ''; }
  };
  function navigate(name) {
    const next = sections.has(name) ? name : defaultSection;
    if (hashName() === next) restore();
    else location.hash = encodeURIComponent(next);
  }
  main.addEventListener('click', event => {
    const control = event.target.closest('[data-open-research], .cr-library-nav button');
    if (control) navigate(control.dataset.openResearch || control.dataset.section);
    const link = event.target.closest('a[href^="#"]');
    if (link) {
      let target = link.getAttribute('href').slice(1);
      try { target = decodeURIComponent(target); } catch { return; }
      if (sections.has(target)) {
        event.preventDefault();
        navigate(target);
      }
    }
  });
  $('#research-section').onchange = event => navigate(event.target.value);
  dialog.addEventListener('close', () => {
    if (sections.has(hashName())) history.replaceState(null, '', location.pathname + location.search);
  });
  const sectionObserver = new IntersectionObserver(entries => {
    const visible = entries.filter(entry => entry.isIntersecting).at(-1);
    if (!visible) return;
    $$('.cr-nav a').forEach(link => {
      if (link.hash === '#' + visible.target.id) link.setAttribute('aria-current', 'location');
      else link.removeAttribute('aria-current');
    });
  }, {rootMargin: '-8% 0px -66% 0px'});
  navigation.forEach(([id]) => sectionObserver.observe(document.getElementById(id)));
  window.addEventListener('hashchange', restore);
  restore();

  function restore() {
    const name = hashName();
    if (!sections.has(name)) {
      if (dialog.open) dialog.close();
      document.getElementById(name)?.scrollIntoView();
      return;
    }
    const opened = !dialog.open;
    if (opened) dialog.showModal();
    $('#research-section').value = name;
    $$('.cr-library-nav button').forEach(item => {
      const selected = item.dataset.section === name;
      item.setAttribute('aria-current', String(selected));
      if (selected) item.parentElement.open = true;
    });
    content.dataset.researchView = name;
    content.scrollTop = 0;
    const host = document.createElement('div');
    host.dataset.researchView = name;
    content.replaceChildren(host);
    if (opened) content.focus({preventScroll: true});
    if (name === 'Scenario lab') {
      host.innerHTML = loadHTML();
      scenarioLab(company, host, config);
      return;
    }
    if (name === 'News') {
      host.innerHTML = `<section class="panel"><h2>Company announcements</h2>${company.news.length
        ? company.news.slice(0, 30).map(item => `<article class="ticket"><p class="small muted">${esc(item.date)} · ${esc(item.category)}</p>
          <p>${esc(item.summary)} <a class="inline-link" href="${esc(item.url)}">Read source ↗</a></p></article>`).join('')
        : '<p>No announcements are available in this snapshot.</p>'}</section>`;
      return;
    }
    const item = company.sections.find(section => section.name === name);
    const statement = ['Annual', 'Quarterly', 'Cash flow', 'Ratios', 'Forecast', 'Balance sheet'].includes(name);
    const visual = statement ? renderStatementGraphic(company, item) : '';
    const original = `<section class="panel"><div class="panel-header"><h2>${esc(title(name))}</h2>
      <span class="tag">${esc(item.status || 'Published research')}</span></div><div class="research-copy">${item.html}</div>
      <div class="source-strip">Dates, units and scope follow the cited source.</div></section>`;
    host.innerHTML = visual
      ? `<div class="vr-overview">${visual}</div><details class="vr-full-research"><summary>Full statements, definitions &amp; source context</summary>${original}</details>`
      : original;
    tableWrap(host);
    if (visual) mountStatementGraphic(item, host);
  }
}

function pricePanel(c) {
  return ` <section class="panel"><div class="panel-header"><div><h2>Price & momentum</h2><p>Daily OHLCV · NSE bhavcopy · split/bonus-adjusted history</p></div><span class="eyebrow">INR / share</span></div><div id="chart-controls" class="toolbar"><span class="seg">${[[30,'1M'],[91,'3M'],[182,'6M'],[365,'1Y'],[0,'2Y']].map(([r,t])=>`<button data-range="${r}" aria-pressed="${r===365}" class="${r===365?'on':''}">${t}</button>`).join('')}</span><details class="indicator-controls"><summary>Indicators and their meanings</summary><div class="indicator-options"><label><input type="checkbox" data-ind="sma" checked>SMA <input type="number" aria-label="SMA period" id="sma-length" value="20" min="2" max="200"></label><label><input type="checkbox" data-ind="sma2">SMA <input type="number" aria-label="Second SMA period" id="sma2-length" value="50" min="2" max="200"></label><label><input type="checkbox" data-ind="ema">EMA <input type="number" aria-label="EMA period" id="ema-length" value="20" min="2" max="200"></label><label><input type="checkbox" data-ind="bb">Bollinger</label><label><input type="checkbox" data-ind="rsi">RSI</label><label><input type="checkbox" data-ind="macd">MACD</label></div><dl class="indicator-help"><dt>SMA · simple moving average</dt><dd>The average closing price over the selected number of sessions.</dd><dt>EMA · exponential moving average</dt><dd>An average that gives more weight to recent closing prices.</dd><dt>Bollinger bands</dt><dd>A 20-session average with bands two standard deviations above and below it.</dd><dt>RSI · relative strength index</dt><dd>A 14-session measure of recent gains versus losses, on a scale from 0 to 100.</dd><dt>MACD · moving average convergence divergence</dt><dd>The difference between 12- and 26-session exponential averages, with a 9-session signal average.</dd></dl></details></div><div class="chart" id="price-chart" role="img" aria-label="${esc(c.name)} price chart; equivalent dated data and indicators are in the table below."></div><p class="chart-caption">${c.bars.length?`${c.bars.length} saved trading sessions · ${date(c.bars[0][0])}–${date(c.bars.at(-1)[0])}`:'Price history not captured.'} · Price history and financial statements may have different as-of dates.</p><details class="chart-access"><summary>Accessible chart data & indicators</summary><p class="small">Latest 30 sessions, independent of visual zoom. Indicator values update with the controls above.</p><div class="table-wrap" tabindex="0" aria-label="Historical price data"><table id="price-data"></table></div></details></section>`;
}

function drawChart(c){
 if(c.bars.length<2){$('#price-chart').innerHTML='<div class="empty">Price history unavailable for this company.</div>';$('#chart-controls').hidden=true;return;}
 const chart=new PriceChart($('#price-chart'),c.bars);let range=365;const closes=c.bars.map(b=>b[4]);
 function draw(){const enabled=k=>$(`[data-ind="${k}"]`).checked;const input=$('#sma-length');let len=Number(input.value);if(!Number.isInteger(len)||len<2||len>200){input.setCustomValidity('Use a whole number from 2 to 200.');input.reportValidity();return;}input.setCustomValidity('');
 const second=$('#sma2-length'),emalen=$('#ema-length');for(const input of [second,emalen]){if(!Number.isInteger(Number(input.value))||Number(input.value)<2||Number(input.value)>200){input.setCustomValidity('Use a whole number from 2 to 200.');input.reportValidity();return;}input.setCustomValidity('');}const series={sma:sma(closes,len),sma2:sma(closes,Number(second.value)),ema:ema(closes,Number(emalen.value)),bb:bollinger(closes),rsi:rsi(closes),macd:macd(closes)};const overlays=[],panes=[];
 if(enabled('sma'))overlays.push({label:'SMA '+len,color:'#305e89',values:series.sma});if(enabled('sma2'))overlays.push({label:'SMA '+second.value,color:'#a77925',values:series.sma2});if(enabled('ema'))overlays.push({label:'EMA '+emalen.value,color:'#7461a3',values:series.ema});
 if(enabled('bb'))for(const key of ['upper','mid','lower'])overlays.push({label:key==='mid'?'Bollinger':'',color:'#8392a1',values:series.bb[key]});
 if(enabled('rsi'))panes.push({label:'RSI 14',lines:[{color:'#305e89',values:series.rsi}],levels:[30,70],range:[0,100]});
 if(enabled('macd'))panes.push({label:'MACD 12 26 9',lines:[{color:'#305e89',values:series.macd.macd},{color:'#a77925',values:series.macd.signal}],hist:{values:series.macd.hist}});
 $('#price-chart').style.height=((innerWidth<640?290:340)+panes.length*136)+'px';chart.set({overlays,panes});chart.range(range);
 const active=['sma','sma2','ema','bb','rsi','macd'].filter(enabled).flatMap(k=>k==='bb'?['BB upper','BB midpoint','BB lower']:k==='macd'?['MACD','Signal','Histogram']:[k]);const v=(k,i)=>k.startsWith('BB')?series.bb[{'BB upper':'upper','BB midpoint':'mid','BB lower':'lower'}[k]][i]:['MACD','Signal','Histogram'].includes(k)?series.macd[{'MACD':'macd','Signal':'signal','Histogram':'hist'}[k]][i]:series[k][i];
 $('#price-data').innerHTML=`<thead><tr>${['Date','Open','High','Low','Close','Volume',...active.map(k=>k==='sma'?'SMA '+len:k==='sma2'?'SMA '+second.value:k==='ema'?'EMA '+emalen.value:k.toUpperCase())].map(h=>`<th scope="col">${h}</th>`).join('')}</tr></thead><tbody>${c.bars.slice(-30).map((b,j)=>`<tr><th scope="row">${date(b[0])}</th>${b.slice(1).map((v,i)=>`<td>${i===4?num(v):money(v)}</td>`).join('')}${active.map(k=>{const n=v(k,c.bars.length-30+j);return `<td>${Number.isFinite(n)?n.toFixed(2):'—'}</td>`;}).join('')}</tr>`).join('')}</tbody>`;
 }
 $('#chart-controls').onchange=draw;$$('[data-range]').forEach(b=>b.onclick=()=>{range=Number(b.dataset.range);$$('[data-range]').forEach(x=>{x.classList.toggle('on',x===b);x.setAttribute('aria-pressed',x===b);});chart.range(range);});draw();
}

async function comparison(){
 main.innerHTML=heading('Compare the business.','Two to four companies. Matching annual periods. Measures chosen for the business type.')+`<section class="panel"><div class="badge-row"><span class="tag partial">Saved public data</span><span class="small muted">No cross-sector rankings or mixed-period comparisons</span></div><form class="comparison-picker" id="compare-form"><label>Find a company to add<input type="search" id="compare-search" list="company-options" placeholder="Type a company name or symbol" autocomplete="off"><datalist id="company-options"></datalist></label><button class="primary">Add to comparison</button></form><div id="compare-message" role="status"></div><div class="selection" id="selection"></div><div id="comparison-result"></div></section>`;
 const options=$('#company-options');function opts(){const q=$('#compare-search').value.toLowerCase();options.innerHTML=registry.filter(c=>c.coverage&&`${c.name} ${c.symbol}`.toLowerCase().includes(q)).slice(0,25).map(c=>`<option value="${esc(c.symbol)}">${esc(c.name)}</option>`).join('');}$('#compare-search').oninput=opts;opts();
 $('#compare-form').onsubmit=e=>{e.preventDefault();const q=$('#compare-search').value.trim().toLowerCase();const c=registry.find(c=>c.symbol.toLowerCase()===q||c.name.toLowerCase()===q);if(!c){$('#compare-message').textContent='Choose a company from the suggestions.';return;}addComparison(c.symbol);$('#compare-search').value='';render();};
 async function render(period){const selected=selection();count();$('#selection').innerHTML=selected.map(s=>`<button data-remove="${esc(s)}" aria-label="Remove ${esc(s)} from comparison">${esc(s)} <span aria-hidden="true">×</span></button>`).join('');$$('[data-remove]').forEach(b=>b.onclick=()=>{save('compare',selection().filter(s=>s!==b.dataset.remove));render();});
 const host=$('#comparison-result');if(selected.length<2){host.innerHTML='<div class="empty"><h2>A useful comparison starts with peers.</h2><p>Add two to four companies of the same business type. Try BSOFT and ZENSARTECH, or HDFCBANK and ICICIBANK.</p><button id="load-peers">Try the IT services comparison</button></div>';$('#load-peers').onclick=()=>{save('compare',['BSOFT','ZENSARTECH']);render();};return;}
 host.innerHTML=loadHTML();try{const d=await api('/api/research/compare?symbols='+encodeURIComponent(selected.join(','))+(period?'&period='+period:''));host.innerHTML=`<div class="compare-meta"><div><h2>${d.family==='Banks'?'Banking fundamentals':esc(d.family.replaceAll('_',' ').toLowerCase())}</h2><p class="small">${esc(d.basis)} · common complete annual periods only</p></div><label>Reporting period<select id="common-period">${d.periods.map(p=>`<option value="${p}" ${p===d.period?'selected':''}>${fy(p)} · ${p.endsWith("-12")?"December":"March"} ${p.slice(0,4)}</option>`).join('')}</select></label></div><div class="table-wrap" tabindex="0" aria-label="Comparable annual metrics"><table class="compare-table"><thead><tr><th scope="col">Measure</th>${d.companies.map(c=>`<th scope="col"><a href="/companies/${encodeURIComponent(c.symbol)}">${esc(c.name)} ↗</a><small>${esc(c.symbol)} · ${fy(d.period)}</small></th>`).join('')}</tr></thead><tbody>${d.rows.map(r=>`<tr><td>${esc(r.label)}<span class="unit">${r.unit}</span></td>${r.values.map(v=>`<td>${v===null?'<span class="small muted">Not captured</span>':esc(v)}</td>`).join('')}</tr>`).join('')}</tbody></table></div><div class="source-strip">Sources: each company’s saved annual statements and calculated ratios / cash-conversion tables. Missing values stay unfilled. ${esc(d.metricNote||'')}</div><details class="chart-access"><summary>Source dates & comparability notes</summary>${d.companies.map(c=>`<p class="small">${esc(c.symbol)}: ${c.sourceDates.length?esc(c.sourceDates[0]+' to '+c.sourceDates.at(-1)):'See original statements; filing dates not separately captured'}. <a class="inline-link" href="/companies/${encodeURIComponent(c.symbol)}">Review research</a></p>`).join('')}<p class="small">Common period and accounting basis do not remove differences in acquisitions, business mix, or restatements. Read company notes before drawing conclusions.</p></details>`;$('#common-period').onchange=()=>render($('#common-period').value);}catch(e){host.innerHTML=`<div class="error-state" role="alert"><h2>These companies need a closer match.</h2><p>${esc(e.message)}</p><button id="reset-comparison">Clear comparison</button></div>`;$('#reset-comparison').onclick=()=>{save('compare',[]);render();};}}
 await render();
}
function addComparison(symbol){const selected=selection();const company=registry.find(c=>c.symbol===symbol);if(!company?.coverage){toast('Published financial statements are needed for comparison. Choose a company with research available.');return;}if(selected.length&&registry.find(c=>c.symbol===selected[0]).family!==company.family){toast('Choose companies of the same business type for a useful comparison.');return;}if(selected.includes(symbol)){toast(symbol+' is already in comparison.');return;}if(selected.length>=4){toast('Comparison holds four companies. Remove one before adding another.');return;}if(save('compare',[...selected,symbol])){count();toast(symbol+' added to comparison.');}}

async function scenarioLab(c,host,config){
 try{const cfg=config??await api('/api/research/scenario/'+encodeURIComponent(c.symbol));if(!host.isConnected)return;if(!cfg.kind){host.innerHTML=`<section class="panel"><h2>Scenario lab unavailable</h2><p class="banner">${esc(cfg.reason)}</p><p>Try the exact published inputs for <a class="inline-link" href="/companies/BSOFT">Birlasoft</a> or <a class="inline-link" href="/companies/HDFCBANK">HDFC Bank</a>.</p></section>`;return;}
 if(cfg.output==='execution'){executionLab(c,host,cfg);return;}
 if(['earnings_multiple','book_multiple'].includes(cfg.output)){earningsLab(c,host,cfg);return;}
 host.innerHTML=`<section class="panel"><div class="panel-header"><div><div class="eyebrow">${esc(cfg.kind)} / Scenario calculation</div><h2>Test your assumptions.</h2><p>${esc(cfg.period)}</p></div><span class="tag ${cfg.exact?'':'demo'}">${cfg.exact?'Exact saved inputs':'Reconstructed inputs'}</span></div><div class="banner">${cfg.exact?'The original Artha model uses its saved base inputs.':'This uses the original Artha model function with rounded inputs reconstructed from published tables. Results can differ from the published value of '+money(cfg.published)+'.'} Changes are illustrative, not management guidance or price targets.</div><div class="scenario-grid"><form id="scenario-form"><div class="fields-grid">${cfg.fields.map(f=>`<label>${esc(f.label)} (${f.key.endsWith("_shift")?"percentage points":"%"})<input name="${f.key}" type="number" min="${f.min}" max="${f.max}" step="${f.step}" value="${f.base}" required></label>`).join('')}</div><p class="local-storage-note">${cfg.kind.startsWith('Bank')?'Bank shifts apply equally to each published year. Fixed balance-sheet inputs, taxes, and the forecast horizon remain as published.':'Model reference inputs, fixed assumptions and the forecast horizon remain as published.'}</p><div class="scenario-actions"><button class="primary" id="calculate">Calculate scenario</button><button type="button" id="reset-scenario">Reset to model base</button></div><p id="scenario-error" class="field-error" role="alert"></p></form><div id="scenario-result" aria-live="polite"></div></div><h3 style="margin:25px 0 13px">Sensitivity · value per share</h3><p class="small muted">Discount rate × terminal growth. A dash marks an invalid economic assumption.</p><div id="sensitivity" class="table-wrap" tabindex="0" aria-label="Valuation sensitivity"></div></section>`;
 const render=(d,base)=>{$('#scenario-result').innerHTML=`<div class="scenario-result"><div class="eyebrow">${base?'Illustrative model base case':'Your scenario'}${!cfg.exact?' · reconstructed':''}</div><div class="scenario-number">${money(d.value)}</div><p class="delta ${d.upside<0?'negative':''}">${d.upside>=0?'+':''}${pct(d.upside)} vs model reference price ${money(d.price)}</p><p class="small muted">Price date follows the model input above, not the chart’s latest date.</p><div class="table-wrap"><table><thead><tr><th>Year</th><th>${esc(d.revenueLabel)} · ₹ cr</th><th>${esc(d.cashLabel)} · ₹ cr</th></tr></thead><tbody>${d.rows.map(r=>`<tr><th scope="row">${r.year}</th><td>${num(r.revenue)}</td><td>${num(r.cash)}</td></tr>`).join('')}</tbody></table></div></div>`;
 $('#sensitivity').innerHTML=`<table class="sensitivity"><thead><tr><th scope="col">Discount rate / growth</th>${d.growths.map(g=>`<th scope="col">${pct(g)}</th>`).join('')}</tr></thead><tbody>${d.matrix.map(r=>`<tr><th scope="row">${pct(r.discount)}</th>${r.values.map(v=>`<td>${v===null?'—':money(v)}</td>`).join('')}</tr>`).join('')}</tbody></table>`;};render(cfg.baseResult,true);
 const form=$('#scenario-form');let request=0;
 form.onsubmit=async e=>{e.preventDefault();const id=++request;$('#scenario-error').textContent='';const values=Object.fromEntries(new FormData(form));for(const k of Object.keys(values))values[k]=Number(values[k]);$('#calculate').disabled=true;$('#calculate').textContent='Calculating…';try{const d=await api('/api/research/scenario/'+encodeURIComponent(c.symbol),values);if(id===request&&form.isConnected)render(d,false);}catch(e){if(id===request&&form.isConnected){$('#scenario-error').textContent=e.message;$('#scenario-result').innerHTML='<div class="error-state"><h3>Scenario not calculated</h3><p>Correct the assumptions or reset to the base case.</p></div>';$('#sensitivity').replaceChildren();}}finally{if(id===request&&form.isConnected){$('#calculate').disabled=false;$('#calculate').textContent='Calculate scenario';}}};
 $('#reset-scenario').onclick=()=>{request++;form.reset();$('#scenario-error').textContent='';$('#calculate').disabled=false;$('#calculate').textContent='Calculate scenario';render(cfg.baseResult,true);toast('Model base assumptions restored.');};
 }catch(e){if(host.dataset.researchView==='Scenario lab')host.innerHTML=errorHTML(e.message,location.pathname);}
}

function earningsLab(c,host,cfg){
 const key=cfg.inputKey||'eps', multipleLabel=cfg.multipleLabel||'P/E';
 host.innerHTML=`<section class="panel"><div class="panel-header"><h2>Test sourced per-share assumptions.</h2><span class="tag">${esc(cfg.epsLabel)} × ${esc(multipleLabel)}</span></div><p>${esc(cfg.source.publisher)} · ${esc(cfg.source.date)} · <a class="inline-link" href="${esc(cfg.source.url)}">Original report ↗</a></p><div class="banner">A hypothetical price sensitivity. The starting multiple is the dated publisher target divided by its last published per-share estimate. This is an arithmetic reference only: it does not reproduce a publisher's SOTP, EV/EBITDA or other valuation method. Only the source's periods are available.</div><p class="small">${esc(cfg.source.basis)} ${esc(cfg.source.note||'')} ${esc(cfg.source.caution||'')}</p><form id="scenario-form" class="form-stack"><div class="fields-grid"><label>Published estimate period<select id="eps-period">${Object.keys(cfg.estimates).map(p=>`<option value="${esc(p)}" ${p===cfg.basePeriod?'selected':''}>${esc(p)}</option>`).join('')}</select></label><label>${esc(cfg.epsLabel)} (₹ per share)<input name="${key}" type="number" min="0.01" max="100000" step="any" value="${cfg.estimates[cfg.basePeriod]}" required></label><label>Chosen ${esc(multipleLabel)} multiple (x)<input name="multiple" type="number" min="0.01" max="1000" step="any" value="${cfg.multiple}" required></label></div><div class="scenario-actions"><button class="primary" id="calculate">Calculate sensitivity</button><button type="button" id="reset-scenario">Reset to source reference</button></div><p id="scenario-error" role="alert"></p></form><div id="scenario-result" aria-live="polite"></div></section>`;
 const render=d=>{$('#scenario-result').innerHTML=`<div class="scenario-result"><h3>Illustrative value · ${esc(d.period)}</h3><div class="scenario-number">${money(d.value)}</div><p>${esc(d[key])} ${esc(cfg.epsLabel)} × ${Number(d.multiple.toFixed(4))} chosen ${esc(multipleLabel)}. Dated publisher target: ${money(cfg.target)} on ${esc(cfg.source.date)}. The result is not a current target or an estimate of upside.</p></div>`;};
 render(cfg.baseResult);
 const form=$('#scenario-form');let request=0;
 form.oninput=()=>{request++;$('#calculate').disabled=false;$('#scenario-error').textContent='';$('#scenario-result').textContent='Calculate to apply these assumptions.';};
 $('#eps-period').onchange=()=>{form.elements[key].value=cfg.estimates[$('#eps-period').value];};
 form.onsubmit=async e=>{e.preventDefault();const id=++request;$('#scenario-error').textContent='';$('#calculate').disabled=true;try{const d=await api('/api/research/scenario/'+encodeURIComponent(c.symbol),{period:$('#eps-period').value,[key]:Number(form.elements[key].value),multiple:Number(form.elements.multiple.value)});if(id===request&&form.isConnected)render(d);}catch(error){if(id===request&&form.isConnected){$('#scenario-error').textContent=error.message;$('#scenario-result').replaceChildren();}}finally{if(id===request&&form.isConnected)$('#calculate').disabled=false;}};
 $('#reset-scenario').onclick=()=>{request++;form.reset();$('#scenario-error').textContent='';$('#calculate').disabled=false;render(cfg.baseResult);};
}

function executionLab(c,host,cfg){
 host.innerHTML=`<section class="panel"><div class="eyebrow">Execution and cash funding · illustrative</div><h2>Test execution and cash funding.</h2><p>${esc(cfg.period)}</p><div class="banner">${esc(cfg.note)}</div><p class="small">Reference: revenue ${money(cfg.reference.revenue)} crore; EBITDA ${money(cfg.reference.ebitda)} crore; operating cash ${money(cfg.reference.cfo)} crore.</p><form id="scenario-form" class="form-stack"><div class="fields-grid">${cfg.fields.map(f=>`<label>${esc(f.label)} (${esc(f.unit)})<input name="${f.key}" type="number" min="${f.min}" max="${f.max}" step="${f.step}" value="${Number(f.base.toFixed(6))}" required></label>`).join('')}</div><div class="scenario-actions"><button class="primary" id="calculate">Calculate scenario</button><button type="button" id="reset-scenario">Reset to reference</button></div><p id="scenario-error" role="alert"></p></form><div id="scenario-result" aria-live="polite"></div><h3>Reference-period operating cash sensitivity · ₹ crore</h3><p class="small">Revenue growth vs extra operating working capital. The cash amount is tied up in this single reference-period sensitivity.</p><div id="sensitivity" class="table-wrap" tabindex="0" role="region" aria-label="Cash funding sensitivity"></div></section>`;
 const render=d=>{
 $('#scenario-result').innerHTML=`<div class="scenario-result"><h3>Reference-period operating cash</h3><div class="scenario-number">${money(d.cumulativeCash)} crore</div><p>Reference-period operating cash shortfall: ${money(d.peakFundingGap)} crore, before investing and financing flows.</p><div class="table-wrap" tabindex="0" role="region" aria-label="Operating cash sensitivity"><table><thead><tr>${['Period','Revenue','EBITDA','Operating cash','Extra working capital'].map(x=>`<th scope="col">${x}</th>`).join('')}</tr></thead><tbody>${d.rows.map(r=>`<tr><th scope="row">${r.year}</th><td>${num(r.revenue)}</td><td>${num(r.ebitda)}</td><td>${num(r.cash)}</td><td>${num(r.workingCapital)}</td></tr>`).join('')}</tbody></table></div><p class="small">All amounts in ₹ crore. Operating cash is a scenario proxy; it excludes capex, project-equity commitments, debt service and distributions.</p></div>`;
 $('#sensitivity').innerHTML=`<table><thead><tr><th scope="col">Growth / extra working capital (INR crore)</th>${d.funding.map(x=>`<th scope="col">${num(x)}</th>`).join('')}</tr></thead><tbody>${d.cashMatrix.map(r=>`<tr><th scope="row">${r.growth}%</th>${r.values.map(v=>`<td>${num(v)}</td>`).join('')}</tr>`).join('')}</tbody></table>`;
 };render(cfg.baseResult);
 const form=$('#scenario-form');let request=0;
 form.onsubmit=async e=>{e.preventDefault();const id=++request;$('#scenario-error').textContent='';$('#calculate').disabled=true;try{const values=Object.fromEntries([...new FormData(form)].map(([k,v])=>[k,Number(v)]));const result=await api('/api/research/scenario/'+encodeURIComponent(c.symbol),values);if(id===request&&form.isConnected)render(result);}catch(error){if(id===request&&form.isConnected){$('#scenario-error').textContent=error.message;$('#scenario-result').replaceChildren();$('#sensitivity').replaceChildren();}}finally{if(id===request&&form.isConnected)$('#calculate').disabled=false;}};
 $('#reset-scenario').onclick=()=>{request++;form.reset();$('#calculate').disabled=false;$('#scenario-error').textContent='';render(cfg.baseResult);};
}

document.addEventListener('click',e=>{
 const w=e.target.closest('[data-watch]');if(w){const symbol=w.dataset.watch,on=watched().includes(symbol);if(save('watch',on?watched().filter(s=>s!==symbol):[...watched(),symbol])){updateSave();toast(symbol+(on?' removed from':' saved to')+' the watchlist.');if(path==='/watchlist')directory();}return;}
 const c=e.target.closest('[data-compare]');if(c){if(selection().includes(c.dataset.compare)){if(save('compare',selection().filter(s=>s!==c.dataset.compare))){count();toast('Removed from comparison.');}}else addComparison(c.dataset.compare);updateComparisonButtons();return;}
 const a=e.target.closest('a[href]');if(a&&/^https?:/.test(a.getAttribute('href'))){a.target='_blank';a.rel='noopener noreferrer';}
});


async function init(){try{registry=await api('/api/research/directory');count();$$('[data-nav]').forEach(a=>a.classList.toggle('active',a.dataset.nav===(path==='/search'?'search':path==='/compare'?'compare':path==='/watchlist'?'watchlist':'search')));
 if(path.startsWith('/companies/'))await companyView(path.split('/')[2]);else if(path==='/compare')await comparison();else directory();
 }catch(e){main.innerHTML=errorHTML(e.message,location.pathname);}}
init();
