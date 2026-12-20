import { notify as toast, direction, paintRange } from './shell.js';
// Isolated version of the existing statement viewer, technical chart and scenario controls.
// Calculations and market data stay with the repository's research handler.
import { papers } from './report-visuals.js';
import { pricePanel,drawChart } from './studies.js';
export { pricePanel,drawChart };
import { renderModelReconciliation, renderScenarioPolicy, renderScenarioComparison, clearEditedScenario } from './company-research.js';
import { labelWithTip } from './glossary-nuances.js';
import { renderStatementGraphic, mountStatementGraphic } from './visual-statements.js';

const $ = (s,root=document) => root.querySelector(s);
const $$ = (s,root=document) => [...root.querySelectorAll(s)];
const esc = x => String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const money = x => '₹'+Number(x).toLocaleString('en-IN',{maximumFractionDigits:2});
const num = x => Number(x).toLocaleString('en-IN',{maximumFractionDigits:0});
const pct = x => (x*100).toFixed(1)+'%';
const date = t => new Date(typeof t==='number'?t*1000:t).toLocaleDateString('en-IN',{day:'numeric',month:'short',year:'numeric',timeZone:'UTC'});
const errorHTML=text=>'<p class="load-error" role="alert">'+esc(text)+' <a href="">Retry</a></p>';
async function api(path,body){const r=await fetch(path,body===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});const d=await r.json();if(!r.ok)throw new Error(d.error||'Research is unavailable.');return d;}
// Shared sections have a fixed place. Other operating disclosures belong to Business.
const groups={
  market:['Summary','Profile and quote','Peer screen'],
  financial:['Annual','Quarterly','Balance sheet','Cash flow','Ratios','Reconciliation','Fields'],
  valuation:['Valuation','Scenarios','Model assumptions'],
  business:['Observations','Prospects and risks'],
  profitability:['Asset quality','Credit quality and funding','Cash conversion','Capital','Solvency and reporting quality'],
  forward:['Forecast'],
  papers:['Research'],
  filings:['Company documents','Sources']
};
export function groupReports(sections){
  const reports=new Map();
  for(const item of sections){
    const group=Object.keys(groups).find(k=>groups[k].includes(item.name))||
      (/valuation|equity bridge|sensitivity|sum of parts/i.test(item.name)?'valuation':
       /reconciliation/i.test(item.name)?'financial':'business');
    const key=group+'-overview';
    if(!reports.has(key))reports.set(key,[]);
    reports.get(key).push(item);
  }
  for(const [key,items] of reports){
    const order=groups[key.split('-')[0]];
    const rank=item=>order.includes(item.name)?order.indexOf(item.name):order.length;
    items.sort((a,b)=>rank(a)-rank(b));
  }
  return reports;
}

const statements=['Annual','Quarterly','Balance sheet','Cash flow','Ratios'];
const headings=new Map([
  ['Annual','Annual income statement'],['Quarterly','Quarterly results'],
  ['Peer screen','Peer comparison'],['Prospects and risks','Risks and opportunities'],
  ['Profile and quote','Company profile'],['Sources','Original sources'],
  ['Forecast','Published estimates and guidance'],['Valuation','Published valuation'],
  ['Research','Research papers']
]);
function wrapTables(section,statement){
  for(const table of section.querySelectorAll('table')){
    const viewer=document.createElement('div');
    viewer.className='table-wrap report-scroll';
    viewer.tabIndex=0;
    viewer.setAttribute('role','region');
    viewer.setAttribute('aria-label',section.querySelector('h2').textContent+' table');
    table.before(viewer);
    viewer.append(table);
    table.classList.toggle('statement-table',statement);
    if(table.rows[0]?.cells.length>4)table.classList.add('wide-table');
    for(const h of table.querySelectorAll('thead th'))h.scope='col';
    for(const cell of table.querySelectorAll('tbody td:first-child')){
      const th=document.createElement('th');
      th.scope='row';
      th.append(...cell.childNodes);
      cell.replaceWith(th);
    }
  }
}

function showLatest(root){
  for(const el of root.querySelectorAll('.vs-chart-wrap,.report-scroll:has(.statement-table)')){
    el.scrollLeft=el.scrollWidth;
  }
}

