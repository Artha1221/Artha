import {$,esc,date,directory,get,saved,watchSymbol,accountReady,notify,direction,paintRange} from './shell.js';
import {addAlertRule} from './user-sync.js';
import {renderCompanyResearch,mountCompanyResearch} from './company-research.js';
import {renderCandlestickCard,extractEpsHistory,normalizeBars} from './research-charts.js';
import {pricePanel,groupReports,appendReports,mountTools,drawChart} from './research-tools.js';
import {targetChart,qualityChart,mountPairs} from './report-visuals.js';
import {fmt,measures,valueLabel,periodName,tape,plotHTML,facts,mountPlot} from './market.js';

const main=$('#main');
const bookmark='<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 3h12v18l-6-4-6 4z"/></svg>';
const chapter=(target,label)=>`<a class="go" href="#${target}">${esc(label)}</a>`;
function actions(c,config){
  const watch=$('#watch');
  function sync(){
    const on=saved('watch').includes(c.symbol);
    watch.setAttribute('aria-pressed',on);
    watch.querySelector('span').textContent=on?'Saved':'Save';
    watch.title=on?'Remove from watchlist':'Save to watchlist';
    watch.setAttribute('aria-label',watch.title);
  }
  watch.disabled=true;
  accountReady.then(()=>{sync();watch.disabled=false});
  watch.onclick=async()=>{
    const on=saved('watch').includes(c.symbol);
    watch.disabled=true;
    const ok=await watchSymbol(c.symbol,!on);
    watch.disabled=false;
    if(!ok)return;
    if(!matchMedia('(prefers-reduced-motion: reduce)').matches)
      watch.animate([{transform:'scale(1)'},{transform:'scale(.95)'},{transform:'scale(1.04)'},{transform:'scale(1)'}],{duration:320});
    notify(c.symbol+(on?' removed from watchlist':' saved to watchlist'));
  };
  window.addEventListener('watch-change',sync);
  window.addEventListener('pageshow',sync);
  $('[data-export-excel]').addEventListener('click', async ({currentTarget: button}) => {
    const sym = button.dataset.exportExcel;
    button.disabled = true;
    button.textContent = 'Exporting…';
    try {
      const res = await fetch('/api/v1/companies/' + encodeURIComponent(sym) + '/export.xlsx', {credentials: 'same-origin'});
      if (res.status === 401) return notify('Sign in to download Excel workbooks.', true);
      if (res.status === 429) {
        const error = await res.json().catch(() => null);
        return notify(error?.error?.message || 'Daily Excel export limit reached. Try again tomorrow.');
      }
      if (!res.ok) throw new Error();
      const link = document.createElement('a');
      link.href = URL.createObjectURL(await res.blob());
      link.download = sym + '-artha.xlsx';
      link.click();
      setTimeout(() => URL.revokeObjectURL(link.href), 1000);
      notify('Downloaded ' + link.download);
    } catch {
      notify('Could not download the Excel workbook. Please try again.');
    } finally {
      button.disabled = false;
      button.textContent = 'Export Excel';
    }
  });
  $('#print-report').onclick=()=>window.print();
  $('#share-card').onclick=async()=>{
    try{
      const [{exportShareCard},{buildValuationModel,calcValuation},{computeCompanyQuality}]=await Promise.all([
        import('./share-card.js'),import('./research-engine.js'),import('./company-research.js')]);
      const model=buildValuationModel(c,config);
      await exportShareCard(c,model,model.available?calcValuation(model,'Base'):null,computeCompanyQuality(c));
      notify('Share card downloaded');
    }catch{notify('Could not create the share card.')}
  };
  $('#share').onclick=async()=>{
    try{await navigator.clipboard.writeText(location.href);notify('Research link copied')}
    catch{notify('Copy the research link from the address bar.')}
  };
}
// NSE mirrors the same filing on two domains. Different documents or disclosures stay separate.
function filingRows(news){
  const seen=new Set();
  return news.filter(n=>{
    const source=String(n.url||'').replace(/^https:\/\/nsearchives\.nseindia\.(com|in)\//i,'nse/');
    const key=JSON.stringify([n.date,n.category,n.summary,source]);
    if(!source)return true;
    if(seen.has(key))return false;
    seen.add(key);
    return true;
  }).sort((a,b)=>String(b.date).localeCompare(String(a.date)));
}
function emptyView(title,message){
  return `<div class="no-estimates"><h2>${title}</h2><p>${message}</p></div>`;
}

function officialNews(c){
  const notices=c.news.filter(n=>n.sourceType&&n.sourceType!=='filing').map(n=>({
    source:n.publisher,title:n.headline||n.category,detail:n.summary===n.headline?'':n.summary,url:n.url,date:n.date
  }));
  if(!notices.length)return emptyView('News','No independent coverage in this snapshot.');
  return `<section class="official-news">
    <header><h2>News</h2><span>Market coverage</span></header>
    ${notices.map(item=>`<article>
      <time datetime="${esc(item.date)}">${date(item.date)}</time>
      <div><div class="issuer">${esc(item.source)}</div>
        <h3><a href="${esc(item.url)}">${esc(item.title)}</a></h3>
        <p>${esc(item.detail)}</p></div>
    </article>`).join('')}
  </section>`;
}

function filings(c){
  const items=filingRows(c.news.filter(n=>!n.sourceType||n.sourceType==='filing'));
  const categories=[...new Set(items.map(n=>n.category||'Announcement'))].sort();
  return `<div class="filing-head"><h2>Company filings</h2>
      ${items.length?`<select id="kind" aria-label="Filing type"><option value="">All filing types</option>${categories.map(x=>`<option>${esc(x)}</option>`).join('')}</select>`:''}</div>
      <div id="timeline">${items.map(n=>`<article data-kind="${esc(n.category||'Announcement')}">
      <time>${esc(date(n.date))}<small>${esc(n.date?.slice(11,16))}</small></time>
      <div><a href="${esc(n.url)}" rel="noopener noreferrer">${esc(n.category||'Announcement')}</a>
      <p>${esc(n.summary)}</p></div></article>`).join('')||'<p>No filings in this snapshot.</p>'}</div>`;
}
function market(c,data){
  const last=c.bars.at(-1);
  const summary=c.sections.find(s=>s.name==='Summary');
  const context=summary?.html||c.intro?.split(/(?<=[.?!])\s+(?=[A-Z])/).slice(0,2).join(' ');
  const year=last?c.bars.filter(b=>b[0]>=last[0]-364*86400):[];
  const low=Math.min(...year.map(b=>b[3])),high=Math.max(...year.map(b=>b[2]));
  const highlights=facts(c,data);
  const range=last&&high>low?`<div class="range-52">
    <div><span>${last[0]-c.bars[0][0]>=361*86400?'52-week range':year.length+'-session range'}</span><span>Close ₹${fmt(last[4])}</span></div>
    <div class="track" data-trend="${direction(last[4],(high+low)/2)}" title="Range midpoint ₹${fmt((high+low)/2)}" style="--position:${Math.min(100,Math.max(0,100*(last[4]-low)/(high-low)))}%"><i></i></div>
    <div><b>₹${fmt(low)}</b><b>₹${fmt(high)}</b></div></div>`:'';
  const latest=filingRows(c.news.filter(n=>!n.sourceType||n.sourceType==='filing'))[0];
  return `<div class="top-read">${plotHTML(c)}${highlights||`<aside class="fact-sheet core"><h2>Trading session</h2>
    ${last?['Open','High','Low','Volume'].map((name,i)=>`<div class="session-pair">${name}<strong>${i<3?'₹':''}${fmt(last[[1,2,3,5][i]])}</strong></div>`).join(''):''}
    <p>Annual statements unavailable</p></aside>`}</div>
    <div class="below-read"><div data-report="Summary"><h2>${context?'The business':'Market context'}</h2>
    ${context?`${summary?.html||'<p>'+esc(context)+'</p>'}${chapter('business-overview','Explore the business')}`:range}</div>
    <div>${context?range:latest?`<h2>Latest filing</h2><p>${esc(latest.category)} · ${date(latest.date)}</p>${chapter('filings-overview','View filings')}`:`<h2>Coverage</h2><p>${esc(c.sector)} · ${esc(c.symbol)}</p>`}</div></div>`;
}

function financials(c,data){
  const {fields}=data;
  return `<section id="annual-detail">
    <div class="annual-head"><h2>Annual performance</h2><span>${esc(c.basis)}</span></div>
    <div class="metric-buttons" role="group" aria-label="Annual measure">${fields.map((f,i)=>`<button data-field="${i}">${esc(f.label)}</button>`).join('')}</div>
    <div class="year-display">
      <div id="year-plot" role="group" aria-label="Fiscal periods"></div>
      <div class="year-value" aria-live="polite"></div>
    </div>
    ${c.symbol==='INFY'?'<p class="basis-note">Net profit includes non-controlling interests. The ₹100 breakdown uses shareholders’ profit.</p>':''}
  </section>`;
}
function annualController({years,fields}){
  if(!$('#annual-detail'))return;
  const controls=[...main.querySelectorAll('[data-field]')];
  let field=0,year=years.length-1;
  function display(){
    const f=fields[field],values=f.values;
    const n=values[year],prev=values[year-1];
    const gap=Number(years[year].slice(0,4))-Number(years[year-1]?.slice(0,4));
    let delta='';
    if(Number.isFinite(n)&&Number.isFinite(prev)&&gap===1){
      const diff=f.unit==='%'?n-prev:prev>0?(n/prev-1)*100:null;
      if(diff!==null)delta=`<span data-trend="${direction(n,prev)}">${diff>0?'+':''}${fmt(diff,1)}${f.unit==='%'?' pp':'%'} vs ${periodName(years[year-1])}</span>`;
    }
    for(const b of $('#year-plot').children)b.setAttribute('aria-pressed',+b.dataset.year===year);
    $('.year-value').innerHTML=`<span>${esc(f.label)} · ${periodName(years[year])}</span><strong>${esc(valueLabel(f,n))}</strong>${delta}
      <small>Year ended ${new Date(years[year]+'-01T00:00:00Z').toLocaleDateString('en-IN',{month:'long',year:'numeric',timeZone:'UTC'})} · ${esc(f.unit)}</small>`;
  }
  function change(index){
    field=index;
    controls.forEach((b,i)=>b.setAttribute('aria-pressed',i===index));
    const f=fields[index],values=f.values.map(x=>x??0);
    const max=Math.max(...values,0),min=Math.min(...values,0),span=max-min||1;
    const baseline=-min/span*82+9;
    $('#year-plot').style.setProperty('--zero',baseline+'%');
    $('#year-plot').innerHTML=years.map((y,i)=>{
      const n=f.values[i];
      const h=Math.abs(n||0)/span*82;
      return `<button data-year="${i}" data-trend="${direction(n,f.values[i-1])}" aria-label="${esc(periodName(y)+' '+valueLabel(f,n))}" class="${n<0?'negative':''}">
        <i style="bottom:${baseline-(n<0?h:0)}%;height:${h}%;--i:${i}"><span>${n==null?'—':fmt(n,n>1000?0:2)}</span></i><small>${periodName(y)}</small></button>`;
    }).join('');
    display();
  }
  controls.forEach((button,i)=>button.onclick=()=>change(i));
  $('#year-plot').onclick=e=>{
    const button=e.target.closest('[data-year]');
    if(button){year=+button.dataset.year;display()}
  };
  main.querySelectorAll('[data-finance]').forEach(b=>b.onclick=()=>{
    year=years.length-1;
    change(+b.dataset.finance);
    location.hash='financial-overview';
  });
  change(0);
}

// Format the visual summaries only. Keep the underlying statements as reported.
function formatSummaries(company,config){
  // Shared charts replace their contents when the user changes a timeframe.
  // Use the original values, since the SVG labels round small changes away.
  const epsHost=main.querySelector('[data-ar-peps-wrap]')?.parentElement;
  if(epsHost){
    const history=extractEpsHistory(company);
    const paintEps=()=>{
      for(const bar of epsHost.querySelectorAll('.eps-bar')){
        const i=Number(bar.dataset.bi);
        bar.dataset.trend=direction(history[i]?.val,history[i-1]?.val);
      }
    };
    paintEps();
    new MutationObserver(paintEps).observe(epsHost,{childList:true});
  }
  const candles=main.querySelector('[data-ar-candle-host]');
  if(config?.baseResult&&candles?.querySelector('.regime-bar')){
    const closes=new Map(normalizeBars(company.bars).map(d=>[d.date,d.c]));
    const paintRegime=()=>{
      for(const segment of candles.querySelectorAll('.regime-seg')){
        const day=segment.title.split(' · ')[0];
        segment.dataset.trend=direction(closes.get(day),config.baseResult.value);
      }
    };
    paintRegime();
    new MutationObserver(paintRegime).observe(candles,{childList:true});
  }
  for(const heading of main.querySelectorAll('.ar-score-top')){
    const title=heading.querySelector('strong');
    const [first,second]=title.textContent.split(' · ');
    if(first===second)title.textContent=first;
    const score=heading.querySelector('.mono');
    const meter=heading.parentElement.querySelector('.seg-meter');
    const [passed,total]=(score.textContent.match(/\d+/g)||[]).map(Number);
    if(meter)meter.dataset.trend=direction(passed,total/2);
    score.textContent=score.textContent.replace('real checks','checks passed');
  }
  const forecasts=main.querySelector('[data-cr-forecast]');
  if(!forecasts)return;
  function groupNumbers(){
    const fields=[...forecasts.querySelectorAll('.vr-forecast-values .vr-value')];
    const values=fields.map(el=>Number(el.textContent.trim().replaceAll(',','').replace('−','-').replace(/%$/,'')));
    for(const chart of forecasts.querySelectorAll('.vr-chart')){
      chart.querySelectorAll('.vr-bar').forEach((bar,i)=>{
        bar.dataset.trend=direction(values[i],values[i-1]);
      });
    }
    for(const value of fields){
      const match=value.textContent.trim().match(/^(-?\d{4,})(\.\d+)?$/);
      if(match)value.textContent=fmt(Number(match[1]),0)+(match[2]||'');
    }
  }
  groupNumbers();
  new MutationObserver(groupNumbers).observe(forecasts,{childList:true});
}

function report(c,config,data,listing){
  const holder=document.createElement('template');
  holder.innerHTML=renderCompanyResearch(c,config,'');
  const content=holder.content;
  const native=id=>content.getElementById(id)?.outerHTML||'';
  const reports=groupReports(c.sections);
  const published=(c.researchPapers||[]).filter(p=>/^https?:\/\//i.test(p.url));
  const hasFigures=!!data.fields.length;
  const panels=[];
  function add(key,title,html){
    if(html||reports.has(key))panels.push({key,title,html:html||''});
  }
  add('market-overview','Overview',market(c,data)+(!c.coverage?content.querySelector('[data-ar-exec-host]')?.outerHTML||'':''));
  add('financial-overview','Financials',hasFigures?native('financial-overview'):'');
  const hasValuation=c.coverage||config||reports.get('valuation-overview')?.some(s=>s.name==='Valuation'&&s.status!=='Valuation unavailable');
  add('valuation-overview','Valuation',hasValuation?native('valuation-overview'):
    '<div class="no-estimates"><h2>Valuation</h2><p>No model or broker target in this snapshot.</p></div>');
  add('business-overview','Business',c.coverage||c.intro||reports.has('business-overview')?
    native('business-overview')+native('sector-overview')+(content.querySelector('.ar-nuance-box')?.outerHTML||''):'');
  add('profitability-overview','Quality',qualityChart(c)+native('profitability-overview')+native('solvency-overview'));
  const target=targetChart(c);
  add('forward-overview','Forecasts',target+(c.coverage?native('forward-overview'):
    target?'':'<div class="no-estimates"><h2>Forecasts</h2><p>No published estimates or guidance in this snapshot.</p></div>'));
  if(c.bars.length>1){
    const candle=content.querySelector('[data-ar-candle-host]')?.outerHTML||
      `<div data-ar-candle-host>${renderCandlestickCard(c,config)}</div>`;
    add('technical-overview','Technicals',candle+
      '<p class="basis-note">Trading sessions · 1M = 22 · 3M = 63 · 6M = 126 · 1Y = 252</p>'+
      '<section class="price-analysis">'+pricePanel(c)+'</section>');
  }
  const exchange=content.querySelector('.ar-doc-links')?.outerHTML||'';
  const papers=published.map(p=>`<article class="published-paper">
      <small>${esc(p.publisher)} · ${date(p.date)}</small>
      <h3><a href="${esc(p.url)}" rel="noopener noreferrer">${esc(p.title||p.kind)}</a></h3>
      ${p.target>0?`<p>Target ₹${fmt(p.target)} · ${esc(p.stance||p.horizon)}</p>`:''}
    </article>`).join('');
  add('papers-overview','Research papers',papers?'<section class="published"><h2>Research papers</h2>'+papers+'</section>':
    reports.has('papers-overview')?'':emptyView('Research papers','No published papers in this snapshot.'));
  add('news-overview','News',officialNews(c));
  add('filings-overview','Filings',filings(c)+exchange);
  const body=panels.map(({key,title,html},i)=>`<section data-key="${key}" aria-label="${title}" class="report-pane" ${i?'hidden':''}>${html}</section>`).join('');
  const nav=panels.map(({key,title},i)=>`<a href="#${key}" ${i?'':'aria-current="page"'}>${title}</a>`).join('');
  main.classList.add('cr-page');
  main.innerHTML=`<div class="report-head">
    <div class="stock-name">
      <div class="stock-code">NSE · ${esc(c.symbol)}<span></span>${esc(listing?.typeName||c.sector)}</div>
      <div class="stock-actions"><h1>${esc(c.name)}</h1>
        <div><button id="watch">${bookmark}<span>Save</span></button>
        <button id="share" aria-label="Copy research link" title="Copy research link"><svg viewBox="0 0 24 24"><path d="M10 13a5 5 0 0 0 7.4.4l3-3a5 5 0 0 0-7-7L11.7 5M14 11a5 5 0 0 0-7.4-.4l-3 3a5 5 0 0 0 7 7l1.7-1.6"/></svg></button></div>
      </div>
    </div>
    <div class="stock-price">${tape(c.bars)}</div>
  </div>
  <nav class="section-nav" aria-label="Research views">
    <div class="nav-scroll"><div class="chapters">${nav}</div></div>
  </nav>
  <div class="report-body">${body}</div>
  <div class="export-tools"><button data-export-excel="${esc(c.symbol)}">Export Excel</button>
    <button id="share-card">Share card</button><button id="print-report">Print</button><a href="/compare">Compare</a></div>`;
  mountCompanyResearch(main,c,config);
  formatSummaries(c,config);
  if(hasFigures){
    const fin=main.querySelector('[data-key="financial-overview"]');
    fin.innerHTML=financials(c,data);
    annualController(data);
  }
  const valuation=$('#valuation-overview');

  if(valuation&&c.scenarioAvailable&&!$('#ar-inline-scenario')){
    valuation.insertAdjacentHTML('beforeend','<div id="ar-inline-scenario"></div>');
  }
  if(valuation&&config?.output==='execution')valuation.querySelector('.cr-empty')?.remove();
  if($('#ar-inline-scenario')&&['earnings_multiple','book_multiple'].includes(config?.output)){
    $('#valuation-overview .cr-value-board')?.remove();
    $('#valuation-overview .cr-buyzone')?.remove();
  }
  if(valuation&&config?.kind){
    const dates=config.referenceDates;
    const notes=[dates?.quote&&'Reference price · '+dates.quote,
      dates?.financial_statement&&'Statement · '+dates.financial_statement,
      config.kind==='IT FCFF'&&config.note].filter(Boolean);
    if(notes.length)valuation.insertAdjacentHTML('beforeend',`<p class="basis-note">${esc(notes.join(' · '))}</p>`);
  }
  const buffer=main.querySelector('[data-ar-mos-slider]');
  if(buffer){
    const paint=()=>paintRange(buffer);
    paint();
    buffer.addEventListener('input',paint);
  }
  const marker=main.querySelector('[data-cr-marker]');
  if(marker&&config?.baseResult){
    const reference=config.baseResult.price??config.price;
    const compare=value=>{
      marker.dataset.trend=main.querySelector('[data-cr-model]').dataset.trend=direction(value,reference);
    };
    compare(config.baseResult.value);
    for(const option of main.querySelectorAll('[data-cr-case]')){
      option.addEventListener('click',()=>compare(Number(option.dataset.value)));
    }
  }
  mountTools(c,config);
  mountPairs(main);
  const category=$('#kind');
  if(category)category.onchange=()=>{
    main.querySelectorAll('[data-kind]').forEach(n=>n.hidden=!!category.value&&category.value!==n.dataset.kind);
  };
  actions(c,config);
  mountPlot(c.bars);
  const navLinks=[...main.querySelectorAll('.chapters a')];
  let current='market-overview';
  const strip=$('.nav-scroll');
  function updateFade(){
    strip.classList.toggle('can-scroll-right',strip.scrollLeft+strip.clientWidth<strip.scrollWidth-1);
  }
  strip.addEventListener('scroll',updateFade);
  function revealChapter(){
    updateFade();
    const link=navLinks.find(a=>a.hash==='#'+current);
    if(!link)return;
    const left=link.offsetLeft,right=left+link.offsetWidth;
    if(left<strip.scrollLeft||right>strip.clientWidth+strip.scrollLeft-12)
      strip.scrollLeft=Math.max(0,left-strip.clientWidth*.25);
  }
  const navResize=new ResizeObserver(revealChapter);
  navResize.observe(strip);
  navResize.observe($('.chapters'));
  const aliases=new Map([['margin','financial-overview'],['sector-overview','business-overview'],
    ['solvency-overview','profitability-overview'],['News','news-overview'],['Filings','filings-overview'],['Research','papers-overview'],['Scenario lab','valuation-overview']]);
  for(const [chapter,items] of reports)for(const item of items)aliases.set(item.name,chapter);
  const mounted=new Set();
  function show(key,scroll){
    try{key=decodeURIComponent(key)}catch{key=''}
    const next=aliases.get(key)||key||'market-overview';
    if(!panels.some(p=>p.key===next))return;
    current=next;
    for(const el of main.querySelectorAll('.report-pane'))el.hidden=el.dataset.key!==next;
    const pane=main.querySelector('.report-pane:not([hidden])');
    if(!mounted.has(next)){
      if(reports.has(next))appendReports(pane,c,reports.get(next));
      if(next==='technical-overview')drawChart(c);
      mounted.add(next);
    }
    for(const link of navLinks){
      if(link.hash==='#'+next)link.setAttribute('aria-current','page');
      else link.removeAttribute('aria-current');
    }
    revealChapter();
    const target=key==='Scenario lab'?$('#ar-inline-scenario'):
      aliases.has(key)&&(document.getElementById(key)||[...pane.querySelectorAll('[data-report]')].find(n=>n.dataset.report===key));
    if(target){
      target.scrollIntoView({block:'start',behavior:'instant'});
    }else if(scroll&&window.scrollY>0)window.scrollTo({top:0,behavior:'instant'});
  }
  const route=()=>show(location.hash.slice(1),true);
  main.addEventListener('click',e=>{
    const a=e.target.closest('a[href^="#"]');
    if(!a||e.metaKey||e.ctrlKey||e.shiftKey||e.altKey)return;
    const key=a.hash.slice(1);
    if(!panels.some(p=>p.key===key)&&!aliases.has(key))return;
    e.preventDefault();
    if(location.hash!==a.hash)history.pushState(null,'',a.hash);
    show(key,true);
  });
  addEventListener('hashchange',route);
  const subview=location.pathname.split('/')[3];
  show(location.hash.slice(1)||({news:'news-overview',business:'business-overview'})[subview],false);
}

async function load(){
  const symbol=decodeURIComponent(location.pathname.split('/')[2]).toUpperCase();
  const url=encodeURIComponent(symbol);
  const endpoint='/api/research/company/'+url;
  const [c,registry]=await Promise.all([get(endpoint+'?mode=fast'),directory().catch(()=>[])]);
  main.addEventListener('artha:pin-alert',async event=>{
    const {symbol,threshold,type}=event.detail||{};
    if(!symbol||!threshold)return;
    try{
      await addAlertRule({symbol,threshold,type:type||'price_below'},{api:get,cachedApi:(_,path)=>get(path),registry});
      notify('Alert saved to Watchlist tools');
    }catch(error){notify(error.message)}
  });
  const config=c.scenarioAvailable?await get('/api/research/scenario/'+url).catch(()=>null):null;
  document.title=c.name+' · Artha';
  report(c,config,measures(c),registry.find(x=>x.symbol===symbol));
}
load().catch(error=>{
  console.error(error);
  main.innerHTML='<div class="loading" role="alert">Research could not be loaded. <button type="button">Retry</button></div>';
  main.querySelector('button').onclick=()=>location.reload();
});
