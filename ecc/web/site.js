const config = await fetch('/api/site/config').then(r => r.ok ? r.json() : null).catch(() => null);
const post = async (route, data) => {
  const r = await fetch(`/api/site/${route}`, {method: 'POST', headers: {'Content-Type': 'application/json', 'X-CSRF-Token': config.csrf}, body: JSON.stringify(data)});
  const result = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(result.error || 'Please try again later.');
  return result;
};
if (config?.signedIn) {
  document.querySelectorAll('[data-account-link]').forEach(a => a.textContent = 'My account');
  document.querySelectorAll('[data-account-new]').forEach(a => a.hidden = true);
}
const account = document.getElementById('account-status');
const googleSlot = document.getElementById('google-signin');
if (googleSlot && config?.googleClientId) {
  const script = document.createElement('script'); script.src = 'https://accounts.google.com/gsi/client';
  script.onload = () => {
    google.accounts.id.initialize({client_id: config.googleClientId, nonce: config.csrf, callback: async response => {
      try { await post('login', {credential: response.credential}); location.assign('/account'); } catch (e) { account.textContent = e.message; }
    }});
    google.accounts.id.renderButton(googleSlot, {theme: 'filled_black', size: 'large', text: 'continue_with', width: googleSlot.clientWidth});
  };
  script.onerror = () => { account.textContent = 'Google sign-in could not load. Use your email and password instead.'; };
  document.head.appendChild(script);
}
document.getElementById('logout')?.addEventListener('click', async () => {
  try { await post('logout', {}); location.assign('/account'); } catch (e) { document.querySelector('.account__head p').textContent = e.message; }
});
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
document.querySelectorAll('form[data-route]').forEach(form => {
  const inputs = [...form.querySelectorAll('input:not([type=hidden])')];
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
      if (!form.dataset.done) return location.assign('/account');
      status.textContent = form.dataset.done; form.reset();
    } catch (error) { status.textContent = error.message; status.classList.add('is-error'); }
    finally { button.disabled = false; }
  });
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
if (config?.analyticsId) { if (cookieChoice() === 'granted') analytics(); else if (!cookieChoice()) consent(); }