// Preserve the shared statement renderer, including its omitted periods and metric selector.
// Each bar title contains the period and displayed, signed number followed by the unit.
function colourPeriods(section){
  let previous=null,kind='';
  for(const column of section.querySelectorAll('.vs-chart > g')){
    const bar=column.querySelector('.vs-bar');
    const label=column.querySelector('text')?.textContent||'';
    const period=/\bQ[1-4]/i.test(label)?'quarter':/\bH[12]/i.test(label)?'half':'annual';
    const raw=bar?.querySelector('title')?.textContent.slice(label.length+2).replaceAll(',','');
    const value=raw?parseFloat(raw):null;
    if(bar)bar.dataset.trend=direction(value,kind===period?previous:null);
    previous=value;
    kind=period;
  }
}

export function appendReports(pane,company,items){
  const fragment=document.createDocumentFragment();
  for(const item of items){
    if(item.name==='Summary'||['Forecast unavailable','Valuation unavailable','Not available'].includes(item.status))continue;
    const section=document.createElement('section');
    section.className='inline-report';
    section.dataset.report=item.name;
    const title=headings.get(item.name)||item.title||item.name;
    const statement=statements.includes(item.name);
    const visual=statement?renderStatementGraphic(company,item):'';
    // HTML comes from the existing server-side research sanitizer.
    section.innerHTML=`<header><h2>${esc(title)}</h2>${item.status?'<span>'+esc(item.status)+'</span>':''}</header>
      ${visual?'<div class="vr-overview">'+visual+'</div>':''}
      <div class="research-copy">${item.html}</div>`;
    if(item.name==='Observations'){
      const lead=section.querySelector('.research-copy > p:first-child');
      if(lead&&lead.textContent===document.querySelector('[data-report="Summary"] p')?.textContent)lead.remove();
    }
    if(item.name==='Research')papers(section);
    const copy=section.querySelector('.research-copy');
    for(const p of copy.querySelectorAll(':scope > p')){
      if(p.textContent.startsWith('No verified publisher price target')&&$('#price-target'))p.remove();
      if(p.textContent.startsWith('Only the periods explicitly supplied'))p.textContent='E = estimate. Periods and accounting bases follow each publisher.';
      if(p.textContent.startsWith('The separately labelled Model assumptions'))p.remove();
      if(p.textContent.startsWith('Scenario lab lets you change'))p.remove();
    }
    if(visual){
      section.querySelector('.vr-card-head')?.remove();
      section.querySelector('.vr-note:not(.vr-warning)')?.remove();
      mountStatementGraphic(item,section);
      colourPeriods(section);
      const options=[...section.querySelectorAll('[data-statement-metric]')];
      const select=document.createElement('select');
      select.setAttribute('aria-label',title+' measure');
      options.forEach((button,i)=>select.add(new Option(button.textContent,String(i),false,button.getAttribute('aria-pressed')==='true')));
      select.onchange=()=>{
        options[select.selectedIndex].click();
        colourPeriods(section);
        showLatest(section);
      };
      section.querySelector('.vr-controls').remove();
      section.querySelector('header').append(select);
    }
    inlineContent(section);
    wrapTables(section,statement);
    fragment.append(section);
  }
  pane.insertBefore(fragment,pane.querySelector('.term-notes'));
  showLatest(pane);
}

// Shared widgets can redraw when a metric changes. Move any glossary text
// into a non-interactive definition list inside the same chapter.
function inlineContent(root){
  root.querySelectorAll('[data-open-research],.cr-subsector-actions,.cr-end,.vr-source[href^="#"]').forEach(n=>n.remove());
  root.querySelectorAll('a[target="_blank"]').forEach(a=>a.removeAttribute('target'));
  // The shared research widgets add outbound arrows when they redraw.
  for(const link of root.querySelectorAll('a[href]')){
    const end=link.lastChild;
    if(end?.nodeType===Node.TEXT_NODE && /[↗→]\s*$/.test(end.data)){
      end.data=end.data.replace(/\s*[↗→]\s*$/,'');
    }
  }
  // Forecast tables already appear in the full statement below the chart.
  root.querySelectorAll('[data-cr-forecast] .vr-details').forEach(n=>n.remove());
  for(const detail of root.querySelectorAll('details')){
    const title=detail.querySelector(':scope > summary');
    const block=document.createElement('section');
    block.className='method';
    if(title){
      const heading=document.createElement('h3');
      heading.textContent=title.textContent;
      title.replaceWith(heading);
    }
    block.append(...detail.childNodes);
    detail.replaceWith(block);
  }
  for(const tip of root.querySelectorAll('.ar-tip-wrap')){
    const pop=tip.querySelector('.ar-tip-pop');
    const pane=tip.closest('.report-pane');
    if(pane&&pop){
      let notes=pane.querySelector('.term-notes');
      if(!notes){
        notes=document.createElement('section');
        notes.className='term-notes';
        notes.innerHTML='<h2>Terms used here</h2><dl></dl>';
        pane.append(notes);
      }
      const term=pop.querySelector('strong').textContent;
      if(![...notes.querySelectorAll('dt')].some(dt=>dt.textContent===term)){
        const meaning=pop.querySelector('span').textContent;

        notes.querySelector('dl').insertAdjacentHTML('beforeend',`<div><dt>${esc(term)}</dt><dd>${esc(meaning)}</dd></div>`);
      }
    }
    tip.remove();
  }
}

