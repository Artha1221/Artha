import { renderCompanyResearch, mountCompanyResearch, renderSnapshotEvidence, renderModelReconciliation, renderScenarioPolicy, renderScenarioComparison, clearEditedScenario, computeCompanyQuality } from './company-research.js?v=sub2';
import { buildValuationModel, calcValuation } from './research-engine.js';
import { metricValue } from './visual-research.js';
import { SECTOR_NUANCES, GLOSSARY, infoTip, labelWithTip, mountInfoTips } from './glossary-nuances.js';
import { renderStatementGraphic, mountStatementGraphic } from './visual-statements.js';
import { addAlertRule, pushWatchlist, syncWatchlistOnLoad } from './user-sync.js';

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
function save(k,x){try{localStorage.setItem(keys[k],JSON.stringify(x));if(k==='watch')pushWatchlist(x);}catch{toast('Browser storage is unavailable. This change could not be saved.');return false;}return true;}
const selection=()=>stored('compare',[]).filter(s=>registry.some(c=>c.symbol===s));
const watched=()=>stored('watch',[]).filter(s=>registry.some(c=>c.symbol===s));
function toast(text, signIn = false) {
  const t = $('#toast');
  t.textContent = text;
  if (signIn) {
    const link = document.createElement('a');
    link.href = '/account';
    link.textContent = 'Sign in free';
    t.append(' ', link);
  }
  t.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => t.hidden = true, signIn ? 12000 : 4500);
}
function updateComparisonButtons(){ $$('[data-compare]').forEach(b=>{const on=selection().includes(b.dataset.compare);b.setAttribute('aria-pressed',on);b.setAttribute('aria-label',`Compare ${b.dataset.compare}; ${on?'remove from':'add to'} comparison`);if(b.querySelector('.compare-label'))b.querySelector('span').textContent=on?'\u2713':'+';else b.textContent=on?'\u2713 In comparison':'+ Compare';}); }
function renderQuickCompareDock() {
  const dock = $('#quick-compare-dock');
  if (!dock) return;
  const sel = selection();
  if (!sel.length || path === '/compare') {
    dock.hidden = true;
    dock.innerHTML = '';
    return;
  }
  const fam = registry.find(c => c.symbol === sel[0])?.family || '';
  const items = sel.map(s => `<span class="qc-chip"><a href="/companies/${encodeURIComponent(s)}">${esc(s)}</a><button type="button" data-qc-remove="${esc(s)}" aria-label="Remove ${esc(s)} from comparison">×</button></span>`).join('');
  const cta = sel.length >= 2
    ? `<a class="btn primary qc-go" href="/compare">Open comparison (${sel.length}) ↗</a>`
    : `<span class="qc-hint">Pick 1 more ${fam ? esc(fam.replaceAll('_', ' ').toLowerCase()) + ' ' : ''}peer to compare</span>`;
  dock.innerHTML = `<div class="qc-inner"><span class="qc-label">Quick compare</span><div class="qc-chips">${items}</div><div class="qc-actions">${cta}<button type="button" class="qc-clear" data-qc-clear>Clear</button></div></div>`;
  dock.hidden = false;
}
function count(){ const cc=$('#compare-count'); if(cc) cc.textContent=selection().length?`(${selection().length})`:''; renderQuickCompareDock(); }
function updateSave(){ $$('[data-watch]').forEach(b=>{const on=watched().includes(b.dataset.watch);b.classList.toggle('saved',on);b.setAttribute('aria-pressed',on);b.setAttribute('aria-label',b.classList.contains('icon-btn')?`${on?'Remove':'Save'} ${b.dataset.watch} ${on?'from':'to'} watchlist`:`${on?'Saved on this device':'Add to Watchlist'} ${b.dataset.watch}; ${on?'remove from':'save to'} watchlist`);b.innerHTML=b.classList.contains('icon-btn')?(on?'★':'☆'):(on?'★ Saved on this device':'☆ Add to Watchlist');}); }
const badge=c=>`<span class="tag ${c.coverage?'':'partial'}">${c.coverage?'● Research available':c.forwardAvailable?'Forward estimates only':'Core listing only'}</span>`;
const loadHTML=()=>'<div class="loading" role="status">Loading the saved research snapshot…</div>';
const errorHTML=(text,retry='/companies')=>`<div class="error-state" role="alert"><h2>We couldn’t load this view</h2><p>${esc(text)}</p><a class="btn primary" href="${retry}">Try again</a> <a class="btn" href="/companies">Company directory</a></div>`;
async function api(path,body){const r=await fetch(path,body===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});const d=await r.json();if(!r.ok)throw new Error(d.error||'Research is unavailable.');return d;}
async function cachedApi(key,url,ttlMs=900000){try{const raw=sessionStorage.getItem(key);if(raw){const hit=JSON.parse(raw);if(hit&&Date.now()-hit.t<ttlMs&&hit.d)return hit.d;}}catch{}const data=await api(url);try{sessionStorage.setItem(key,JSON.stringify({t:Date.now(),d:data}));}catch{}return data;}
function heading(title,description,side=''){return `<div class="page-heading"><div><h1>${title}</h1><p>${description}</p></div>${side}</div>`;}
function tableWrap(root){$$('table',root).forEach(t=>{if(!t.parentElement.classList.contains('table-wrap')){const w=document.createElement('div');w.className='table-wrap';w.tabIndex=0;w.setAttribute('role','region');w.setAttribute('aria-label','Research table; scroll horizontally for more columns');t.before(w);w.append(t);}$$('thead th',t).forEach(th=>th.scope='col');
 const source=$$('thead th',t).findIndex(th=>/\bsources?\b/i.test(th.textContent));
 if(source>=0){t.classList.add('source-table');[...t.rows].forEach(r=>r.cells[source]?.classList.add('source-cell'));t.parentElement.insertAdjacentHTML('afterend','<p class="table-scroll-note">Scroll across the table for definitions and sources.</p>');}
});}

function companyRows(rows){return `<div class="table-wrap directory-table" tabindex="0" role="region" aria-label="Company results"><table><thead><tr><th scope="col">Company</th><th scope="col">Sector</th><th scope="col" class="type">Business type</th><th scope="col">Coverage</th><th scope="col"><span class="small">Actions</span></th></tr></thead><tbody>${rows.map(c=>`<tr><td><a class="company-link" href="/companies/${encodeURIComponent(c.symbol)}"><span class="monogram" aria-hidden="true">${esc(c.symbol.slice(0,2))}</span><span><b>${esc(c.name)}</b><small>NSE: ${esc(c.symbol)}</small></span></a></td><td class="sector-text">${esc(c.sector)}</td><td class="type">${esc(c.typeName)}</td><td>${badge(c)}</td><td><div class="row-actions"><button class="icon-btn" data-watch="${esc(c.symbol)}" aria-label="Save ${esc(c.symbol)} to watchlist">☆</button><button data-compare="${esc(c.symbol)}" aria-label="Compare ${esc(c.symbol)}; ${selection().includes(c.symbol)?'remove from':'add to'} comparison"><span aria-hidden="true">${selection().includes(c.symbol)?'✓':'+'}</span><span class="compare-label">Compare</span></button></div></td></tr>`).join('')}</tbody></table></div>`;}

const FEATURED_ENTRY = [
  ['HDFCBANK', 'Private Bank', 'Deposits, CASA %, NIM & Net NPA'],
  ['SUNPHARMA', 'Formulations', 'US specialty & India generics mix'],
  ['TCS', 'IT Services', 'Attrition, workforce & vertical mix'],
  ['AFCONS', 'EPC Contractor', 'Order backlog & working capital'],
];

