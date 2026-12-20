import {esc} from './shell.js';
import {priceWindows,price,fmt} from './market.js';
import {PriceChart} from './momentum.js';
import {sma,ema,bollinger,rsi,macd} from './indicators.js';

// Each study returns a value per daily bar. A missing warm-up remains null.
export function weighted(closes,n){
  return closes.map((_,i)=>{
    if(i<n-1)return null;
    let total=0;
    for(let j=0;j<n;j++)total+=(n-j)*closes[i-j];
    return total/(n*(n+1)/2);
  });
}
export function channel(bars,n){
  const high=[],low=[];
  for(let i=0;i<bars.length;i++){
    const window=bars.slice(Math.max(0,i+1-n),i+1);
    high.push(i<n-1?null:Math.max(...window.map(b=>b[2])));
    low.push(i<n-1?null:Math.min(...window.map(b=>b[3])));
  }
  return {high,low};
}
export function stochastic(bars,n){
  const {high,low}=channel(bars,n);
  return bars.map((b,i)=>high[i]===low[i]?null:100*(b[4]-low[i])/(high[i]-low[i]));
}
export function atr(bars,n){
  let current=0;
  return bars.map((bar,i)=>{
    const previous=i?bars[i-1][4]:bar[4];
    const range=Math.max(bar[2],previous)-Math.min(bar[3],previous);
    current=i<n?current+range/n:(current*(n-1)+range)/n;
    return i<n-1?null:current;
  });
}
export function roc(closes,n){
  return closes.map((c,i)=>closes[i-n]>0?100*(c/closes[i-n]-1):null);
}

const studies=[
  ['sma','SMA','Simple moving average',20],
  ['sma2','SMA 2','Second moving average',50],
  ['ema','EMA','Exponential moving average',20],
  ['wma','WMA','Weighted moving average',20],
  ['bb','Bollinger','Bands at ±2 standard deviations',20],
  ['dc','Donchian','Highest high and lowest low',20],
  ['rsi','RSI','Relative strength index',14],
  ['macd','MACD','Moving average convergence/divergence',0],
  ['atr','ATR','Average true range',14],
  ['roc','ROC','Rate of change',12],
  ['stoch','Stochastic','Fast %K oscillator',14]
];
const day=t=>new Date(t*1000).toLocaleDateString('en-IN',{day:'numeric',month:'short',year:'numeric',timeZone:'UTC'});

export function pricePanel(c){
  const periods=priceWindows(c.bars);
  const initial=periods.some(([,n])=>n===252)?252:0;
  return `<section class="panel">
    <div class="panel-header"><div><h2>Price &amp; momentum</h2><p>NSE · adjusted for splits and bonuses</p></div><span class="eyebrow">INR / share</span></div>
    <div id="chart-controls">
      <div class="seg" role="group" aria-label="Price history range">${periods.map(([t,n])=>`<button data-range="${n?(c.bars.at(-1)[0]-c.bars.at(-n)[0])/86400:0}" aria-pressed="${n===initial}">${t}</button>`).join('')}</div>
      <button id="choose-study" aria-expanded="false" aria-controls="studies">Indicators <span></span>
        <svg viewBox="0 0 20 20" aria-hidden="true"><path d="m5 8 5 5 5-5"/></svg>
      </button>
      <div id="studies" hidden>
        <input type="search" id="filter-study" aria-label="Search indicators" placeholder="Search indicators" autocomplete="off">
        <div id="study-options">${studies.map(([id,name,full,n])=>`<div class="study-row" data-study="${id}">
          <button aria-pressed="false" aria-label="${name}"><strong>${name}</strong><span>${full}</span><i aria-hidden="true"></i></button>
          ${n?`<input type="number" aria-label="${name} period" min="2" max="200" value="${n}" title="Sessions (2–200)">`:'<small>12/26/9</small>'}
        </div>`).join('')}</div>
        <p id="no-match" hidden>No matching indicator.</p>
        <div class="study-actions"><button id="clear-studies">Clear all</button><button id="done-studies">Done</button></div>
      </div>
    </div>
    <div class="chart" id="price-chart" role="img" aria-label="${esc(c.name)} price chart. Dated values in the table below."></div>
    <p class="chart-caption">${c.bars.length} saved trading sessions · ${day(c.bars[0][0])}–${day(c.bars.at(-1)[0])}</p>
    <section class="chart-access"><h3>Daily prices and indicators</h3>
      <p class="small">Last ${Math.min(30,c.bars.length)} sessions · ₹ per share</p>
      <div class="table-wrap" tabindex="0" aria-label="Historical price data"><table id="price-data"></table></div>
    </section></section>`;
}

