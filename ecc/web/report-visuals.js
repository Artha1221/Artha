import {esc,date,direction} from './shell.js';
import {fmt,periodName} from './market.js';
import {metricValue} from './visual-research.js';

const rupees=n=>'₹'+fmt(n);
const change=(n,base)=>(n>base?'+':'')+fmt((n/base-1)*100,1)+'%';
const day=86400;

// A target is an endpoint. Never extend recorded trading history to fill a gap.
export function targetChart(company){
  const consensus=company.analystConsensus;
  if(!(consensus?.mean>0))return '';
  const t={target:consensus.mean,low:consensus.low,high:consensus.high,count:consensus.analysts,
    date:(consensus.updatedAt||company.priceDate||'').slice(0,10),publisher:consensus.source||'Analyst consensus'};
  const published=Date.parse(t.date+'T00:00:00Z')/1000;
  const series=company.bars.filter(row=>row[0]<=published&&row[0]>=published-365*day);
  if(!series.length||!(t.target>0))return '';
  const last=series.at(-1),close=t.close??last[4],stamp=t.close?published:last[0];
  if(!(close>0))return '';
  const hasRange=t.count>1&&t.low<=t.target&&t.high>=t.target;
  const points=hasRange?[['High',t.high],['Average',t.target],['Low',t.low]]:[['Target',t.target]];
  const values=[close,...series.map(row=>row[4]),...points.map(p=>p[1])];
  const min=Math.min(...values),max=Math.max(...values);
  const x=d=>12+490*(d-series[0][0])/Math.max(1,stamp-series[0][0]);
  const y=n=>225-195*(n-min)/(max-min||1);
  const path=series.map(([d,,,,p],i)=>(i?'L':'M')+x(d).toFixed(2)+' '+y(p).toFixed(2)).join('');
  const source=t.count?t.count+(t.count===1?' analyst':' analysts'):'Analyst consensus';
  const asOf=d=>date(new Date(d*1000).toISOString());
  const desc=points.map(([label,n])=>label+' '+rupees(n)).join(', ');
  const dot=(cx,cy)=>`<circle cx="${cx}" cy="${cy}" r="5.5" fill="currentColor"/>`;
  return `<section class="target-chart">
    <header><div><h2>Target price</h2><span>${source}${t.horizon?' · '+t.horizon:''}</span></div>
      <div class="target-value"><strong>${rupees(t.target)}</strong><span data-trend="${direction(t.target,close)}">${change(t.target,close)}</span><small>vs ${rupees(close)} close · ${asOf(stamp)}</small></div>
    </header>
    <div class="target-graph">
      <svg role="img" viewBox="0 0 860 252" aria-label="${esc('Price history from '+asOf(series[0][0])+' through '+asOf(last[0])+'. Reference close '+rupees(close)+' on '+asOf(stamp)+'. '+desc)}">
        <rect x="502" y="5" width="345" height="242" fill="var(--green-wash)"/>
        ${[30,95,160,225].map(v=>`<path d="M12 ${v}H847" stroke="#fff1df18" stroke-dasharray="4 6"/>`).join('')}
        <path d="M502 5V247" stroke="#fff1df45" stroke-dasharray="5 5"/>
        <path d="${path}" class="history" data-trend="${direction(last[4],series[0][4])}" pathLength="1"/>
        ${hasRange?`<path class="fan" data-trend="${direction(t.target,close)}" d="M502 ${y(close)}L842 ${y(t.high)}V${y(t.low)}Z"/>`:''}
        ${points.map(([label,n])=>`<g data-trend="${direction(n,close)}"><path d="M502 ${y(close)}L842 ${y(n)}" stroke="currentColor" stroke-width="2" stroke-dasharray="6 5"/>${dot(842,y(n))}</g>`).join('')}
        ${dot(502,y(close))}
      </svg>
      <div class="target-labels">${points.map(([label,n])=>`<div data-trend="${direction(n,close)}" style="--level:${100*y(n)/252}%"><small>${label}</small><strong>${rupees(n)}</strong></div>`).join('')}</div>
    </div>
    <div class="target-caption"><span>History to ${asOf(last[0])}</span>
      <span>${esc(t.publisher)} · ${date(t.date)}</span></div>
  </section>`;
}