function directory(){
 const params=new URLSearchParams(location.search), watch=path==='/watchlist';
 if(params.get('state')==='error'){main.innerHTML=errorHTML('Demonstration: the research snapshot request failed. Retry restores the directory.');return;}
 if(params.get('state')==='loading'){main.innerHTML=loadHTML()+'<a class="btn" href="/companies">Finish loading demonstration</a>';return;}
 const coveredCount = registry.filter(c=>c.coverage).length;
 const coreCount = registry.length - coveredCount;
 const intro = heading(
   watch ? 'Watchlist' : 'Search NSE research',
   watch ? 'Companies saved on this device.' : `Filter ${registry.length} NSE stocks by sector nuances, business type, or ticker. Press / to search.`,
   `<div class="heading-side"><strong>${watch ? watched().length : coveredCount}</strong>${watch ? 'saved on this device' : `full research · ${registry.length} listed`}</div>`
 );
 const sectorCounts = [...registry.filter(c => c.coverage).reduce((m, c) => m.set(c.sector, (m.get(c.sector) || 0) + 1), new Map()).entries()]
   .sort((a, b) => b[1] - a[1]);
 main.innerHTML = intro +
   (watch ? `<section id="watchlist-xray-host" aria-label="Portfolio X-Ray"></section><section id="watchlist-alerts-host" aria-label="Watchlist alerts"></section><section id="watchlist-signal-host" aria-label="Signal news and filings feed"></section>` : '') +
   (!watch ? `<section class="sr-spotlights" aria-label="Featured sector research">${FEATURED_ENTRY.map(([sym, kind, angle]) => {
     const row = registry.find(r => r[0] === sym);
     return `<a class="sr-spot" href="/companies/${encodeURIComponent(sym)}"><span class="cr-eyebrow">${esc(kind)}</span><strong>${esc(row?.name || sym)}</strong><small>${esc(angle)}</small></a>`;
   }).join('')}</section>` : '') +
   `<section class="directory-panel" aria-labelledby="directory-title">
     <div class="panel-title">
       <div><h2 id="directory-title">${watch ? 'Saved companies' : 'Company directory'}</h2></div>
       ${watch ? `<button type="button" class="text-btn" id="clear-watch">Clear watchlist</button>` : `<div class="sr-cov-seg" role="group" aria-label="Coverage filter">
         <button type="button" data-cov="all" aria-pressed="true">All (${registry.length})</button>
         <button type="button" data-cov="full" aria-pressed="false">Full research (${coveredCount})</button>
         <button type="button" data-cov="core" aria-pressed="false">Core (${coreCount})</button>
       </div>`}
     </div>
     <form class="filter-bar" id="filters">
       <label class="search-field">Search companies<span aria-hidden="true">⌕</span><input id="company-search" name="q" type="search" placeholder="Try HDFC Bank, pharma, TCS, AFCONS..." autocomplete="off" value="${esc(params.get('q')||'')}"></label>
       <label>Sector<select id="sector"><option value="">All sectors</option>${[...new Set(registry.map(c=>c.sector))].sort().map(s=>`<option>${esc(s)}</option>`).join('')}</select></label>
       <label>Business type<select id="business"><option value="">All types</option></select></label>
     </form>
     ${!watch ? `<div class="sr-chips" role="group" aria-label="Filter by researched sector"><button type="button" class="sr-chip" data-sector-chip="" aria-pressed="true">All sectors</button>${sectorCounts.map(([sec, cnt]) => `<button type="button" class="sr-chip" data-sector-chip="${esc(sec)}" aria-pressed="false">${esc(sec)} (${cnt})</button>`).join('')}</div>` : ''}
     <div id="search-nuance-strip"></div>
     <div class="results-bar"><span id="result-count" role="status" aria-live="polite"></span><button id="clear-filters" type="button">Reset filters</button></div>
     <div id="company-list"></div>
     <div class="pagination"><span id="page-count"></span><div><button id="prev" type="button">← Previous</button><button id="next" type="button">Next →</button></div></div>
   </section>`;
 let page=0, covFilter='all'; const size=12;
 function types(){const sector=$('#sector').value;const types=[...new Map(registry.filter(c=>!sector||c.sector===sector).map(c=>[c.subtype,c.typeName])).entries()].sort((a,b)=>a[1].localeCompare(b[1]));$('#business').innerHTML='<option value="">All types</option>'+types.map(([k,v])=>`<option value="${k}">${esc(v)}</option>`).join('');}
 function updateNuanceStrip(rows){
   const strip = $('#search-nuance-strip');
   if(!strip) return;
   const biz = $('#business').value, sec = $('#sector').value;
   const targetSubtype = biz || (sec ? rows.find(r=>r.coverage && SECTOR_NUANCES[r.subtype])?.subtype : '');
   const nuance = targetSubtype && SECTOR_NUANCES[targetSubtype];
   if(!nuance){ strip.innerHTML=''; return; }
   const watches = (nuance.watchTerms||[]).map(t=>GLOSSARY[t]?`<span>${esc(GLOSSARY[t].title.split(' · ')[0])} ${infoTip(t)}</span>`:'').filter(Boolean).join('');
   strip.innerHTML = `<div class="sr-nuance-strip"><div class="ar-nuance-box" style="margin:0"><div class="ar-nuance-head"><h3>${esc(nuance.title)}</h3><span class="cr-eyebrow">${esc(sec || targetSubtype.replaceAll('_',' '))}</span></div><p class="ar-nuance-why" style="margin-bottom:6px">${esc(nuance.whyDifferent)}</p>${watches ? `<div class="sr-watch-terms">${watches}</div>` : ''}</div></div>`;
 }
 function syncChipStates(){
   const sec=$('#sector').value;
   $$('[data-sector-chip]').forEach(b=>b.setAttribute('aria-pressed', String(b.dataset.sectorChip===sec)));
   $$('[data-cov]').forEach(b=>b.setAttribute('aria-pressed', String(b.dataset.cov===covFilter)));
 }
 function render(){const q=$('#company-search').value.trim().toLowerCase(),sector=$('#sector').value,business=$('#business').value;
 const spot=$('.sr-spotlights'); if(spot) spot.hidden=Boolean(q||sector||business||covFilter!=='all');
 syncChipStates();
 const rows=registry.filter(c=>(!watch||watched().includes(c.symbol))&&(covFilter==='all'||(covFilter==='full'?c.coverage:!c.coverage))&&(!sector||c.sector===sector)&&(!business||c.subtype===business)&&`${c.name} ${c.symbol} ${c.sector} ${c.typeName}`.toLowerCase().includes(q)).sort((a,b)=>Number(b.coverage)-Number(a.coverage)||a.name.localeCompare(b.name));
 updateNuanceStrip(rows);
 page=Math.max(0,Math.min(page,Math.ceil(rows.length/size)-1));
 $('#result-count').textContent=`${rows.length} ${rows.length===1?'company':'companies'}${q?' matching “'+$('#company-search').value+'”':''}`;
 $('#company-list').innerHTML=rows.length?companyRows(rows.slice(page*size,page*size+size)):`<div class="empty"><h2>${watch&&!watched().length?'Your watchlist is empty.':'No companies match these filters.'}</h2><p>${watch&&!watched().length?'Save a company with the star, or browse the directory.':'Try a broader search or reset your filters.'}</p><a class="btn" href="/companies">Browse all companies</a></div>`;
 $('#page-count').textContent=rows.length?`${page*size+1}–${Math.min((page+1)*size,rows.length)} of ${rows.length}`:'0 results';$('#prev').disabled=page===0;$('#next').disabled=(page+1)*size>=rows.length;
 updateSave();updateComparisonButtons(); }
 $('#sector').value=params.get('sector')||'';types();
 if(params.get('coverage')==='full') covFilter='full';
 render();
 $$('[data-cov]').forEach(b=>b.onclick=()=>{covFilter=b.dataset.cov;page=0;render();});
 $$('[data-sector-chip]').forEach(b=>b.onclick=()=>{$('#sector').value=b.dataset.sectorChip;types();page=0;render();});
 $('#filters').onsubmit=e=>{e.preventDefault();render();};
 $('#company-search').oninput=()=>{clearTimeout(searchTimer);page=0;searchTimer=setTimeout(render,100);};
 $('#sector').onchange=()=>{types();page=0;render();};$('#business').onchange=()=>{page=0;render();};
 $('#clear-filters').onclick=()=>{clearTimeout(searchTimer);$('#filters').reset();$('#company-search').value='';covFilter='all';types();page=0;render();$('#company-search').focus();};
 $('#prev').onclick=()=>{page--;render();};$('#next').onclick=()=>{page++;render();};
 if (watch) {
   const clr = $('#clear-watch');
   if (clr) clr.onclick = () => { if (save('watch', [])) { directory(); toast('Watchlist cleared.'); } };
   const xrayHost = $('#watchlist-xray-host');
   if (xrayHost) {
     import('./portfolio-xray.js').then((m) => m.renderPortfolioXRay({
       host: xrayHost, watched, cachedApi, esc,
     }));
   }
   const alertsHost = $('#watchlist-alerts-host');
   if (alertsHost) {
     import('./alerts-panel.js').then((m) => m.renderAlertsPanel({
       host: alertsHost, registry, watched, api, cachedApi, esc, toast,
     }));
   }
   const feedHost = $('#watchlist-signal-host');
   if (feedHost) {
     import('./watchlist-feed.js?v=ntm').then((m) => m.renderWatchlistFeed({
       host: feedHost,
       api,
       esc,
       watched,
       onQuickAdd: (sym) => {
         const cur = watched();
         if (!cur.includes(sym) && save('watch', [...cur, sym])) {
           toast(`${sym} saved to the watchlist.`);
           directory();
         }
       },
     }));
   }
 }
 if(!main.dataset.arTipsBound){ main.dataset.arTipsBound='1'; mountInfoTips(main); }
}

