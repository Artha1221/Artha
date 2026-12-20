import {accountReady,saved,watchSymbol} from './shell.js';
import { SECTOR_NUANCES, GLOSSARY, infoTip, labelWithTip, mountInfoTips } from './glossary-nuances.js';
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
const watched=()=>saved('watch').filter(s=>registry.some(c=>c.symbol===s));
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
    ? `<a class="btn primary qc-go" href="/compare">Open comparison (${sel.length})</a>`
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
function companyRows(rows){return `<div class="table-wrap directory-table" tabindex="0" role="region" aria-label="Company results"><table><thead><tr><th scope="col">Company</th><th scope="col">Sector</th><th scope="col" class="type">Business type</th><th scope="col">Coverage</th><th scope="col"><span class="small">Actions</span></th></tr></thead><tbody>${rows.map(c=>`<tr><td><a class="company-link" href="/companies/${encodeURIComponent(c.symbol)}"><span class="monogram" aria-hidden="true">${esc(c.symbol.slice(0,2))}</span><span><b>${esc(c.name)}</b><small>NSE: ${esc(c.symbol)}</small></span></a></td><td class="sector-text">${esc(c.sector)}</td><td class="type">${esc(c.typeName)}</td><td>${badge(c)}</td><td><div class="row-actions"><button class="icon-btn" data-watch="${esc(c.symbol)}" aria-label="Save ${esc(c.symbol)} to watchlist">☆</button><button data-compare="${esc(c.symbol)}" aria-label="Compare ${esc(c.symbol)}; ${selection().includes(c.symbol)?'remove from':'add to'} comparison"><span aria-hidden="true">${selection().includes(c.symbol)?'✓':'+'}</span><span class="compare-label">Compare</span></button></div></td></tr>`).join('')}</tbody></table></div>`;}

const FEATURED_ENTRY = [
  ['HDFCBANK', 'Private Bank', 'Deposits, CASA %, NIM & Net NPA'],
  ['SUNPHARMA', 'Formulations', 'US specialty & India generics mix'],
  ['TCS', 'IT Services', 'Attrition, workforce & vertical mix'],
  ['AFCONS', 'EPC Contractor', 'Order backlog & working capital'],
];

