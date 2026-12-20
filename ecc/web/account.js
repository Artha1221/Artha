import {$,account,accountReady,configReady,changeAccount,initials,date,notify} from './shell.js';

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
      await changeAccount(op,fields);
      done();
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
  submit($('#auth'),create?'signup':'login',()=>location.replace('/profile'));
  // A family of contour lines follows the shape of the Artha mark.
  $('.signature svg').innerHTML=Array.from({length:44},(_,i)=>{
    const t=i/43;
    return `<path opacity="${.22+.73*t}" d="M-50 ${200+120*t} C160 ${230-320*t} 190 ${5+510*t} 410 ${100+90*t} S600 ${265-290*t} 765 ${80-60*t}"/>`;
  }).join('');
}
function watchCount(){
  const n=account.watch.length;
  $('#companies').textContent=n===1?'1 saved company':n+' saved companies';
}
function profile(){
  if(!account)return location.replace('/login');
  $('#profile').hidden=false;
  $('#since').textContent=account.created?'Member since '+date(account.created):'Artha';
  $('#security').closest('.profile-row').hidden=account.google;
  $('#verify').hidden=account.verified;
  if(!account.verified)configReady.then(config=>{
    if(!config?.emailReady)$('#verify').textContent='Email verification is currently offline.';
  });
  $('#display').textContent=account.name;
  watchCount();
  addEventListener('watch-change',watchCount);
  const details=$('#details'),security=$('#security');
  details.elements.name.value=account.name;
  details.elements.email.value=security.elements.email.value=account.email;
  $('#palette').innerHTML=['green','blue','gold','lilac'].map(colour=>
    `<input type="radio" name="colour" data-colour="${colour}" value="${colour}" aria-label="${colour}" ${colour===account.colour?'checked':''}>`).join('');
  function preview(){
    const avatar=$('.monogram');
    avatar.textContent=initials(details.elements.name.value||account.name);
    avatar.dataset.colour=details.elements.colour.value;
  }
  preview();
  details.addEventListener('input',preview);
  submit(details,'profile',()=>{
    details.elements.name.value=account.name;
    $('#display').textContent=account.name;
    preview();
    notify('Profile saved');
  });
  security.querySelectorAll('[data-password]').forEach(passwordField);
  submit(security,'password',()=>{
    security.reset();
    security.querySelectorAll('.password-field input[type=text]').forEach(input=>input.nextElementSibling.click());
    notify('Password updated');
  });
  $('#signout').onclick=async()=>{
    try{
      await changeAccount('logout');
      location.replace('/login');
    }catch(error){notify(error.message)}
  };
}
accountReady.then(()=>{
  if(account===undefined){
    $('#account-loading').innerHTML='Account unavailable. <a href="">Retry</a>';
    return;
  }
  $('#account-loading').hidden=true;
  if(route==='/profile')profile();else access();
});
