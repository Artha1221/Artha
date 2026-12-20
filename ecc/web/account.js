import {$,account,accountReady,configReady,changeAccount,initials,date,notify,get,esc,applyPreferences} from './shell.js';

const route=location.pathname.replace(/\/$/,'');
const create=route==='/signup';
function passwordField(container){
  const label=container.dataset.password;
  const current=label==='Current password';
  const name=current?'current':'password';
  const fresh=!current&&(create||route==='/profile');
  const id=container.closest('form').id+'-'+name;
  container.innerHTML=`<label for="${id}">${label}</label>
    <div class="password-field">
      <input id="${id}" name="${name}" type="password" autocomplete="${fresh?'new':'current'}-password" required minlength="10" maxlength="128" placeholder="${fresh?'At least 10 characters':'Enter your password'}">
      <button type="button" aria-label="Show ${label.toLowerCase()}" aria-controls="${id}">
        <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M2 12Q12 -4 22 12Q12 28 2 12Z"/><circle cx="12" cy="12" r="3"/><path hidden d="M4 4L20 20"/></svg>
      </button>
    </div>`;
  const button=container.querySelector('button'),input=container.querySelector('input');
  if(fresh){
    const hint=document.createElement('small');
    input.closest('.password-field').after(hint);
    input.addEventListener('input',()=>{
      const n=input.value.length;
      hint.textContent=!n?'':n<10?(10-n)+' more characters required':n<16?'Length accepted. A longer unique phrase is stronger.':'Good length. Use a unique passphrase.';
    });
    input.form.addEventListener('reset',()=>hint.textContent='');
  }
  button.onclick=()=>{
    const show=input.type==='password';
    input.type=show?'text':'password';
    button.setAttribute('aria-label',(show?'Hide ':'Show ')+label.toLowerCase());
    button.querySelector('path:last-child').toggleAttribute('hidden',!show);
  };
}
function submit(form,op,done){
  const button=form.querySelector('[type=submit]'),message=form.querySelector('[role=status]');
  form.oninput=()=>message.textContent='';
  form.onsubmit=async e=>{
    e.preventDefault();
    if(button.disabled)return;
    const fields=Object.fromEntries(new FormData(form));
    const label=button.textContent;
    button.disabled=true;
    button.textContent='Please wait…';
    message.textContent='';
    try{
      const result=await changeAccount(typeof op==='function'?op():op,form.payload?form.payload(fields):fields);
      await done(result);
    }catch(error){
      message.textContent=error.message;
    }finally{
      button.disabled=false;
      button.textContent=label;
    }
  };
}
function access(){
  if(account)return location.replace('/profile');
  $('#access').hidden=false;
  $('#greeting').textContent=create?'Create account':'Welcome back';
  $('#switch').innerHTML=create?'Already a member? <a href="/login">Log in</a>':'New to Artha? <a href="/signup">Sign up</a>';
  $('#signup-name').hidden=!create;
  $('#recover').hidden=create;
  if(!create)configReady.then(config=>{
    if(!config?.emailReady){
      $('#recover').href='/contact';
      $('#recover').textContent='Email recovery is offline. Contact support';
    }
  });
  const name=$('#signup-name input');
  name.required=create;
  name.disabled=!create;
  passwordField($('#auth [data-password]'));
  $('#auth [type=submit]').textContent=create?'Sign up':'Log in';
  submit($('#auth'),create?'signup':'login',result=>{
    if(result.challenge){
      $('#second').hidden=false;
      const input=$('#second input');
      input.disabled=false;
      input.required=true;
      input.focus();
      return;
    }
    if(create){
      try{sessionStorage.setItem('artha-registration',result.verificationSent?'sent':'failed')}catch{}
    }
    location.replace(create?'/profile#security':'/profile');
  });
  // A family of contour lines follows the shape of the Artha mark.
  $('.signature svg').innerHTML=Array.from({length:44},(_,i)=>{
    const t=i/43;
    return `<path opacity="${.22+.73*t}" d="M-50 ${200+120*t} C160 ${230-320*t} 190 ${5+510*t} 410 ${100+90*t} S600 ${265-290*t} 765 ${80-60*t}"/>`;
  }).join('');
}

