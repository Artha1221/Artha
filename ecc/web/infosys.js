import { direction,paintRange } from './shell.js';
const $=sel=>document.querySelector(sel);
const all=sel=>Array.from(document.querySelectorAll(sel));
const root=document.documentElement;
const reduced=matchMedia('(prefers-reduced-motion: reduce)');
let paused=reduced.matches;
const home=!!$(".opening");
if(home){
function setMotion(stop){
  paused=stop;
  root.classList.toggle('is-paused',stop);
  $('#motion span').textContent=stop?'Play':'Pause';
  $('#motion').setAttribute('aria-label',stop?'Play animations':'Pause animations');
}
setMotion(paused);
$('#motion').onclick=()=>setMotion(!paused);
reduced.onchange=()=>setMotion(reduced.matches);
}
const entries=new IntersectionObserver(items=>{
  for(const item of items) if(item.isIntersecting){
    item.target.classList.add('visible');
    entries.unobserve(item.target);
  }
},{threshold:.12});
all('.explain,#research,#api .wrap,footer h2').forEach(e=>{e.classList.add('reveal');entries.observe(e)});

// Infosys FY26 integrated annual report, pp. 30–31. Values in ₹ crore except EPS.
const labels=['FY22','FY23','FY24','FY25','FY26'];
const metrics=[
  {name:'Revenue',data:[121641,146767,153670,162990,178650]},
  {name:'Net profit',data:[22110,24095,26233,26713,29440]},
  {name:'Basic EPS',data:[52.52,57.63,63.39,64.50,71.58]}
];
const fmt=(n,d=0)=>n.toLocaleString('en-IN',{minimumFractionDigits:d,maximumFractionDigits:d});
let metric=0,year=4;
function select(group,index){
  group.forEach((el,i)=>el.setAttribute('aria-pressed',i===index));
}
function buttonFor(el,label,fn){
  const button=document.createElement('button');
  button.textContent=label;
  button.onclick=fn;
  el.append(button);
  return button;
}
if(home){
  initGraph();
  initWave();
  initMoney();
}else{
  const mount=()=>{
    const anchor=$('#annual-detail');
    if(!anchor)return false;
    anchor.after($('#detail-margin').content.cloneNode(true));
    initMoney();
    if(location.hash==='#margin'){
      requestAnimationFrame(()=>$('#margin').scrollIntoView({block:'start'}));
    }
    return true;
  };
  const wait=new MutationObserver(()=>{if(mount())wait.disconnect()});
  if(!mount())wait.observe($('#main'),{childList:true});
}

function initMoney(){
const money=$('#money');
const tiles=[];
for(let r=0;r<10;r++){
  for(let c=0;c<10;c++){
    const x=320+(c-r)*31,y=95+(r+c)*18;
    tiles.push(`<g transform="translate(${x} ${y})">
    <g class="tile">
      <path d="M-29 0V24L0 41V17Z" fill="var(--left)"/>
      <path d="M29 0V24L0 41V17Z" fill="var(--right)"/>
      <path d="M0 -17 29 0 0 17 -29 0Z" fill="var(--face)"/>
      <path class="partial" fill="var(--glow)"/>
    </g></g>`);
  }
}
money.innerHTML=tiles.join('');
const cubes=all('#money .tile');
let lastYear;
function drawBlocks(percent){
  money.setAttribute('aria-label',percent.toFixed(2)+' of 100 blocks represent profit');
  cubes.forEach((cube,i)=>{
    const part=Math.max(0,Math.min(1,percent-i));
    const [left,right,top,piece]=cube.children;
    if(lastYear!==year && lastYear!==undefined && !paused && i<20 && money.classList.contains('visible')){
      cube.animate([{translate:'0 0'},{translate:'0 -17px'},{translate:'0 0'}],
        {duration:440,delay:(i%10)*30,easing:'ease-in-out'});
    }
    const lift=part>0?54:0;
    cube.style.setProperty('--elevation',(-lift)+'px');
    cube.style.setProperty('--delay',((i%10+Math.floor(i/10))*27)+'ms');
    left.setAttribute('d',`M-29 0V${24+lift}L0 ${41+lift}V17Z`);
    right.setAttribute('d',`M29 0V${24+lift}L0 ${41+lift}V17Z`);
    left.setAttribute('fill',part?'var(--g-left)':'var(--left)');
    right.setAttribute('fill',part===1?'var(--g-right)':'var(--right)');
    top.setAttribute('fill',part===1?'var(--glow)':'var(--face)');
    if(part>0&&part<1) piece.setAttribute('d',`M0 -17l${29*part} ${17*part} -29 17L-29 0Z`);
    else piece.removeAttribute('d');
  });
}
entries.observe(money);
money.classList.add('matrix');
function fillMargin(){
  const margin=100*metrics[1].data[year]/metrics[0].data[year];
  if(!home){
    select(all('#margin .years button'),year);
    $('#profit').textContent='₹'+fmt(margin,2);
    $('#year').textContent=labels[year].slice(2);
    $('#formula').textContent=fmt(metrics[1].data[year])+' ÷ '+fmt(metrics[0].data[year])+' × 100 = '+fmt(margin,2)+'%';
  }
  drawBlocks(margin);
  lastYear=year;
}
if(!home) labels.forEach((label,index)=>buttonFor($('#margin .years'),label,()=>{year=index;fillMargin()}));
fillMargin();
}

