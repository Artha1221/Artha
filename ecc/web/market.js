import {esc,date,direction} from './shell.js';
import {definitions,metricValue} from './visual-research.js';

export const fmt=(n,d=2)=>n.toLocaleString('en-IN',{maximumFractionDigits:d});
export const price=n=>'₹'+n.toLocaleString('en-IN',{minimumFractionDigits:2,maximumFractionDigits:2});
const day=t=>date(new Date(t*1000).toISOString());
const signed=n=>(n>0?'+':'')+n.toFixed(2)+'%';
export const periodName=p=>p.endsWith('-03')?'FY'+p.slice(2,4):p.endsWith('-12')?'CY'+p.slice(2,4):p;

export function measures(company){
  const years=Object.keys(company.annual).sort().slice(-6);
  const financial=company.financialMetrics.map(([label,aliases,unit])=>({label,aliases,unit}));
  const sets=financial.length?financial:definitions(company);
  const extras=[
    {label:'Operating margin',unit:'%',aliases:['OPM %','Operating margin %']},
    {label:'Earnings per share',unit:'₹',aliases:['EPS in Rs','EPS in Rs.','EPS (₹)','EPS']},
    {label:'Return on equity',unit:'%',aliases:['ROE %','Return on equity %']},
    {label:'Return on capital',unit:'%',aliases:['ROCE %']},
  ];
  return {years,fields:[...sets.slice(0,2),...extras,...sets.slice(2)]
    .filter(f=>f.unit)
    .map(f=>({...f,values:years.map(y=>metricValue(company,y,f.aliases).value)}))
    .filter((f,i,all)=>f.values.some(Number.isFinite)&&all.findIndex(other=>other.label===f.label)===i)};
}
export function valueLabel(f,n){
  if(!Number.isFinite(n))return '—';
  if(f.unit==='%')return fmt(n)+'%';
  if(f.unit==='₹')return price(n);
  return (f.unit.startsWith('₹')?'₹':'')+fmt(n)+' '+f.unit.replace(/^₹\s*/,'').replace(/^crore$/i,'Cr');
}
function trend(f){
  const max=Math.max(1,...f.values.map(v=>Math.abs(v||0)));
  return '<span class="tiny-bars" aria-hidden="true">'+f.values.map((v,i)=>
    `<i style="--level:${v?Math.max(5,100*Math.abs(v)/max):0}%;--i:${i}" data-trend="${direction(v,f.values[i-1])}"></i>`).join('')+'</span>';
}
export function facts(company,data){
  const {years,fields}=data;
  const period=years.at(-1);
  const shown=fields.filter(f=>Number.isFinite(f.values.at(-1))).slice(0,4);
  if(!shown.length)return '';
  return `<aside class="fact-sheet">
    <div class="fact-title"><h2>Key figures</h2><span>${esc(periodName(period))}</span></div>
    <div class="fact-list">${shown.map(f=>`<button data-finance="${fields.indexOf(f)}">
      <span><span class="fact-name">${esc(f.label)}</span><strong>${esc(valueLabel(f,f.values.at(-1)))}</strong></span>${trend(f)}
    </button>`).join('')}</div>
    <div class="fact-base">${esc(company.basis)} · ${esc(period)} <a href="#financial-overview" aria-label="Explore financials">Financials</a></div>
  </aside>`;
}

// Match the research engine's trading-session windows in research-charts.js.
const spans=[['1M',22],['3M',63],['6M',126],['1Y',252]];
export function priceWindows(bars){
  if(bars.length<2)return [];
  const days=(bars.at(-1)[0]-bars[0][0])/86400;
  return [...spans.filter(([,n])=>n<bars.length),[Math.abs(days-730)<=10?'2Y':'Max',0]];
}