export function mountTools(company,config){
  const scenario=$('#ar-inline-scenario');
  if(scenario&&company.scenarioAvailable)scenarioLab(company,scenario,config);
  const main=$('#main');
  inlineContent(main);
  for(const panel of main.querySelectorAll('#sector-overview,[data-cr-forecast],#ar-inline-scenario')){
    new MutationObserver(()=>inlineContent(panel)).observe(panel,{childList:true,subtree:true});
  }
}

async function scenarioLab(c,host,config){
 const q = s => host.querySelector(s);
 try{const cfg=config??await api('/api/research/scenario/'+encodeURIComponent(c.symbol));if(!host.isConnected)return;if(!cfg.kind){host.innerHTML=`<section class="panel"><h2>Scenario lab unavailable</h2><p class="banner">${esc(cfg.reason)}</p><p>Try the exact published inputs for <a class="inline-link" href="/companies/BSOFT">Birlasoft</a> or <a class="inline-link" href="/companies/HDFCBANK">HDFC Bank</a>.</p></section>`;return;}
 if(cfg.output==='execution'){executionLab(c,host,cfg);return;}
 if(['earnings_multiple','book_multiple'].includes(cfg.output)){earningsLab(c,host,cfg);return;}
 host.innerHTML=`<section class="panel"><div class="panel-header"><div><div class="eyebrow">${esc(cfg.kind)} / Scenario calculation</div><h2>Model inputs</h2><p>${esc(cfg.period)}</p></div><span class="tag ${cfg.exact?'':'demo'}">${cfg.exact?'Exact saved inputs':'Reconstructed inputs'}</span></div><div class="banner">${cfg.exact?'Using saved inputs.':'Rounded inputs may differ from the published value of '+money(cfg.published)+'.'} Illustrative scenarios only.</div>${renderScenarioPolicy(cfg)}${cfg.publishedSensitivity?'<button type="button" id="explore-published-sensitivity">Explore published estimate sensitivity</button>':''}<div class="scenario-grid"><form id="scenario-form"><div class="fields-grid">${cfg.fields.map(f=>`<label><span>${labelWithTip(f.label)} (${f.key.endsWith("_shift")?"percentage points":"%"})</span><input name="${f.key}" type="number" min="${f.min}" max="${f.max}" step="${f.step}" value="${f.base}" required></label>`).join('')}</div><p class="local-storage-note">${cfg.kind.startsWith('Bank')?'Bank shifts apply equally to each published year. Fixed balance-sheet inputs, taxes, and the forecast horizon remain as published.':'Model reference inputs, fixed assumptions and the forecast horizon remain as published.'}</p><div class="scenario-actions"><button class="primary" id="calculate">Calculate scenario</button><button type="button" id="reset-scenario">Reset to model base</button></div><p id="scenario-error" class="field-error" role="alert"></p></form><div id="scenario-result" aria-live="polite"></div></div><h3 style="margin:25px 0 13px">Sensitivity · value per share</h3><p class="small muted">Discount rate × terminal growth. A dash marks an invalid economic assumption.</p><div id="sensitivity" class="table-wrap" tabindex="0" role="region" aria-label="Valuation sensitivity; scroll horizontally"></div></section>`;
 const render=(d,base)=>{q('#scenario-result').innerHTML=`<div class="scenario-result"><div class="eyebrow">${base?'Illustrative model base case':'Your scenario'}${!cfg.exact?' · reconstructed':''}</div><div class="scenario-number">${money(d.value)}</div>${renderScenarioComparison(d)}<p class="small muted">Price date follows the model input above, not the chart’s latest date.</p><div class="table-wrap" tabindex="0" role="region" aria-label="Scenario forecast values; scroll horizontally"><table><thead><tr><th scope="col">Year</th><th scope="col">${esc(d.revenueLabel)} · ₹ cr</th><th scope="col">${esc(d.cashLabel)} · ₹ cr</th></tr></thead><tbody>${d.rows.map(r=>`<tr><th scope="row">${r.year}</th><td>${num(r.revenue)}</td><td>${num(r.cash)}</td></tr>`).join('')}</tbody></table></div>${renderModelReconciliation(d)}</div>`;
 q('#sensitivity').innerHTML=`<table class="sensitivity"><thead><tr><th scope="col">Discount rate / growth</th>${d.growths.map(g=>`<th scope="col">${pct(g)}</th>`).join('')}</tr></thead><tbody>${d.matrix.map(r=>`<tr><th scope="row">${pct(r.discount)}</th>${r.values.map(v=>`<td>${v===null?'—':money(v)}</td>`).join('')}</tr>`).join('')}</tbody></table>`;};render(cfg.baseResult,true);
 const alternative=q('#explore-published-sensitivity');if(alternative)alternative.onclick=()=>earningsLab(c,host,cfg.publishedSensitivity,cfg);
 const form=q('#scenario-form');let request=0;
 form.oninput=()=>{request++;clearEditedScenario(host);};
 form.onsubmit=async e=>{e.preventDefault();const id=++request;q('#scenario-error').textContent='';const values=Object.fromEntries(new FormData(form));for(const k of Object.keys(values))values[k]=Number(values[k]);q('#calculate').disabled=true;q('#calculate').textContent='Calculating…';try{const d=await api('/api/research/scenario/'+encodeURIComponent(c.symbol),values);if(id===request&&form.isConnected)render(d,false);}catch(e){if(id===request&&form.isConnected){q('#scenario-error').textContent=e.message;q('#scenario-result').innerHTML='<div class="error-state"><h3>Scenario not calculated</h3><p>Correct the assumptions or reset to the base case.</p></div>';q('#sensitivity').replaceChildren();}}finally{if(id===request&&form.isConnected){q('#calculate').disabled=false;q('#calculate').textContent='Calculate scenario';}}};
 q('#reset-scenario').onclick=()=>{request++;form.reset();q('#scenario-error').textContent='';q('#calculate').disabled=false;q('#calculate').textContent='Calculate scenario';render(cfg.baseResult,true);toast('Model base assumptions restored.');};
 }catch(e){if(host.isConnected)host.innerHTML=errorHTML(e.message);}
}