function initGraph(){
const bars=labels.map((label,index)=>{
  const bar=buttonFor($('#chart'),'',()=>{year=index;updateData()});
  bar.innerHTML='<span></span><small>'+label+'</small>';
  return bar;
});
all('.metrics button').forEach((b,i)=>b.onclick=()=>{metric=i;updateData()});
function updateData(){
  const {name,data}=metrics[metric],d=metric===2?2:0;
  const moneyUnit=metric===2?'per share':'crore';
  select(all('.metrics button'),metric);
  select(bars,year);
  bars.forEach((bar,i)=>{
    bar.dataset.trend=direction(data[i],data[i-1]);
    bar.style.setProperty('--h',data[i]/Math.max(...data)*92+'%');
    bar.firstElementChild.textContent=fmt(data[i],d);
    bar.setAttribute('aria-label',labels[i]+' '+name+' ₹'+fmt(data[i],d)+' '+moneyUnit);
  });
  $('#measure').textContent=name+' · '+labels[year]+' · ₹ '+moneyUnit;
  $('#amount').textContent='₹'+fmt(data[year],d);
  $('#basis').textContent='Year ended 31 March '+(2022+year)+(metric===1?' · Attributable to owners':'');
  $('#change').dataset.trend=direction(data[year],data[year-1]);
  $('#change').textContent=year?(data[year]>data[year-1]?'+':'')+fmt((data[year]/data[year-1]-1)*100,1)+'% vs '+labels[year-1]:'First year in this view';
}
updateData();
$('#amount').setAttribute('aria-live','polite');
const tabs=all('[role=tab]');
function displayTab(index){
  tabs.forEach((tab,i)=>{
    const panel=$('[aria-labelledby="'+tab.id+'"]');
    panel.id='panel-'+tab.id;
    panel.hidden=i!==index;
    tab.setAttribute('aria-controls',panel.id);
    tab.setAttribute('aria-selected',i===index);
    tab.tabIndex=i===index?0:-1;
    panel.tabIndex=0;
  });
}
tabs.forEach((tab,i)=>{
  tab.onclick=()=>displayTab(i);
  tab.onkeydown=e=>{
    const j={ArrowLeft:(i+4)%5,ArrowRight:(i+1)%5,Home:0,End:4}[e.key];
    if(j===undefined)return;
    e.preventDefault();displayTab(j);tabs[j].focus();
  };
});
displayTab(1);
all('a[href="#research"]').forEach(a=>a.onclick=()=>displayTab(1));
const multiple=$('#multiple');
function estimate(){
  const eps=metrics[2].data[4];
  $('#price').dataset.trend=$('#ratio').dataset.trend=paintRange(multiple);
  $('#ratio').textContent=multiple.value+'×';
  $('#price').textContent='₹'+fmt(eps*multiple.value,2);
  $('#estimate').textContent='₹'+eps+' × '+multiple.value+' earnings multiple';
}
multiple.oninput=estimate;
estimate();

}

