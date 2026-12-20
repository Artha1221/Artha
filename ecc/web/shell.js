export const $=selector=>document.querySelector(selector);
export const esc=s=>String(s??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'","&#39;");
export const companyUrl=s=>'/companies/'+encodeURIComponent(s);
export const date=s=>account?.preferences?.dates==='iso'&&s?s.slice(0,10):s ? new Date(s.slice(0,10)+'T00:00:00Z').toLocaleDateString(account?.preferences?.dates||'en-IN',{day:'numeric',month:'short',year:'numeric',timeZone:'UTC'}) : '—';
export async function get(path,signal){
  const response=await fetch(path,{signal});
  const value=await response.json();
  if(!response.ok)throw Error(value.error||'Could not load research.');
  return value;
}
let list;
export function directory(){
  return list??=get('/api/research/directory').catch(error=>{list=null;throw error});
}
let toastId;
export function notify(message){
  $('#toast').textContent=message;
  $('#toast').hidden=false;
  clearTimeout(toastId);
  toastId=setTimeout(()=>$('#toast').hidden=true,3200);
}
export let account;
const sessionChannel='BroadcastChannel' in window?new BroadcastChannel('artha-account'):null;
export function initials(name){
  const parts=name.trim().split(/\s+/);
  return [parts[0],parts.length>1?parts.at(-1):''].map(s=>Array.from(s)[0]).join('').toUpperCase();
}
export function applyPreferences(p={}){
  const root=document.documentElement;
  root.dataset.reduce=p.motion==='reduce';
  root.dataset.contrast=p.contrast||'standard';
  root.dataset.size=p.size||'standard';
  root.dataset.theme=p.appearance==='system'?(matchMedia('(prefers-color-scheme:light)').matches?'light':'dark'):p.appearance||'dark';
}
function setAccount(next){
  account=next;
  const link=$('.account-link');
  if(!account)return;
  applyPreferences(account.preferences);
  link.href='/profile';
  link.setAttribute('aria-label','Your profile');
  link.title='Your profile';
  if(location.pathname.startsWith('/profile'))link.setAttribute('aria-current','page');
  link.dataset.colour=account.colour;
  link.textContent=initials(account.name);
  if(account.hasAvatar)get('/api/site/avatar').then(({avatar})=>{
    if(account!==next||!avatar)return;
    const img=new Image();
    img.alt='';
    img.src=avatar;
    link.replaceChildren(img);
  }).catch(()=>{});
}
export const configReady=window.__arthaConfigPromise??=get('/api/site/config').catch(()=>null);
async function loadAccount(config){
  if(!config)throw Error('Account unavailable');
  if(!config.user)return null;
  const {symbols}=await get('/api/site/watchlist');
  return {...config.user,watch:symbols};
}
export const accountReady=configReady.then(loadAccount).then(setAccount).catch(()=>{
  notify('Account unavailable. Reload to try again.');
});
export async function changeAccount(op,fields={}){
  await accountReady;
  const config=await configReady;
  if(!config?.accountsReady)throw Error('Accounts are temporarily unavailable.');
  const route={signup:'register',login:'signin',watch:'watchlist'}[op]||op;
  let data=fields;
  if(op==='password')data={current:fields.current,new:fields.password};
  if(op==='watch')data={action:fields.add?'merge':'remove',symbols:[fields.symbol]};
  const response=await fetch('/api/site/'+route,{method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':config.csrf},
    body:JSON.stringify(data)});
  const result=await response.json();
  if(!response.ok)throw Error(result.error||'Please try again.');
  if(op==='watch')account.watch=result.symbols;
  if(op==='profile')setAccount({...account,...result});
  if(['logout','profile','watch','preferences','delete','password','signout-others'].includes(op)||
    (op==='login'&&!result.challenge)||op==='signup')sessionChannel?.postMessage(op);
  return result;
}
if(sessionChannel)sessionChannel.onmessage=async e=>{
  if(e.data!=='watch'){location.reload();return}
  if(account){
    try{
      account.watch=(await get('/api/site/watchlist')).symbols;
      window.dispatchEvent(new Event('watch-change'));
    }catch{notify('Reload to sync your watchlist.')}
  }
};
addEventListener('pageshow',e=>{if(e.persisted)location.reload()});
addEventListener('storage',e=>{
  if(!account&&e.key==='artha-watch-v1')window.dispatchEvent(new Event('watch-change'));
});
let pendingWatch=Promise.resolve();
export function watchSymbol(symbol,add){
  pendingWatch=pendingWatch.then(async()=>{
    await accountReady;
    if(account===undefined)throw Error('Reload to check your account before saving.');
    if(account)await changeAccount('watch',{symbol,add});
    else{
      const list=new Set(saved('watch'));
      if(add)list.add(symbol);else list.delete(symbol);
      if(!save('watch',[...list]))return false;
    }
    window.dispatchEvent(new Event('watch-change'));
    return true;
  }).catch(error=>{notify(error.message);return false});
  return pendingWatch;
}
export function saved(type){
  if(type==='watch'&&account)return account.watch;
  try{
    const symbols=JSON.parse(localStorage.getItem('artha-'+type+'-v1'));
    return Array.isArray(symbols)?symbols.filter(s=>typeof s==='string'):[];
  }catch{return []}
}
export function save(type,symbols){
  try{
    localStorage.setItem('artha-'+type+'-v1',JSON.stringify(symbols));
    return true;
  }catch{
    notify('Allow local storage to save changes on this device.');
    return false;
  }
}
export const normal=s=>s.toLowerCase().replace(/[^a-z0-9]/g,'');
export function matches(rows,query){
  const term=normal(query);
  if(!term)return [];
  const priority=c=>normal(c.symbol)===term?0:normal(c.name)===term?1:normal(c.symbol).startsWith(term)?2:normal(c.name).startsWith(term)?3:4;
  return rows.filter(c=>normal(c.symbol).includes(term)||normal(c.name).includes(term)).sort((a,b)=>priority(a)-priority(b));
}

const path=location.pathname.replace(/\/$/,'');
document.querySelectorAll('#site-links a').forEach(link=>{
  if(path===link.pathname||path.startsWith(link.pathname+'/'))link.setAttribute('aria-current','page');
});
const launch=()=>$('#site-head .start-search').click();
document.addEventListener('keydown',e=>{
  if(e.key==='/'&&!e.ctrlKey&&!e.altKey&&!e.metaKey&&!e.target.closest('input,select,textarea,[contenteditable],dialog')){
    e.preventDefault();
    launch();
  }
});
document.querySelectorAll('[data-search]').forEach(b=>b.onclick=launch);

for(const box of document.querySelectorAll('.locator')){
  const find=s=>box.querySelector(s);
  const button=find('.start-search'),field=find('.query'),input=find('input');
  const results=find('.matches'),options=find('[role=listbox]');
  let open=false,idx=-1,version=0;
  function setActive(i){
    idx=i;
    options.querySelectorAll('[role=option]').forEach((link,n)=>link.setAttribute('aria-selected',n===i));
    const selected=options.querySelector('[aria-selected=true]');
    if(selected){
      input.setAttribute('aria-activedescendant',selected.id);
      selected.scrollIntoView({block:'nearest',behavior:'instant'});
    }else input.removeAttribute('aria-activedescendant');
  }
  function panel(visible){
    input.setAttribute('aria-expanded',visible);
    results.hidden=!visible;
    if(!visible)options.replaceChildren();
  }
  async function render(){
    const seq=++version;
    const term=input.value.trim();
    setActive(-1);
    if(!term){panel(false);return}
    try{
      const companies=await directory();
      if(!open||version!==seq)return;
      const rows=matches(companies,term);
      const existing=new Map([...options.querySelectorAll('a')].map(el=>[el.dataset.symbol,el]));
      const oldTop=options.getBoundingClientRect().top;
      const positions=new Map();
      for(const company of rows.slice(0,7)){
        const row=existing.get(company.symbol);
        if(row)positions.set(row,row.getBoundingClientRect().top-oldTop);
      }
      const items=rows.map((c,i)=>{
        const row=existing.get(c.symbol)||document.createElement('a');
        if(!row.dataset.symbol){
          row.href=companyUrl(c.symbol);
          if(box.classList.contains('watch-add'))row.onclick=e=>{
            e.preventDefault();
            toggle(false,true);
            box.dispatchEvent(new CustomEvent('pick-company',{detail:c.symbol}));
          };
          row.dataset.symbol=c.symbol;
          row.setAttribute('role','option');
          row.setAttribute('aria-selected','false');
          row.tabIndex=-1;
          row.innerHTML='<span>'+esc(c.name)+'</span><small>'+esc(c.symbol)+'</small>';
        }
        row.id=options.id+'-'+i;
        return row;
      });
      options.replaceChildren(...items);
      if(!items.length)options.innerHTML='<span class="no-match" role="status">No matching company</span>';
      panel(true);
      results.scrollTop=0;
      if(matchMedia('(prefers-reduced-motion: reduce)').matches)return;
      const top=options.getBoundingClientRect().top;
      const shifts=items.slice(0,7).map(el=>positions.has(el)?positions.get(el)-(el.getBoundingClientRect().top-top):null);
      shifts.forEach((dy,i)=>{
        if(dy===0)return;
        const start=dy===null?{opacity:0,transform:'translateY(6px)'}:
          {opacity:.7,transform:'translateY('+Math.max(-36,Math.min(dy,36))+'px)'};
        items[i].animate([start,{opacity:1,transform:'none'}],
          {duration:205,delay:dy===null?i*18:0,easing:'cubic-bezier(.2,.7,.25,1)',fill:'backwards'});
      });
    }catch{
      if(open&&seq===version){panel(true);options.textContent='Search unavailable. Please try again.'}
    }
  }
  function toggle(next,focus=false){
    open=next;
    box.classList.toggle('is-open',next);
    field.inert=!next;
    button.inert=next;
    button.setAttribute('aria-expanded',next);
    panel(false);
    if(next){
      directory().catch(()=>{});
      input.value='';
      input.focus({preventScroll:true});
      const top=box.getBoundingClientRect().top;
      if(box.classList.contains('at-top')&&top<0)window.scrollTo({top:0,behavior:'instant'});
      if(box.classList.contains('at-end')&&top<380)box.scrollIntoView({block:'end',behavior:'instant'});
      render();
    }else if(focus)button.focus({preventScroll:true});
  }
  button.onclick=()=>toggle(true);
  find('.stop-search').onclick=()=>toggle(false,true);
  input.addEventListener('input',render);
  box.addEventListener('keydown',e=>{
    if(e.key==='Escape'){toggle(false,true);return}
    if(e.target!==input||e.isComposing)return;
    const links=options.querySelectorAll('a');
    if(e.key==='Enter'){
      e.preventDefault();
      if(input.value.trim())links[Math.max(idx,0)]?.click();
    }else if(links.length&&['ArrowUp','ArrowDown'].includes(e.key)){
      e.preventDefault();
      setActive(idx<0?(e.key==='ArrowDown'?0:links.length-1):(idx+(e.key==='ArrowDown'?1:-1)+links.length)%links.length);
    }
  });
  document.addEventListener('pointerdown',e=>{if(open&&!box.contains(e.target))toggle(false)});
  document.addEventListener('focusin',e=>{if(open&&!box.contains(e.target))toggle(false)});
}

export function direction(value,previous){
  if(!Number.isFinite(value)||!Number.isFinite(previous)||value===previous)return 'flat';
  return value>previous?'up':'down';
}

// Compare with the starting assumption, even when a typed value extends the bounds.
export function paintRange(input){
  const base=Number(input.defaultValue);
  const trend=direction(input.valueAsNumber,base);
  input.dataset.trend=trend;
  const comparison={up:'above',down:'below',flat:'at'}[trend];
  input.setAttribute('aria-valuetext',input.value+', '+comparison+' starting value '+base);
  return trend;
}