const GROUPS = [
  ['Read the business', ['Summary', 'Observations', 'Prospects and risks', 'Reading guide']],
  ['Financial statements', ['Annual', 'Quarterly', 'Balance sheet', 'Cash flow', 'Ratios', 'Peer screen', 'Birlasoft', 'Zensar', 'eClerx']],
  ['Valuation & scenarios', ['Forecast', 'Valuation', 'Scenarios', 'Scenario lab', 'Model assumptions']],
  ['Evidence & sources', ['Research', 'News', 'Reconciliation', 'Sources', 'Fields', 'Regulation and policy', 'Policy and trade', 'Company documents']],
];

async function openQuickCompare(company, config) {
  const backdrop = $('#cmp-backdrop'), drawer = $('#cmp-drawer');
  if (!backdrop || !drawer) return;
  const peers = registry.filter(c => c.coverage && c.symbol !== company.symbol && (c.subtype === company.subtype || c.family === company.family || c.sector === company.sector))
    .sort((a, b) => Number(b.subtype === company.subtype) - Number(a.subtype === company.subtype) || a.name.localeCompare(b.name));
  let peerSym = peers[0]?.symbol || registry.find(c => c.coverage && c.symbol !== company.symbol)?.symbol;
  if (!peerSym) { toast('No covered peer available in directory.'); return; }

  const pickVal = (co, aliases) => {
    const latestP = Object.keys(co?.annual || {}).sort().at(-1);
    if (!latestP) return '—';
    const m = metricValue(co, latestP, aliases);
    return Number.isFinite(m.value) ? m.raw : '—';
  };
  const lastPrice = (co) => co?.bars?.at(-1)?.[4];
  const drawPeer = async (sym) => {
    peerSym = sym;
    drawer.innerHTML = `<div class="card-head" style="margin-bottom:14px"><h2 style="margin:0;font-size:18px">Quick compare: ${esc(company.symbol)} vs ${esc(peerSym)}</h2><button type="button" class="btn" id="close-cmp" aria-label="Close compare drawer">Close ✕</button></div><div class="loading">Loading ${esc(peerSym)}…</div>`;
    $('#close-cmp')?.addEventListener('click', closeCmp);
    try {
      const peer = await cachedApi('artha-co-v1:' + peerSym, '/api/research/company/' + encodeURIComponent(peerSym) + '?mode=fast', 300000);
      const pA = lastPrice(company), pB = lastPrice(peer);
      const qA = computeCompanyQuality(company), qB = computeCompanyQuality(peer);
      const mA = buildValuationModel(company, config), mB = buildValuationModel(peer, null);
      const fvA = mA.available ? calcValuation(mA, 'Base') : null;
      const fvB = mB.available ? calcValuation(mB, 'Base') : null;
      const fvTxt = (fv, p) => fv && Number.isFinite(fv.blended) ? `${money(fv.blended)} (${fv.upsidePct >= 0 ? '+' : ''}${Math.round(fv.upsidePct)}%)` : '—';
      const opts = peers.slice(0, 30).map(p => `<option value="${esc(p.symbol)}" ${p.symbol === peerSym ? 'selected' : ''}>${esc(p.symbol)} · ${esc(p.name)}</option>`).join('');
      drawer.innerHTML = `
        <div class="card-head" style="margin-bottom:14px">
          <h2 style="margin:0;font-size:18px">Quick compare: ${esc(company.symbol)} vs ${esc(peerSym)}</h2>
          <button type="button" class="btn" id="close-cmp" aria-label="Close compare drawer">Close ✕</button>
        </div>
        <div style="display:flex;gap:8px;align-items:center;justify-content:space-between;flex-wrap:wrap">
          <select class="sym-select" id="cmp-select" aria-label="Select peer to compare" style="flex:1;min-height:38px">${opts}</select>
          <a class="btn primary" href="/companies/${encodeURIComponent(peerSym)}" style="text-decoration:none">Open ${esc(peerSym)} →</a>
        </div>
        <table class="cmp-tbl">
          <thead><tr><th>Metric</th><th>${esc(company.symbol)}</th><th>${esc(peerSym)}</th></tr></thead>
          <tbody>
            <tr><td>NSE Close</td><td class="mono">${pA ? money(pA) : '—'}</td><td class="mono">${pB ? money(pB) : '—'}</td></tr>
            <tr><td>Artha Fair Value</td><td class="mono">${esc(fvTxt(fvA, pA))}</td><td class="mono">${esc(fvTxt(fvB, pB))}</td></tr>
            <tr><td>Quality (Prof / Solv)</td><td class="mono">${qA.qualityPct}/100 (${qA.profPct}/${qA.solvPct})</td><td class="mono">${qB.qualityPct}/100 (${qB.profPct}/${qB.solvPct})</td></tr>
            <tr><td>Revenue / NII</td><td class="mono">${esc(pickVal(company, ['Sales', 'Revenue', 'Revenue from operations', 'Net interest income']))}</td><td class="mono">${esc(pickVal(peer, ['Sales', 'Revenue', 'Revenue from operations', 'Net interest income']))}</td></tr>
            <tr><td>OPM / Spread %</td><td class="mono">${esc(pickVal(company, ['OPM %', 'Financing Margin %', 'NIM']))}</td><td class="mono">${esc(pickVal(peer, ['OPM %', 'Financing Margin %', 'NIM']))}</td></tr>
            <tr><td>Net Profit</td><td class="mono">${esc(pickVal(company, ['Net Profit', 'Net profit', 'PAT']))}</td><td class="mono">${esc(pickVal(peer, ['Net Profit', 'Net profit', 'PAT']))}</td></tr>
            <tr><td>ROCE / ROE / ROA</td><td class="mono">${esc(pickVal(company, ['ROCE %', 'ROE %', 'ROE', 'ROA']))}</td><td class="mono">${esc(pickVal(peer, ['ROCE %', 'ROE %', 'ROE', 'ROA']))}</td></tr>
            <tr><td>CFO / PAT</td><td class="mono">${esc(pickVal(company, ['CFO / positive PAT']))}</td><td class="mono">${esc(pickVal(peer, ['CFO / positive PAT']))}</td></tr>
          </tbody>
        </table>`;
      $('#close-cmp')?.addEventListener('click', closeCmp);
      $('#cmp-select')?.addEventListener('change', e => drawPeer(e.target.value));
    } catch (err) {
      drawer.innerHTML = `<div class="card-head"><h2>Quick compare unavailable</h2><button type="button" class="btn" id="close-cmp">Close ✕</button></div><p>${esc(err.message)}</p>`;
      $('#close-cmp')?.addEventListener('click', closeCmp);
    }
  };
  const closeCmp = () => {
    document.body.classList.remove('cmp-open');
    drawer.setAttribute('aria-hidden', 'true');
  };
  backdrop.onclick = closeCmp;
  document.addEventListener('keydown', e => { if (e.key === 'Escape' && document.body.classList.contains('cmp-open')) closeCmp(); });
  document.body.classList.add('cmp-open');
  drawer.setAttribute('aria-hidden', 'false');
  drawPeer(peerSym);
}

