import { renderCompanyResearch, mountCompanyResearch } from './research-explorer.js';

const $ = (s,root=document) => root.querySelector(s);
const $$ = (s,root=document) => [...root.querySelectorAll(s)];
const esc = x => String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const money = x => '₹'+Number(x).toLocaleString('en-IN',{maximumFractionDigits:2});
const num = x => Number(x).toLocaleString('en-IN',{maximumFractionDigits:0});
const pct = x => (x*100).toFixed(1)+'%';
const date = t => new Date(typeof t==='number'?t*1000:t).toLocaleDateString('en-IN',{day:'numeric',month:'short',year:'numeric',timeZone:'UTC'});
const main=$('#main');
const path=decodeURIComponent(location.pathname).replace(/\/+$/,'')||'/';
let registry=[], toastTimer, searchTimer;
const keys={watch:'artha-watch-v1'};
function stored(k, fallback){try{const x=JSON.parse(localStorage.getItem(keys[k]));return Array.isArray(fallback)?(Array.isArray(x)?x:fallback):(x&&typeof x==='object'&&!Array.isArray(x)?x:fallback);}catch{return fallback;}}
function save(k,x){try{localStorage.setItem(keys[k],JSON.stringify(x));}catch{toast('Browser storage is unavailable. This change could not be saved.');return false;}return true;}
const watched=()=>stored('watch',[]).filter(s=>registry.some(c=>c.symbol===s));
function toast(text){const t=$('#toast');t.textContent=text;t.hidden=false;clearTimeout(toastTimer);toastTimer=setTimeout(()=>t.hidden=true,4500);}
function updateSave(){ $$('[data-watch]').forEach(b=>{const on=watched().includes(b.dataset.watch);b.classList.toggle('saved',on);b.setAttribute('aria-pressed',on);b.setAttribute('aria-label',b.classList.contains('icon-btn')?`${on?'Remove':'Save'} ${b.dataset.watch} ${on?'from':'to'} watchlist`:`${on?'Saved on this device':'Watch company'} ${b.dataset.watch}; ${on?'remove from':'save to'} watchlist`);b.innerHTML=b.classList.contains('icon-btn')?(on?'★':'☆'):(on?'★ Saved on this device':'☆ Watch company');}); }
const badge=c=>`<span class="tag ${c.coverage?'':'partial'}">${c.coverage?'● Research available':c.forwardAvailable?'Forward estimates only':'Core listing only'}</span>`;
const loadHTML=()=>'<div class="loading" role="status">Loading the saved research snapshot…</div>';
const errorHTML=(text,retry='/companies')=>`<div class="error-state" role="alert"><h2>We couldn’t load this view</h2><p>${esc(text)}</p><a class="btn primary" href="${retry}">Try again</a> <a class="btn" href="/companies">Company directory</a></div>`;
async function api(path,body){const r=await fetch(path,body===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});const d=await r.json();if(!r.ok)throw new Error(d.error||'Research is unavailable.');return d;}
function heading(title,description,side=''){return `<div class="page-heading"><div><h1>${title}</h1><p>${description}</p></div>${side}</div>`;}
function companyRows(rows){return `<div class="table-wrap directory-table" tabindex="0" role="region" aria-label="Company results"><table><thead><tr><th scope="col">Company</th><th scope="col">Sector</th><th scope="col" class="type">Business type</th><th scope="col">Coverage</th><th scope="col"><span class="small">Actions</span></th></tr></thead><tbody>${rows.map(c=>`<tr><td><a class="company-link" href="/companies/${encodeURIComponent(c.symbol)}"><span class="monogram" aria-hidden="true">${esc(c.symbol.slice(0,2))}</span><span><b>${esc(c.name)}</b><small>NSE: ${esc(c.symbol)}</small></span></a></td><td class="sector-text">${esc(c.sector)}</td><td class="type">${esc(c.typeName)}</td><td>${badge(c)}</td><td><div class="row-actions"><button class="icon-btn" data-watch="${esc(c.symbol)}" aria-label="Save ${esc(c.symbol)} to watchlist">☆</button></div></td></tr>`).join('')}</tbody></table></div>`;}