export function drawChart(c){
  const $=id=>document.getElementById(id);
  const controls=$('chart-controls'), menu=$('studies'),toggle=$('choose-study'),search=$('filter-study');
  const rows=[...menu.querySelectorAll('.study-row')];
  const active=new Set(['sma']);
  const periods=Object.fromEntries(studies.map(([key,,,n])=>[key,n]));
  const bars=c.bars,closes=bars.map(b=>b[4]);
  const chart=new PriceChart($('price-chart'),bars);
  const ranges=[...controls.querySelectorAll('[data-range]')];
  const css=getComputedStyle($('price-chart'));
  function paint(){
    const ink=key=>css.getPropertyValue('--plot-'+key).trim();
    const overlays=[],panes=[],columns=[];
    const line=(name,values,color,label=name)=>{
      overlays.push({label,values,color});
      columns.push([name,values]);
    };
    function panel(label,values,levels=[],range=null){
      panes.push({label,lines:[{color:ink('primary'),values}],levels,range});
      columns.push([label,values]);
    }
    for(const [id,short] of studies){
      if(!active.has(id))continue;
      const n=periods[id],label=short+' '+n;
      switch(id){
        case 'sma':line(label,sma(closes,n),ink('primary'));break;
        case 'sma2':line('SMA '+n,sma(closes,n),ink('signal'));break;
        case 'ema':line(label,ema(closes,n),ink('ema'));break;
        case 'wma':line(label,weighted(closes,n),ink('wma'));break;
        case 'bb':{
          const b=bollinger(closes,n);
          line('BB upper',b.upper,ink('band'),'');
          line('BB midpoint',b.mid,ink('band'),label);
          line('BB lower',b.lower,ink('band'),'');
          break;
        }
        case 'dc':{
          const d=channel(bars,n);
          line('DC high '+n,d.high,ink('channel'));
          line('DC low '+n,d.low,ink('channel'));
          break;
        }
        case 'rsi':panel(label,rsi(closes,n),[30,70],[0,100]);break;
        case 'stoch':panel('%K '+n,stochastic(bars,n),[20,80],[0,100]);break;
        case 'atr':panel(label,atr(bars,n));break;
        case 'roc':panel(label+' (%)',roc(closes,n),[0]);break;
        case 'macd':{
          const a=macd(closes);
          panes.push({label:'MACD 12/26/9',lines:[{color:ink('primary'),values:a.macd},{color:ink('signal'),values:a.signal}],hist:{values:a.hist}});
          columns.push(['MACD',a.macd],['Signal',a.signal],['Histogram',a.hist]);
        }
      }
    }
    $('price-chart').style.setProperty('--panes',panes.length);
    chart.set({overlays,panes});
    const first=Math.max(0,bars.length-30);
    const names=['Date','Open','High','Low','Close','Volume',...columns.map(([name])=>name)];
    $('price-data').innerHTML=`<thead><tr>${names.map(h=>`<th scope="col">${h}</th>`).join('')}</tr></thead>
      <tbody>${bars.slice(first).map((b,j)=>`<tr><th scope="row">${day(b[0])}</th>
      ${b.slice(1,5).map(v=>`<td>${price(v)}</td>`).join('')}<td>${fmt(b[5],0)}</td>
      ${columns.map(([,data])=>`<td>${data[first+j]?.toFixed(2)??'—'}</td>`).join('')}</tr>`).join('')}</tbody>`;
    toggle.querySelector('span').textContent=active.size||'';
    for(const row of rows)row.querySelector('button').setAttribute('aria-pressed',active.has(row.dataset.study));
  }
  function filter(){
    const needle=search.value.trim().toLowerCase();
    rows.forEach(row=>row.hidden=!row.textContent.toLowerCase().includes(needle)&&!row.dataset.study.includes(needle));
    $('no-match').hidden=rows.some(r=>!r.hidden);
  }
  function fitMenu(){
    if(menu.hidden)return;
    const frame=window.visualViewport;
    const bottom=frame?frame.height+frame.offsetTop:innerHeight;
    const overflow=controls.getBoundingClientRect().bottom+8+menu.offsetHeight+12-bottom;
    if(overflow>0)window.scrollBy({top:Math.ceil(overflow),behavior:'instant'});
  }
  window.visualViewport?.addEventListener('resize',fitMenu);
  function show(open,focus=true){
    menu.hidden=!open;
    toggle.setAttribute('aria-expanded',open);
    if(open){
      search.value='';filter();
      $('study-options').scrollTop=0;
      search.focus({preventScroll:true});
      fitMenu();
    }else if(focus)toggle.focus({preventScroll:true});
  }
  toggle.onclick=()=>show(menu.hidden);
  $('done-studies').onclick=()=>show(false);
  $('clear-studies').onclick=()=>{active.clear();paint()};
  search.oninput=()=>{filter();fitMenu()};
  search.onkeydown=e=>{
    const first=rows.find(r=>!r.hidden)?.querySelector('button');
    if(e.key==='ArrowDown'){e.preventDefault();first?.focus()}
    if(e.key==='Enter'){e.preventDefault();first?.click()}
  };
  menu.onkeydown=e=>{
    if(e.key==='Escape'){e.preventDefault();show(false)}
  };
  document.addEventListener('pointerdown',e=>{
    if(!menu.hidden&&!menu.contains(e.target)&&!toggle.contains(e.target)&&e.target.localName!=='artha-review')show(false,false);
  });
  controls.onfocusout=e=>{
    if(!menu.hidden&&e.relatedTarget&&!controls.contains(e.relatedTarget))show(false,false);
  };
  for(const row of rows){
    const id=row.dataset.study,input=row.querySelector('input');
    row.querySelector('button').onclick=()=>{
      if(active.has(id))active.delete(id);else active.add(id);
      paint();
    };
    if(input)input.onchange=()=>{
      if(!input.value||!input.validity.valid){input.value=periods[id];return}
      periods[id]=Number(input.value);active.add(id);paint();
    };
  }
  for(const b of ranges)b.onclick=()=>{
    for(const other of ranges)other.setAttribute('aria-pressed',other===b);
    chart.range(Number(b.dataset.range));
  };
  document.addEventListener('research-theme-change',()=>{chart.refreshTheme();paint()});
  paint();chart.range(Number(ranges.find(b=>b.getAttribute('aria-pressed')==='true').dataset.range));
}