async function companyView(symbol, prefetchedCompany = null, prefetchedConfig = undefined) {
  let company = prefetchedCompany;
  let config = prefetchedConfig;
  if (!company) {
    const symEnc = encodeURIComponent(symbol);
    [company, config] = await Promise.all([
      api('/api/research/company/' + symEnc + '?mode=fast'),
      api('/api/research/scenario/' + symEnc).catch(() => null),
    ]);
  } else if (config === undefined) {
    config = company.scenarioAvailable
      ? await api('/api/research/scenario/' + encodeURIComponent(symbol)).catch(() => null)
      : null;
  }
  if (!company.scenarioAvailable) config = null;
  document.title = company.name + ' · Artha';
  main.classList.add('cr-page');
  const companyPath = '/companies/' + encodeURIComponent(company.symbol);
  const last = company.bars.at(-1);
  const previous = company.bars.at(-2);
  const change = last && previous?.[4] > 0 ? last[4] / previous[4] - 1 : null;
  const fixedModel = buildValuationModel(company, config);
  const fixedVal = fixedModel.available ? calcValuation(fixedModel, 'Base') : null;
  const fv = fixedVal?.blended ?? config?.baseResult?.value;
  const diff = Number.isFinite(fv) && config?.currentComparisonAvailable !== false && last?.[4] > 0 ? (fv - last[4]) / last[4] : null;
  const verdictPill = diff !== null
    ? `<span class="pill ${diff >= 0.08 ? 'good' : diff <= -0.08 ? 'bad' : 'warn'}" id="ar-head-verdict">${diff >= 0.08 ? `Undervalued ${Math.round(diff * 100)}%` : diff <= -0.08 ? `Overvalued ${Math.round(Math.abs(diff) * 100)}%` : 'Near Fair Value'}</span>`
    : `<span id="ar-head-verdict">${badge(company)}</span>`;
  const quote = last ? `<b class="mono">${money(last[4])}</b>
    <small>${change === null ? '' : `<span class="mono" style="color:var(--ar-${change < 0 ? 'bad' : 'good'});font-weight:700">${change >= 0 ? '+' : ''}${pct(change)}</span> · `}NSE close · ${date(last[0])}</small>` : '<small>Saved price unavailable</small>';
  const known = new Set(GROUPS.flatMap(([, names]) => names));
  const sectorSections = company.sections.map(item => item.name).filter(name => !known.has(name));
  const groups = [GROUPS[0], ['Sector research', sectorSections], ...GROUPS.slice(1)];
  const title = name => company.sections.find(item => item.name === name)?.title || name;
  const available = groups.map(([group, names]) => [group, names.filter(name =>
    name === 'News' || name === 'Scenario lab' || company.sections.some(item => item.name === name)
  )]).filter(([, names]) => names.length);
  const sections = new Set(available.flatMap(([, names]) => names));
  const defaultSection = sections.has('Summary') ? 'Summary' : available[0][1][0];
  const navigation = company.coverage ? [
    ['market-overview', 'Summary'],
    ['valuation-overview', 'Valuation'],
    ['profitability-overview', 'Profitability'],
    ['solvency-overview', 'Solvency'],
    ['financial-overview', 'Financials'],
    ['forward-overview', 'Forecasts'],
    ['papers-overview', 'Prices'],
    ['sector-overview', 'Sector Factors'],
    ['news-overview', 'News & Filings'],
    ['business-overview', 'Business'],
  ] : [
    ['valuation-overview', 'Valuation'], ['market-overview', 'Price history'],
    ['financial-overview', 'Financials'], ['forward-overview', 'Forward view'], ['business-overview', 'The business'],
  ];
  const quality = computeCompanyQuality(company);
  const paperCount = company.analystConsensus?.analysts || (Array.isArray(company.researchPapers) ? company.researchPapers.length : 0);
  const badgeText = name => {
    if (name === 'Profitability' && Number.isFinite(quality.profPct)) return ` <span class="tab-score" style="display:inline-block">${quality.profPct}</span>`;
    if (name === 'Solvency' && Number.isFinite(quality.solvPct)) return ` <span class="tab-score" style="display:inline-block">${quality.solvPct}</span>`;
    if (name === 'Prices' && paperCount > 0) return ` <span class="tab-score" style="display:inline-block">${paperCount}</span>`;
    return '';
  };
  main.innerHTML = `
    <div class="ar-head-shell">
      <div class="ar-co-row">
        <div class="ar-co-left">
          <div class="ar-co-badge" aria-hidden="true">${esc(company.symbol.slice(0, 2))}</div>
          <div>
            <h1>${esc(company.name)}</h1>
            <div class="ar-co-meta">NSE:${esc(company.symbol)} · ${esc(company.sector)} · ${esc(registry.find(row => row.symbol === company.symbol)?.typeName || company.subtype)} · ${esc(company.basis)}</div>
          </div>
        </div>
        <div class="ar-co-right">
          <button type="button" data-watch="${esc(company.symbol)}">Add to Watchlist</button>
          <button type="button" id="open-cmp">Quick Compare</button>
          <button type="button" id="share-card-btn" title="Download branded PNG valuation card">Share Card</button>
          <button type="button" id="export-excel-btn" data-export-excel="${esc(company.symbol)}" title="Download 7-sheet formatted Excel workbook (.xlsx)">Export Excel</button>
          <button type="button" id="print-report" title="Print or save PDF tear-sheet">Print / PDF</button>
          ${verdictPill}
          <div class="ar-price-stack">${quote}</div>
        </div>
      </div>
      <div class="ar-nav-wrap">
        <div class="ar-tabs-scroll">
          <nav class="top-tabs cr-nav-links" aria-label="Company research navigation">
            <div class="tab-indicator" id="ar-tab-ind"></div>
            ${navigation.map(([id, label], index) =>
              (company.coverage && id === 'financial-overview')
                ? `<button type="button" class="tab-btn tab-dd-btn" data-fin-trigger aria-haspopup="menu" aria-expanded="false">${label} <span class="tab-caret" aria-hidden="true">▾</span></button>`
                : (company.coverage && id === 'papers-overview')
                  ? `<button type="button" class="tab-btn tab-dd-btn" data-prices-trigger aria-haspopup="menu" aria-expanded="false">${label}${badgeText(label)} <span class="tab-caret" aria-hidden="true">▾</span></button>`
                  : `<a class="tab-btn" href="${companyPath}#${id}" ${index === 0 ? 'aria-current="location"' : ''}>${label}${badgeText(label)}</a>`).join('')}
          </nav>
        </div>
        ${company.coverage ? `<div class="ar-fin-menu" id="ar-fin-menu" role="menu" aria-label="Financials menu" hidden>
          <button type="button" role="menuitem" data-fin-action="overview"><strong>Overview</strong><small>Graphical financial summary &amp; balance sheet</small></button>
          <button type="button" role="menuitem" data-fin-action="statements"><strong>Financial Statements</strong><small>Income Statement, Balance Sheet &amp; Cash Flow</small></button>
        </div>
        <div class="ar-fin-menu" id="ar-prices-menu" role="menu" aria-label="Prices menu" hidden>
          <button type="button" role="menuitem" data-prices-action="targets"><strong>Target Price</strong><small>12-month analyst consensus chart &amp; rating votes</small></button>
          <button type="button" role="menuitem" data-prices-action="reports"><strong>Research Reports</strong><small>All brokerage notes, target prices &amp; source links</small></button>
        </div>` : ''}
      </div>
    </div>
    ${company.coverage ? '' : '<p class="cr-coverage">Core listing. Available estimates and sources are shown where captured.</p>'}
    ${renderCompanyResearch(company, config)}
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
  navigation.forEach(([id]) => {
    if (!main.querySelector('#' + id)) main.querySelector(`.top-tabs a[href$="#${id}"]`)?.remove();
  });
  const moveTabIndicator = () => {
    const active = main.querySelector('.top-tabs [aria-current="location"]');
    const ind = main.querySelector('#ar-tab-ind');
    if (active && ind) {
      ind.style.width = active.offsetWidth + 'px';
      ind.style.transform = `translateX(${active.offsetLeft}px)`;
    }
  };
  const finTrigger = main.querySelector('[data-fin-trigger]');
  const finMenu = main.querySelector('#ar-fin-menu');
  const pricesTrigger = main.querySelector('[data-prices-trigger]');
  const pricesMenu = main.querySelector('#ar-prices-menu');
  const navWrap = main.querySelector('.ar-nav-wrap');
  const closeFinMenu = () => {
    if (!finMenu || !finTrigger) return;
    finMenu.hidden = true;
    finTrigger.setAttribute('aria-expanded', 'false');
  };
  const closePricesMenu = () => {
    if (!pricesMenu || !pricesTrigger) return;
    pricesMenu.hidden = true;
    pricesTrigger.setAttribute('aria-expanded', 'false');
  };
  const openMenuUnder = (trigger, menu) => {
    const tr = trigger.getBoundingClientRect();
    const wr = navWrap.getBoundingClientRect();
    menu.hidden = false;
    const maxL = Math.max(0, wr.width - (menu.offsetWidth || 260));
    menu.style.left = Math.min(maxL, Math.max(0, tr.left - wr.left)) + 'px';
    trigger.setAttribute('aria-expanded', 'true');
  };
  const setCurrentTab = (el) => {
    $$('.top-tabs .tab-btn').forEach(b => b.removeAttribute('aria-current'));
    el?.setAttribute('aria-current', 'location');
    moveTabIndicator();
  };
  requestAnimationFrame(moveTabIndicator);
  addEventListener('resize', () => { closeFinMenu(); closePricesMenu(); moveTabIndicator(); });
  const routeSubview = () => {
    const seg = decodeURIComponent(location.pathname).replace(/\/+$/, '').split('/')[3];
    return seg === 'news' ? 'news' : seg === 'business' ? 'business' : 'overview';
  };
  const initialSubview = routeSubview();
  main.dataset.initialSubview = initialSubview;
  const subviewTab = (view) => main.querySelector(`.top-tabs a[href$="#${view === 'news' ? 'news-overview' : view === 'business' ? 'business-overview' : 'market-overview'}"]`);
  main.querySelector('.top-tabs')?.addEventListener('click', (ev) => {
    const a = ev.target.closest('a.tab-btn');
    if (!a) return;
    closeFinMenu();
    closePricesMenu();
    const hashId = a.getAttribute('href')?.split('#')[1] || '';
    if (hashId === 'news-overview' || hashId === 'business-overview') {
      ev.preventDefault();
      const view = hashId === 'news-overview' ? 'news' : 'business';
      main.dispatchEvent(new CustomEvent('artha:subview', { detail: { view } }));
      setCurrentTab(a);
      return;
    }
    main.dispatchEvent(new CustomEvent('artha:subview', { detail: { view: 'overview', skipHistory: true } }));
    if (location.pathname !== companyPath) history.pushState({ view: 'overview' }, '', companyPath + (hashId ? '#' + hashId : ''));
    setCurrentTab(a);
  });
  finTrigger?.addEventListener('click', (ev) => {
    ev.stopPropagation();
    if (!finMenu || !navWrap) return;
    const opening = finMenu.hidden;
    closePricesMenu();
    if (!opening) { closeFinMenu(); return; }
    openMenuUnder(finTrigger, finMenu);
  });
  pricesTrigger?.addEventListener('click', (ev) => {
    ev.stopPropagation();
    if (!pricesMenu || !navWrap) return;
    const opening = pricesMenu.hidden;
    closeFinMenu();
    if (!opening) { closePricesMenu(); return; }
    openMenuUnder(pricesTrigger, pricesMenu);
  });
  finMenu?.addEventListener('click', (ev) => {
    const btn = ev.target.closest('[data-fin-action]');
    if (!btn) return;
    closeFinMenu();
    setCurrentTab(finTrigger);
    if (btn.dataset.finAction === 'overview') {
      main.dispatchEvent(new CustomEvent('artha:fin-window', { detail: { open: false } }));
      if (location.pathname !== companyPath || location.hash === '#financial-statements') history.replaceState(null, '', companyPath + '#financial-overview');
      document.getElementById('financial-overview')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
    } else {
      history.replaceState(null, '', companyPath + '#financial-statements');
      main.dispatchEvent(new CustomEvent('artha:fin-window', { detail: { open: true, tab: 'income' } }));
    }
  });
  pricesMenu?.addEventListener('click', (ev) => {
    const btn = ev.target.closest('[data-prices-action]');
    if (!btn) return;
    closePricesMenu();
    setCurrentTab(pricesTrigger);
    const view = btn.dataset.pricesAction === 'reports' ? 'reports' : 'targets';
    main.dispatchEvent(new CustomEvent('artha:fin-window', { detail: { open: false } }));
    main.dispatchEvent(new CustomEvent('artha:prices-view', { detail: { view } }));
    history.replaceState(null, '', companyPath + (view === 'reports' ? '#research-reports' : '#target-price'));
    document.getElementById('papers-overview')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  });
  main.addEventListener('artha:fin-state', (ev) => {
    if (ev.detail?.open) {
      setCurrentTab(finTrigger);
      if (location.hash !== '#financial-statements') history.replaceState(null, '', companyPath + '#financial-statements');
    } else if (location.hash === '#financial-statements') {
      history.replaceState(null, '', companyPath);
    }
  });
  main.addEventListener('artha:subview-state', (ev) => {
    const view = ev.detail?.view || 'overview';
    if (view === 'news' || view === 'business') {
      setCurrentTab(subviewTab(view));
      const targetUrl = companyPath + '/' + view;
      if (!ev.detail?.skipHistory && location.pathname !== targetUrl) history.pushState({ view }, '', targetUrl);
    } else if (view === 'overview') {
      setCurrentTab(subviewTab('overview'));
      if (!ev.detail?.skipHistory && (location.pathname === companyPath + '/news' || location.pathname === companyPath + '/business')) {
        history.pushState({ view: 'overview' }, '', companyPath);
      }
    }
  });
  addEventListener('popstate', () => {
    const nextView = routeSubview();
    main.dispatchEvent(new CustomEvent('artha:subview', { detail: { view: nextView, skipHistory: true } }));
  });
  document.addEventListener('click', (ev) => {
    if (finMenu && !finMenu.hidden && !ev.target.closest('#ar-fin-menu, [data-fin-trigger]')) closeFinMenu();
    if (pricesMenu && !pricesMenu.hidden && !ev.target.closest('#ar-prices-menu, [data-prices-trigger]')) closePricesMenu();
  });
  document.addEventListener('keydown', (ev) => {
    if (ev.key === 'Escape') {
      if (finMenu && !finMenu.hidden) closeFinMenu();
      if (pricesMenu && !pricesMenu.hidden) closePricesMenu();
    }
  });
  $('#open-cmp')?.addEventListener('click', () => openQuickCompare(company, config));
  $('#share-card-btn')?.addEventListener('click', async () => {
    try {
      const { exportShareCard } = await import('./share-card.js');
      const res = await exportShareCard(company, fixedModel, fixedVal, quality);
      toast(res.copied ? 'Share card downloaded & copied to clipboard.' : 'Share card downloaded as PNG.');
    } catch {
      toast('Could not generate share card in this browser.');
    }
  });
  $('[data-export-excel]').addEventListener('click', async ({currentTarget: button}) => {
    const sym = button.dataset.exportExcel;
    button.disabled = true;
    button.textContent = 'Exporting…';
    try {
      const res = await fetch('/api/v1/companies/' + encodeURIComponent(sym) + '/export.xlsx', {credentials: 'same-origin'});
      if (res.status === 401) return toast('Sign in to download Excel workbooks.', true);
      if (res.status === 429) {
        const error = await res.json().catch(() => null);
        return toast(error?.error?.message || 'Daily Excel export limit reached. Try again tomorrow.');
      }
      if (!res.ok) throw new Error();
      const link = document.createElement('a');
      link.href = URL.createObjectURL(await res.blob());
      link.download = sym + '-artha.xlsx';
      link.click();
      setTimeout(() => URL.revokeObjectURL(link.href), 1000);
      toast('Downloaded ' + link.download);
    } catch {
      toast('Could not download the Excel workbook. Please try again.');
    } finally {
      button.disabled = false;
      button.textContent = 'Export Excel';
    }
  });
  $('#print-report')?.addEventListener('click', () => window.print());
  updateSave();
  updateComparisonButtons();
  mountCompanyResearch(main, company, config);
  // Throttle live refresh to once per 5 min per symbol to keep repeat navigation fast and light
  const liveKey = 'artha-live-ts:' + company.symbol;
  const lastLive = (() => { try { return Number(sessionStorage.getItem(liveKey) || 0); } catch { return 0; } })();
  if (Date.now() - lastLive > 300000) {
    try { sessionStorage.setItem(liveKey, String(Date.now())); } catch {}
    api('/api/research/company/' + encodeURIComponent(symbol)).then((fresh) => {
      if (!fresh || !decodeURIComponent(location.pathname).replace(/\/+$/, '').startsWith(companyPath)) return;
      const fLast = fresh.bars?.at(-1);
      const fPrev = fresh.bars?.at(-2);
      const barsChanged = Boolean(fLast && (!last || fLast[0] !== last[0] || fLast[4] !== last[4] || (fresh.bars?.length || 0) !== (company.bars?.length || 0)));
      if (barsChanged) {
        const fChg = fLast && fPrev?.[4] > 0 ? fLast[4] / fPrev[4] - 1 : null;
        const pStack = main.querySelector('.ar-price-stack');
        if (pStack) {
          pStack.innerHTML = `<b class="mono">${money(fLast[4])}</b><small>${fChg === null ? '' : `<span class="mono" style="color:var(--ar-${fChg < 0 ? 'bad' : 'good'});font-weight:700">${fChg >= 0 ? '+' : ''}${pct(fChg)}</span> · `}NSE close · ${date(fLast[0])}</small>`;
        }
      }
      const newsChanged = Array.isArray(fresh.news) && (fresh.news.length !== (company.news || []).length || fresh.news[0]?.headline !== company.news?.[0]?.headline);
      const fundChanged = Boolean(fresh.liveFundamentals && JSON.stringify(fresh.liveFundamentals) !== JSON.stringify(company.liveFundamentals || null));
      const consChanged = Boolean(fresh.analystConsensus && JSON.stringify(fresh.analystConsensus) !== JSON.stringify(company.analystConsensus || null));
      const papersChanged = Array.isArray(fresh.researchPapers) && fresh.researchPapers.length !== (company.researchPapers || []).length;
      const vbChanged = Boolean(fresh.valuationBands && JSON.stringify(fresh.valuationBands) !== JSON.stringify(company.valuationBands || null));
      const shpChanged = Boolean(fresh.shareholding && JSON.stringify(fresh.shareholding) !== JSON.stringify(company.shareholding || null));
      if (barsChanged || newsChanged || fundChanged || consChanged || papersChanged || vbChanged || shpChanged) {
        main.dispatchEvent(new CustomEvent('artha:live-refresh', { detail: { company: fresh, ...fresh } }));
      }
    }).catch(() => {});
  }
  const peerHost = main.querySelector('#ar-peer-table-host');
  const scatterHost = main.querySelector('#ar-peer-scatter-host');
  if (company.coverage && (peerHost || scatterHost)) {
    cachedApi('artha-screener-v1', '/api/research/screener', 900000).then((scData) => {
      const rows = scData?.rows || [];
      const selfRow = rows.find((r) => r.symbol === company.symbol);
      const selfMcap = selfRow?.marketCapCr ?? fixedModel?.profile?.marketCapCr ?? 0;
      const peerRows = rows
        .filter((r) => r.coverage && r.symbol !== company.symbol && (r.subtype === company.subtype || r.sector === company.sector))
        .sort((a, b) => Number(b.subtype === company.subtype) - Number(a.subtype === company.subtype) || Math.abs((a.marketCapCr || 0) - selfMcap) - Math.abs((b.marketCapCr || 0) - selfMcap))
        .slice(0, 5);
      const selfYrs = quality.fin?.series?.filter((x) => Number.isFinite(x.rev) && x.rev > 0).slice(-4) || [];
      const selfGrowth3y = selfRow?.revCagr3Y ?? (selfYrs.length >= 2 ? +((((selfYrs.at(-1).rev / selfYrs[0].rev) ** (1 / (selfYrs.length - 1))) - 1) * 100).toFixed(1) : null);
      const list = [
        { co: company, pr: last?.[4] ?? fixedModel.price, v: fixedVal, q: quality, growth3y: selfGrowth3y },
        ...peerRows.map((r) => ({
          co: { symbol: r.symbol, name: r.name },
          pr: r.price,
          v: { blended: r.arthaFv, upsidePct: r.arthaUpside },
          q: {
            profPct: r.profScore ?? '—',
            solvPct: r.solvScore ?? '—',
            qualityPct: (Number.isFinite(r.profScore) && Number.isFinite(r.solvScore)) ? Math.round((r.profScore + r.solvScore) / 2) : '—',
          },
          growth3y: r.revCagr3Y,
        })),
      ];
      if (peerHost) {
        peerHost.innerHTML = `<div class="wb-side"><strong style="font-size:13px;display:block;margin-bottom:8px">Peer Valuation Comparison (${esc(company.subtype.replaceAll('_', ' '))})</strong><div class="tbl-wrap"><table class="peer-tbl"><thead><tr><th>Company</th><th>NSE Close</th><th>Fair Value</th><th>Upside</th><th>Prof / Solv</th><th>Quality</th></tr></thead><tbody>${list.slice(0, 4).map(({ co, pr, v, q }) => `<tr class="${co.symbol === company.symbol ? 'self-row' : ''}"><td>${co.symbol === company.symbol ? esc(co.symbol) : `<a href="/companies/${encodeURIComponent(co.symbol)}">${esc(co.symbol)}</a>`} · <small style="color:var(--ar-muted)">${esc(co.name.slice(0, 22))}</small></td><td class="mono">${Number.isFinite(pr) ? money(pr) : '—'}</td><td class="mono">${v && Number.isFinite(v.blended) ? money(v.blended) : '—'}</td><td class="mono" style="color:var(--ar-${(v?.upsidePct ?? 0) >= 0 ? 'good' : 'bad'})">${v && Number.isFinite(v.upsidePct) ? `${v.upsidePct >= 0 ? '+' : ''}${Math.round(v.upsidePct)}%` : '—'}</td><td class="mono">${q.profPct}/${q.solvPct}</td><td class="mono"><b>${q.qualityPct}/100</b></td></tr>`).join('')}</tbody></table></div></div>`;
      }
      if (scatterHost) {
        const pts = list.filter((x) => Number.isFinite(x.v?.upsidePct) && Number.isFinite(x.growth3y));
        if (pts.length >= 2) {
          const xs = pts.map((x) => x.v.upsidePct), ys = pts.map((x) => x.growth3y);
          const xMin = Math.min(-40, ...xs) - 8, xMax = Math.max(40, ...xs) + 8;
          const yMin = Math.min(0, ...ys) - 3, yMax = Math.max(25, ...ys) + 4;
          const w = 480, h = 230, pL = 44, pR = 16, pT = 18, pB = 28, pw = w - pL - pR, ph = h - pT - pB;
          const px = (v) => +(pL + ((v - xMin) / (xMax - xMin || 1)) * pw).toFixed(1);
          const py = (v) => +(pT + ph - ((v - yMin) / (yMax - yMin || 1)) * ph).toFixed(1);
          const zx = px(0), zy = py(12);
          scatterHost.innerHTML = `<div class="wb-side"><strong style="font-size:13px;display:block;margin-bottom:6px">Competitive Landscape · Upside vs 3Y Growth</strong>
            <svg viewBox="0 0 ${w} ${h}" style="width:100%;height:auto;display:block" role="img" aria-label="2D peer quadrant scatter of valuation upside vs 3-year growth">
              <rect x="${pL}" y="${pT}" width="${pw}" height="${ph}" rx="6" fill="var(--ar-surface)" stroke="var(--ar-border)"/>
              <line x1="${zx}" y1="${pT}" x2="${zx}" y2="${pT + ph}" stroke="var(--ar-border-strong)" stroke-dasharray="4 3"/>
              <line x1="${pL}" y1="${zy}" x2="${pL + pw}" y2="${zy}" stroke="var(--ar-border-strong)" stroke-dasharray="4 3"/>
              <text x="${pL + pw - 6}" y="${pT + 14}" text-anchor="end" font-size="9.5" fill="var(--ar-good)" font-weight="700">UNDERVALUED + HIGH GROWTH</text>
              <text x="${pL + 6}" y="${pT + 14}" font-size="9.5" fill="var(--ar-muted)">PREMIUM GROWTH</text>
              ${pts.map(({ co, v, growth3y }) => {
                const cx = px(v.upsidePct), cy = py(growth3y), isSelf = co.symbol === company.symbol;
                const col = isSelf ? 'var(--ar-accent)' : v.upsidePct >= 0 ? 'var(--ar-good)' : 'var(--ar-warn)';
                return `<a href="/companies/${encodeURIComponent(co.symbol)}"><g class="as-quad-dot"><circle cx="${cx}" cy="${cy}" r="${isSelf ? 7 : 5.5}" fill="${col}" stroke="var(--ar-surface)" stroke-width="2"><title>${esc(co.symbol)}: ${v.upsidePct >= 0 ? '+' : ''}${Math.round(v.upsidePct)}% upside · ${growth3y}% 3Y CAGR</title></circle><text x="${cx}" y="${cy - 9}" text-anchor="middle" font-size="10" font-weight="${isSelf ? '800' : '600'}" fill="var(--ar-ink)" class="mono">${esc(co.symbol)}</text></g></a>`;
              }).join('')}
              <text x="${pL + pw / 2}" y="${h - 6}" text-anchor="middle" font-size="10" fill="var(--ar-muted)">← Overvalued · Valuation Upside (%) · Undervalued →</text>
            </svg></div>`;
        } else {
          scatterHost.innerHTML = '';
        }
      }
    }).catch(() => {});
  }
  const headShell = main.querySelector('.ar-head-shell');
  if (headShell) new ResizeObserver(() => {
    main.style.setProperty('--masthead-height', headShell.offsetHeight + 'px');
    moveTabIndicator();
  }).observe(headShell);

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
    if (main.querySelector('#ar-fin-window') && !main.querySelector('#ar-fin-window').hidden) return;
    const visible = entries.filter(entry => entry.isIntersecting).at(-1);
    if (!visible) return;
    $$('.top-tabs .tab-btn, .cr-nav a').forEach(el => {
      const match = el.hash
        ? (el.hash === '#' + visible.target.id)
        : (el.hasAttribute('data-fin-trigger') && visible.target.id === 'financial-overview')
          || (el.hasAttribute('data-prices-trigger') && visible.target.id === 'papers-overview');
      if (match) el.setAttribute('aria-current', 'location');
      else el.removeAttribute('aria-current');
    });
    moveTabIndicator();
  }, {rootMargin: '-14% 0px -62% 0px'});
  navigation.forEach(([id]) => { const el = document.getElementById(id); if (el) sectionObserver.observe(el); });
  window.addEventListener('hashchange', restore);
  restore();

  function restore() {
    const name = hashName();
    if ((name === 'target-price' || name === 'research-reports') && company.coverage) {
      if (dialog.open) dialog.close();
      main.dispatchEvent(new CustomEvent('artha:prices-view', { detail: { view: name === 'research-reports' ? 'reports' : 'targets' } }));
      setCurrentTab(pricesTrigger);
      document.getElementById('papers-overview')?.scrollIntoView();
      return;
    }
    if (name === 'financial-statements' && company.coverage) {
      if (dialog.open) dialog.close();
      main.dispatchEvent(new CustomEvent('artha:fin-window', { detail: { open: true } }));
      return;
    }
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
 const q = s => host.querySelector(s);
 try{const cfg=config??await api('/api/research/scenario/'+encodeURIComponent(c.symbol));if(!host.isConnected)return;if(!cfg.kind){host.innerHTML=`<section class="panel"><h2>Scenario lab unavailable</h2><p class="banner">${esc(cfg.reason)}</p><p>Try the exact published inputs for <a class="inline-link" href="/companies/BSOFT">Birlasoft</a> or <a class="inline-link" href="/companies/HDFCBANK">HDFC Bank</a>.</p></section>`;return;}
 if(cfg.output==='execution'){executionLab(c,host,cfg);return;}
 if(['earnings_multiple','book_multiple'].includes(cfg.output)){earningsLab(c,host,cfg);return;}
 host.innerHTML=`<section class="panel"><div class="panel-header"><div><div class="eyebrow">${esc(cfg.kind)} / Scenario calculation</div><h2>Test your assumptions.</h2><p>${esc(cfg.period)}</p></div><span class="tag ${cfg.exact?'':'demo'}">${cfg.exact?'Exact saved inputs':'Reconstructed inputs'}</span></div><div class="banner">${cfg.exact?'The original Artha model uses its saved base inputs.':'This uses the original Artha model function with rounded inputs reconstructed from published tables. Results can differ from the published value of '+money(cfg.published)+'.'} Changes are illustrative, not management guidance or price targets.</div>${renderScenarioPolicy(cfg)}${cfg.publishedSensitivity?'<button type="button" id="explore-published-sensitivity">Explore published estimate sensitivity</button>':''}<div class="scenario-grid"><form id="scenario-form"><div class="fields-grid">${cfg.fields.map(f=>`<label><span>${labelWithTip(f.label)} (${f.key.endsWith("_shift")?"percentage points":"%"})</span><input name="${f.key}" type="number" min="${f.min}" max="${f.max}" step="${f.step}" value="${f.base}" required></label>`).join('')}</div><p class="local-storage-note">${cfg.kind.startsWith('Bank')?'Bank shifts apply equally to each published year. Fixed balance-sheet inputs, taxes, and the forecast horizon remain as published.':'Model reference inputs, fixed assumptions and the forecast horizon remain as published.'}</p><div class="scenario-actions"><button class="primary" id="calculate">Calculate scenario</button><button type="button" id="reset-scenario">Reset to model base</button></div><p id="scenario-error" class="field-error" role="alert"></p></form><div id="scenario-result" aria-live="polite"></div></div><h3 style="margin:25px 0 13px">Sensitivity · value per share</h3><p class="small muted">Discount rate × terminal growth. A dash marks an invalid economic assumption.</p><div id="sensitivity" class="table-wrap" tabindex="0" role="region" aria-label="Valuation sensitivity; scroll horizontally"></div></section>`;
 const render=(d,base)=>{q('#scenario-result').innerHTML=`<div class="scenario-result"><div class="eyebrow">${base?'Illustrative model base case':'Your scenario'}${!cfg.exact?' · reconstructed':''}</div><div class="scenario-number">${money(d.value)}</div>${renderScenarioComparison(d)}<p class="small muted">Price date follows the model input above, not the chart’s latest date.</p><div class="table-wrap" tabindex="0" role="region" aria-label="Scenario forecast values; scroll horizontally"><table><thead><tr><th scope="col">Year</th><th scope="col">${esc(d.revenueLabel)} · ₹ cr</th><th scope="col">${esc(d.cashLabel)} · ₹ cr</th></tr></thead><tbody>${d.rows.map(r=>`<tr><th scope="row">${r.year}</th><td>${num(r.revenue)}</td><td>${num(r.cash)}</td></tr>`).join('')}</tbody></table></div>${renderModelReconciliation(d)}</div>`;
 q('#sensitivity').innerHTML=`<table class="sensitivity"><thead><tr><th scope="col">Discount rate / growth</th>${d.growths.map(g=>`<th scope="col">${pct(g)}</th>`).join('')}</tr></thead><tbody>${d.matrix.map(r=>`<tr><th scope="row">${pct(r.discount)}</th>${r.values.map(v=>`<td>${v===null?'—':money(v)}</td>`).join('')}</tr>`).join('')}</tbody></table>`;};render(cfg.baseResult,true);
 const alternative=q('#explore-published-sensitivity');if(alternative)alternative.onclick=()=>earningsLab(c,host,cfg.publishedSensitivity,cfg);
 const form=q('#scenario-form');let request=0;
 form.oninput=()=>{request++;clearEditedScenario(host);};
 form.onsubmit=async e=>{e.preventDefault();const id=++request;q('#scenario-error').textContent='';const values=Object.fromEntries(new FormData(form));for(const k of Object.keys(values))values[k]=Number(values[k]);q('#calculate').disabled=true;q('#calculate').textContent='Calculating…';try{const d=await api('/api/research/scenario/'+encodeURIComponent(c.symbol),values);if(id===request&&form.isConnected)render(d,false);}catch(e){if(id===request&&form.isConnected){q('#scenario-error').textContent=e.message;q('#scenario-result').innerHTML='<div class="error-state"><h3>Scenario not calculated</h3><p>Correct the assumptions or reset to the base case.</p></div>';q('#sensitivity').replaceChildren();}}finally{if(id===request&&form.isConnected){q('#calculate').disabled=false;q('#calculate').textContent='Calculate scenario';}}};
 q('#reset-scenario').onclick=()=>{request++;form.reset();q('#scenario-error').textContent='';q('#calculate').disabled=false;q('#calculate').textContent='Calculate scenario';render(cfg.baseResult,true);toast('Model base assumptions restored.');};
 }catch(e){if(host.dataset.researchView==='Scenario lab')host.innerHTML=errorHTML(e.message,location.pathname);}
}

function earningsLab(c,host,cfg,originalConfig=null){
 const q = s => host.querySelector(s);
 const key=cfg.inputKey||'eps', multipleLabel=cfg.multipleLabel||'P/E';
 host.innerHTML=`<section class="panel">${originalConfig?'<button type="button" id="back-to-equity-model">Return to Artha equity scenario</button>':''}<div class="panel-header"><h2>Test sourced per-share assumptions.</h2><span class="tag">${esc(cfg.epsLabel)} × ${esc(multipleLabel)}</span></div><p>${esc(cfg.source.publisher)} · ${esc(cfg.source.date)} · <a class="inline-link" href="${esc(cfg.source.url)}">Original report ↗</a></p><div class="banner">A hypothetical price sensitivity. The starting multiple is the dated publisher target divided by its last published per-share estimate. This is an arithmetic reference only: it does not reproduce a publisher's SOTP, EV/EBITDA or other valuation method. Only the source's periods are available.</div><p class="small">${esc(cfg.source.basis)} ${esc(cfg.source.note||'')} ${esc(cfg.source.caution||'')}</p><form id="scenario-form" class="form-stack"><div class="fields-grid"><label>Published estimate period<select id="eps-period">${Object.keys(cfg.estimates).map(p=>`<option value="${esc(p)}" ${p===cfg.basePeriod?'selected':''}>${esc(p)}</option>`).join('')}</select></label><label>${esc(cfg.epsLabel)} (₹ per share)<input name="${key}" type="number" min="0.01" max="100000" step="any" value="${cfg.estimates[cfg.basePeriod]}" required></label><label>Chosen ${esc(multipleLabel)} multiple (x)<input name="multiple" type="number" min="0.01" max="1000" step="any" value="${cfg.multiple}" required></label></div><div class="scenario-actions"><button class="primary" id="calculate">Calculate sensitivity</button><button type="button" id="reset-scenario">Reset to source reference</button></div><p id="scenario-error" role="alert"></p></form><div id="scenario-result" aria-live="polite"></div></section>`;
 const render=d=>{q('#scenario-result').innerHTML=`<div class="scenario-result"><h3>Illustrative value · ${esc(d.period)}</h3><div class="scenario-number">${money(d.value)}</div><p>${esc(d[key])} ${esc(cfg.epsLabel)} × ${Number(d.multiple.toFixed(4))} chosen ${esc(multipleLabel)}. Dated publisher target: ${money(cfg.target)} on ${esc(cfg.source.date)}. The result is not a current target or an estimate of upside.</p></div>`;};
 render(cfg.baseResult);
 const back=q('#back-to-equity-model');if(back)back.onclick=()=>scenarioLab(c,host,originalConfig);
 const form=q('#scenario-form');let request=0;
 form.oninput=()=>{request++;clearEditedScenario(host,'Calculate sensitivity');};

 q('#eps-period').onchange=()=>{form.elements[key].value=cfg.estimates[q('#eps-period').value];};
 form.onsubmit=async e=>{e.preventDefault();const id=++request;q('#scenario-error').textContent='';q('#calculate').disabled=true;try{const d=await api('/api/research/scenario/'+encodeURIComponent(c.symbol),{period:q('#eps-period').value,[key]:Number(form.elements[key].value),multiple:Number(form.elements.multiple.value)});if(id===request&&form.isConnected)render(d);}catch(error){if(id===request&&form.isConnected){q('#scenario-error').textContent=error.message;q('#scenario-result').replaceChildren();}}finally{if(id===request&&form.isConnected)q('#calculate').disabled=false;}};
 q('#reset-scenario').onclick=()=>{request++;form.reset();q('#scenario-error').textContent='';q('#calculate').disabled=false;render(cfg.baseResult);};
}

function executionLab(c,host,cfg){
 const q = s => host.querySelector(s);
 host.innerHTML=`<section class="panel"><div class="eyebrow">Execution and cash funding · illustrative</div><h2>Test execution and cash funding.</h2><p>${esc(cfg.period)}</p><div class="banner">${esc(cfg.note)}</div><p class="small">Reference: revenue ${money(cfg.reference.revenue)} crore; EBITDA ${money(cfg.reference.ebitda)} crore; operating cash ${money(cfg.reference.cfo)} crore.</p><form id="scenario-form" class="form-stack"><div class="fields-grid">${cfg.fields.map(f=>`<label><span>${labelWithTip(f.label)} (${esc(f.unit)})</span><input name="${f.key}" type="number" min="${f.min}" max="${f.max}" step="${f.step}" value="${Number(f.base.toFixed(6))}" required></label>`).join('')}</div><div class="scenario-actions"><button class="primary" id="calculate">Calculate scenario</button><button type="button" id="reset-scenario">Reset to reference</button></div><p id="scenario-error" role="alert"></p></form><div id="scenario-result" aria-live="polite"></div><h3>Reference-period operating cash sensitivity · ₹ crore</h3><p class="small">Revenue growth vs extra operating working capital. The cash amount is tied up in this single reference-period sensitivity.</p><div id="sensitivity" class="table-wrap" tabindex="0" role="region" aria-label="Cash funding sensitivity"></div></section>`;
 const render=d=>{
 q('#scenario-result').innerHTML=`<div class="scenario-result"><h3>Reference-period operating cash</h3><div class="scenario-number">${money(d.cumulativeCash)} crore</div><p>Reference-period operating cash shortfall: ${money(d.peakFundingGap)} crore, before investing and financing flows.</p><div class="table-wrap" tabindex="0" role="region" aria-label="Operating cash sensitivity"><table><thead><tr>${['Period','Revenue','EBITDA','Operating cash','Extra working capital'].map(x=>`<th scope="col">${x}</th>`).join('')}</tr></thead><tbody>${d.rows.map(r=>`<tr><th scope="row">${r.year}</th><td>${num(r.revenue)}</td><td>${num(r.ebitda)}</td><td>${num(r.cash)}</td><td>${num(r.workingCapital)}</td></tr>`).join('')}</tbody></table></div><p class="small">All amounts in ₹ crore. Operating cash is a scenario proxy; it excludes capex, project-equity commitments, debt service and distributions.</p></div>`;
 q('#sensitivity').innerHTML=`<table><thead><tr><th scope="col">Growth / extra working capital (INR crore)</th>${d.funding.map(x=>`<th scope="col">${num(x)}</th>`).join('')}</tr></thead><tbody>${d.cashMatrix.map(r=>`<tr><th scope="row">${r.growth}%</th>${r.values.map(v=>`<td>${num(v)}</td>`).join('')}</tr>`).join('')}</tbody></table>`;
 };render(cfg.baseResult);
 const form=q('#scenario-form');let request=0;
 form.oninput=()=>{request++;clearEditedScenario(host);};
 form.onsubmit=async e=>{e.preventDefault();const id=++request;q('#scenario-error').textContent='';q('#calculate').disabled=true;try{const values=Object.fromEntries([...new FormData(form)].map(([k,v])=>[k,Number(v)]));const result=await api('/api/research/scenario/'+encodeURIComponent(c.symbol),values);if(id===request&&form.isConnected)render(result);}catch(error){if(id===request&&form.isConnected){q('#scenario-error').textContent=error.message;q('#scenario-result').replaceChildren();q('#sensitivity').replaceChildren();}}finally{if(id===request&&form.isConnected)q('#calculate').disabled=false;}};
 q('#reset-scenario').onclick=()=>{request++;form.reset();q('#calculate').disabled=false;q('#scenario-error').textContent='';render(cfg.baseResult);};
}

document.addEventListener('click',e=>{
 const qr=e.target.closest('[data-qc-remove]');if(qr){if(save('compare',selection().filter(s=>s!==qr.dataset.qcRemove))){count();updateComparisonButtons();toast('Removed from comparison.');if(path==='/compare')comparison();}return;}
 if(e.target.closest('[data-qc-clear]')){if(save('compare',[])){count();updateComparisonButtons();toast('Comparison cleared.');}return;}
 const w=e.target.closest('[data-watch]');if(w){const symbol=w.dataset.watch,on=watched().includes(symbol);if(save('watch',on?watched().filter(s=>s!==symbol):[...watched(),symbol])){updateSave();toast(symbol+(on?' removed from':' saved to')+' the watchlist.');if(path==='/watchlist')directory();}return;}
 const c=e.target.closest('[data-compare]');if(c){if(selection().includes(c.dataset.compare)){if(save('compare',selection().filter(s=>s!==c.dataset.compare))){count();toast('Removed from comparison.');}}else addComparison(c.dataset.compare);updateComparisonButtons();return;}
 const a=e.target.closest('a[href]');if(a&&/^https?:/.test(a.getAttribute('href'))){a.target='_blank';a.rel='noopener noreferrer';}
});
document.addEventListener('keydown',e=>{
 if(e.key==='/' && !e.metaKey && !e.ctrlKey && !e.altKey && !['INPUT','TEXTAREA','SELECT'].includes(document.activeElement?.tagName)){
  const box=$('#company-search'); if(box){ e.preventDefault(); box.focus(); box.select?.(); }
 }
});


main.addEventListener('artha:pin-alert', async (e) => {
 const d = e.detail || {};
 if (!d.symbol || !d.threshold) return;
 try {
  await addAlertRule({ symbol: d.symbol, type: d.type || 'price_below', threshold: d.threshold }, { api, cachedApi, registry });
  toast(`Buy alert pinned for ${d.symbol} ≤ ₹${Number(d.threshold).toLocaleString('en-IN')}. View in Watchlist.`);
 } catch (err) {
  toast(err.message || 'Could not pin alert.');
 }
});

function syncAccountWatchlist() {
 syncWatchlistOnLoad(watched()).then((res) => {
  if (!res?.signedIn || !Array.isArray(res.symbols)) return;
  const cur = watched();
  if (JSON.stringify(res.symbols) !== JSON.stringify(cur)) {
   try { localStorage.setItem(keys.watch, JSON.stringify(res.symbols)); } catch {}
   updateSave();
   if (path === '/watchlist') directory();
  }
 }).catch(() => {});
}

async function init(){try{
 $$('[data-nav]').forEach(a=>a.classList.toggle('active',a.dataset.nav===(path==='/compare'?'compare':path==='/watchlist'?'watchlist':path==='/screener'?'screener':'')));
 const dirReq = cachedApi('artha-dir-v1', '/api/research/directory');
 if(path.startsWith('/companies/')){
  const sym = path.split('/')[2];
  const symEnc = encodeURIComponent(sym);
  const [dirData, coData, scData] = await Promise.all([
   dirReq,
   cachedApi('artha-co-v1:' + sym, '/api/research/company/' + symEnc + '?mode=fast', 300000),
   cachedApi('artha-sc-v1:' + sym, '/api/research/scenario/' + symEnc, 300000).catch(() => null),
  ]);
  registry = dirData; count();
  syncAccountWatchlist();
  await companyView(sym, coData, scData);
  return;
 }
 registry = await dirReq; count();
 syncAccountWatchlist();
 if(path==='/compare')await comparison();else if(path==='/screener'){const m=await import('./screener.js?v=ntm');await m.renderScreener({main,api,cachedApi,esc,updateSave,updateComparisonButtons,toast});}else directory();
 }catch(e){main.innerHTML=errorHTML(e.message,location.pathname);}}
init();
