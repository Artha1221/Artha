import {mountResearchMotion} from './research-motion.js';
import {presentBankStatement, bankOverview, bankMonitor, bankRatios, bankPeerTable, profitabilityScore, targetProjection, mountBankResearch, bankTimeline, bankMeasures, measureValues} from './bank-research.js';
import { numeric, statementData, marketSeries, ratioSeries } from './explorer-financials.js';
const esc = x => String(x ?? '').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const fmt = x => Number.isFinite(x) ? x.toLocaleString('en-IN',{maximumFractionDigits:2}) : 'Not available';
const money = x => Number.isFinite(x) ? '₹'+fmt(x) : 'Not available';
const sec = (c,n) => c.sections.find(s=>s.name===n);
function table(headers,rows){return `<div class="table-wrap" tabindex="0" role="region" aria-label="Financial data"><table><thead><tr>${headers.map(h=>`<th scope="col">${esc(h)}</th>`).join('')}</tr></thead><tbody>${rows.map(r=>`<tr>${r.map((v,i)=>i?`<td>${esc(v??'Not available')}</td>`:`<th scope="row">${esc(v)}</th>`).join('')}</tr>`).join('')}</tbody></table></div>`;}
const empty = text => `<div class="ex-empty">${esc(text)}</div>`;
export function chart(labels,values,unit,title,options={}){
 const valid=values.filter(Number.isFinite);if(!valid.length)return empty('No captured values for this measure.');
 const lo=Math.min(...valid),hi=Math.max(...valid),pad=(hi-lo||Math.abs(hi)||1)*.12;
 const y=v=>185-(v-lo+pad)/(hi-lo+pad*2)*155,x=i=>65+i*610/Math.max(1,labels.length-1);
 let path='',gap=true;values.forEach((v,i)=>{if(!Number.isFinite(v)){gap=true;return;}path+=`${gap?'M':'L'}${x(i)} ${y(v)} `;gap=false;});
 return `<div class="ex-chart" data-series='${esc(JSON.stringify({labels,values,unit}))}'><h3>${esc(title)}</h3><output aria-live="polite"><span data-chart-period>${esc(labels.at(-1))}</span> · <strong data-chart-value>${fmt(values.at(-1))}</strong> ${esc(unit)}</output><svg viewBox="0 0 740 225" data-chart-surface role="img" aria-label="${esc(title+'; '+unit)}">
 ${[lo,(lo+hi)/2,hi].map(v=>`<line x1="65" x2="680" y1="${y(v)}" y2="${y(v)}" class="ex-grid"/><text x="57" y="${y(v)+4}" text-anchor="end">${fmt(v)}</text>`).join('')}
 ${options.overlay?(()=>{const o=options.overlay,top=Math.max(1,...o.values.filter(Number.isFinite));return o.labels.map((label,i)=>{const date=Date.UTC(Number(label.slice(0,4)),Number(label.slice(-2)),0);if(date<Date.parse(labels[0])||date>Date.parse(labels.at(-1)))return '';const index=labels.findIndex(l=>Date.parse(l)>=date);if(index<0||!Number.isFinite(o.values[i]))return '';const h=o.values[i]/top*135;return `<rect class="bank-overlay-bar" x="${x(index)-10}" y="${185-h}" width="20" height="${h}"><title>${esc(label)}: ${fmt(o.values[i])} ${esc(o.unit)}</title></rect><text class="bank-overlay-label" x="${x(index)}" y="${178-h}" text-anchor="middle">${fmt(o.values[i])}</text>`;}).join('');})():''}
 <path d="${path}" pathLength="1" class="ex-line"/><line class="ex-cursor" data-chart-cursor x1="675" x2="675" y1="20" y2="190"/>${values.map((v,i)=>Number.isFinite(v)?`<circle cx="${x(i)}" cy="${y(v)}" r="${labels.length>30?2:4}" tabindex="-1" data-point="${i}" aria-label="${esc(labels[i])}: ${fmt(v)} ${esc(unit)}"><title>${esc(labels[i])}: ${fmt(v)} ${esc(unit)}</title></circle>`:'').join('')}
 <text x="65" y="218">${esc(labels[0])}</text><text x="680" y="218" text-anchor="end">${esc(labels.at(-1))}</text></svg>
 <label class="ex-scrub">Explore period<input type="range" min="0" max="${labels.length-1}" value="${labels.length-1}" aria-label="Explore ${esc(title)} by period"></label><details><summary>Chart data</summary>${table(['Period',unit],labels.map((l,i)=>[l,fmt(values[i])]))}</details></div>`;
}
const navIcon = name => {
 const paths={summary:'M7 4H5v16h14V4h-2M9 3h6v4H9zM8 11h8M8 15h6',fundamentals:'M5 3h14v18H5zM8 7h8M8 11h2m4 0h2M8 15h2m4 0h2M8 18h2m4 0h2',forecast:'M4 4v16h17M7 15l4-5 4 3 5-7',sources:'M6 3h9l4 4v14H6zM14 3v5h5M9 12h7M9 16h7'};
 return `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${paths[name]}"/></svg>`;
};
function researchNavigation(c){
 const groups=[['fundamentals','Fundamentals','ex-fundamentals',[['statements','Financial statements'],['profitability','Profitability'],['solvency','Solvency ratios']]],['forecast','Forecasts','ex-forecast',[['targets','Price targets'],['estimates','Estimates']]]];
 return `<nav class="ex-filter" aria-label="Company research sections"><div class="ex-filter-track">${c.symbol==='HDFCBANK'?`<a class="bank-nav-symbol" href="#main"><b>HDFCBANK</b><span>${money(c.bars.at(-1)?.[4])}</span></a>`:''}<button type="button" data-ex-tab="overview" aria-pressed="true">${navIcon('summary')}Summary</button>${groups.map(([group,label,id,items])=>`<button type="button" id="${id}" value="${items[0][0]}" data-ex-group="${group}" aria-haspopup="menu" aria-expanded="false" aria-controls="${id}-menu" aria-pressed="false">${navIcon(group)}${label}<span class="ex-chevron" aria-hidden="true">⌄</span></button>`).join('')}<button type="button" data-ex-tab="sources" aria-pressed="false">${navIcon('sources')}Sources</button>${c.symbol==='HDFCBANK'?`<button type="button" data-bank-open="bank-returns">${navIcon('forecast')}Shareholder returns</button><button type="button" data-bank-open="bank-evidence">${navIcon('sources')}Investor relations</button>`:''}</div>${groups.map(([group,label,id,items])=>`<div id="${id}-menu" class="ex-nav-menu" role="menu" aria-label="${label}" hidden>${items.map(([value,label],i)=>`<button type="button" role="menuitemradio" aria-checked="${i===0}" data-ex-choice="${value}" data-ex-parent="${id}" data-ex-section="${group}" tabindex="-1"><span>${label}</span><span class="ex-menu-check" aria-hidden="true">✓</span></button>`).join('')}</div>`).join('')}<button type="button" class="ex-nav-more" aria-label="Scroll to more research sections" hidden>»</button></nav>`;
}
function methods(data){const v=data.valuation;return `<section class="ex-section" id="intrinsic"><div class="ex-heading"><div><h2>Intrinsic value</h2></div><label>Valuation method<select id="ex-method">${v.methods.length?v.methods.map(m=>`<option value="${esc(m.id)}">${esc(m.label)}${m.id===v.default?' · Default':''}</option>`).join(''):'<option>No supported method</option>'}</select></label></div><div id="ex-value"></div><details><summary>Valuation evidence & assumptions</summary><div id="ex-valuation-evidence"></div><div id="ex-method-editor"></div>${!v.methods.length?'<button class="cr-link" data-open-research="Scenario lab">Explore available scenario tools ↗</button>':''}<div id="ex-scenario-host"></div></details></section>`;}
export function renderCompanyResearch(c,data){return `<div class="ex-content">${researchNavigation(c)}<div id="ex-summary">
 <section class="ex-section" id="market"><div class="ex-heading"><div><h2>${c.symbol==='HDFCBANK'?'HDFC Bank · market & earnings':'Market & earnings'}</h2><p class="bank-chart-intro">${c.symbol==='HDFCBANK'?'Read the market alongside the bank’s reported financial history.':''}</p></div><div class="ex-controls">${c.symbol==='HDFCBANK'?`<label>Financial overlay<select id="bank-chart-metric"><option value="eps">Earnings per share</option><option value="nii">Net interest income</option><option value="pat">Net profit</option><option value="assets">Total assets</option><option value="none">None</option></select></label>`:''}<label>Chart<select id="ex-market"><option value="pe">P/E history</option><option value="price">Price history</option></select></label><label>Range<select id="ex-range"><option value="365">1 year</option><option value="30">1 month</option><option value="91">3 months</option><option value="182">6 months</option><option value="0">All history</option></select></label></div></div><div id="ex-market-chart"></div></section>
 ${methods(data)}${c.symbol==='HDFCBANK'?bankMonitor(c,data):''}<section class="ex-section" id="related"><div class="ex-heading"><div><span class="cr-eyebrow">SAME BUSINESS TYPE</span><h2>Related companies</h2></div></div><div class="ex-peers">${data.peers.map(p=>{const comparable=Number.isFinite(p.value)&&p.referencePrice>0;return `<a class="ex-peer" href="/companies/${encodeURIComponent(p.symbol)}"><span>${esc(p.symbol)} ↗</span><h3>${esc(p.name)}</h3><strong class="${comparable?(p.value>p.referencePrice?'ex-positive':'ex-negative'):''}">${comparable?(p.value>p.referencePrice?'Undervalued':p.value<p.referencePrice?'Overvalued':'At model value'):'Valuation unavailable'}</strong><p>Model ${money(p.value)} · reference ${money(p.referencePrice)}</p><small>${esc(p.method||'Model inputs not captured')} · ${esc(p.valuationPeriod)}</small></a>`;}).join('')||empty('No related companies captured.')}</div><p class="ex-note">Labels compare each company’s default illustrative value with its own dated model reference price. Dates and methods may differ; these are not current trading signals.</p></section>
 ${c.symbol==='HDFCBANK'?bankOverview(c,data):`<section class="ex-section"><h2>Business summary</h2><p>${esc(c.intro)}</p><div class="cr-thesis">${[['Strengths',c.strengths],['Risks',c.risks]].map(([name,items])=>`<div><h3>${name}</h3>${items.map(i=>`<h4>${esc(i.title)}</h4><p>${esc(i.detail)}</p>`).join('')||'<p>No structured notes captured.</p>'}</div>`).join('')}</div></section>`}</div>
 <section class="ex-section" id="ex-detail" aria-live="polite" hidden></section></div>`;}

