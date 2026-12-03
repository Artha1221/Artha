const configPromise = (window.__arthaConfigPromise ||= fetch('/api/site/config').then(r => r.ok ? r.json() : null).catch(() => null));
const config = await configPromise;
const post = async (route, data) => {
  const r = await fetch(`/api/site/${route}`, {method: 'POST', headers: {'Content-Type': 'application/json', 'X-CSRF-Token': config.csrf}, body: JSON.stringify(data)});
  const result = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(result.error || 'Please try again later.');
  return result;
};
if (config?.signedIn) {
  document.querySelectorAll('[data-account-link]').forEach(a => a.textContent = 'My account');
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

// Global top-bar live autocomplete search across all 527 NSE stocks
(() => {
  const input = document.getElementById('global-nav-search');
  const dd = input?.closest('.nav-search')?.querySelector('.nav-search-dd');
  if (!input || !dd) return;
  let dir = null, hits = [], activeIdx = -1, fetching = false;
  const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

  async function ensureDirectory() {
    if (dir || fetching) return dir;
    fetching = true;
    try {
      const pageData = JSON.parse(document.getElementById('page-data')?.textContent || '{}');
      if (Array.isArray(pageData.registry) && pageData.registry.length) {
        dir = pageData.registry.map(r => Array.isArray(r)
          ? { symbol: r[0], name: r[1], sector: r[2], subtype: r[3], coverage: Boolean(r[4]) }
          : r);
      } else {
        const res = await fetch('/api/research/directory');
        if (res.ok) dir = await res.json();
      }
    } catch {}
    fetching = false;
    return dir;
  }

  function render() {
    const q = input.value.trim().toLowerCase();
    if (!q || !dir) { dd.hidden = true; dd.innerHTML = ''; hits = []; activeIdx = -1; return; }
    hits = dir.filter(c => `${c.symbol} ${c.name} ${c.sector} ${c.subtype}`.toLowerCase().includes(q))
      .sort((a, b) => Number(Boolean(b.coverage)) - Number(Boolean(a.coverage)) || (a.symbol.toLowerCase().startsWith(q) ? -1 : 0) - (b.symbol.toLowerCase().startsWith(q) ? -1 : 0) || a.name.localeCompare(b.name))
      .slice(0, 7);
    dd.hidden = false;
    dd.innerHTML = hits.length
      ? hits.map((c, i) => `<li><a class="nav-search-item" href="/companies/${encodeURIComponent(c.symbol)}" aria-selected="${i === activeIdx}"><span><b>${esc(c.name)}</b> <span style="opacity:.72;font-size:11.5px">${esc(c.symbol)} · ${esc(c.sector)}</span></span><span class="nav-search-badge ${c.coverage ? '' : 'core'}">${c.coverage ? 'Full' : 'Core'}</span></a></li>`).join('')
      : `<li style="padding:10px 12px;font-size:12.5px;opacity:.72">No match — press Enter to search directory</li>`;
  }

  input.addEventListener('focus', () => ensureDirectory().then(render));
  input.addEventListener('input', () => ensureDirectory().then(render));
  input.addEventListener('keydown', e => {
    if (e.key === 'ArrowDown' && hits.length) { e.preventDefault(); activeIdx = (activeIdx + 1) % hits.length; render(); }
    else if (e.key === 'ArrowUp' && hits.length) { e.preventDefault(); activeIdx = (activeIdx - 1 + hits.length) % hits.length; render(); }
    else if (e.key === 'Escape') { dd.hidden = true; input.blur(); }
    else if (e.key === 'Enter' && input.value.trim()) {
      e.preventDefault();
      const picked = hits[activeIdx >= 0 ? activeIdx : 0];
      location.assign(picked ? `/companies/${encodeURIComponent(picked.symbol)}` : `/search?q=${encodeURIComponent(input.value.trim())}`);
    }
  });
  document.addEventListener('keydown', e => {
    if (e.key === '/' && !e.ctrlKey && !e.metaKey && !e.altKey && !/^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement?.tagName || '')) {
      e.preventDefault();
      input.focus();
    }
  });
  document.addEventListener('click', e => { if (!e.target.closest('.nav-search')) dd.hidden = true; });
})();