export function qualityChart(company){
  const years=Object.keys(company.annual).sort().slice(-6);
  const bank=years.some(y=>company.annual[y]['Gross NPA %']!=null);
  const labels=bank?['Gross NPA','Net NPA']:['Operating cash flow','Net profit'];
  const pairs=years.map(year=>[year,
    metricValue(company,year,bank?['Gross NPA %']:['Cash from Operating Activity','Cash from operations','Operating cash flow']).value,
    metricValue(company,year,bank?['Net NPA %']:['Net Profit','Profit after tax']).value
  ]).filter(([,a,b])=>Number.isFinite(a)&&Number.isFinite(b));
  if(pairs.length<2)return '';
  const values=pairs.flatMap(([,a,b])=>[a,b]);
  const hi=Math.max(...values,0),lo=Math.min(...values,0),span=hi-lo||1;
  const label=n=>bank?fmt(n)+'%':rupees(n)+' Cr';
  const bar=(n,previous)=>`<i data-trend="${direction(n,previous)}" style="height:${Math.abs(n)*100/span}%;bottom:${(Math.min(0,n)-lo)*100/span}%"></i>`;
  return `<section class="paired">
    <header><h2>${bank?'Loan quality':'Cash vs profit'}</h2><span>${esc(company.basis)} · ${bank?'% of advances':'₹ crore'}</span></header>
    <div class="pair-key">${labels.map((k,i)=>`<span>${k} <strong>${label(pairs.at(-1)[i+1])}</strong></span>`).join('')}<small>${periodName(pairs.at(-1)[0])}</small></div>
    <div class="pair-plot" style="--base:${-lo*100/span}%">${pairs.map(([year,a,b],i)=>`<button type="button" data-first="${label(a)}" data-second="${label(b)}" aria-pressed="${year===pairs.at(-1)[0]}" aria-label="${periodName(year)} · ${labels[0]} ${label(a)}, ${labels[1]} ${label(b)}">${bar(a,pairs[i-1]?.[1])}${bar(b,pairs[i-1]?.[2])}<small>${periodName(year)}</small></button>`).join('')}</div>
  </section>`;
}
export function mountPairs(root){
  const plot=root.querySelector('.pair-plot');
  if(!plot)return;
  const labels=root.querySelectorAll('.pair-key strong');
  const show=b=>{
    for(const other of plot.children)other.setAttribute('aria-pressed',other===b);
    labels.forEach((label,i)=>label.parentElement.dataset.trend=b.children[i].dataset.trend);
    labels[0].textContent=b.dataset.first;
    labels[1].textContent=b.dataset.second;
    root.querySelector('.pair-key small').textContent=b.querySelector('small').textContent;
  };
  show(plot.lastElementChild);
  for(const b of plot.children)b.onpointerenter=b.onfocus=b.onclick=()=>show(b);
}

// Present published summaries and source URLs directly, without a field/value grid.
function addOpinion(header,row){
  const opinion=document.createElement('dl');
  const tone=({Buy:'gain',Add:'gain',Hold:'hold',Sell:'loss',Reduce:'loss'})[row.rating]||'unrated';
  opinion.className='paper-view '+tone;
  opinion.innerHTML=`<div><dt>Target price</dt><dd>${rupees(row.target)}</dd></div>
    ${row.rating?`<div><dt>Rating</dt><dd>${esc(row.rating)}</dd></div>`:''}`;
  const body=document.createElement('section');
  body.append(...header.childNodes);
  header.classList.add('with-view');
  header.append(body,opinion);
}

export function papers(section){
  const views=JSON.parse(document.getElementById('paper-views')?.textContent||'[]');
  const unmatched=new Set(views);

  const copy=section.querySelector('.research-copy');
  for(const table of [...copy.querySelectorAll('table')]){
    const rows=Array.from(table.rows).slice(1);
    const fields=new Map(rows.map(r=>[r.cells[0]?.textContent.trim(),r.cells[1]]));
    const title=fields.get('Title'),link=fields.get('Original source')?.querySelector('a');
    if(!title||!link)continue;
    const header=document.createElement('div');
    header.className='paper-head';
    const prior=table.previousElementSibling;
    if(prior?.matches('h3'))prior.remove();
    const field=key=>fields.get(key)?.textContent.trim();
    const line=['Label','Publisher','Date'].map(field).filter(Boolean).join(' · ');
    header.innerHTML=`<div>${esc(line)}</div><h3></h3>`;
    link.textContent=title.textContent.trim();
    header.querySelector('h3').append(link);
    for(const [key,cell] of fields){
      if(!cell||['Label','Publisher','Title','Original source','Date'].includes(key))continue;
      const p=document.createElement('p');
      if(key!=='Scope')p.append(key+' · ');
      p.append(...cell.childNodes);
      header.append(p);
    }
    const match=views.find(r=>r.url===link.href && r.date===field('Date'));
    if(match){
      addOpinion(header,match);
      unmatched.delete(match);
    }
    table.replaceWith(header);
  }
  if(copy.firstElementChild?.textContent.startsWith('Published research with summaries and links'))copy.firstElementChild.remove();
  if(copy.lastElementChild?.textContent.startsWith('Reports are linked,'))copy.lastElementChild.textContent='Ratings and price targets reflect the publisher’s view.';
  for(const table of copy.querySelectorAll('table')){
    if(table.rows.length===2&&table.rows[1].cells[0]?.textContent.trim()==='Last reviewed'){
      const note=document.createElement('div');
      note.className='review-date';
      note.textContent='Reviewed · '+table.rows[1].cells[1].textContent;
      table.replaceWith(note);
      continue;
    }
    if(table.rows[0]?.cells[0]?.textContent.trim()!=='Summary')continue;
    const list=document.createElement('dl');
    list.className='paper-notes';
    for(const row of Array.from(table.rows).slice(1)){
      const pair=document.createElement('div');
      for(const [i,cell] of Array.from(row.cells).entries()){
        const part=document.createElement(i?'dd':'dt');
        part.append(...cell.childNodes);
        pair.append(part);
      }
      list.append(pair);
    }
    table.replaceWith(list);
  }
  // Place any additional company-specific reports ahead of the existing summaries.
  const fragment=document.createDocumentFragment();
  for(const row of unmatched){
    const header=document.createElement('div');
    header.className='paper-head';
    const title=row.title.replace(': dated company research report',' · Company update');
    const name=esc(title);
    header.innerHTML=`<div>${esc(row.publisher)} · ${date(row.date)}</div>
      <h3>${row.replaced?name:`<a href="${esc(row.url)}">${name}</a>`}</h3>
      ${row.replaced?'<p>Archived target · The publisher has replaced this edition.</p>':''}`;
    addOpinion(header,row);
    fragment.append(header);
  }
  copy.prepend(fragment);
}