function earningsLab(c,host,cfg,originalConfig=null){
  const q=s=>host.querySelector(s);
  const key=cfg.inputKey||'eps', label=cfg.multipleLabel||'P/E';
  const rounded=n=>Number(n.toFixed(4));
  const published=cfg.estimates[cfg.basePeriod];
  const input=(name,description,amount,limit)=>`<div class="assumption">
    <label>${esc(description)}<input type="number" name="${esc(name)}" required min="0.01" max="${limit}" step="any" value="${rounded(amount)}"></label>
    <input type="range" aria-label="${esc(description)} slider" min="${Math.max(.01,amount*.45).toFixed(2)}" max="${Math.min(limit,amount*1.85).toFixed(2)}" step="0.01" value="${amount.toFixed(2)}"></div>`;
  host.innerHTML=`<div class="lab-board">
    ${originalConfig?'<button type="button" id="back-to-equity-model">Back to the equity model</button>':''}
    <form class="model-form">
      <div class="assumptions">
        <label class="period-picker">Estimate period<select name="period">${Object.keys(cfg.estimates).map(p=>`<option value="${esc(p)}" ${p===cfg.basePeriod?'selected':''}>${esc(p)}</option>`).join('')}</select></label>
        ${input(key,cfg.epsLabel+' (₹)',published,100000)}
        ${input('multiple',label+' multiple (×)',cfg.multiple,1000)}
        <button type="reset">Reset to published inputs</button>
      </div>
      <div class="model-output"><span>Illustrative value per share</span>
        <output aria-live="polite"></output><p class="model-formula"></p>
        <label class="cushion">Margin of safety <span></span><input aria-label="Safety buffer" type="range" min="0" max="40" step="5" value="20"></label>
        <div class="comparison-strip">
          <div><span>Broker target</span><strong>${money(cfg.target)}</strong><i></i></div>
          <div><span>After margin of safety</span><strong class="discount"></strong><i></i></div>
        </div>
        <p class="model-error" role="alert"></p>
      </div>
    </form>
    <p class="reference">Based on <a href="${esc(cfg.source.url)}" rel="noopener noreferrer">${esc(cfg.source.publisher)}</a> · ${esc(cfg.source.date)}</p>
    <section class="method"><h3>Calculation</h3>
      <p>Starting multiple = ${money(cfg.target)} broker target ÷ ${esc(cfg.basePeriod)} estimate. Edits are hypothetical.</p>
      ${cfg.source.caution?'<p>'+esc(cfg.source.caution)+'</p>':''}
    </section></div>`;
  if(originalConfig)q('#back-to-equity-model').onclick=()=>scenarioLab(c,host,originalConfig);
  const form=q('form'), output=q('output'),note=q('.model-formula'),error=q('.model-error'),buffer=q('.cushion input');
  let version=0,timer,current=null;
  function discount(){
    q('.cushion span').textContent=buffer.value+'%';
    q('.cushion span').dataset.trend=paintRange(buffer);
    const adjusted=current==null?null:current*(1-buffer.value/100);
    // Match displayed paise to avoid signalling differences caused by floating point.
    const paise=n=>n==null?null:Math.round(n*100);
    output.dataset.trend=direction(paise(current),paise(cfg.target));
    q('.discount').textContent=current==null?'—':money(adjusted);
    const max=Math.max(cfg.target,adjusted,1);
    const lines=q('.comparison-strip').querySelectorAll('i');
    lines[0].dataset.trend=direction(paise(cfg.target),paise(adjusted));
    lines[1].dataset.trend=direction(paise(adjusted),paise(cfg.target));
    lines[0].style.transform='scaleX('+cfg.target/max+')';
    lines[1].style.transform='scaleX('+adjusted/max+')';
  }
  function render(d){
    current=d.value;
    output.textContent=money(current);
    note.textContent=d.period+' · '+money(d[key])+' × '+rounded(d.multiple)+' '+label;
    discount();
  }
  function calculate(){
    clearTimeout(timer);
    const id=++version;
    error.textContent='';
    if(!form.checkValidity()){
      current=null;discount();output.textContent='—';note.textContent='';
      error.textContent='Enter values within the allowed range.';return;
    }
    const multiple=+form.elements.multiple.value;
    const inputs={period:form.elements.period.value,[key]:+form.elements[key].value,
      multiple:multiple===rounded(cfg.multiple)?cfg.multiple:multiple};
    render({...inputs,value:inputs[key]*inputs.multiple});
    note.textContent+=' · preview';
    timer=setTimeout(async()=>{
      try{
        const result=await api('/api/research/scenario/'+encodeURIComponent(c.symbol),inputs);
        if(id===version&&host.isConnected)render(result);
      }catch(e){if(id===version){error.textContent=e.message;current=null;output.textContent='—';note.textContent='';discount()}}
    },110);
  }
  buffer.oninput=discount;
  function syncSlider(amount){
    if(!amount.validity.valid)return;
    const slider=amount.closest('.assumption').querySelector('input[type=range]');
    const value=+amount.value;
    if(value<+slider.min)slider.min=value.toFixed(2);
    if(value>+slider.max)slider.max=value.toFixed(2);
    slider.value=value.toFixed(2);
    amount.dataset.trend=paintRange(slider);
  }
  const resetSliders=[];
  for(const row of host.querySelectorAll('.assumption')){
    const [amount,slider]=row.querySelectorAll('input');
    const {min,max}=slider;
    resetSliders.push(()=>{
      slider.min=min;slider.max=max;
      slider.value=slider.defaultValue;
      amount.dataset.trend=paintRange(slider);
    });
    amount.dataset.trend=paintRange(slider);
    slider.oninput=()=>{
      amount.dataset.trend=paintRange(slider);
      amount.value=rounded(+slider.value);
      calculate();
    };
    amount.oninput=()=>{syncSlider(amount);calculate()};
  }
  form.elements.period.onchange=()=>{
    const value=cfg.estimates[form.elements.period.value];
    form.elements[key].value=value;
    syncSlider(form.elements[key]);
    calculate();
  };
  form.onsubmit=e=>{e.preventDefault();calculate()};
  form.onreset=()=>{
    version++;clearTimeout(timer);error.textContent='';
    // A native reset restores the controls after this event. Use the same
    // defaults now so labels, colours and the discounted value reset together.
    buffer.value=buffer.defaultValue;
    resetSliders.forEach(reset=>reset());
    render(cfg.baseResult);
  };
  render(cfg.baseResult);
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