function initWave(){
const opening=$('.opening');
const canvas=$('#scene');
const ctx=canvas.getContext('2d');
const {sin,cos,abs,min,max}=Math;
const clamp=x=>min(1,max(0,x));
const mix=(a,b,t)=>a+(b-a)*t;
let w=0,h=0,time=0,progress=0,reveal=0,px=0,py=0,tx=0,ty=0;
let visible=true,request=0,last=0,active=false;

function keepOpeningVisible(){
  if(opening.getBoundingClientRect().top < -8)window.scrollTo({top:0,behavior:'instant'});
}
{
  canvas.setAttribute('role','img');
  canvas.setAttribute('aria-label','Infosys consolidated revenue in ₹ crore, '+labels.map((yr,i)=>yr+' '+fmt(metrics[0].data[i])).join(', '));
}
function redraw(){
  if(visible&&!request&&!document.hidden)request=requestAnimationFrame(frame);
}
function resize(){
  const scale=min(1.65,devicePixelRatio||1);
  w=canvas.clientWidth;h=canvas.clientHeight;
  canvas.width=Math.round(w*scale);
  canvas.height=Math.round(h*scale);
  ctx.setTransform(scale,0,0,scale,0,0);
  redraw();
}
function frame(now){
  request=0;
  if(!visible||document.hidden)return;
  if(!paused && last && now-last<15){redraw();return}
  const dt=min(.05,(now-last)/1000);
  last=now;
  if(!paused){
    time+=dt;
    const ease=1-Math.exp(-dt*6);
    px=mix(px,tx,ease);py=mix(py,ty,ease);
  }
  reveal=paused?Number(active):mix(reveal,Number(active),1-Math.exp(-dt*5.4));
  if(abs(reveal-Number(active))<.001)reveal=Number(active);
  ctx.clearRect(0,0,w,h);
  drawCurrent();
  if(!paused)redraw();
}
new ResizeObserver(resize).observe(canvas);
new IntersectionObserver(([entry])=>{
  visible=entry.isIntersecting;
  if(visible){last=0;redraw()}
}).observe(opening);
document.addEventListener('visibilitychange',redraw);
$('#motion').addEventListener('click',redraw);
reduced.addEventListener('change',redraw);
opening.addEventListener('pointermove',event=>{
  if(event.pointerType==='touch')return;
  const rect=opening.getBoundingClientRect();
  tx=(event.clientX-rect.left)/rect.width-.5;
  ty=(event.clientY-rect.top)/rect.height-.5;
});
opening.addEventListener('pointerleave',()=>{tx=ty=0});
addEventListener('scroll',()=>{
  if(!visible||paused)return;
  progress=clamp(-opening.getBoundingClientRect().top/opening.offsetHeight);
},{passive:true});
{
  $('#focusPlot').onclick=e=>{
    keepOpeningVisible();
    active=!active;
    canvas.setAttribute('aria-hidden',String(!active));
    opening.classList.toggle('plotting',active);
    e.currentTarget.textContent=active?'Back to the wave':'Reveal the figures';
    e.currentTarget.setAttribute('aria-pressed',active);
    redraw();
  };
}
// Rising candles, from deep emerald in the troughs to mint at the crest.
const colors=['#10401f','#155b29','#217d32','#32a840','#49ca4b','#70df69','#a0f792','#e0ffd4'];
function drawCurrent(){
  const t=time;
  const mobile=w<761;
  const top=h*.27,base=h*.79;
  const x0=w*(mobile?.07:.13),width=w-2*x0;
  const col=width/5;
  const fade=reveal*reveal*(3-2*reveal);
  const rows=mobile?46:55, per=mobile?23:52;

  ctx.save();
  for(let r=0;r<rows;r++){
    const v=r/(rows-1);
    ctx.fillStyle=colors[max(0,min(7,Math.floor(1+5*v+1.65*sin(v*12+t*.55))))];
    const size=.95+v*(mobile?1.1:1.56);
    ctx.globalAlpha=mix(.25+v*.62,1,fade);
    for(let i=0;i<per*5;i++){
      const u=i/(per*5);
      const g=Math.floor(i/per);
      const amp=sin(u*8-v*2.5-t*.58)+.48*sin(u*15+v*6+t*.6);
      // Keep the central heading clear and let the wave climb at the edges.
      const shape=mobile?.75-.03*u:.825-.38*Math.pow(2*u-1,2)-.08*(u-.5);
      const wa=(mobile?.045:.089)*amp+.24*(v-.5)*(mobile?.69:1)+.029*sin(u*22+v*9+t);
      const x=u*w;
      const y=h*(shape+wa+.035*py+progress*.05);
      const tx=x0+col*(g+.16+.68*(i%per)/per);
      const ty=base-v*(base-top)*metrics[0].data[g]/185000;
      const dx=(u-.5-px),dy=(y/h-.5-py)*h/w;
      const ripple=17*sin(47*dx+t*2)*Math.exp(-50*(dx*dx+dy*dy));
      ctx.fillRect(mix(x,tx,fade),mix(y+ripple,ty,fade),size,size);
    }
  }
  ctx.restore();
  if(fade<.03)return;
  ctx.save();ctx.globalAlpha=fade;
  ctx.textAlign='center';ctx.fillStyle='#fff4e7';
  ctx.font='500 '+(mobile?16:25)+'px Hanken, sans-serif';
  ctx.fillText('Infosys revenue · ₹ crore',w/2,h*.195);
  for(let i=0;i<5;i++){
    const x=x0+col*(i+.5);
    const y=base-(base-top)*metrics[0].data[i]/185000;
    ctx.font='500 '+(mobile?max(10,min(14,w*.029)):17)+'px Hanken, sans-serif';
    ctx.fillText(fmt(metrics[0].data[i]),x,y-14);
    ctx.fillText(labels[i],x,base+24);
  }
  ctx.font='400 '+(mobile?12:15)+'px Hanken, sans-serif';
  ctx.fillStyle='#cab9a5';ctx.fillText('Consolidated IFRS · Infosys FY26 annual report',w/2,base+51);
  ctx.restore();
}
resize();

}