// Older charts redraw their own controls. Keep one full-history option when
// several of their default ranges would display the same short history.
function syncRanges(bars){
  const periods=priceWindows(bars);
  const full=periods.at(-1)[0];
  for(const root of [document.querySelector('[data-ar-candle-host]'),document.querySelector('[data-ar-peps-wrap]')?.parentElement]){
    if(!root)continue;
    function update(){
      const buttons=[...root.querySelectorAll('[data-ar-tf],[data-ar-ptf]')];
      const extras=buttons.filter(b=>!periods.some(([label])=>label.toLowerCase()===(b.dataset.arTf||b.dataset.arPtf)));
      const keep=extras.find(b=>b.getAttribute('aria-pressed')==='true')||extras.at(-1);
      for(const b of extras){
        b.hidden=b!==keep;
        if(b===keep)(b.querySelector('span')||b).textContent=full;
      }
    }
    update();
    new MutationObserver(update).observe(root,{childList:true});
  }
}
export function tape(bars){
  if(!bars.length)return '<p>No saved market close.</p>';
  const latest=bars.at(-1),previous=bars.at(-2);
  const move=previous?.[4]>0?100*(latest[4]/previous[4]-1):null;
  return `<div class="quote-label"><strong>${price(latest[4])}</strong>
    ${move===null?'':`<span class="${move<0?'loss':'gain'}">${signed(move)} <small>1D</small></span>`}</div>
    <div class="quote-date">NSE close · ${day(latest[0])}</div>`;
}
export function plotHTML(company){
  if(company.bars.length<2)return '<p>Price history is unavailable.</p>';
  const periods=priceWindows(company.bars);
  const selected=periods.some(([,n])=>n===126)?126:0;
  return `<div class="market-plot">
    <div class="plot-tools">
      <div class="plot-caption"><h2>Price</h2><span id="span-change"></span></div>
      <div class="time-toggle" role="group" aria-label="Price period">
        ${periods.map(([label,m])=>`<button aria-pressed="${m===selected}" data-sessions="${m}">${label}</button>`).join('')}
      </div>
    </div>
    <div class="trace" role="slider" tabindex="0" aria-label="${esc(company.name)} closing price by trading date" aria-valuemin="1">
      <svg aria-hidden="true"></svg>
      <div class="point-info" hidden></div>
    </div>
    <div class="plot-foot"><span class="time-note"></span><a href="#technical-overview"><svg viewBox="0 0 24 24"><path d="M6 3v4m0 10v4m12-18v8m0 7v3M3 7h6v10H3zM15 11h6v7h-6z"/></svg>Technical chart</a></div>
  </div>`;
}
export function mountPlot(bars){
  const host=document.querySelector('.trace');
  if(!host)return;
  syncRanges(bars);
  const svg=host.querySelector('svg'),tip=host.querySelector('.point-info');
  const status=document.querySelector('#span-change');
  const buttons=document.querySelectorAll('[data-sessions]');
  let selected=document.querySelector('[data-sessions][aria-pressed=true]');
  let series,pointer=-1,width,height,x,y,guide,marker;
  function inspect(i,display=true){
    const [t,,, ,close,volume]=series[i];
    pointer=i;
    host.setAttribute('aria-valuenow',i+1);
    host.setAttribute('aria-valuetext',day(t)+' '+price(close));
    tip.hidden=!display;
    guide.style.opacity=display?'1':'0';
    marker.setAttribute('transform',`translate(${x(i)},${y(close)})`);
    if(!display)return;
    guide.setAttribute('x1',x(i));guide.setAttribute('x2',x(i));
    tip.innerHTML=`<small>${day(t)}</small><b>${price(close)}</b>${Number.isFinite(volume)?`<small>Vol ${fmt(volume,0)}</small>`:''}`;
    tip.style.left=Math.max(2,Math.min(width-tip.offsetWidth-2,x(i)+(x(i)>width*.56?-tip.offsetWidth-14:14)))+'px';
    tip.style.top=Math.max(2,Math.min(height-tip.offsetHeight-30,y(close)-37))+'px';
  }
  function draw(animate=true){
    host.classList.toggle('reflow',!animate);
    width=host.clientWidth;height=host.clientHeight;
    if(!width||!height)return;
    const count=Number(selected.dataset.sessions);
    series=count?bars.slice(-count):bars;
    const last=series.at(-1),first=series[0];
    const delta=first[4]>0?100*(last[4]/first[4]-1):null;
    status.textContent=delta===null?'':signed(delta)+' · '+selected.textContent;
    const movement=direction(last[4],first[4]);
    host.dataset.trend=movement;
    status.dataset.trend=movement;
    const rangeLabel=document.querySelector('.time-note');
    rangeLabel.textContent=day(first[0])+' – '+day(last[0]);
    rangeLabel.title=series.length+' trading sessions';
    host.setAttribute('aria-valuemax',series.length);
    const values=series.map(b=>b[4]),lo=Math.min(...values),hi=Math.max(...values);
    const range=(hi-lo)||Math.max(1,hi*.02),min=lo-range*.1,max=hi+range*.1;
    const pad=width<500?52:69,right=width-pad,base=height-49;
    x=i=>Math.round((9+i*(right-9)/(series.length-1))*100)/100;
    y=v=>Math.round((12+(base-12)*(max-v)/(max-min))*100)/100;
    const line=values.map((v,i)=>(i?'L':'M')+x(i)+' '+y(v)).join('');
    const grid=Array.from({length:5},(_,i)=>{
      const v=max-(max-min)*i/4;
      return `<path d="M9 ${y(v)}H${right}" class="market-grid"/><text x="${width-2}" y="${y(v)+4}" text-anchor="end">${fmt(v,range<8?2:0)}</text>`;
    }).join('');
    const ticks=Math.min(width<475?4:6,series.length);
    const dates=Array.from({length:ticks},(_,i)=>{
      const index=Math.round(i*(series.length-1)/(ticks-1));
      const stamp=new Date(series[index][0]*1000).toLocaleDateString('en-IN',last[0]-first[0]<100*86400?
        {day:'numeric',month:'short',timeZone:'UTC'}:{month:'short',year:'2-digit',timeZone:'UTC'});
      return `<text x="${x(index)}" y="${height-5}" text-anchor="${i===0?'start':i===ticks-1?'end':'middle'}">${stamp}</text>`;
    }).join('');
    const volumeMax=Math.max(1,...series.map(row=>row[5]||0));
    const volumes=series.map((row,i)=>`M${x(i)} ${height-25}v-${(row[5]||0)/volumeMax*32}`).join('');
    svg.setAttribute('viewBox',`0 0 ${width} ${height}`);
    svg.innerHTML=`<defs><linearGradient id="sunset" x1="0" y1="0" x2="0" y2="1">
      <stop stop-color="var(--trend)" stop-opacity=".25"/><stop offset="1" stop-color="var(--trend)" stop-opacity=".01"/>
      </linearGradient><pattern id="print-grain" width="5" height="5" patternUnits="userSpaceOnUse">
      <circle cx="1" cy="1" r=".7" fill="var(--trend)" opacity=".27"/></pattern></defs>
      ${grid}${dates}<path class="volume" d="${volumes}" stroke-width="${Math.min(5,(right-9)/series.length*.64)}"/>
      <g class="trace-fill"><path fill="url(#sunset)" d="${line}V${height-25}H9Z"/>
      <path fill="url(#print-grain)" d="${line}V${height-25}H9Z"/></g>
      <path class="trace-line" pathLength="1" d="${line}"/>
      <line class="trace-guide" y1="5" y2="${height-24}" />
      <g class="trace-point"><circle r="9" fill="var(--trend)" opacity=".27"/><circle r="4" fill="var(--trend)" stroke="#14120f" stroke-width="1.5"/></g>`;
    guide=svg.querySelector('.trace-guide');marker=svg.querySelector('.trace-point');
    inspect(series.length-1,false);
  }
  const reset=()=>{if(series)inspect(series.length-1,false)};
  function pointerAt(e){
    const ratio=(e.clientX-host.getBoundingClientRect().left-9)/(x(series.length-1)-9);
    const i=Math.round(Math.min(1,Math.max(0,ratio))*(series.length-1));
    if(pointer!==i||tip.hidden)inspect(i);
  }
  host.onpointerdown=host.onpointermove=pointerAt;
  host.onpointerleave=host.onpointercancel=host.onblur=reset;
  host.onfocus=()=>inspect(pointer<0?series.length-1:pointer);
  host.onkeydown=e=>{
    const index={Home:0,End:series.length-1,ArrowRight:pointer+1,ArrowLeft:pointer-1,ArrowDown:pointer-1,ArrowUp:pointer+1}[e.key];
    if(e.key==='Escape')reset();
    if(index===undefined)return;
    e.preventDefault();inspect(Math.max(0,Math.min(series.length-1,index)));
  };
  buttons.forEach(b=>b.onclick=()=>{
    if(b===selected)return;
    selected=b;
    buttons.forEach(el=>el.setAttribute('aria-pressed',el===b));
    draw();
  });
  draw();
  new ResizeObserver(()=>{if(host.clientWidth!==width||host.clientHeight!==height)draw(false)}).observe(host);
}
