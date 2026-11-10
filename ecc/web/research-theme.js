(() => {
 const key='artha-research-theme',root=document.documentElement;
 let preference;try{preference=localStorage.getItem(key);}catch{}
 root.dataset.researchTheme=preference==='light'?'light':'dark';
 document.addEventListener('DOMContentLoaded',()=>{
  let select=document.querySelector('.research-theme');
  if(!select){select=document.createElement('select');select.className='research-theme';select.setAttribute('aria-label','Color theme');select.innerHTML='<option value="light">Light</option><option value="dark">Dark</option>';(document.querySelector('nav .links')||document.body).append(select);}
  function artwork(){
   const picture=document.querySelector('.hero-market');if(!picture)return;
   const path=root.dataset.researchTheme==='light'?'/market-motion-light.svg':'/market-motion.svg';
   picture.querySelector('img').src=path;
   picture.querySelector('source').srcset=path+'#still';
  }
  artwork();
  select.value=root.dataset.researchTheme;select.hidden=false;
  select.addEventListener('change',()=>{root.dataset.researchTheme=select.value;artwork();try{localStorage.setItem(key,select.value);}catch{}document.dispatchEvent(new Event('research-theme-change'));});
 });
})();