const sections={
  identity:['My profile','M20 21v-2a8 6 0 0 0-16 0v2 M16 7a4 4 0 1 1-8 0 4 4 0 1 1 8 0'],
  security:['Security & sign-in','M12 2l8 3v6q0 7-8 11-8-4-8-11V5z M9 11l2 2 4-4'],
  privacy:['Privacy','M5 10h14v11H5z M8 10V7a4 4 0 0 1 8 0v3 M12 15v2'],
  preferences:['Preferences','M3 6h5m4 0h9M3 18h10m4 0h4M8 3v6h4V3zM13 15v6h4v-6z'],
  notifications:['Notifications','M4 17h16l-2-4V9a6 6 0 0 0-12 0v4zM10 20q2 2 4 0'],
  data:['Plan & data','M3 5h18v14H3zM3 10h18M7 15h4']
};
function navigate(){
  const nav=$('.settings-side nav');
  nav.innerHTML=Object.entries(sections).map(([id,[title,path]])=>
    `<a href="#${id}"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="${path}"/></svg>${title}</a>`).join('');
  function show(move){
    const hash=location.hash.slice(1);
    const id=Object.hasOwn(sections,hash)?hash:'identity';
    for(const link of nav.children){
      if(link.hash==='#'+id)link.setAttribute('aria-current','page');
      else link.removeAttribute('aria-current');
    }
    document.querySelectorAll('[data-panel]').forEach(panel=>panel.hidden=panel.dataset.panel!==id);
    $('#profile h1').innerHTML=sections[id][0]+'<em>.</em>';
    document.title=sections[id][0]+' | Artha';
    if(move){
      $('#profile h1').focus({preventScroll:true});
      scrollTo(0,0);
    }
  }
  nav.onclick=e=>{
    const a=e.target.closest('a');
    if(!a||e.ctrlKey||e.metaKey)return;
    e.preventDefault();
    history.pushState(null,'',a.hash);
    show(true);
  };
  addEventListener('hashchange',()=>show(true));
  show(false);
}
function action(selector,handler){
  const button=$(selector);
  button.onclick=async()=>{
    button.disabled=true;
    try{await handler()}catch(err){notify(err.message)}
    finally{button.disabled=false}
  };
}
function identity(state){
  const form=$('#details'), fields=form.elements, photos=state.identity;
  for(const [key,value] of Object.entries(photos)){
    if(fields.namedItem(key))fields.namedItem(key).value=value;
  }
  fields.name.value=account.name;
  fields.handle.value=state.handle;
  function handleLock(){
    fields.handle.readOnly=!!state.handle||!account.verified;
    $('#handle-hint').textContent=state.handle?'Locked after first save.':account.verified?
      'Optional. Permanent once saved.':'Verify your email to claim a handle.';
  }
  handleLock();
  $('#palette').innerHTML=['green','blue','gold','lilac'].map(colour=>
    `<input type="radio" name="colour" data-colour="${colour}" value="${colour}" aria-label="${colour}" ${colour===account.colour?'checked':''}>`).join('');
  $('#banner svg').innerHTML=Array.from({length:52},(_,i)=>{
    const t=i/51;
    return `<path opacity="${.32+.6*t}" d="M-40 ${135+t*115} C200 ${-180+t*350} 310 ${380-t*280} 510 ${84+t*80} S730 ${-70+t*290} 850 ${72+t*120}"/>`;
  }).join('');
  function preview(){
    for(const el of document.querySelectorAll('.monogram')){
      el.dataset.colour=fields.colour.value;
      el.textContent=initials(fields.name.value||account.name);
      if(photos.avatar){
        const img=new Image();
        img.src=photos.avatar;
        img.alt=photos.avatarAlt||'';
        el.replaceChildren(img);
      }
    }
    const cover=$('#banner img');
    cover.hidden=!photos.cover;
    if(photos.cover)cover.src=photos.cover;
    else cover.removeAttribute('src');
    cover.alt=photos.coverAlt||'';
    form.querySelector('.monogram').setAttribute('aria-hidden',String(!photos.avatar));
  }
  fields.name.oninput=preview;
  $('#palette').onchange=preview;
  preview();
  const panel=$('#crop'),file=$('#crop input'),alt=$('#description'),error=$('#crop small');
  const [zoom,x,y]=document.querySelectorAll('#adjust input');
  let target,image;
  function crop(){
    if(!image)return;
    const canvas=document.createElement('canvas');
    const w=canvas.width=target==='avatar'?256:1120;
    const h=canvas.height=target==='avatar'?256:280;
    const scale=Math.max(w/image.width,h/image.height)*Number(zoom.value);
    canvas.getContext('2d').drawImage(image,(w-image.width*scale)*x.value,(h-image.height*scale)*y.value,image.width*scale,image.height*scale);
    photos[target]=canvas.toDataURL('image/jpeg',.82);
    preview();
  }
  for(const button of document.querySelectorAll('[data-edit]'))button.onclick=()=>{
    target=button.dataset.edit;
    panel.hidden=false;
    $('#crop h2').textContent=target==='avatar'?'Profile photo':'Cover image';
    alt.value=photos[target+'Alt']||'';
    file.value=error.textContent='';
    $('#adjust').hidden=true;
    image?.close();
    image=null;
    file.focus();
  };
  alt.oninput=()=>{photos[target+'Alt']=alt.value;preview()};
  file.onchange=async()=>{
    const blob=file.files[0];
    if(!blob)return;
    error.textContent='';
    if(blob.size>8*1024*1024||!['image/png','image/jpeg','image/webp'].includes(blob.type)){
      error.textContent='Use a JPEG, PNG or WebP under 8 MB.';return;
    }
    try{
      const bitmap=await createImageBitmap(blob);
      if(file.files[0]!==blob){bitmap.close();return}
      image?.close();image=bitmap;
      zoom.value=1;x.value=y.value=.5;
      $('#adjust').hidden=false;
      crop();
    }catch{error.textContent='This image could not be opened.'}
  };
  $('#adjust').oninput=crop;
  $('#remove-image').onclick=()=>{
    photos[target]=photos[target+'Alt']=alt.value=file.value='';
    image?.close();image=null;
    $('#adjust').hidden=true;
    preview();
  };
  $('#finish-crop').onclick=()=>panel.hidden=true;
  form.payload=data=>({...data,...Object.fromEntries(['cover','avatar','avatarAlt','coverAlt'].map(k=>[k,photos[k]||'']))});
  submit(form,'profile',result=>{
    fields.name.value=$('#display').textContent=result.name;
    fields.handle.value=state.handle=result.handle;
    handleLock();
    panel.hidden=true;
    notify('Profile saved');
  });
}
function timestamp(seconds,p){
  const timeZone=p.zone==='local'?undefined:p.zone||'Asia/Kolkata';
  const d=new Date(seconds*1000);
  const locale=p.dates==='iso'?'sv-SE':p.dates||'en-IN';
  const day=d.toLocaleDateString(locale,{timeZone,dateStyle:p.dates==='iso'?'short':'medium'});
  return day+' · '+d.toLocaleTimeString(locale,{timeZone,hour:'numeric',minute:'2-digit',hour12:p.clock!=='24',timeZoneName:'short'});
}
function devices(state){
  $('#devices').innerHTML=state.sessions.map(s=>{
    const info=[s.browser||'Earlier session',s.platform,s.country].filter(Boolean).join(' · ');
    return `<div class="row"><div>${esc(info)}<small>${s.at?esc(timestamp(s.at,account.preferences||{})):''}</small></div>${s.current?'<em>This device</em>':''}</div>`;
  }).join('');
  $('#others').hidden=state.sessions.length<2;
}

