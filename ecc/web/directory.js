import {$,esc,date,directory,get,companyUrl,saved,watchSymbol,accountReady,account,notify,direction} from './shell.js';

const rows=$('#rows'), undo=$('#undo-row');
let order='saved', version=0, removed=null;
const rupees=new Intl.NumberFormat('en-IN',{style:'currency',currency:'INR'});
function spark(values){
  if(!values||values.length<2||!values.every(Number.isFinite))return '—';
  const lo=Math.min(...values),hi=Math.max(...values);
  const points=values.map((v,i)=>[2+i*136/(values.length-1),hi===lo?21:38-34*(v-lo)/(hi-lo)].join(','));
  const change=direction(values.at(-1),values[0]);
  return `<svg class="spark" data-trend="${change}" role="img" aria-label="${values.length} closes, from ${rupees.format(values[0])} to ${rupees.format(values.at(-1))}" viewBox="0 0 140 42">
    <path d="M${points.join(' L')} V42 H2 Z" fill="currentColor" stroke="none" opacity=".08"/>
    <polyline points="${points.join(' ')}"/></svg>`;
}
function listing({c,day,price,move,history}){
  const symbol=esc(c.symbol);
  return `<article class="listing">
    <a class="company-name" href="${companyUrl(c.symbol)}">${esc(c.name)}<small>${symbol} · ${esc(c.typeName)}</small></a>
    <div class="history">${spark(history)}</div>
    <div class="closing">${price==null?'—':rupees.format(price)}<small>${day?date(day):'No quote'}</small></div>
    <span class="movement" data-trend="${direction(move,0)}">${move==null?'—':(move>0?'+':'')+move.toFixed(2)+'%'}</span>
    <button class="unwatch" data-remove="${symbol}" aria-label="Remove ${symbol} from watchlist" title="Remove ${symbol}"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 3h12v18l-6-4-6 4z"/></svg></button>
  </article>`;
}
async function render(){
  const seq=++version, symbols=saved('watch');
  $('#sort').hidden=symbols.length<2;
  const count=symbols.length+(symbols.length===1?' company':' companies');
  $('#total').textContent=(symbols.length?count+' · ':'')+(account?'Saved to your profile':'Saved in this browser');
  if(!symbols.length){
    rows.innerHTML=`<section class="no-results"><svg viewBox="0 0 100 66" aria-hidden="true"><path d="M9 54H91" opacity=".25"/><path d="M19 46V31M34 46V20M49 46V26M64 46V12" stroke-width="6"/><path d="M76 22H93V45L84.5 39L76 45Z"/></svg>
      <h2>Follow your first company</h2><p>Choose Add company above or save a company from its research page.</p></section>`;
    return;
  }
  if(!rows.querySelector('article'))rows.innerHTML='<div class="quote-error" role="status">Loading prices…</div>';
  try{
    const all=await directory();
    const known=new Set(all.map(c=>c.symbol));
    const tickers=symbols.filter(symbol=>known.has(symbol));
    const batches=[];
    for(let i=0;i<tickers.length;i+=40){
      const query=encodeURIComponent(tickers.slice(i,i+40).join(','));
      batches.push(get('/api/research/quotes?symbols='+query).catch(()=>[]));
    }
    const prices=new Map((await Promise.all(batches)).flat().map(row=>[row[0],row]));
    if(seq!==version)return;
    const index=new Map(all.map(c=>[c.symbol,c]));
    const list=symbols.map(symbol=>{
      const [,day,price,move,history]=prices.get(symbol)||[];
      return {c:index.get(symbol)||{symbol,name:symbol,typeName:'Unavailable'},day,price,move,history};
    });
    if(order==='name')list.sort((a,b)=>a.c.name.localeCompare(b.c.name));
    if(order==='move')list.sort((a,b)=>(b.move??-Infinity)-(a.move??-Infinity));
    rows.innerHTML=`<div class="listing labels" aria-hidden="true"><span>Company</span><span class="history">20 sessions</span><span>NSE close</span><span>Day change</span></div>`+list.map(listing).join('');
    if(!prices.size)rows.insertAdjacentHTML('beforeend','<p class="quote-error">Quotes unavailable. <a href="/watchlist">Retry</a></p>');
  }catch{
    if(seq===version)rows.innerHTML='<p class="quote-error">Watchlist unavailable. <a class="source" href="/watchlist">Retry</a></p>';
  }
}
$('#sort').onclick=e=>{
  const btn=e.target.closest('[data-order]');
  if(!btn||btn.dataset.order===order)return;
  order=btn.dataset.order;
  for(const b of $('#sort').children)b.setAttribute('aria-pressed',b===btn);
  render();
};
rows.onclick=async e=>{
  const b=e.target.closest('[data-remove]');
  if(!b)return;
  b.disabled=true;
  const symbol=b.dataset.remove;
  if(await watchSymbol(symbol,false)){
    removed=symbol;
    undo.querySelector('span').textContent=symbol+' removed';
    undo.hidden=false;
    undo.querySelector('button').focus({preventScroll:true});
  }else b.disabled=false;
};
undo.querySelector('button').onclick=async()=>{
  if(removed&&await watchSymbol(removed,true)){
    undo.hidden=true;
    $('.watch-add .start-search').focus({preventScroll:true});
  }
};
$('.watch-add').addEventListener('pick-company',async e=>{
  const symbol=e.detail;
  if(saved('watch').includes(symbol))return notify(symbol+' is already on your watchlist');
  if(await watchSymbol(symbol,true))notify(symbol+' added to watchlist');
});
addEventListener('watch-change',()=>{
  if(removed&&saved('watch').includes(removed))undo.hidden=true;
  render();
});
accountReady.then(()=>{
  if(account===undefined)$('#total').innerHTML='Watchlist unavailable. <a href="/watchlist">Retry</a>';
  else render();
});