function directory(){
 const params=new URLSearchParams(location.search);
 if(params.get('state')==='error'){main.innerHTML=errorHTML('Demonstration: the research snapshot request failed. Retry restores the directory.');return;}
 if(params.get('state')==='loading'){main.innerHTML=loadHTML()+'<a class="btn" href="/companies">Finish loading demonstration</a>';return;}
 const coveredCount = registry.filter(c=>c.coverage).length;
 const coreCount = registry.length - coveredCount;
 const intro = heading(
   'Search NSE research',
   `Filter ${registry.length} NSE stocks by sector nuances, business type, or ticker. Press / to search.`,
   `<div class="heading-side"><strong>${coveredCount}</strong>${`full research · ${registry.length} listed`}</div>`
 );
 const sectorCounts = [...registry.filter(c => c.coverage).reduce((m, c) => m.set(c.sector, (m.get(c.sector) || 0) + 1), new Map()).entries()]
   .sort((a, b) => b[1] - a[1]);
 main.innerHTML = intro +
   (`<section class="sr-spotlights" aria-label="Featured sector research">${FEATURED_ENTRY.map(([sym, kind, angle]) => {
     const row = registry.find(r => r.symbol === sym);
     return `<a class="sr-spot" href="/companies/${encodeURIComponent(sym)}"><span class="cr-eyebrow">${esc(kind)}</span><strong>${esc(row?.name || sym)}</strong><small>${esc(angle)}</small></a>`;
   }).join('')}</section>`) +
   `<section class="directory-panel" aria-labelledby="directory-title">
     <div class="panel-title">
       <div><h2 id="directory-title">Company directory</h2></div>
       <div class="sr-cov-seg" role="group" aria-label="Coverage filter">
         <button type="button" data-cov="all" aria-pressed="true">All (${registry.length})</button>
         <button type="button" data-cov="full" aria-pressed="false">Full research (${coveredCount})</button>
         <button type="button" data-cov="core" aria-pressed="false">Core (${coreCount})</button>
       </div>
     </div>
     <form class="filter-bar" id="filters">
       <label class="search-field">Search companies<span aria-hidden="true">⌕</span><input id="company-search" name="q" type="search" placeholder="Try HDFC Bank, pharma, TCS, AFCONS..." autocomplete="off" value="${esc(params.get('q')||'')}"></label>
       <label>Sector<select id="sector"><option value="">All sectors</option>${[...new Set(registry.map(c=>c.sector))].sort().map(s=>`<option>${esc(s)}</option>`).join('')}</select></label>
       <label>Business type<select id="business"><option value="">All types</option></select></label>
     </form>
     <div class="sr-chips" role="group" aria-label="Filter by researched sector"><button type="button" class="sr-chip" data-sector-chip="" aria-pressed="true">All sectors</button>${sectorCounts.map(([sec, cnt]) => `<button type="button" class="sr-chip" data-sector-chip="${esc(sec)}" aria-pressed="false">${esc(sec)} (${cnt})</button>`).join('')}</div>
     <div id="search-nuance-strip"></div>
     <div class="results-bar"><span id="result-count" role="status" aria-live="polite"></span><button id="clear-filters" type="button">Reset filters</button></div>
     <div id="company-list"></div>
     <div class="pagination"><span id="page-count"></span><div><button id="prev" type="button">Previous</button><button id="next" type="button">Next</button></div></div>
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
 const rows=registry.filter(c=>(covFilter==='all'||(covFilter==='full'?c.coverage:!c.coverage))&&(!sector||c.sector===sector)&&(!business||c.subtype===business)&&`${c.name} ${c.symbol} ${c.sector} ${c.typeName}`.toLowerCase().includes(q)).sort((a,b)=>Number(b.coverage)-Number(a.coverage)||a.name.localeCompare(b.name));
 updateNuanceStrip(rows);
 page=Math.max(0,Math.min(page,Math.ceil(rows.length/size)-1));
 $('#result-count').textContent=`${rows.length} ${rows.length===1?'company':'companies'}${q?' matching “'+$('#company-search').value+'”':''}`;
 $('#company-list').innerHTML=rows.length?companyRows(rows.slice(page*size,page*size+size)):`<div class="empty"><h2>No companies match these filters.</h2><p>Try a broader search or reset your filters.</p><a class="btn" href="/companies">Browse all companies</a></div>`;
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
 if(!main.dataset.arTipsBound){ main.dataset.arTipsBound='1'; mountInfoTips(main); }
}

async function comparison(){
 main.innerHTML=heading('Compare the business.','Two to four companies. Matching annual periods. Measures chosen for the business type.')+`<section class="panel"><div class="badge-row"><span class="tag partial">Saved public data</span><span class="small muted">No cross-sector rankings or mixed-period comparisons</span></div><form class="comparison-picker" id="compare-form"><label>Find a company to add<input type="search" id="compare-search" list="company-options" placeholder="Type a company name or symbol" autocomplete="off"><datalist id="company-options"></datalist></label><button class="primary">Add to comparison</button></form><div id="compare-message" role="status"></div><div class="selection" id="selection"></div><div id="comparison-result"></div></section>`;
 const options=$('#company-options');function opts(){const q=$('#compare-search').value.toLowerCase();options.innerHTML=registry.filter(c=>c.coverage&&`${c.name} ${c.symbol}`.toLowerCase().includes(q)).slice(0,25).map(c=>`<option value="${esc(c.symbol)}">${esc(c.name)}</option>`).join('');}$('#compare-search').oninput=opts;opts();
 $('#compare-form').onsubmit=e=>{e.preventDefault();const q=$('#compare-search').value.trim().toLowerCase();const c=registry.find(c=>c.symbol.toLowerCase()===q||c.name.toLowerCase()===q);if(!c){$('#compare-message').textContent='Choose a company from the suggestions.';return;}addComparison(c.symbol);$('#compare-search').value='';render();};
 async function render(period){const selected=selection();count();$('#selection').innerHTML=selected.map(s=>`<button data-remove="${esc(s)}" aria-label="Remove ${esc(s)} from comparison">${esc(s)} <span aria-hidden="true">×</span></button>`).join('');$$('[data-remove]').forEach(b=>b.onclick=()=>{save('compare',selection().filter(s=>s!==b.dataset.remove));render();});
 const host=$('#comparison-result');if(selected.length<2){host.innerHTML='<div class="empty"><h2>A useful comparison starts with peers.</h2><p>Add two to four companies of the same business type. Try BSOFT and ZENSARTECH, or HDFCBANK and ICICIBANK.</p><button id="load-peers">Try the IT services comparison</button></div>';$('#load-peers').onclick=()=>{save('compare',['BSOFT','ZENSARTECH']);render();};return;}
 host.innerHTML=loadHTML();try{const d=await api('/api/research/compare?symbols='+encodeURIComponent(selected.join(','))+(period?'&period='+period:''));host.innerHTML=`<div class="compare-meta"><div><h2>${d.family==='Banks'?'Banking fundamentals':esc(d.family.replaceAll('_',' ').toLowerCase())}</h2><p class="small">${esc(d.basis)} · common complete annual periods only</p></div><label>Reporting period<select id="common-period">${d.periods.map(p=>`<option value="${p}" ${p===d.period?'selected':''}>${fy(p)} · ${p.endsWith("-12")?"December":"March"} ${p.slice(0,4)}</option>`).join('')}</select></label></div><div class="table-wrap" tabindex="0" aria-label="Comparable annual metrics"><table class="compare-table"><thead><tr><th scope="col">Measure</th>${d.companies.map(c=>`<th scope="col"><a href="/companies/${encodeURIComponent(c.symbol)}">${esc(c.name)}</a><small>${esc(c.symbol)} · ${fy(d.period)}</small></th>`).join('')}</tr></thead><tbody>${d.rows.map(r=>`<tr><td>${esc(r.label)}<span class="unit">${r.unit}</span></td>${r.values.map(v=>`<td>${v===null?'<span class="small muted">Not captured</span>':esc(v)}</td>`).join('')}</tr>`).join('')}</tbody></table></div><div class="source-strip">Sources: each company’s saved annual statements and calculated ratios / cash-conversion tables. Missing values stay unfilled. ${esc(d.metricNote||'')}</div><details class="chart-access"><summary>Source dates & comparability notes</summary>${d.companies.map(c=>`<p class="small">${esc(c.symbol)}: ${c.sourceDates.length?esc(c.sourceDates[0]+' to '+c.sourceDates.at(-1)):'See original statements; filing dates not separately captured'}. <a class="inline-link" href="/companies/${encodeURIComponent(c.symbol)}">Review research</a></p>`).join('')}<p class="small">Common period and accounting basis do not remove differences in acquisitions, business mix, or restatements. Read company notes before drawing conclusions.</p></details>`;$('#common-period').onchange=()=>render($('#common-period').value);}catch(e){host.innerHTML=`<div class="error-state" role="alert"><h2>These companies need a closer match.</h2><p>${esc(e.message)}</p><button id="reset-comparison">Clear comparison</button></div>`;$('#reset-comparison').onclick=()=>{save('compare',[]);render();};}}
 await render();
}
function addComparison(symbol){const selected=selection();const company=registry.find(c=>c.symbol===symbol);if(!company?.coverage){toast('Published financial statements are needed for comparison. Choose a company with research available.');return;}if(selected.length&&registry.find(c=>c.symbol===selected[0]).family!==company.family){toast('Choose companies of the same business type for a useful comparison.');return;}if(selected.includes(symbol)){toast(symbol+' is already in comparison.');return;}if(selected.length>=4){toast('Comparison holds four companies. Remove one before adding another.');return;}if(save('compare',[...selected,symbol])){count();toast(symbol+' added to comparison.');}}

document.addEventListener('click',e=>{
 const qr=e.target.closest('[data-qc-remove]');if(qr){if(save('compare',selection().filter(s=>s!==qr.dataset.qcRemove))){count();updateComparisonButtons();toast('Removed from comparison.');if(path==='/compare')comparison();}return;}
 if(e.target.closest('[data-qc-clear]')){if(save('compare',[])){count();updateComparisonButtons();toast('Comparison cleared.');}return;}
 const w=e.target.closest('[data-watch]');if(w){const symbol=w.dataset.watch,on=watched().includes(symbol);watchSymbol(symbol,!on).then(ok=>{if(ok){updateSave();toast(symbol+(on?' removed from':' saved to')+' the watchlist.')}});return;}
 const c=e.target.closest('[data-compare]');if(c){if(selection().includes(c.dataset.compare)){if(save('compare',selection().filter(s=>s!==c.dataset.compare))){count();toast('Removed from comparison.');}}else addComparison(c.dataset.compare);updateComparisonButtons();return;}
 const a=e.target.closest('a[href]');if(a&&/^https?:/.test(a.getAttribute('href'))){a.target='_blank';a.rel='noopener noreferrer';}
});
async function init(){try{
 $$('[data-nav]').forEach(a=>a.classList.toggle('active',a.dataset.nav===(path==='/compare'?'compare':path==='/watchlist'?'watchlist':path==='/screener'?'screener':'')));
 const dirReq = cachedApi('artha-dir-v1', '/api/research/directory');
 registry = await dirReq; count();
 await accountReady;
 window.addEventListener("watch-change",updateSave);
 if(path==='/watchlist/tools'){
   main.innerHTML='<div class="page-heading"><h1>Watchlist tools</h1><a class="btn" href="/watchlist">View watchlist</a></div><section id="watchlist-xray-host"></section><section id="watchlist-alerts-host"></section><section id="watchlist-signal-host"></section>';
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
         watchSymbol(sym,true).then(ok=>{if(ok)location.reload()});
       },
     }));
   }
 }else if(path==='/compare')await comparison();else if(path==='/screener'){const m=await import('./screener.js?v=ntm');await m.renderScreener({main,api,cachedApi,esc,updateSave,updateComparisonButtons,toast});}else directory();
 }catch(e){main.innerHTML=errorHTML(e.message,location.pathname);}}
init();