function statement(c,kind,frequency,view='values'){
 let {blocks,sections}=statementData(c,kind,frequency);
 const presentation=c.symbol==='HDFCBANK'?blocks.map(b=>presentBankStatement(b,view,kind)):blocks;
 const viewNote=presentation[0]?.note||'';
 const notes=sections.map(s=>(s.html||'').replace(/<table[\s\S]*?<\/table>/g,'')).join('');
 return `<h3>${kind==='income'?'Income statement':kind==='balance'?'Balance sheet':'Cash flow statement'} · ${frequency==='annual'?'Annual':'Quarterly'}</h3><p class="ex-note">${esc(c.basis)} · original filed units and labels. ${kind!=='income'&&frequency==='quarterly'?'Only captured quarterly reporting dates are included; half-year statements are not substituted.':''}</p>${viewNote?`<p class="bank-caption">${esc(viewNote)}</p>`:''}${blocks.length?presentation.map(t=>table(t.headers,t.rows)).join(''):empty('This statement and reporting frequency are not captured.')}${notes?`<details><summary>Statement definitions & source notes</summary><div class="research-copy">${notes}</div></details>`:''}`;
}
function peerRatios(c,peers,type,measure){
 const own=ratioSeries(c,type).find(m=>m.name===measure);if(!own)return '';
 const period=own.labels.at(-1);
 const rows=[c,...peers].map(p=>{
  const same=p.symbol===c.symbol||(p.basis===c.basis&&['Standalone','Consolidated'].includes(c.basis));
  const m=same?ratioSeries({...p,family:c.family,financialMetrics:c.financialMetrics},type).find(m=>m.name===measure):null;
  const i=m?.labels.indexOf(period);
  return {company:p,value:m&&i>=0?m.values[i]:null,context:same?'Not captured':'Accounting basis differs or is unverified'};
 });
 const scale=Math.max(1,...rows.map(r=>Math.abs(r.value??0)));
 return `<h3>Peer comparison · ${esc(period)}</h3><p class="ex-note">Same business type, annual period, metric definition and verified accounting basis. Bars show magnitude; signs remain in the values.</p><div class="ex-peer-bars">${rows.map(({company:p,value,context})=>`<a href="/companies/${encodeURIComponent(p.symbol)}" class="ex-peer-bar ${p.symbol===c.symbol?'ex-peer-current':''}"><span>${esc(p.name)} ↗</span><span class="ex-bar-track"><i style="width:${Number.isFinite(value)?Math.abs(value)/scale*100:0}%" class="${value<0?'ex-bar-negative':''}"></i></span><strong>${Number.isFinite(value)?fmt(value)+' '+esc(own.unit):esc(context)}</strong></a>`).join('')}</div>`;
}
export function mountCompanyResearch(root,c,data){
 const $=s=>root.querySelector(s);let tab='overview',statementKind='income',frequency='annual',statementView='values',ratioIndex=0,valuationRequest=0;
 const customValues=new Map();
 function market(){
  const mode=$('#ex-market').value,range=Number($('#ex-range').value);
  const {labels,values}=marketSeries(c,mode,range);
  const measure=bankMeasures.find(m=>m.key===root.querySelector('#bank-chart-metric')?.value),points=c.symbol==='HDFCBANK'?bankTimeline(c):[];
  const overlay=mode==='price'&&measure?{labels:points.map(p=>p.period),values:measureValues(points,measure),unit:measure.unit}:null;
  const readings=`<div class="ex-market-readings"><div><span>${mode==='price'?'Price':'P/E · annual EPS proxy'}</span><strong data-market-readout>${mode==='price'?money(values.at(-1)):fmt(values.at(-1))+' ×'}</strong><small data-market-date>${esc(labels.at(-1)||'No saved sessions')}</small></div>${measure&&mode==='price'?`<div><span>${esc(measure.label)}</span><strong data-bank-overlay-readout>${esc(measure.unit==='₹ crore'?money(overlay.values.at(-1))+' cr':money(overlay.values.at(-1)))}</strong><small data-bank-overlay-period>${esc(points.at(-1)?.label||'')} · saved annual figure</small></div>`:''}</div>`;
  $('#ex-market-chart').innerHTML=readings+chart(labels,values,mode==='price'?'₹':'×',mode==='price'?'Closing price':'P/E · annual earnings proxy',{overlay})+(mode==='pe'?'<p class="ex-note">Price ÷ most recent annual EPS, using a seven-month reporting lag. This is an annual earnings proxy, not reported point-in-time trailing P/E. Filing publication dates, TTM EPS and consistent corporate-action adjustments are needed for exact historical P/E. Loss-making or missing periods are left blank.</p>':`<p class="ex-note">Saved NSE closing prices; historical snapshot, not a live quote.${overlay?' Bars: '+esc(measure.label)+' · '+esc(measure.unit)+' on a separate normalized scale; periods refer to fiscal year ends, not filing publication dates.':''}</p>`);
 }
 function value(){
  valuationRequest++;
  const v=data.valuation,m=v.methods.find(m=>m.id===$('#ex-method').value),custom=m&&customValues.get(m.id);
  const cases=custom?.cases||m?.cases,base=cases?.find(k=>k.label==='Base')?.value;
  const price=m?.id!=='multiple'?v.price:null;
  $('#ex-value').innerHTML=m?`<div class="ex-value-summary"><div><span class="cr-eyebrow">${custom?'YOUR SCENARIO':'DEFAULT BASE CASE'}</span><strong>${money(base)}</strong><span>${esc(m.label)} · per share</span></div>${base>0&&price>0?`<div><span>Model reference price</span><b>${money(price)}</b><span>${Math.abs((price/base-1)*100).toFixed(1)}% ${base>=price?'below':'above'} model value on reference basis</span></div>`:''}</div><p class="ex-note">${esc(m.period)} · ${esc(m.note)}</p><div class="ex-cases">${cases.map(k=>`<article><span>${esc(k.label)}</span><strong>${money(k.value)}</strong><p>${esc(k.thesis)}</p></article>`).join('')}</div>`:empty(v.reason);
  $('#ex-valuation-evidence').innerHTML=sec(c,'Valuation')?.html||empty('No additional valuation evidence captured.');
  $('#ex-method-editor').innerHTML=m?`<h3>Explore ${esc(m.label)} assumptions</h3><p class="ex-note">Changes apply to this method and recalculate all three cases. The saved model and other companies remain unchanged.</p><form id="ex-valuation-form"><div class="fields-grid">${m.fields.map(f=>`<label>${esc(f.label)} (${esc(f.unit)})<input type="number" name="${esc(f.key)}" min="${f.min}" max="${f.max}" step="${f.step}" value="${custom?.inputs[f.key]??f.base}" required></label>`).join('')}</div><div class="ex-controls"><button type="submit">Recalculate cases</button><button type="button" data-reset-valuation>Reset this method</button></div><p id="ex-valuation-status" role="status"></p></form>`:'';
 }
 root.addEventListener('submit',async event=>{
  if(event.target.id!=='ex-valuation-form')return;
  event.preventDefault();const form=event.target,method=$('#ex-method').value,request=++valuationRequest;
  const assumptions=Object.fromEntries([...new FormData(form)].map(([k,v])=>[k,Number(v)]));
  const status=$('#ex-valuation-status'),submit=form.querySelector('[type=submit]');submit.disabled=true;status.textContent='Calculating cases…';
  try{
   const response=await fetch('/api/research/valuation/'+encodeURIComponent(c.symbol),{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({method,assumptions})});
   const result=await response.json();if(!response.ok)throw new Error(result.error||'Unable to calculate these assumptions.');
   if(request!==valuationRequest||!form.isConnected)return;
   customValues.set(method,result);value();$('#ex-valuation-status').textContent='Your bear, base and bull cases are updated.';
  }catch(error){if(request===valuationRequest&&form.isConnected){status.textContent=error.message+' The displayed cases retain their previous assumptions.';submit.disabled=false;}}
 });
 root.addEventListener('click',event=>{if(event.target.closest('[data-reset-valuation]')){customValues.delete($('#ex-method').value);value();$('#ex-valuation-status').textContent='Saved method assumptions restored.';}});
 function fundamentals(){const type=$('#ex-fundamentals').value;
  if(type==='statements')return `<h2>Financial statements</h2><div class="ex-controls"><label>Statement<select id="ex-statement"><option value="income">Income statement</option><option value="balance">Balance sheet</option><option value="cash">Cash flow</option></select></label><label>Reporting frequency<select id="ex-frequency"><option value="annual">Annually</option><option value="quarterly">Quarterly</option></select></label>${c.symbol==='HDFCBANK'?'<label>Presentation<select id="ex-statement-view"><option value="values">Values</option><option value="growth">Growth</option><option value="common">Common size</option></select></label>':''}</div><div id="ex-statements">${statement(c,statementKind,frequency,statementView)}</div>`;
  if(c.symbol==='HDFCBANK'){
   const score=profitabilityScore(c);
   return `<h2>${type==='profitability'?'Profitability summary':'Solvency & funding'}</h2>${type==='profitability'?`<div class="bank-score-summary"><div><h3>Profitable through the captured years</h3><p>Positive net profit in ${score.periods} captured annual periods. The consistency score is the percentage of those periods with positive PAT; it is not the reference website’s proprietary quality rating.</p></div><strong><span data-bank-count="profit-score">${score.score??'—'}</span><small>/100</small></strong></div>`:''}${bankRatios(c,type,chart)}<h3>Peer comparison</h3>${bankPeerTable(c,data.peers,type)}`;
  }
  const series=ratioSeries(c,type);ratioIndex=Math.min(ratioIndex,Math.max(0,series.length-1));const m=series[ratioIndex];
  const profitYears=Object.values(c.annual).map(r=>numeric(Object.entries(r).find(([k])=>/^(net profit|profit after tax|PAT)$/i.test(k))?.[1])).filter(Number.isFinite);
  return `<h2>${type==='profitability'?'Profitability':'Solvency ratios'}</h2>${type==='profitability'?`<div class="ex-score"><strong data-motion-count="profit-score">${profitYears.length?Math.round(profitYears.filter(v=>v>0).length/profitYears.length*100)+'/100':'Not available'}</strong><span>Profitability consistency score</span><p class="ex-note">Share of captured annual periods with positive net profit (${profitYears.length} periods). This measures consistency, not investment quality.</p></div>`:''}<label>Ratio<select id="ex-ratio">${series.map((m,i)=>`<option value="${i}" ${i===ratioIndex?'selected':''}>${esc(m.name)}</option>`).join('')||'<option>No captured ratios</option>'}</select></label>${m?chart(m.labels,m.values,m.unit,m.name)+`<p class="ex-note">${esc(m.note)}</p>`+peerRatios(c,data.peers,type,m.name):empty('No comparable ratio history captured. Missing capital, margin or NIM figures are not inferred.')}`;
 }
 function forward(){const kind=$('#ex-forecast').value;
  const records=data.forward;
  if(kind==='estimates')return `<h2>Financial estimates</h2><div class="ex-controls"><label>Reporting frequency<select id="ex-est-frequency"><option value="annual">Annually</option><option value="quarterly">Quarterly</option></select></label></div><div id="ex-estimates"></div>`;
  const targets=records.filter(e=>Number.isFinite(e.valuation?.target));
  return `<h2>Analyst price targets</h2><p class="ex-note">Dated publisher opinions. Averages use only records with the same captured target horizon and basis; historical editions from the same publisher are not counted twice.</p>${targets.length?`<label>Target horizon / basis<select id="ex-target-group">${[...new Set(targets.map(e=>e.valuation.basis+' · '+e.basis))].map(b=>{const entry=targets.find(e=>e.valuation.basis+' · '+e.basis===b);return `<option value="${esc(b)}">${esc(c.symbol==='HDFCBANK'?entry.sourceInfo.publisher+' · '+entry.sourceInfo.date:b)}</option>`;}).join('')}</select></label><div id="ex-targets"></div>`:empty('No verified analyst price target captured for this company.')}`;
 }
 function estimates(){const freq=$('#ex-est-frequency').value;const entries=data.forward.map(e=>({...e,metrics:(e.metrics||[]).map(m=>({...m,values:Object.fromEntries(Object.entries(m.values).filter(([p])=>freq==='quarterly'?/Q[1-4]/i.test(p):!/[QH][1-4]/i.test(p)))})).filter(m=>Object.keys(m.values).length)})).filter(e=>e.metrics.length);
 $('#ex-estimates').innerHTML=entries.length?entries.map(e=>{const periods=[...new Set(e.metrics.flatMap(m=>Object.keys(m.values)))];
 const requested=[['Revenue',/revenue|sales/i],['Gross profit',/gross profit/i],['Operating income',/operating (income|profit)|EBIT(?!DA)/i],['EBITDA',/EBITDA/i],['Net income',/net (income|profit)|PAT|profit after tax/i]];
 const missing=requested.filter(([,pattern])=>!e.metrics.some(m=>pattern.test(m.name))).map(([name])=>[name,...periods.map(()=>c.family==='Banks'&&['Gross profit','EBITDA'].includes(name)?'Not applicable':'Not published')]);
 return `<article class="ex-estimate"><h3>${esc(e.sourceInfo.publisher)} · ${esc(e.sourceInfo.date)}</h3><p>${esc(e.basis)} · ${esc(e.kind)}</p>${table(['Metric',...periods],[...e.metrics.map(m=>[m.name+' ('+m.unit+')',...periods.map(p=>m.values[p]??'Not published')]),...missing])}<a href="${esc(e.sourceInfo.url)}" target="_blank" rel="noopener">Original report ↗</a></article>`;}).join(''):empty('No published '+freq+' estimates captured. Annual forecasts are not divided into invented quarterly results.');
 }
 function targets(){let entries=data.forward.filter(e=>e.valuation?.basis+' · '+e.basis===$('#ex-target-group').value&&Number.isFinite(e.valuation?.target)).sort((a,b)=>b.sourceInfo.date.localeCompare(a.sourceInfo.date));const seen=new Set();entries=entries.filter(e=>{if(seen.has(e.sourceInfo.publisher))return false;seen.add(e.sourceInfo.publisher);return true;});const vals=entries.map(e=>e.valuation.target),avg=vals.reduce((a,b)=>a+b,0)/vals.length;
 $('#ex-targets').innerHTML=(c.symbol==='HDFCBANK'?targetProjection(c,entries):chart(['Low','Average','High'],[Math.min(...vals),avg,Math.max(...vals)],'₹',`${vals.length} captured analyst${vals.length===1?'':'s'} · target range`))+entries.map(e=>`<p><a href="${esc(e.sourceInfo.url)}" target="_blank" rel="noopener">${esc(e.sourceInfo.publisher)} ↗</a> · ${esc(e.sourceInfo.date)} · ${money(e.valuation.target)}</p>`).join('')+`<p class="ex-note">${vals.length===1?'One analyst: low, average and high are identical. ':''}Captured reports only; not a live market consensus. Per-share corporate-action bases follow each original report.</p>`;
 }
 function detail(){const host=$('#ex-detail');$('#ex-summary').hidden=tab!=='overview';host.hidden=tab==='overview';host.innerHTML=tab==='fundamentals'?fundamentals():tab==='forecast'?forward():tab==='sources'?`<h2>Sources</h2>${sec(c,'Sources')?.html||empty('Source details are included in the available reports.')}`:`<h2>Business overview</h2><p>${esc(c.intro)}</p><div class="cr-thesis">${[['Strengths',c.strengths],['Risks',c.risks]].map(([name,items])=>`<div><h3>${name}</h3>${items.map(i=>`<h4>${esc(i.title)}</h4><p>${esc(i.detail)}</p>`).join('')}</div>`).join('')}</div>`;
 root.querySelectorAll('[data-ex-tab], [data-ex-group]').forEach(b=>b.setAttribute('aria-pressed',String((b.dataset.exTab||b.dataset.exGroup)===tab)));
 if($('#ex-statement')){$('#ex-statement').value=statementKind;$('#ex-frequency').value=frequency;if($('#ex-statement-view'))$('#ex-statement-view').value=statementView;}
 if($('#ex-estimates'))estimates();if($('#ex-targets'))targets();}
 const navigation=$('.ex-filter'),track=$('.ex-filter-track');
 function closeMenus(focus=false){navigation.querySelectorAll('[data-ex-group]').forEach(button=>{if(button.getAttribute('aria-expanded')==='true'&&focus)button.focus();button.setAttribute('aria-expanded','false');$('#'+button.getAttribute('aria-controls')).hidden=true;});}
 function openMenu(button,focus=false){
  const open=button.getAttribute('aria-expanded')==='true';closeMenus();if(open&&!focus)return;
  const menu=$('#'+button.getAttribute('aria-controls')),navBox=navigation.getBoundingClientRect(),box=button.getBoundingClientRect();
  menu.style.left=Math.max(4,Math.min(box.left-navBox.left,navBox.width-264))+'px';menu.hidden=false;button.setAttribute('aria-expanded','true');
  if(focus)(menu.querySelector('[aria-checked="true"]')||menu.querySelector('button')).focus();
 }
 function overflow(){const more=$('.ex-nav-more'),has=track.scrollWidth>track.clientWidth+2;more.hidden=!has;navigation.dataset.overflow=String(has);}
 new ResizeObserver(()=>{closeMenus();overflow();}).observe(track);
 $('.ex-nav-more').onclick=()=>{track.scrollBy({left:track.scrollLeft+track.clientWidth>=track.scrollWidth-8?-track.scrollWidth:220,behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'instant':'smooth'});};
 track.addEventListener('scroll',()=>{
  const button=navigation.querySelector('[aria-expanded="true"]');if(!button)return;
  const navBox=navigation.getBoundingClientRect(),box=button.getBoundingClientRect();
  $('#'+button.getAttribute('aria-controls')).style.left=Math.max(4,Math.min(box.left-navBox.left,navBox.width-264))+'px';
 },{passive:true});
 document.addEventListener('pointerdown',event=>{if(!navigation.contains(event.target))closeMenus();});
 navigation.addEventListener('focusout',event=>{if(event.relatedTarget&&!navigation.contains(event.relatedTarget))closeMenus();});
 navigation.addEventListener('keydown',event=>{
  const trigger=event.target.closest('[data-ex-group]'),menu=event.target.closest('[role=menu]');
  if(event.key==='Escape'){event.preventDefault();closeMenus(true);}
  if(trigger&&['ArrowDown','ArrowUp'].includes(event.key)){event.preventDefault();openMenu(trigger,true);}
  if(menu&&['ArrowDown','ArrowUp','Home','End'].includes(event.key)){
   event.preventDefault();const items=[...menu.querySelectorAll('button')],index=items.indexOf(document.activeElement);
   items[event.key==='Home'?0:event.key==='End'?items.length-1:(index+(event.key==='ArrowDown'?1:-1)+items.length)%items.length].focus();
  }
 });
 root.addEventListener('click',event=>{
  const group=event.target.closest('[data-ex-group]');if(group){openMenu(group);return;}
  const choice=event.target.closest('[data-ex-choice]');
  if(choice){const trigger=$('#'+choice.dataset.exParent);trigger.value=choice.dataset.exChoice;tab=choice.dataset.exSection;ratioIndex=0;
   choice.parentElement.querySelectorAll('[role=menuitemradio]').forEach(item=>item.setAttribute('aria-checked',String(item===choice)));
   closeMenus();trigger.focus({preventScroll:true});detail();return;
  }
  const bankSection=event.target.closest('[data-bank-open]');if(bankSection){closeMenus();tab='overview';detail();root.querySelector('#'+bankSection.dataset.bankOpen)?.scrollIntoView({block:'start',behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'instant':'smooth'});return;}
  const jump=event.target.closest('[data-bank-jump]');if(jump){
   const choice=jump.dataset.bankJump;
   if(choice==='sources'){tab='sources';detail();}
   else{const id=choice==='targets'?'ex-forecast':'ex-fundamentals';const item=root.querySelector(`[data-ex-parent="${id}"][data-ex-choice="${choice}"]`);item?.click();}
   navigation.scrollIntoView({block:'start',behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'instant':'smooth'});return;
  }
  const button=event.target.closest('[data-ex-tab]');if(button){closeMenus();tab=button.dataset.exTab;detail();}
 });
 root.addEventListener('change',e=>{const id=e.target.id;if(['ex-market','ex-range','bank-chart-metric'].includes(id)){if(id==='bank-chart-metric')$('#ex-market').value='price';market();}if(id==='ex-method')value();if(id==='ex-fundamentals'){tab='fundamentals';ratioIndex=0;detail();}if(id==='ex-forecast'){tab='forecast';detail();}if(id==='ex-ratio'){ratioIndex=Number(e.target.value);detail();}if(['ex-statement','ex-frequency','ex-statement-view'].includes(id)){statementKind=$('#ex-statement').value;frequency=$('#ex-frequency').value;statementView=$('#ex-statement-view')?.value||'values';$('#ex-statements').innerHTML=statement(c,statementKind,frequency,statementView);}if(id==='ex-est-frequency')estimates();if(id==='ex-target-group')targets();});
 function readPoint(el,index){const parent=el.closest('[data-series]');if(!parent)return;const s=JSON.parse(parent.dataset.series);parent.querySelector('[data-chart-period]').textContent=s.labels[index];const reading=parent.querySelector('[data-chart-value]');if(root.researchMotion)root.researchMotion.count(reading,fmt(s.values[index]),reading.textContent,130);else reading.textContent=fmt(s.values[index]);const cursor=parent.querySelector('[data-chart-cursor]');if(cursor){const x=65+index*610/Math.max(1,s.labels.length-1);cursor.setAttribute('x1',0);cursor.setAttribute('x2',0);cursor.style.transform=`translateX(${x}px)`;}
 if(parent.closest('#ex-market-chart')){
  const price=root.querySelector('[data-market-readout]'),text=$('#ex-market').value==='price'?money(s.values[index]):fmt(s.values[index])+' ×';
  if(root.researchMotion)root.researchMotion.count(price,text,price.textContent,130);else price.textContent=text;
  root.querySelector('[data-market-date]').textContent=s.labels[index];
  const metric=bankMeasures.find(m=>m.key===$('#bank-chart-metric')?.value),annual=bankTimeline(c).filter(p=>Date.UTC(Number(p.period.slice(0,4)),Number(p.period.slice(-2)),0)<=Date.parse(s.labels[index])).at(-1);
  const value=root.querySelector('[data-bank-overlay-readout]');if(value&&metric){const n=annual?measureValues([annual],metric)[0]:null,txt=money(n)+(metric.unit==='₹ crore'&&Number.isFinite(n)?' cr':'');if(root.researchMotion)root.researchMotion.count(value,txt,value.textContent,150);else value.textContent=txt;root.querySelector('[data-bank-overlay-period]').textContent=annual?annual.label+' · saved annual figure':'No annual figure before this date';}
 }
 parent.querySelectorAll('circle').forEach(c=>c.classList.toggle('ex-active',Number(c.dataset.point)===index));}
 root.addEventListener('input',e=>{if(e.target.matches('.ex-scrub input'))readPoint(e.target,Number(e.target.value));});
 root.addEventListener('focusin',e=>{if(e.target.matches('[data-point]'))readPoint(e.target,Number(e.target.dataset.point));});
 root.addEventListener('pointermove',event=>{
  const svg=event.target.closest('[data-chart-surface]');if(!svg)return;
  const parent=svg.closest('[data-series]'),series=JSON.parse(parent.dataset.series),box=svg.getBoundingClientRect();
  const x=(event.clientX-box.left)/box.width*740;
  const index=Math.max(0,Math.min(series.labels.length-1,Math.round((x-65)/610*(series.labels.length-1))));
  readPoint(svg,index);parent.querySelector('input[type=range]').value=index;
 });
 root.addEventListener('pointerover',e=>{if(e.target.matches('[data-point]'))readPoint(e.target,Number(e.target.dataset.point));});
 if(c.symbol==='HDFCBANK')$('#ex-market').value='price';
 market();value();detail();
 if(c.symbol==='HDFCBANK')mountBankResearch(root,c,data);
 mountResearchMotion(root);
}
