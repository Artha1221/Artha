// Shared company motion; semantic values are committed before visuals tween.
export function numberParts(text) {
 const match=text.match(/[-+−]?\d[\d,]*(?:\.\d+)?/);
 if(!match)return null;
 const value=Number(match[0].replace(/,/g,'').replace('−','-'));
 return Number.isFinite(value)?{value,prefix:text.slice(0,match.index),suffix:text.slice(match.index+match[0].length),decimals:match[0].split('.')[1]?.length||0,group:match[0].includes(',')}:null;
}
export function numberFrame(from,to,progress) {
 const start=numberParts(from),end=numberParts(to);
 if(!start||!end||start.prefix!==end.prefix||start.suffix!==end.suffix||progress>=1)return to;
 const value=start.value+(end.value-start.value)*(1-(1-progress)**4);
 return end.prefix+value.toLocaleString('en-IN',{minimumFractionDigits:end.decimals,maximumFractionDigits:end.decimals,useGrouping:end.group})+end.suffix;
}
const COUNTERS='[data-motion-count], [data-chart-value], [data-bank-count], [data-market-readout], [data-bank-overlay-readout], .ex-value-summary strong, .ex-cases strong, .bank-target-summary strong, [data-bank-safety-value]';
const EASE='cubic-bezier(.16,1,.3,1)';
export function mountResearchMotion(root) {
 const reduce=matchMedia('(prefers-reduced-motion: reduce)'),native=new Set(),active=new WeakMap(),jobs=new Map(),seen=new WeakSet(),previous=new Map(),menuState=new WeakMap(),curves=new Map();
 let frame=0,queued=0,silent=false;
 const enabled=()=>!root.classList.contains('cr-paused')&&(root.dataset.researchMotion==='full'||!reduce.matches);
 const visible=el=>el.isConnected&&el.getClientRects().length&&el.getBoundingClientRect().bottom>0&&el.getBoundingClientRect().top<innerHeight;
 const key=el=>el.dataset.motionCount||el.dataset.bankCount||(el.hasAttribute('data-chart-value')?'chart-'+el.closest('.ex-chart').querySelector('h3').textContent:el.hasAttribute('data-market-readout')?'market-price':el.hasAttribute('data-bank-overlay-readout')?'market-overlay':el.hasAttribute('data-bank-safety-value')?'safety-level':el.matches('.ex-value-summary strong')?'model-base':el.matches('.bank-target-summary strong')?'analyst-target':el.closest('.ex-cases article')?.querySelector('span')?.textContent);
 function play(el,frames,options={}) {
  if(!enabled()||!el.animate)return;
  active.get(el)?.cancel();
  const animation=el.animate(frames,{duration:260,easing:EASE,...options});native.add(animation);
  active.set(el,animation);
  const done=()=>native.delete(animation);animation.addEventListener('finish',done,{once:true});animation.addEventListener('cancel',done,{once:true});return animation;
 }
 function tick(time) {
  frame=0;
  for(const [el,job] of jobs){if(!el.isConnected){job.finish();jobs.delete(el);continue;}const progress=Math.min(1,(time-job.start)/job.duration);job.update(progress);if(progress===1){job.finish();jobs.delete(el);}}
  if(jobs.size)frame=requestAnimationFrame(tick);
 }
 function schedule(el,job) {jobs.get(el)?.finish();jobs.set(el,{...job,start:performance.now()});if(!frame)frame=requestAnimationFrame(tick);}
 function count(el,to,from,duration=600) {
  if(!el)return;
  if(jobs.get(el)?.to===to)return;
  const current=el.querySelector('.ex-number-visual')?.dataset.value;
  const old=current||from||previous.get(key(el));
  jobs.get(el)?.finish();jobs.delete(el);el.textContent=to;previous.set(key(el),to);seen.add(el);
  const end=numberParts(to),start=numberParts(old||'');
  if(!enabled()||old===to)return;
  if(!end||!start||end.prefix!==start.prefix||end.suffix!==start.suffix){play(el,[{opacity:.35,transform:'translateY(4px)',filter:'blur(1px)'},{opacity:1,transform:'none',filter:'blur(0)'}],{duration:240});return;}
  const real=document.createElement('span'),visual=document.createElement('span');real.className='ex-number-final';real.textContent=to;visual.className='ex-number-visual';visual.setAttribute('aria-hidden','true');visual.dataset.value=old;el.classList.add('ex-counting');el.replaceChildren(real,visual);
  schedule(el,{to,duration,update:p=>visual.dataset.value=numberFrame(old,to,p),finish:()=>{el.textContent=to;el.classList.remove('ex-counting');}});
 }
 function sample(path) {try{if((path.getAttribute('d').match(/M/g)||[]).length!==1)return null;const length=path.getTotalLength();return Array.from({length:64},(_,i)=>{const p=path.getPointAtLength(length*i/63);return [p.x,p.y];});}catch{return null;}}
 function graphKey(path) {return path.closest('.ex-chart')?.querySelector('h3')?.textContent||'history';}
 function draw(path) {
  if(!enabled()||seen.has(path)||!visible(path))return;
  seen.add(path);const final=path.getAttribute('d'),old=curves.get(graphKey(path)),next=sample(path);
  if(old&&next){schedule(path,{duration:620,update:p=>{const t=1-(1-p)**4;path.setAttribute('d',next.map(([x,y],i)=>`${i?'L':'M'}${old[i][0]+(x-old[i][0])*t} ${old[i][1]+(y-old[i][1])*t}`).join(' '));},finish:()=>path.setAttribute('d',final)});}
  else play(path,[{strokeDasharray:'1',strokeDashoffset:1},{strokeDasharray:'1',strokeDashoffset:0}],{duration:850});
 }
 function indicator(group) {
  const selected=group.querySelector('button[aria-pressed=true]');if(!selected||!visible(group))return;
  let marker=group.querySelector(':scope>.ex-active-indicator');const before=marker?.getBoundingClientRect();
  if(!marker){marker=document.createElement('span');marker.className='ex-active-indicator';marker.setAttribute('aria-hidden','true');group.prepend(marker);}
  group.classList.add('ex-motion-group');const box=selected.getBoundingClientRect(),parent=group.getBoundingClientRect();
  marker.style.left=(box.left-parent.left+group.scrollLeft)+'px';marker.style.top=(box.top-parent.top+group.scrollTop)+'px';marker.style.width=box.width+'px';marker.style.height=box.height+'px';
  if(before&&Math.abs(before.left-box.left)+Math.abs(before.width-box.width)>1)play(marker,[{transform:`translateX(${before.left-box.left}px) scaleX(${before.width/box.width})`},{transform:'none'}],{duration:340});
 }
 function menuMotion() {
  root.querySelectorAll('.ex-nav-menu:not(.ex-motion-ghost)').forEach(menu=>{
   const open=!menu.hidden,old=menuState.get(menu);
   if(open&&!old?.open)play(menu,[{opacity:0,transform:'translateY(-7px) scale(.97)',filter:'blur(2px)'},{opacity:1,transform:'none',filter:'blur(0)'}],{duration:230});
   if(!open&&old?.open&&old.clone&&enabled()){
    const ghost=old.clone;for(const el of [ghost,...ghost.querySelectorAll('*')])for(const attribute of [...el.attributes])if(attribute.name==='id'||attribute.name.startsWith('data-'))el.removeAttribute(attribute.name);ghost.hidden=false;ghost.inert=true;ghost.setAttribute('aria-hidden','true');ghost.classList.add('ex-motion-ghost');Object.assign(ghost.style,{position:'fixed',left:old.box.left+'px',top:old.box.top+'px',width:old.box.width+'px',margin:'0',pointerEvents:'none',zIndex:'999'});root.append(ghost);
    const animation=play(ghost,[{opacity:1,transform:'none'},{opacity:0,transform:'translateY(-4px) scale(.98)'}],{duration:130});if(animation){animation.addEventListener('finish',()=>ghost.remove(),{once:true});animation.addEventListener('cancel',()=>ghost.remove(),{once:true});}else ghost.remove();
   }
   menuState.set(menu,{open,box:open?menu.getBoundingClientRect():null,clone:open?menu.cloneNode(true):null});
  });
 }
 const sectionObserver=new IntersectionObserver(entries=>entries.forEach(({target,isIntersecting})=>{if(!isIntersecting)return;sectionObserver.unobserve(target);animateContent(target);}),{threshold:.12});
 function animateContent(host) {
  if(!enabled())return;
  const graphs=[...host.querySelectorAll('.ex-line')];if(host.matches('.ex-line'))graphs.unshift(host);graphs.forEach(draw);
  host.querySelectorAll('.bank-target-history,.bank-target-chart g path,.bank-target-band').forEach(path=>{if(seen.has(path)||!visible(path))return;seen.add(path);play(path,[{opacity:.1,clipPath:'inset(0 100% 0 0)'},{opacity:getComputedStyle(path).opacity,clipPath:'inset(0)'}],{duration:650});});
  const bars=host.querySelectorAll('.bank-mini-chart rect,.bank-mini-chart circle,.bank-mini-chart line,.bank-overlay-bar');
  bars.forEach((bar,i)=>{if(seen.has(bar)||!visible(bar))return;seen.add(bar);const opacity=Number(getComputedStyle(bar).opacity)||1;play(bar,[{transform:'scaleY(.12)',opacity:.1},{transform:'scaleY(1)',opacity}],{duration:600,delay:Math.min(i*18,180)});});
  host.querySelectorAll('.ex-bar-track i').forEach((bar,i)=>{if(seen.has(bar)||!visible(bar))return;seen.add(bar);play(bar,[{transform:'scaleX(.05)'},{transform:'scaleX(1)'}],{duration:500,delay:Math.min(i*30,120)});});
  host.querySelectorAll(COUNTERS).forEach(el=>{if(!visible(el))return;const target=el.textContent,parts=numberParts(target),old=previous.get(key(el));if(seen.has(el)&&(!old||old===target))return;seen.add(el);if(parts)count(el,target,old||parts.prefix+'0'+parts.suffix);});
  host.querySelectorAll('h2,h3,.bank-caption').forEach((el,i)=>{if(seen.has(el)||!visible(el))return;seen.add(el);play(el,[{opacity:.35,clipPath:'inset(0 12% 0 0)',transform:'translateY(5px)'},{opacity:1,clipPath:'inset(0)',transform:'none'}],{duration:300,delay:Math.min(i*12,72)});});
 }
 function refresh(host=root) {
  if(!root.isConnected)return;
  menuMotion();root.querySelectorAll('.ex-filter-track,.bank-segment').forEach(indicator);
  if(silent||!enabled())return;
  if(host!==root&&visible(host)&&!seen.has(host)){seen.add(host);play(host,[{opacity:.4,transform:'translateY(9px)',filter:'blur(1px)'},{opacity:1,transform:'none',filter:'blur(0)'}],{duration:300});}
  animateContent(host);
  root.querySelectorAll('.ex-section,.bank-section,.bank-health-strip,.bank-theses,.bank-ratio-grid').forEach(el=>{if(!seen.has(el)){seen.add(el);sectionObserver.observe(el);}});
 }
 function capture() {
  root.querySelectorAll(COUNTERS).forEach(el=>previous.set(key(el),el.querySelector('.ex-number-visual')?.dataset.value||el.textContent));
  root.querySelectorAll('.ex-line').forEach(path=>{const points=sample(path);if(points)curves.set(graphKey(path),points);});
  root.querySelectorAll('.ex-nav-menu:not([hidden]):not(.ex-motion-ghost)').forEach(menu=>menuState.set(menu,{open:true,box:menu.getBoundingClientRect(),clone:menu.cloneNode(true)}));
 }
 function settle() {for(const job of jobs.values())job.finish();jobs.clear();cancelAnimationFrame(frame);frame=0;for(const animation of native)animation.cancel();native.clear();}
 const observer=new MutationObserver(records=>{
  const changed=records.some(record=>record.type==='attributes'||[...record.addedNodes].some(n=>n.nodeType===1&&!n.matches('.ex-number-final,.ex-number-visual,.ex-active-indicator,.ex-motion-ghost')));
  const target=records.map(r=>r.target).find(el=>el.nodeType===1&&el.matches('#ex-detail,#ex-market-chart,#ex-value,#ex-targets,#ex-estimates,[data-bank-financials],[data-bank-balance]'));
  if(changed&&!queued)queued=requestAnimationFrame(()=>{queued=0;refresh(target||root);});
 });observer.observe(root,{childList:true,subtree:true,attributes:true,attributeFilter:['hidden']});
 for(const type of ['click','change','submit']){root.addEventListener(type,capture,{capture:true});root.addEventListener(type,event=>{if(type==='click'){const button=event.target.closest('button');if(button&&!button.disabled)play(button,[{transform:'scale(.96)'},{transform:'none'}],{duration:190});}queueMicrotask(()=>refresh());});}
 const pause=root.querySelector('[data-cr-pause]');
 function setMotion(on) {root.classList.toggle('cr-paused',!on);root.dataset.researchMotion=on?'full':'reduced';pause.textContent=on?'Pause motion':'Enable motion';pause.setAttribute('aria-pressed',String(!on));if(!on)settle();else refresh();}
 pause.onclick=()=>setMotion(!enabled());if(reduce.matches)setMotion(false);else root.dataset.researchMotion='full';
 reduce.addEventListener('change',event=>{if(event.matches)setMotion(false);});
 document.addEventListener('visibilitychange',()=>{if(document.hidden)settle();});
 document.addEventListener('research-theme-change',()=>{silent=true;queueMicrotask(()=>{refresh();silent=false;});});
 addEventListener('resize',()=>requestAnimationFrame(()=>root.querySelectorAll('.ex-filter-track,.bank-segment').forEach(indicator)));
 root.researchMotion={count,refresh,settle,enabled};refresh();
}
