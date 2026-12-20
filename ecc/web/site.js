const isMailLink=/^\/account\/(verify|reset)\/?$/.test(location.pathname);
if(isMailLink&&location.search)history.replaceState(null,'',location.pathname);
const configPromise = (window.__arthaConfigPromise ||= fetch('/api/site/config').then(r => r.ok ? r.json() : null).catch(() => null));
const config = await configPromise;
const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const post = async (route, data) => {
  const r = await fetch(`/api/site/${route}`, {method: 'POST', headers: {'Content-Type': 'application/json', 'X-CSRF-Token': config.csrf}, body: JSON.stringify(data)});
  const result = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(result.error || 'Please try again later.');
  return result;
};
if (config?.signedIn) {
  document.querySelectorAll('[data-account-link]').forEach(a => a.textContent = 'My account');
}
const manager = document.getElementById('api-key-manager');
if (manager) {
  document.querySelectorAll('[data-copy-target]').forEach(button => {
    button.addEventListener('click', async () => {
      const target = document.getElementById(button.dataset.copyTarget);
      try {
        await navigator.clipboard.writeText(target.textContent);
        button.textContent = 'Copied!';
      } catch {
        window.getSelection().selectAllChildren(target);
        button.textContent = 'Copy manually';
      }
      setTimeout(() => button.textContent = 'Copy', 2000);
    });
  });
  initKeyManager(manager);
}

async function initKeyManager(box) {
  const status = box.querySelector('#api-key-status');
  if (!config?.accountsReady) {
    status.textContent = 'Account services are unavailable. Please reload the page and try again later.';
    return;
  }
  if (!config.signedIn) {
    status.textContent = 'Sign in or create a free account to generate an artha_... API key instantly.';
    box.querySelector('#api-key-login').hidden = false;
    return;
  }
  const controls = box.querySelector('fieldset'), form = box.querySelector('form');
  const reveal = box.querySelector('#api-key-reveal'), value = box.querySelector('#api-key-value');
  const table = box.querySelector('tbody'), usage = box.querySelector('#api-key-usage');
  function render(payload) {
    const keys = payload.keys, max = Number(payload.maxKeys ?? box.dataset.maxKeys);
    box.querySelector('#api-key-slots').textContent = `${Math.max(0, max - keys.length)} of ${max} slots remaining`;
    if (usage && payload.limit != null) usage.textContent = `Used Today / ${payload.limit}`;
    form.querySelector('button').disabled = keys.length >= max;
    table.innerHTML = keys.map(k => `<tr><td>${esc(k.label)}</td><td><code>${esc(k.prefix)}</code></td>
      <td>${esc(k.created)}</td><td>${esc(k.usedToday)}</td>
      <td><button class="btn btn--danger" type="button" data-revoke="${esc(k.id)}" aria-label="Revoke ${esc(k.label)}">Revoke</button></td></tr>`).join('')
      || '<tr><td colspan="5">No active keys yet.</td></tr>';
  }
  function clearKey() {
    value.textContent = '';
    reveal.hidden = true;
  }
  async function change(data) {
    controls.disabled = true;
    status.textContent = '';
    try {
      const result = await post('api-keys', data);
      if (result.key) {
        value.textContent = result.key;
        reveal.querySelector('button').textContent = 'Copy';
        reveal.dataset.id = result.record.id;
        reveal.hidden = false;
        form.reset();
      } else {
        if (data.id === reveal.dataset.id) clearKey();
        status.textContent = 'API key revoked.';
      }
      render(result);
    } catch (error) { status.textContent = error.message; }
    finally { controls.disabled = false; }
  }
  try {
    const response = await fetch('/api/site/api-keys');
    if (!response.ok) throw new Error();
    render(await response.json());
  } catch {
    status.textContent = 'Could not load API keys. Refresh the page to try again.';
    return;
  }
  status.textContent = '';
  controls.hidden = false;
  window.addEventListener('pagehide', clearKey);
  form.addEventListener('submit', event => {
    event.preventDefault();
    change({action: 'create', label: form.elements.label.value.trim()});
  });
  table.addEventListener('click', event => {
    const button = event.target.closest('[data-revoke]');
    if (button && confirm('Revoke this API key? Applications using it will lose access immediately.')) {
      change({action: 'revoke', id: button.dataset.revoke});
    }
  });
}

const account = document.getElementById('account-status');
const googleSlot = document.getElementById('google-signin');
if (googleSlot && !config?.signedIn && config?.googleClientId) {
  const script = document.createElement('script'); script.src = 'https://accounts.google.com/gsi/client';
  script.onload = () => {
    google.accounts.id.initialize({client_id: config.googleClientId, nonce: config.csrf, callback: async response => {
      try { await post('login', {credential: response.credential}); location.assign('/profile'); } catch (e) { account.textContent = e.message; }
    }});
    google.accounts.id.renderButton(googleSlot, {theme: 'filled_black', size: 'large', text: 'continue_with', width: Math.min(400, Math.max(240, Math.floor(googleSlot.getBoundingClientRect().width || googleSlot.clientWidth || 320)))});
  };
  script.onerror = () => { account.textContent = 'Google sign-in could not load. Use your email and password instead.'; };
  document.head.appendChild(script);
}
document.querySelectorAll('[data-reveal-password]').forEach(b => b.addEventListener('click', () => {
  const input = document.getElementById(b.getAttribute('aria-controls')), show = input.type === 'password';
  input.type = show ? 'text' : 'password'; b.setAttribute('aria-pressed', show); b.textContent = show ? 'Hide' : 'Show';
}));
function check(input) {
  const label = input.labels[0].textContent, v = input.validity;
  const message = v.valueMissing ? `${label} is required.` : v.typeMismatch ? 'Write the email as name@example.com.' : v.tooShort ? `Use at least ${input.minLength} characters.` : '';
  input.setAttribute('aria-invalid', String(Boolean(message)));
  document.getElementById(input.getAttribute('aria-describedby')).textContent = message;
  return !message;
}

