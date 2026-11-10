import {numeric, tables, periodEnd} from './explorer-financials.js';

export const escape = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const format = value => Number.isFinite(value) ? value.toLocaleString('en-IN',{maximumFractionDigits:2}) : 'Not captured';
const money = value => Number.isFinite(value) ? '₹'+format(value) : 'Not captured';
const compact = value => !Number.isFinite(value)?'—':Math.abs(value)>=100000?'₹'+format(value/100000)+' lakh cr':money(value)+' cr';
const section = (c,name) => c.sections.find(s=>s.name===name);
const read = (row,pattern) => numeric(Object.entries(row||{}).find(([key])=>pattern.test(key))?.[1]);
export function bankTimeline(c,frequency='annual') {
 const points = new Map();
 for(const name of [frequency==='annual'?'Annual':'Quarterly','Ratios']) {
  for(const table of tables(section(c,name)?.markdown||'')) {
   const columns=table[0].map((label,i)=>({label,i,period:periodEnd(label)})).filter(col=>col.period&&(frequency==='annual'?!/^Q/.test(col.label):/^Q/.test(col.label)));
   for(const col of columns) {
    const point=points.get(col.period)||{label:col.label,period:col.period,row:{}};
    for(const row of table.slice(1))if(row[col.i]!==undefined)point.row[row[0]]=row[col.i];
    points.set(col.period,point);
   }
  }
 }
 return [...points.values()].sort((a,b)=>a.period.localeCompare(b.period));
}
export const bankMeasures = [
 {key:'nii',label:'Net interest income',pattern:/^Net interest income$/i,unit:'₹ crore'},
 {key:'other',label:'Non-interest income',pattern:/^Other income$/i,unit:'₹ crore'},
 {key:'pat',label:'Net profit',pattern:/^Profit after tax$/i,unit:'₹ crore'},
 {key:'eps',label:'Earnings per share',pattern:/^EPS/i,unit:'₹ per share'},
 {key:'assets',label:'Total assets',pattern:/^Total assets$/i,unit:'₹ crore'},
 {key:'equity',label:'Net worth',pattern:/^Net worth$/i,unit:'₹ crore'},
 {key:'deposits',label:'Deposits',pattern:/^Deposits$/i,unit:'₹ crore'},
 {key:'advances',label:'Net advances',pattern:/^(Net advances|Advances \(net\))$/i,unit:'₹ crore'},
];
export function measureValues(points,measure) {return points.map(point=>read(point.row,measure.pattern));}
export function bankRatioValues(points,key) {
 return points.map(({row})=>{
  const get=pattern=>read(row,pattern), assets=get(/^Total assets$/i),equity=get(/^Net worth$/i),loans=get(/^(Net advances|Advances \(net\))$/i),deposits=get(/^Deposits$/i);
  const nii=get(/^Net interest income$/i),other=get(/^Other income$/i),pat=get(/^Profit after tax$/i);
  if(key==='funding')return loans!==null&&deposits>0?loans/deposits:null;
  if(key==='liabilities')return assets>0&&equity!==null&&assets>=equity?(assets-equity)/assets*100:null;
  if(key==='margin')return pat!==null&&nii!==null&&other!==null&&nii+other>0?pat/(nii+other)*100:null;
  return get({nim:/^NIM.*reported/i,nimComputed:/^NIM \(NII/i,roe:/^ROE$/i,roa:/^ROA$/i,tier1:/^Tier.?1.*ratio/i,capital:/^Total capital.*ratio/i}[key]||/^$/);
 });
}
export function balanceParts(point) {
 const assets=read(point?.row,/^Total assets$/i),equity=read(point?.row,/^Net worth$/i);
 return assets>0&&equity!==null&&equity>=0&&equity<=assets?{assets,equity,liabilities:assets-equity}:null;
}
export function profileFacts(c) {
 return Object.fromEntries(tables(section(c,'Profile and quote')?.markdown||'').flatMap(t=>t.slice(1).map(row=>[row[0],row[1]])));
}
export function profitabilityScore(c) {
 const values=bankTimeline(c).map(p=>read(p.row,/^Profit after tax$/i)).filter(Number.isFinite);
 return {score:values.length?Math.round(values.filter(v=>v>0).length/values.length*100):null,periods:values.length};
}
function miniChart(labels,values,unit,kind='bar') {
 const valid=values.filter(Number.isFinite);if(!valid.length)return '<p class="bank-unavailable">History not captured.</p>';
 const low=Math.min(0,...valid),high=Math.max(0,...valid),span=high-low||1;
 const x=i=>14+i*272/Math.max(1,labels.length-1),y=v=>76-(v-low)/span*58;
 const marks=values.map((v,i)=>v===null?'':kind==='bar'?`<rect x="${x(i)-6}" y="${Math.min(y(v),y(0))}" width="12" height="${Math.max(1,Math.abs(y(v)-y(0)))}" rx="2"><title>${escape(labels[i])}: ${format(v)} ${escape(unit)}</title></rect>`:`<line x1="${x(i)}" x2="${x(i)}" y1="${y(0)}" y2="${y(v)}"/><circle cx="${x(i)}" cy="${y(v)}" r="2.5"><title>${escape(labels[i])}: ${format(v)} ${escape(unit)}</title></circle>`).join('');
 return `<svg class="bank-mini-chart" viewBox="0 0 300 94" role="img" aria-label="${escape(labels.map((l,i)=>l+': '+format(values[i])).join('; '))}">${marks}<text x="8" y="92">${escape(labels[0])}</text><text x="292" y="92" text-anchor="end">${escape(labels.at(-1))}</text></svg>`;
}
export function bankFinancialCards(c,frequency='annual') {
 const points=bankTimeline(c,frequency),labels=points.map(p=>p.label);
 return `<div class="bank-metric-grid">${bankMeasures.slice(0,4).map(m=>{
  const values=measureValues(points,m),latest=values.at(-1),prior=values.at(-2),growth=Number.isFinite(latest)&&prior>0?(latest/prior-1)*100:null;
  return `<article class="bank-metric"><div class="bank-metric-top"><strong data-bank-count="financial-${m.key}">${m.unit==='₹ crore'?compact(latest):money(latest)}</strong>${growth===null?'':`<span class="bank-change ${growth<0?'negative':''}">${growth>=0?'+':''}${format(growth)}%</span>`}</div><h3>${m.label}</h3>${miniChart(labels,values,m.unit)}<span class="bank-caption">${escape(labels.at(-1))} · ${frequency==='annual'?'vs prior annual period':'vs prior quarter'}</span></article>`;
 }).join('')}</div>`;
}
export function bankBalance(c,index=-1) {
 const points=bankTimeline(c),point=points.at(index),parts=balanceParts(point);
 if(!parts)return '<p class="bank-unavailable">A reconciled balance-sheet decomposition is not captured.</p>';
 const equity=parts.equity/parts.assets*100;
 return `<div class="bank-balance-stats"><div><span>Total assets</span><strong data-bank-count="balance-assets">${compact(parts.assets)}</strong></div><div><span>Liabilities</span><strong data-bank-count="balance-liabilities">${compact(parts.liabilities)}</strong></div><div><span>Net worth</span><strong data-bank-count="balance-equity">${compact(parts.equity)}</strong></div></div><div class="bank-balance-track" role="img" aria-label="Liabilities ${format(100-equity)} percent and equity ${format(equity)} percent of assets"><span style="flex:${100-equity}">Liabilities ${format(100-equity)}%</span><span style="flex:${equity}" class="bank-equity">${format(equity)}%</span></div><p class="bank-caption">${escape(point.label)} · standalone · liabilities = total assets − net worth. Deposits form part of bank liabilities.</p>`;
}
export function bankRatios(c,type,chart) {
 const points=bankTimeline(c),labels=points.map(p=>p.label);
 const measures=type==='profitability'?[['nim','Net interest margin','%'],['margin','Net banking margin','%'],['roe','Return on equity','%'],['roa','Return on assets','%']]:[['funding','Net advances / deposits','×'],['liabilities','Liabilities / assets','%'],['tier1','Tier-1 capital','%'],['capital','Total capital ratio','%']];
 return `<div class="bank-ratio-grid">${measures.map(([key,label,unit])=>{const values=bankRatioValues(points,key);return `<article class="bank-metric bank-ratio"><header><h3>${label}</h3><strong data-bank-count="efficiency-${key}">${format(values.at(-1))}${values.at(-1)===null?'':unit}</strong></header>${chart(labels,values,unit,label)}</article>`;}).join('')}</div><p class="bank-caption">Net banking margin = PAT / (net interest income + other income). Reported NIM retains the bank’s original denominator; it is separate from computed NIM. Ratios share the standalone annual period.</p>`;
}
export function bankPeerTable(c,peers,type='overview') {
 const ownPoints=bankTimeline(c),period=ownPoints.at(-1)?.period;
 const all=[c,...peers],rows=all.map(p=>{
  const current=p.symbol===c.symbol,point=current?ownPoints.at(-1):{row:{...p.annual[period],...p.ratios[period]}};
  const same=current||(p.basis===c.basis&&p.basis==='Standalone');
  let values;
  if(type==='profitability')values=[same?bankRatioValues([point],'nimComputed')[0]:null,same?bankRatioValues([point],'roe')[0]:null,same?bankRatioValues([point],'roa')[0]:null];
  else if(type==='solvency')values=[same?bankRatioValues([point],'funding')[0]:null,same?bankRatioValues([point],'tier1')[0]:null,same?bankRatioValues([point],'capital')[0]:null];
  else values=[p.value,p.referencePrice,same?bankRatioValues([point],'roe')[0]:null];
  return `<tr><th scope="row"><a href="/companies/${encodeURIComponent(p.symbol)}"><b>${escape(p.name)}</b><small>NSE: ${escape(p.symbol)}</small></a></th>${values.map((v,i)=>`<td>${type==='overview'&&i<2?money(v):format(v)}</td>`).join('')}<td>${type==='overview'&&Number.isFinite(p.value)&&p.referencePrice>0?`<span class="bank-pill ${p.value>p.referencePrice?'good':'caution'}">${p.value>p.referencePrice?'Undervalued':'Overvalued'}</span>`:same?'Standalone':'Scope unverified'}</td></tr>`;
 });
 const cols=type==='profitability'?['NIM / avg assets %','ROE %','ROA %']:type==='solvency'?['Advances / deposits ×','Tier-1 %','Capital %']:['Model value','Model reference','ROE %'];
 return `<div class="table-wrap" tabindex="0" role="region" aria-label="Bank peer comparison"><table class="bank-peer-table"><thead><tr><th scope="col">Company</th>${cols.map(n=>`<th scope="col">${n}</th>`).join('')}<th scope="col">${type==='overview'?'Model / scope':'Accounting scope'}</th></tr></thead><tbody>${rows.join('')}</tbody></table></div><p class="bank-caption">Ratios: ${escape(period||'annual period')} · matching standalone basis only. Peer NIM = NII / average total assets, separately from reported NIM above. Valuations use each company’s own dated model reference; unavailable fields stay blank.</p>`;
}
export function bankOverview(c,data) {
 const facts=profileFacts(c),score=profitabilityScore(c),annual=bankTimeline(c),latest=annual.at(-1),labels=annual.map(p=>p.label);
 const targets=data.forward.filter(e=>Number.isFinite(e.valuation?.target));
 const dividend=bankTimeline(c).map(p=>read(p.row,/^DPS/i));
 const loans=tables(section(c,'Loan mix')?.markdown||'')[1];
 const latestMix=loans?.slice(1).filter(r=>r[0]!=='Total AUM')||[];
 return `<div class="bank-health-strip"><article><h3>Company quality</h3><div class="bank-score-line"><strong><span data-bank-count="quality-score">${score.score??'—'}</span><small>/100</small></strong><span>Profitability consistency<br>${score.periods} captured annual periods</span></div><p>Tier-1 capital <b>${format(bankRatioValues([latest],'tier1')[0])}%</b></p><button data-bank-jump="profitability">Explore quality</button></article><article><h3>Analyst estimates</h3><strong>${targets.length?money(targets.at(-1).valuation.target):'Not captured'}</strong><p>${targets.length?'Dated publisher target · '+escape(targets.at(-1).sourceInfo.date):'No verified analyst target'}</p><button data-bank-jump="targets">Targets & estimates</button></article><article><h3>Shareholder returns</h3><strong>${escape(facts['Dividend yield']||'Not captured')}</strong><p>Dividend yield · saved quote basis</p><button data-bank-scroll="bank-returns">Dividend history</button></article><article><h3>Ownership & activity</h3><strong>${escape(facts['Promoter holding']==='none'?'No promoter group':facts['Promoter holding']||'Not captured')}</strong><p>Insider transactions are not captured in this snapshot.</p><button data-bank-scroll="bank-evidence">Review filing evidence</button></article></div>
 <section class="bank-theses"><div><h2>Bear thesis</h2>${c.risks.map(s=>`<details><summary>${escape(s.title)}</summary><p>${escape(s.detail)}</p></details>`).join('')||'<p>No structured bear thesis captured.</p>'}</div><div><h2>Bull thesis</h2>${c.strengths.map(s=>`<details><summary>${escape(s.title)}</summary><p>${escape(s.detail)}</p></details>`).join('')||'<p>No structured bull thesis captured.</p>'}</div></section>
 <section class="bank-section"><header class="bank-section-head"><div><h2>Financial performance</h2><p>The bank’s income engine, one reported period at a time.</p></div><div class="bank-segment" role="group" aria-label="Financial chart reporting period"><button data-bank-frequency="annual" aria-pressed="true">Annual</button><button data-bank-frequency="quarterly" aria-pressed="false">Quarterly</button></div></header><div data-bank-financials>${bankFinancialCards(c)}</div></section>
 <section class="bank-section"><header class="bank-section-head"><div><h2>Balance-sheet decomposition</h2><p>How the bank’s assets are funded.</p></div><label>Financial year<select data-bank-balance-year>${annual.map((p,i)=>`<option value="${i}" ${i===annual.length-1?'selected':''}>${escape(p.label)}</option>`).join('')}</select></label></header><div data-bank-balance>${bankBalance(c)}</div></section>
 <section class="bank-section"><header class="bank-section-head"><div><h2>Efficiency & returns</h2><p>Reported margins and returns on the same annual basis.</p></div><button data-bank-jump="profitability">Explore profitability</button></header><div class="bank-efficiency-grid">${[['nim','NIM'],['roe','ROE'],['roa','ROA']].map(([key,label])=>{const values=bankRatioValues(annual,key);return `<article class="bank-metric"><h3>${label}</h3><strong data-bank-count="efficiency-${key}">${format(values.at(-1))}%</strong>${miniChart(labels,values,'%', 'stem')}</article>`;}).join('')}</div></section>
 <section class="bank-section bank-business"><header class="bank-section-head"><h2>Understand the business</h2></header><p>${escape(c.intro)}</p><div class="bank-business-grid"><div><h3>Loan portfolio · latest captured AUM mix</h3>${latestMix.map((r,i)=>`<div class="bank-mix-row"><span>${escape(r[0])}</span><b>${escape(r.at(-1))}</b><div><i style="width:${Math.max(0,Math.min(100,numeric(r.at(-1))||0))}%;--mix-index:${i}"></i></div></div>`).join('')}<p class="bank-caption">Q2 FY27 · AUM includes loans sold down and differs from net advances.</p></div><div><h3>Competitive position</h3><p>Read the bank’s funding franchise, asset quality and capital through sourced research. No proprietary economic-moat rating is assigned.</p><details><summary>Deposits & funding</summary>${section(c,'Deposits and funding')?.html||''}</details><details><summary>Subsidiaries</summary>${section(c,'Subsidiaries')?.html||''}</details></div></div></section>
 <section class="bank-section" id="bank-returns"><header class="bank-section-head"><h2>Capital returns</h2><strong>${escape(facts['Dividend yield']||'Not captured')} dividend yield</strong></header>${miniChart(labels,dividend,'₹ per share')}<div class="bank-inline-stats">${annual.map((p,i)=>`<span>${escape(p.label)} <b>${money(dividend[i])}</b> DPS</span>`).join('')}</div><p class="bank-caption">Declared DPS as captured in the bank’s annual research. Dividend yield uses the dated quote’s trailing ex-date basis. Buyback yield and dividend-safety ratings are not captured.</p></section>
 <section class="bank-section"><header class="bank-section-head"><h2>Competitive landscape</h2></header>${bankPeerTable({...c,value:data.valuation.methods.find(m=>m.id===data.valuation.default)?.cases.find(k=>k.label==='Base')?.value,referencePrice:data.valuation.price},data.peers)}</section>
 <section class="bank-section" id="bank-evidence"><header class="bank-section-head"><h2>Investor relations & evidence</h2><button data-bank-jump="sources">All sources</button></header><details><summary>Latest captured exchange announcements</summary>${c.news.length?c.news.slice(0,5).map(n=>`<article class="bank-news"><span>${escape(n.date)}</span><h3>${escape(n.category)}</h3><p>${escape(n.summary)}</p><a href="${escape(n.url)}" target="_blank" rel="noopener">Original NSE filing</a></article>`).join(''):'<p>No announcements captured.</p>'}</details><details><summary>Ownership data coverage</summary><p>Promoter holding: ${escape(facts['Promoter holding']||'Not captured')}. Shareholder-category histories, ownership changes and insider buy/sell transactions are not captured. Missing transactions do not mean there were no trades.</p></details></section>`;
}
export function bankMonitor(c,data) {
 const model=data.valuation.methods.find(m=>m.id===data.valuation.default),base=model?.cases.find(s=>s.label==='Base')?.value;
 return `<section class="bank-monitor"><div><h3>Monitor HDFCBANK</h3><p>Keep a reading level on this device.</p></div><label>Margin of safety · saved default model<select data-bank-safety>${[0,10,20,30,40,50].map(v=>`<option value="${v}" ${v===20?'selected':''}>${v}% below model value</option>`).join('')}</select></label><div><span>Reading level</span><strong data-bank-safety-value>${base>0?money(base*.8):'Unavailable'}</strong></div><button data-bank-save-level ${base>0?'':'disabled'}>Save price level</button><p data-bank-level-status role="status">Local reading reminder only. No notifications or automatic price monitoring.</p></section>`;
}
export function targetProjection(c,entries) {
 const values=entries.map(e=>e.valuation.target),average=values.reduce((a,b)=>a+b,0)/values.length,low=Math.min(...values),high=Math.max(...values);
 const reportDate=entries[0].sourceInfo.date,stamp=Date.parse(reportDate)/1000;
 const bars=c.bars.filter(b=>b[0]<=stamp).slice(-120),reference=bars.at(-1)?.[4],history=bars.map(b=>b[4]);
 const min=Math.min(low,...history),max=Math.max(high,...history),span=max-min||1,y=v=>230-(v-min)/span*170;
 const path=history.map((v,i)=>`${i?'L':'M'}${35+i*285/Math.max(1,history.length-1)} ${y(v)}`).join(' ');
 return `<div class="bank-target-summary"><strong>${money(average)}</strong><span>Average of ${entries.length} captured publisher${entries.length===1?'':'s'}</span></div><svg class="bank-target-chart" viewBox="0 0 800 290" role="img" aria-label="Captured targets: low ${money(low)}, average ${money(average)}, high ${money(high)}. These are opinions, not a forecast price path."><rect class="bank-target-future" x="330" y="20" width="310" height="235"/><path class="bank-target-history" d="${path}"/>${Number.isFinite(reference)?`<path class="bank-target-band" d="M330 ${y(reference)}L640 ${y(high)}L640 ${y(low)}Z"/>`:''}${[['Low',low],['Average',average],['High',high]].map(([name,v],i)=>`<g data-bank-target-line="${i}" class="${i===1?'is-highlighted':''}"><path d="M330 ${y(Number.isFinite(reference)?reference:v)}L640 ${y(v)}"/><circle cx="640" cy="${y(v)}" r="4"/><text x="658" y="${entries.length===1?64+i*48:y(v)-6}">${name} ${money(v)}</text></g>`).join('')}<line class="bank-target-divider" x1="330" x2="330" y1="20" y2="255"/><text x="35" y="278">Saved price history</text><text x="330" y="278">${escape(reportDate)}</text><text x="640" y="278" text-anchor="end">Published target horizon</text></svg><div class="bank-segment" role="group" aria-label="Highlight analyst target">${['Low','Average','High'].map((label,i)=>`<button data-bank-target="${i}" aria-pressed="${i===1}">${label} ${money([low,average,high][i])}</button>`).join('')}</div><p class="bank-caption">The shaded wedge connects the saved close near the report date to the source target range; it is not a predicted path or probability interval. Corporate-action basis and horizon follow the original reports. Analyst ratings are not captured.</p>`;
}
export function mountBankResearch(root,c,data) {
 try{
  const saved=JSON.parse(localStorage.getItem('artha-reading-level-HDFCBANK'));
  if(saved&&[0,10,20,30,40,50].includes(saved.margin)&&Number.isFinite(saved.level)&&saved.level>0){
   root.querySelector('[data-bank-safety]').value=String(saved.margin);root.querySelector('[data-bank-safety-value]').textContent=money(saved.level);
   root.querySelector('[data-bank-level-status]').textContent=`Saved reading level ${money(saved.level)} on this device. No automatic alerts are sent.`;
  }
 }catch{}
 const header=document.querySelector('.masthead');if(header)new ResizeObserver(()=>root.style.setProperty('--bank-nav-top',header.offsetHeight+'px')).observe(header);
 root.addEventListener('click',event=>{
  const freq=event.target.closest('[data-bank-frequency]');if(freq){root.querySelectorAll('[data-bank-frequency]').forEach(b=>b.setAttribute('aria-pressed',String(b===freq)));root.querySelector('[data-bank-financials]').innerHTML=bankFinancialCards(c,freq.dataset.bankFrequency);}
  const scroll=event.target.closest('[data-bank-scroll]');if(scroll)root.querySelector('#'+scroll.dataset.bankScroll)?.scrollIntoView({behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'instant':'smooth'});
  const target=event.target.closest('[data-bank-target]');if(target){root.querySelectorAll('[data-bank-target]').forEach(b=>b.setAttribute('aria-pressed',String(b===target)));root.querySelectorAll('[data-bank-target-line]').forEach(line=>line.classList.toggle('is-highlighted',line.dataset.bankTargetLine===target.dataset.bankTarget));}
  if(event.target.closest('[data-bank-save-level]')){
   const model=data.valuation.methods.find(m=>m.id===data.valuation.default),base=model?.cases.find(s=>s.label==='Base')?.value;
   const margin=Number(root.querySelector('[data-bank-safety]').value),level=base*(1-margin/100),status=root.querySelector('[data-bank-level-status]');
   try{localStorage.setItem('artha-reading-level-HDFCBANK',JSON.stringify({margin,level,method:model.id,period:model.period}));status.textContent=`Saved ${money(level)} on this device. No automatic alerts are sent.`;}catch{status.textContent='Browser storage is unavailable; the price level could not be saved.';}
  }
 });
 root.addEventListener('change',event=>{
  if(event.target.matches('[data-bank-balance-year]'))root.querySelector('[data-bank-balance]').innerHTML=bankBalance(c,Number(event.target.value));
  if(event.target.matches('[data-bank-safety]')){const model=data.valuation.methods.find(m=>m.id===data.valuation.default),base=model?.cases.find(s=>s.label==='Base')?.value;root.querySelector('[data-bank-safety-value]').textContent=base>0?money(base*(1-Number(event.target.value)/100)):'Unavailable';root.querySelector('[data-bank-level-status]').textContent='Unsaved reading level. Save it to keep it on this device; no automatic alerts are sent.';}
 });
}

export function presentBankStatement(block,view,kind){
 if(view==='values')return {...block,note:'Original filed figures and units.'};
 const columns=block.headers.length-1;
 const base=kind==='income'?Array.from({length:columns},(_,i)=>{
  const nii=numeric(block.rows.find(r=>/^Net interest income$/i.test(r[0]))?.[i+1]);
  const other=numeric(block.rows.find(r=>/^Other income$/i.test(r[0]))?.[i+1]);
  return nii!==null&&other!==null?nii+other:null;
 }):Array.from({length:columns},(_,i)=>numeric(block.rows.find(r=>/^Total assets$/i.test(r[0]))?.[i+1]));
 const rows=block.rows.map(row=>[row[0],...row.slice(1).map((raw,i)=>{
  const value=numeric(raw);if(value===null)return 'Not captured';
  if(view==='growth'){const previous=i>0?numeric(row[i]):null;return previous>0?format((value/previous-1)*100)+'%':'—';}
  if(/EPS|DPS|per share|%|ratio/i.test(row[0]))return '—';
  return base[i]>0?format(value/base[i]*100)+'%':'—';
 })]);
 return {headers:['Metric · %',...block.headers.slice(1)],rows,note:view==='growth'?'Change versus previous displayed period. A dash marks a missing or nonpositive comparison base.':kind==='income'?'Common size: each monetary row / (net interest income + other income). Per-share figures and ratios are excluded.':'Common size: each monetary row / total assets. Per-share figures and ratios are excluded.'};
}
