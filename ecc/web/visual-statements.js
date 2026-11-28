// A graphical reading layer over the existing, unmodified research tables.
const esc = x => String(x ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const fmt = n => n.toLocaleString('en-IN', {maximumFractionDigits:2});
function numeric(s) {
  let t=String(s).replace(/[,₹%\s*]/g,'').replace(/x$/i,'');
  if(/^\(\d+(\.\d+)?\)$/.test(t))t='-'+t.slice(1,-1);
  return /^-?\d+(\.\d+)?$/.test(t) ? Number(t) : null;
}
function tables(md) {
  const result=[];let block=[];
  for(const line of [...md.split('\n'),'']){
    if(line.trim().startsWith('|')){
      const cells=line.trim().replace(/^\||\|$/g,'').split('|').map(x=>x.trim());
      if(!cells.every(x=>/^[:\-\s]*$/.test(x)))block.push(cells);
    }else if(block.length){result.push(block);block=[];}
  }
  return result;
}
function chartData(sec) {
  for(const t of tables(sec.markdown)){
    const columns=t[0].map((label,i)=>({label,i})).filter(({label,i})=>i>0&&/\b(?:FY\s?\d{2}|CY\s?\d{2}|20\d{2}|Q[1-4])/i.test(label)&&!/^TTM$/i.test(label)).slice(-8);
    if(!columns.length)continue;
    const rows=t.slice(1).map(row=>({name:row[0],raw:columns.map(c=>row[c.i]||''),values:columns.map(c=>numeric(row[c.i]))})).filter(row=>row.values.some(v=>v!==null));
    if(rows.length)return {columns,rows,unit:t[0][0],epsNote:sec.markdown.match(/EPS is as filed[^.\n]*(?:\.|$)/i)?.[0]||''};
  }
  return null;
}
function unitFor(row, base) {
  const own=row.name.match(/\(([^)]+)\)/)?.[1];
  if(own&&/₹|%|USD|crore|million|billion|per share/i.test(own))return own;
  const captured=row.raw.filter((_,i)=>row.values[i]!==null);
  if(captured.length&&captured.every(v=>/%\s*$/.test(v)))return '%';
  if(captured.length&&captured.every(v=>/x\s*$/i.test(v)))return 'x';
  if(/EPS|per share/i.test(row.name))return '₹ per share';
  if(/days|cash conversion cycle/i.test(row.name))return 'days';
  return /₹|crore|million|billion|USD|INR/i.test(base)?base:'As published';
}
function graphic(data,index) {
  const row=data.rows[index], unit=unitFor(row,data.unit), nums=row.values.filter(v=>v!==null);
  const low=Math.min(0,...nums), high=Math.max(0,...nums), spread=high-low||1;
  const min=low-spread*.08,max=high+spread*.12,y=v=>180-(v-min)/(max-min)*150;
  const slot=500/data.columns.length,bw=Math.min(42,slot*.6),zero=y(0);
  const ticks=[min<0?low:0, high/2, high].filter((v,i,a)=>a.indexOf(v)===i);
  const latest=row.values.at(-1), previous=row.values.at(-2);
  const periodKind=label=>/\bH[12]\b/i.test(label)?'half':/\bQ[1-4]\b/i.test(label)?'quarter':'full';
  const comparable=periodKind(data.columns.at(-1).label)===periodKind(data.columns.at(-2)?.label||'');
  const delta=comparable&&latest!==null&&previous!==null&&(unit==='%'||previous>0)?(unit==='%'?latest-previous:(latest/previous-1)*100):null;
  return `<div class="vs-reading"><div><span class="vr-eyebrow">${esc(data.columns.at(-1).label)}</span><div class="vr-stat">${latest===null?'Not captured':fmt(latest)}</div><span class="vr-muted">${esc(unit)}</span></div>${delta!==null?`<p class="vs-change">${delta>=0?'+':''}${fmt(delta)}${unit==='%'?' pp':'%'}<span>vs ${esc(data.columns.at(-2).label)}</span></p>`:''}</div>
    ${/EPS|per share/i.test(row.name)&&data.epsNote?`<p class="vr-note vr-warning">${esc(data.epsNote)}</p>`:''}<div class="vs-chart-wrap" tabindex="0" role="region" aria-label="Financial chart; scroll horizontally on small screens"><svg class="vs-chart" viewBox="0 0 600 230" role="img" aria-label="${esc(row.name)}; ${esc(unit)}. ${esc(data.columns.map((c,i)=>c.label+': '+(row.values[i]===null?'not captured':fmt(row.values[i]))).join('; '))}">
    ${ticks.map(v=>`<line class="vr-gridline" x1="68" x2="580" y1="${y(v)}" y2="${y(v)}"/><text class="vr-label" x="56" y="${y(v)+4}" text-anchor="end">${esc(fmt(v))}</text>`).join('')}
    <line class="vr-axis" x1="68" x2="580" y1="${zero}" y2="${zero}"/>
    ${data.columns.map((c,i)=>{const v=row.values[i],x=80+i*slot;return `<g><text class="vr-label" x="${x+bw/2}" y="211" text-anchor="middle">${esc(c.label)}</text>${v===null?`<text class="vr-label" x="${x+bw/2}" y="${zero-6}" text-anchor="middle">—</text>`:`<rect class="vs-bar ${v<0?'vs-bar--negative':''}" x="${x}" y="${Math.min(y(v),zero)}" width="${bw}" height="${Math.max(1,Math.abs(y(v)-zero))}" rx="3"><title>${esc(c.label)}: ${esc(fmt(v))} ${esc(unit)}</title></rect>`}</g>`;}).join('')}</svg></div>`;
}
export function renderStatementGraphic(c,sec) {
  const data=chartData(sec);if(!data)return '';
  const preferred=data.rows.findIndex(r=>/^(Sales|Revenue|Net sales|Net interest income|Cash from Operating|Operating cash)/i.test(r.name));
  const index=Math.max(0,preferred);
  // Short labels are selectors only; the original units and full row names remain visible.
  const context=sec.name==='Forecast'?`<div class="vs-context">${sec.html.split('<table>')[0]}</div>`:'';
  return `<section class="vr-card vs-statement" data-statement-graphic><div class="vr-card-head"><div><p class="vr-eyebrow">${esc((c.basis||'Source')+' · '+(sec.status||'financial statements'))}</p><h2>${esc(sec.title||sec.name)}</h2></div><a class="inline-link" href="#Sources">Sources ↗</a></div>${context}<div class="vr-controls" role="group" aria-label="Choose a financial measure">${data.rows.map((r,i)=>`<button class="vr-pill" type="button" data-statement-metric="${i}" aria-pressed="${i===index}">${esc(r.name)}</button>`).join('')}</div><div data-statement-chart>${graphic(data,index)}</div><p class="vr-note">${sec.name==='Forecast'?'Published source periods only. Estimates and guidance are not actual results.':'Saved statement figures. Each period retains its original reporting scope. Scroll within the chart on smaller screens.'}</p></section>`;
}
export function mountStatementGraphic(sec,host) {
  const data=chartData(sec);if(!data)return;
  host.querySelectorAll('[data-statement-metric]').forEach(button=>button.onclick=()=>{
    host.querySelectorAll('[data-statement-metric]').forEach(b=>b.setAttribute('aria-pressed',String(b===button)));
    host.querySelector('[data-statement-chart]').innerHTML=graphic(data,Number(button.dataset.statementMetric));
  });
}