function security(state,config){
  const verified=account.verified;
  let status='Unverified';
  try{
    const sent=sessionStorage.getItem('artha-registration');
    sessionStorage.removeItem('artha-registration');
    if(sent==='sent')status='Check your inbox to confirm this address.';
    if(sent==='failed')status='Your account is ready. The confirmation email could not be sent. Try again below.';
  }catch{}
  $('#verified').textContent=verified?'Verified':config.emailReady?status:'Verification emails are currently unavailable.';
  $('#verify').hidden=verified||!config.emailReady;
  action('#verify',async()=>{
    await changeAccount('verify');
    $('#verified').textContent='Verification sent. Check your inbox and spam folder.';
    $('#verify').hidden=true;
  });
  devices(state);
  action('#others',async()=>{
    await changeAccount('signout-others');
    state.sessions=state.sessions.filter(s=>s.current);
    devices(state);
    notify('Other sessions signed out');
  });
  $('#google-access').hidden=!account.google;
  $('#local-access').hidden=account.google;
  if(account.google)return;
  const password=$('#security');
  password.elements.email.value=account.email;
  password.querySelectorAll('[data-password]').forEach(passwordField);
  submit(password,'password',()=>{
    password.reset();
    password.querySelectorAll('input[type=text]').forEach(input=>input.nextElementSibling.click());
    state.sessions=state.sessions.filter(s=>s.current);
    devices(state);
    notify('Password updated');
  });
  const form=$('#factor');
  form.hidden=!state.mfa&&(!verified||!state.canEnroll);
  $('#disable-code').hidden=form.elements.code.disabled=!state.mfa;
  form.elements.code.required=state.mfa;
  $('#factor-state').textContent=state.mfa?'On · Authenticator app':!verified?'Verify your email to set up an authenticator app.':state.canEnroll?'Off · Require a code when signing in.':'Setup is temporarily unavailable.';
  if(state.mfa)form.querySelector('button').textContent='Turn off two-factor authentication';
  submit(form,state.mfa?'mfa-disable':'mfa-start',result=>{
    form.reset();
    if(state.mfa)return location.reload();
    form.hidden=true;
    $('#enrol').hidden=false;
    $('#qr').src=result.qr;
    $('#manual').textContent=result.secret;
  });
  submit($('#enrol'),'mfa-enable',result=>{
    $('#enrol').reset();
    $('#enrol').hidden=true;
    $('#qr').removeAttribute('src');
    $('#manual').textContent='';
    $('#codes').hidden=false;
    $('#codes pre').textContent=result.codes.join('\n');
    $('#factor-state').textContent='On · Authenticator app';
    $('#codes button').onclick=()=>location.reload();
    $('#erase [name=code]').disabled=false;
    $('#erase [name=code]').parentElement.hidden=false;
    state.sessions=state.sessions.filter(s=>s.current);
    devices(state);
  });
}
function options(state){
  const prefs=$('#prefs'), privacy=$('#privacy');
  function update(){
    const p=account.preferences||{};
    $('.email').textContent=p.privacy==='masked'?account.email[0]+'•••@'+account.email.split('@').at(-1):account.email;
    $('#since').textContent=account.created?'Joined '+date(account.created):'Artha';
    devices(state);
  }
  for(const form of [prefs,privacy]){
    for(const [key,value] of Object.entries(account.preferences||{})){
      if(form.elements[key])form.elements[key].value=value;
    }
    submit(form,'preferences',()=>{
      account.preferences={...account.preferences,...Object.fromEntries(new FormData(form))};
      update();
      notify('Settings saved');
    });
  }
  prefs.onchange=()=>{
    const p=Object.fromEntries(new FormData(prefs));
    applyPreferences(p);
    $('#sample').textContent=timestamp(Date.now()/1000,p);
  };
  prefs.onchange();
  update();
}
function dataControls(state,config){
  const digest=$('#digest'),toggle=digest.elements.emailDigest;
  toggle.checked=state.emailDigest;
  toggle.disabled=!state.emailDigest&&(!account.verified||!config.emailReady);
  digest.querySelector('button').hidden=toggle.disabled;
  $('#digest-note').textContent=!account.verified?'Verify your email in Security to receive alerts.':!config.emailReady?'Email delivery is unavailable.':'Sent to your verified sign-in email.';
  digest.payload=()=>({action:'prefs',emailDigest:toggle.checked});
  submit(digest,'alerts',()=>notify('Notifications saved'));
  $('#companies').textContent=account.watch.length===1?'1 saved company':account.watch.length+' saved companies';
  $('#tier').textContent=(account.plan||'free').replace(/^./,c=>c.toUpperCase())+' plan';
  action('#download',async()=>{
    const result=await changeAccount('export');
    const a=document.createElement('a');
    a.href=URL.createObjectURL(new Blob([JSON.stringify(result,null,2)],{type:'application/json'}));
    a.download='artha-account.json';
    a.click();
    setTimeout(()=>URL.revokeObjectURL(a.href),10000);
  });
  const form=$('#erase');
  for(const [key,hide] of [['password',account.google],['code',!state.mfa]]){
    form.elements[key].disabled=form.elements[key].parentElement.hidden=hide;
  }
  $('#delete-start').onclick=()=>{form.hidden=false;$('#delete-start').hidden=true;form.elements.confirm.focus()};
  $('#cancel').onclick=()=>{form.reset();form.hidden=true;$('#delete-start').hidden=false};
  submit(form,'delete',()=>location.replace('/'));
}
async function profile(){
  if(!account)return location.replace('/login');
  const [config,state]=await Promise.all([configReady,get('/api/site/settings')]);
  $('#display').textContent=account.name;
  navigate();
  identity(state);
  security(state,config);
  options(state);
  dataControls(state,config);
  action('#signout',async()=>{await changeAccount('logout');location.replace('/login')});
  $('#profile').hidden=false;
}
accountReady.then(async()=>{
  if(account===undefined)throw Error('Account unavailable');
  if(route==='/profile')await profile();else access();
  $('#account-loading').hidden=true;
}).catch(()=>{
  $('#account-loading').innerHTML='Account unavailable. <a href="">Retry</a>';
});