function directory(){
 const params=new URLSearchParams(location.search), watch=path==='/watchlist';
 if(params.get('state')==='error'){main.innerHTML=errorHTML('Demonstration: the research snapshot request failed. Retry restores the directory.');return;}
 if(params.get('state')==='loading'){main.innerHTML=loadHTML()+'<a class="btn" href="/companies">Finish loading demonstration</a>';return;}
 const intro=heading(watch?'Keep a closer watch.':'Find your next question.',watch?'Your reading list, saved on this device. No alerts or account sync.':'Company research, with the context that matters. Start with a business, then follow the evidence.',`<div class="heading-side"><strong>${watch?watched().length:registry.filter(c=>c.coverage).length}</strong>${watch?'saved on this device':'research views'}<br>Published research snapshot</div>`);
 main.innerHTML=intro+
 (watch?`<div class="banner">Your selections are saved on this device. <button class="text-btn" id="clear-watch">Clear watchlist</button></div>`:'')+
 `<section class="directory-panel" aria-labelledby="directory-title"><div class="panel-title"><div><h2 id="directory-title">${watch?'Your watchlist':'Company directory'}</h2><p>Search by company, NSE symbol, or business type.</p></div></div>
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
 updateSave(); }
 $('#sector').value=params.get('sector')||'';types();render();if($('.lead-grid'))main.append($('.lead-grid'));$('#filters').onsubmit=e=>{e.preventDefault();render();};
 $('#company-search').oninput=()=>{clearTimeout(searchTimer);page=0;searchTimer=setTimeout(render,100);};
 $('#sector').onchange=()=>{types();page=0;render();};$('#business').onchange=()=>{page=0;render();};
 $('#clear-filters').onclick=()=>{clearTimeout(searchTimer);$('#filters').reset();$('#company-search').value='';types();page=0;render();$('#company-search').focus();};
 $('#prev').onclick=()=>{page--;render();};$('#next').onclick=()=>{page++;render();};
 if(watch)$('#clear-watch').onclick=()=>{if(save('watch',[])){render();toast('Watchlist cleared.');}};
}

async function companyView(symbol) {
  main.innerHTML = loadHTML();
  const [company,data] = await Promise.all([
    api('/api/research/company/' + encodeURIComponent(symbol)),
    api('/api/research/explorer/' + encodeURIComponent(symbol)),
  ]);
  document.title = company.name + ' · Artha';
  main.classList.add('cr-page');
  if(company.symbol==='HDFCBANK'){
    main.classList.add('bank-page');document.body.dataset.company=company.symbol;
    if(!document.querySelector('link[data-bank-style]')){const style=document.createElement('link');style.rel='stylesheet';style.href='/bank-research.css';style.dataset.bankStyle='';document.head.append(style);}
  }
  const last = company.bars.at(-1);
  const previous = company.bars.at(-2);
  const change = last && previous?.[4] > 0 ? last[4] / previous[4] - 1 : null;
  const quote = last ? `<strong>${money(last[4])}</strong>
    ${change === null ? '' : `<span class="${change < 0 ? 'risk-text' : 'good-text'}">${change >= 0 ? '+' : ''}${pct(change)}</span>`}
    <small>NSE close · ${date(last[0])} · historical snapshot</small>` : '<p>Saved price unavailable</p>';
  main.innerHTML = `<div class="cr-crumb"><a href="/search">Company directory</a> / ${esc(company.sector)} / ${esc(company.symbol)}</div>
    <div class="cr-identity"><div class="cr-company"><div class="cr-monogram">${esc(company.symbol.slice(0,2))}</div><div><span class="company-symbol">NSE · ${esc(company.symbol)}</span><h1>${esc(company.name)}</h1><p>${esc(company.sector)} · ${esc(company.basis)}</p></div></div><div class="cr-quote">${quote}</div></div>
    <div class="cr-actions">${badge(company)}<button data-watch="${esc(company.symbol)}">Watch company</button><a class="cr-link" href="/search">Find another company ↗</a><button type="button" data-cr-pause aria-pressed="false">Pause motion</button></div>
    ${renderCompanyResearch(company,data)}`;
  updateSave();
  mountCompanyResearch(main,company,data);
  main.addEventListener('click', event => {
    const control=event.target.closest('[data-open-research]');
    if(control) {
      const host=$('#ex-scenario-host');
      if(control.dataset.openResearch==='Scenario lab') { scenarioLab(company,host,null);host.scrollIntoView({block:'nearest'}); }
    }
  });
}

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
 }catch(e){if(host.isConnected)host.innerHTML=errorHTML(e.message,location.pathname);}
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
 const a=e.target.closest('a[href]');if(a&&/^https?:/.test(a.getAttribute('href'))){a.target='_blank';a.rel='noopener noreferrer';}
});


async function init(){try{registry=await api('/api/research/directory');$$('[data-nav]').forEach(a=>a.classList.toggle('active',a.dataset.nav===(path==='/search'?'search':path==='/compare'?'compare':path==='/watchlist'?'watchlist':'search')));
 if(path.startsWith('/companies/'))await companyView(path.split('/')[2]);else if(path==='/compare')location.replace('/search');else directory();
 }catch(e){main.innerHTML=errorHTML(e.message,location.pathname);}}
init();