const feedbackPath = location.pathname.replace(/\/+$/, '');
if (feedbackPath === '/feedback') {
  const params = new URLSearchParams(location.search);
  const topic = document.getElementById('feedback-topic');
  const page = (params.get('page') || '').trim();
  if (topic) {
    const choice = [...topic.options].find(option => option.value === params.get('topic'));
    if (choice) choice.defaultSelected = true;
    if (page.startsWith('/') && !page.startsWith('//') && page.length <= 200) {
      document.getElementById('feedback-page').value = page;
    }
  }
  const rateInp = document.getElementById('feedback-rating');
  const rateBtns = [...document.querySelectorAll('.fb-rating-pills button')];
  const setPageRate = val => {
    if (rateInp) rateInp.value = val;
    rateBtns.forEach(b => b.setAttribute('aria-pressed', String(b.value === val)));
  };
  rateBtns.forEach(b => b.addEventListener('click', () => setPageRate(rateInp?.value === b.value ? '' : b.value)));
  document.querySelector('form[data-route="feedback"]')?.addEventListener('reset', () => setPageRate(''));
}
document.querySelectorAll('form[data-route]').forEach(form => {
  const inputs = form.noValidate ? [...form.querySelectorAll('input:not([type=hidden])')] : [];
  inputs.forEach(input => {
    input.addEventListener('blur', () => { if (input.value) check(input); });
    input.addEventListener('input', () => { if (input.getAttribute('aria-invalid') === 'true') check(input); });
  });
  form.addEventListener('submit', async e => {
    e.preventDefault();
    const status = form.querySelector('.form-status') || account, button = form.querySelector('[type=submit]');
    const bad = inputs.filter(input => !check(input));
    if (bad.length) { bad[0].focus(); return; }
    status.classList.remove('is-error');
    if (!config) { status.textContent = 'Connection unavailable. Please refresh and try again.'; status.classList.add('is-error'); return; }
    button.disabled = true; status.textContent = '';
    try {
      const data = Object.fromEntries(new FormData(form));
      if ('everywhere' in form.dataset) data.everywhere = '1';
      await post(form.dataset.route, data);
      if (!form.dataset.done) return location.assign('/profile');
      status.textContent = form.dataset.done;
      if (isMailLink && form.dataset.route !== 'forgot') form.hidden = true;
      form.reset();
    } catch (error) { status.textContent = error.message; status.classList.add('is-error'); }
    finally { button.disabled = false; }
  });
  form.querySelector('[data-wait-for-handler]')?.removeAttribute('disabled');
});
const form = document.getElementById('contact-form');
if (form) form.addEventListener('submit', async e => {
  e.preventDefault(); const status = document.getElementById('contact-status'), button = form.querySelector('button');
  if (!config) { status.textContent = 'Connection unavailable. Please refresh and try again.'; return; }
  button.disabled = true; status.textContent = 'Sending…';
  try { await post('contact', Object.fromEntries(new FormData(form))); status.textContent = 'Your message has been sent. Thank you.'; form.reset(); }
  catch (error) { status.textContent = error.message; }
  finally { button.disabled = false; }
});
let analyticsLoaded = false;
function analytics() {
  if (analyticsLoaded || !/^G-[A-Z0-9]+$/.test(config?.analyticsId || '')) return;
  analyticsLoaded = true; window.dataLayer = window.dataLayer || [];
  window.gtag = function () { dataLayer.push(arguments); };
  gtag('js', new Date()); gtag('config', config.analyticsId, {allow_google_signals: false, allow_ad_personalization_signals: false});
  const script = document.createElement('script'); script.src = `https://www.googletagmanager.com/gtag/js?id=${config.analyticsId}`; script.async = true; document.head.appendChild(script);
}
function cookieChoice() { try { return localStorage.getItem('artha-analytics'); } catch { return 'denied'; } }
function choose(value) {
  try { localStorage.setItem('artha-analytics', value); } catch {}
  if (value === 'granted') analytics();
  else if (config?.analyticsId) {
    window[`ga-disable-${config.analyticsId}`] = true;
    for (const cookie of document.cookie.split(';')) {
      const name = cookie.split('=')[0].trim();
      if (name === '_ga' || name.startsWith('_ga_')) {
        document.cookie = `${name}=; Max-Age=0; Path=/`;
        document.cookie = `${name}=; Max-Age=0; Path=/; Domain=${location.hostname}`;
      }
    }
  }
}
function consent() {
  document.getElementById('cookie-choice')?.remove();
  const box = document.createElement('section'); box.id = 'cookie-choice'; box.className = 'cookie-choice'; box.setAttribute('aria-label', 'Analytics preferences');
  box.innerHTML = '<p>Allow optional analytics to help us understand how Artha is used? <a href="/privacy">Privacy policy</a></p><button class="btn" data-value="granted">Allow analytics</button><button class="btn" data-value="denied">Decline</button>';
  if (!config?.analyticsId) box.innerHTML = '<p>Optional analytics is not currently enabled.</p><button class="btn">Close</button>';
  box.querySelectorAll('button').forEach(b => b.onclick = () => { if (b.dataset.value) { if (config?.analyticsId) window[`ga-disable-${config.analyticsId}`] = b.dataset.value !== 'granted'; choose(b.dataset.value); } box.remove(); });
  document.body.appendChild(box);
}
document.querySelectorAll('[data-cookie-settings]').forEach(b => b.onclick = consent);
if (!isMailLink && config?.analyticsId) { if (cookieChoice() === 'granted') analytics(); else if (!cookieChoice()) consent(); }
