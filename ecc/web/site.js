const configPromise = (window.__arthaConfigPromise ||= fetch('/api/site/config').then(r => r.ok ? r.json() : null).catch(() => null));
const config = await configPromise;
const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const post = async (route, data) => {
  const r = await fetch(`/api/site/${route}`, {method: 'POST', headers: {'Content-Type': 'application/json', 'X-CSRF-Token': config.csrf}, body: JSON.stringify(data)});
  const result = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(result.error || 'Please try again later.');
  return result;
};
if (config?.signedIn && config.user) {
  const u = config.user;
  const display = u.nickname ? `@${u.nickname}` : (u.name || u.email || 'Account');
  const initials = (u.name || u.email || 'A').trim().split(/\s+/).slice(0, 2).map(s => s[0]?.toUpperCase() || '').join('') || 'A';
  const avatarInner = u.avatar
    ? `<img src="${esc(u.avatar)}" alt="" referrerpolicy="no-referrer">`
    : `<span aria-hidden="true">${esc(initials)}</span>`;
  const manageSvg = '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9c.26.6.85 1 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/></svg>';
  const outSvg = '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4M16 17l5-5-5-5M21 12H9"/></svg>';
  document.querySelectorAll('[data-account-link]').forEach(a => {
    const wrap = document.createElement('div');
    wrap.className = 'ar-profile-menu';
    wrap.setAttribute('data-account-link', '');
    wrap.innerHTML = `<button type="button" class="ar-profile-btn" aria-haspopup="menu" aria-expanded="false" aria-label="Profile menu">${avatarInner}</button>
<div class="ar-profile-dd" role="menu" hidden>
  <div class="ar-profile-head"><strong>${esc(display)}</strong><span>${esc(u.email || '')}</span></div>
  <a class="ar-profile-item" role="menuitem" href="/account">${manageSvg}<span>Manage your account</span></a>
  <button type="button" class="ar-profile-item ar-profile-item--danger" role="menuitem" data-profile-signout>${outSvg}<span>Sign out</span></button>
</div>`;
    a.replaceWith(wrap);
    const btn = wrap.querySelector('.ar-profile-btn');
    const dd = wrap.querySelector('.ar-profile-dd');
    const img = btn.querySelector('img');
    if (img) img.onerror = () => { img.replaceWith(Object.assign(document.createElement('span'), {textContent: initials})); };
    let hideTimer = null, hoverOpenedAt = 0;
    const setOpen = open => {
      clearTimeout(hideTimer);
      dd.hidden = !open;
      btn.setAttribute('aria-expanded', String(open));
    };
    btn.addEventListener('click', e => {
      e.stopPropagation();
      if (!dd.hidden && Date.now() - hoverOpenedAt < 350) return;
      setOpen(dd.hidden);
    });
    wrap.addEventListener('mouseenter', () => {
      if (matchMedia('(hover: hover)').matches && dd.hidden) { hoverOpenedAt = Date.now(); setOpen(true); }
    });
    wrap.addEventListener('mouseleave', () => { if (matchMedia('(hover: hover)').matches) hideTimer = setTimeout(() => setOpen(false), 160); });
    document.addEventListener('click', e => { if (!wrap.contains(e.target)) setOpen(false); });
    document.addEventListener('keydown', e => { if (e.key === 'Escape') setOpen(false); });
    wrap.querySelector('[data-profile-signout]').addEventListener('click', async () => {
      try { await post('logout', {}); location.assign('/'); } catch { location.assign('/account'); }
    });
  });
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
function show2faPrompt(challenge) {
  const panel = document.querySelector('.auth__panel');
  if (!panel) return;
  panel.querySelectorAll('.auth__google, .auth__or, .auth__form, .auth__switch').forEach(el => { el.hidden = true; });
  panel.querySelector('#ah-2fa-login-form')?.remove();
  const title = panel.querySelector('#auth-title');
  if (title) title.textContent = 'Two-factor verification';
  const lede = panel.querySelector('.auth__lede');
  if (lede) lede.textContent = 'Enter the 6-digit code from your authenticator app or an 8-character recovery code.';
  const form = document.createElement('form');
  form.id = 'ah-2fa-login-form';
  form.className = 'auth__form';
  form.innerHTML = `<div class="field"><div class="field__label"><label for="login-2fa-code">Verification code</label></div><div class="field__control"><input id="login-2fa-code" name="code" type="text" inputmode="numeric" autocomplete="one-time-code" maxlength="12" required autofocus placeholder="000000"></div><p class="field__help" id="login-2fa-code-help"></p></div><button class="btn btn--primary btn--block" type="submit">Verify &amp; sign in</button>`;
  panel.appendChild(form);
  if (account) { account.classList.remove('is-error'); account.textContent = ''; }
  form.addEventListener('submit', async e => {
    e.preventDefault();
    const btn = form.querySelector('button'), code = form.elements.code.value.trim();
    if (!code) return;
    btn.disabled = true;
    if (account) { account.classList.remove('is-error'); account.textContent = 'Verifying…'; }
    try {
      await post('2fa-login', {challenge, code});
      location.assign('/');
    } catch (err) {
      if (account) { account.classList.add('is-error'); account.textContent = err.message; }
      btn.disabled = false;
    }
  });
}
const googleSlot = document.getElementById('google-signin');
if (googleSlot && config?.googleClientId) {
  window.addEventListener('pageshow', e => { if (e.persisted) location.reload(); });
  const script = document.createElement('script'); script.src = 'https://accounts.google.com/gsi/client';
  script.onload = () => {
    const setStatus = (msg, isError = false) => {
      if (!account) return;
      account.classList.toggle('is-error', isError);
      account.textContent = msg;
      if (isError) account.scrollIntoView({block: 'nearest', behavior: 'smooth'});
    };
    google.accounts.id.initialize({client_id: config.googleClientId, nonce: config.csrf, callback: async response => {
      if (!response?.credential) return setStatus('Google sign-in did not return a credential. Please try again.', true);
      setStatus('Signing in with Google…');
      try {
        const res = await post('login', {credential: response.credential});
        if (res.requires2fa && res.challenge) return show2faPrompt(res.challenge);
        location.assign('/');
      }
      catch (e) { setStatus(e.message, true); }
    }});
    const panelWidth = googleSlot.closest('.auth__panel')?.querySelector('form')?.getBoundingClientRect().width || googleSlot.getBoundingClientRect().width || 364;
    const theme = document.documentElement.dataset.researchTheme === 'light' ? 'outline' : 'filled_black';
    google.accounts.id.renderButton(googleSlot, {theme, size: 'large', text: 'continue_with', width: Math.min(400, Math.max(240, Math.floor(panelWidth)))});
  };
  script.onerror = () => {
    if (account) { account.classList.add('is-error'); account.textContent = 'Google sign-in could not load. Use your email and password instead.'; }
  };
  document.head.appendChild(script);
}
document.getElementById('logout')?.addEventListener('click', async () => {
  try { await post('logout', {}); location.assign('/'); } catch (e) { if (account) account.textContent = e.message; }
});
document.querySelectorAll('[data-reveal-password]').forEach(b => b.addEventListener('click', () => {
  const input = document.getElementById(b.getAttribute('aria-controls')), show = input.type === 'password';
  input.type = show ? 'text' : 'password'; b.setAttribute('aria-pressed', show); b.textContent = show ? 'Hide' : 'Show';
}));
function check(input) {
  const label = input.labels[0].textContent, v = input.validity;
  const message = v.customError ? input.validationMessage : v.valueMissing ? `${label} is required.` : v.typeMismatch ? 'Write the email as name@example.com.' : v.tooShort ? `Use at least ${input.minLength} characters.` : '';
  input.setAttribute('aria-invalid', String(Boolean(message)));
  document.getElementById(input.getAttribute('aria-describedby')).textContent = message;
  return !message;
}
if (document.querySelector('.workspace-account input[type="password"]')) {
  import('/password-craft.js?v=1').then(m => m.initPasswordCraft()).catch(() => {});
}

// Mobile navigation drawer + aria-current highlighting (theme switching delegated to research-theme.js)
(() => {
  const curPath = location.pathname.replace(/\/+$/, '') || '/';
  document.querySelectorAll('header a[href], nav a[href]').forEach((a) => {
    const href = (a.getAttribute('href') || '').split('#')[0].replace(/\/+$/, '') || '/';
    if (href === curPath || (href !== '/' && curPath.startsWith(href + '/'))) {
      a.setAttribute('aria-current', 'page');
    }
  });
  const toggle = document.querySelector('[data-ar-nav-toggle]');
  const drawer = document.getElementById('ar-mobile-nav');
  if (!toggle || !drawer) return;
  const links = [
    ['/', 'Home'],
    ['/screener', 'Screener'],
    ['/companies', 'Companies'],
    ['/sectors', 'Sectors'],
    ['/watchlist', 'Watchlist'],
    ['/ipos', 'IPOs'],
    ['/api-docs', 'API Docs'],
    ['/pricing', 'Pricing'],
    ['/account', config?.signedIn ? 'Account' : 'Sign in'],
  ];
  const curTheme = () => (document.documentElement.dataset.researchTheme === 'light' ? 'light' : 'dark');
  drawer.innerHTML = `<div class="ar-mobile-nav__panel" role="dialog" aria-modal="true" aria-label="Site navigation">
    <div class="ar-mobile-nav__head">
      <a class="logo" href="/"><span class="brand-pip" aria-hidden="true"></span>Artha<span>.</span></a>
      <button type="button" class="ev-drawer__close" data-ar-nav-close aria-label="Close navigation"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M18 6 6 18M6 6l12 12"/></svg></button>
    </div>
    <nav class="ar-mobile-nav__links">${links.map(([href, label]) => `<a href="${href}"${href === curPath ? ' aria-current="page"' : ''}>${label}</a>`).join('')}</nav>
    <div class="ar-mobile-nav__tools">
      <div class="research-theme-bar" role="group" aria-label="Theme">
        <button type="button" data-theme-opt="light" aria-pressed="${curTheme() === 'light'}" aria-label="Light · Ribbon Glass">Ribbon Light</button>
        <button type="button" data-theme-opt="dark" aria-pressed="${curTheme() === 'dark'}" aria-label="Obsidian &amp; Liquid Chrome">Obsidian</button>
      </div>
    </div>
  </div>`;
  const closeBtn = drawer.querySelector('[data-ar-nav-close]');
  const themeBar = drawer.querySelector('.research-theme-bar');
  themeBar?.addEventListener('click', (event) => {
    const btn = event.target.closest('[data-theme-opt]');
    if (!btn) return;
    const mode = btn.dataset.themeOpt === 'light' ? 'light' : 'dark';
    document.documentElement.dataset.researchTheme = mode;
    document.querySelectorAll('[data-theme-opt]').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.themeOpt === mode)));
    try { localStorage.setItem('artha-research-theme', mode); } catch {}
    document.dispatchEvent(new Event('research-theme-change'));
  });
  const openDrawer = () => {
    drawer.hidden = false;
    toggle.setAttribute('aria-expanded', 'true');
    closeBtn?.focus();
  };
  const closeDrawer = () => {
    if (drawer.hidden) return;
    drawer.hidden = true;
    toggle.setAttribute('aria-expanded', 'false');
    toggle.focus();
  };
  toggle.addEventListener('click', () => (drawer.hidden ? openDrawer() : closeDrawer()));
  closeBtn?.addEventListener('click', closeDrawer);
  drawer.addEventListener('click', (e) => { if (e.target === drawer) closeDrawer(); });
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && !drawer.hidden) closeDrawer(); });
})();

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
} else {
  const topics = config?.feedbackTopics || [];
  const defaultTopic = ['/api-docs', '/api-beta'].includes(feedbackPath) ? 'API / Developer Docs' : topics[0];
  const msgSvg = '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/></svg>';
  const closeSvg = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M18 6 6 18M6 6l12 12"/></svg>';
  document.body.insertAdjacentHTML('beforeend', `
    <button type="button" id="artha-fb-fab" class="artha-fb-fab" data-open-feedback aria-haspopup="dialog">${msgSvg}<span>Feedback</span></button>
    <dialog id="artha-fb-dialog" class="artha-fb-dialog" aria-labelledby="artha-fb-title">
      <div class="artha-fb-head">
        <h2 id="artha-fb-title">Send feedback to Artha</h2>
        <button type="button" class="artha-fb-close" aria-label="Close feedback">${closeSvg}</button>
      </div>
      <span class="artha-fb-page"></span>
      <form method="post" data-route="feedback" data-done="Thank you! Your feedback has reached the Artha team.">
        <input type="hidden" name="page">
        <label>Topic<select name="topic">${topics.map(t => `<option${t === defaultTopic ? ' selected' : ''}>${esc(t)}</option>`).join('')}</select></label>
        <fieldset><legend>Rating (optional)</legend>
          <input type="hidden" name="rating">
          <div class="artha-fb-ratings">${[1, 2, 3, 4, 5].map(n => `<button type="button" value="${n}" aria-pressed="false">${n}</button>`).join('')}</div>
        </fieldset>
        <label>Your feedback<textarea name="message" rows="4" required minlength="10" maxlength="3000" placeholder="What worked well or could be sharper?"></textarea></label>
        <div class="artha-fb-contact">
          <label>Email (optional)<input name="email" type="email" maxlength="254" autocomplete="email"></label>
          <label>Name (optional)<input name="name" maxlength="100" autocomplete="name"></label>
        </div>
        <label class="honeypot" aria-hidden="true">Leave blank<input name="website" tabindex="-1" autocomplete="off"></label>
        <button type="submit" class="artha-fb-submit">Send feedback</button>
        <p class="form-status" role="status" aria-live="polite"></p>
      </form>
    </dialog>`);
  const dialog = document.getElementById('artha-fb-dialog');
  const form = dialog.querySelector('form'), fields = form.elements;
  fields.email.defaultValue = config?.user?.email || '';
  fields.name.defaultValue = config?.user?.name || '';
  const ratings = dialog.querySelectorAll('.artha-fb-ratings button');
  function setRating(value) {
    fields.rating.value = value;
    ratings.forEach(button => button.setAttribute('aria-pressed', String(button.value === value)));
  }
  ratings.forEach(button => button.addEventListener('click', () => {
    setRating(fields.rating.value === button.value ? '' : button.value);
  }));
  form.addEventListener('reset', () => setRating(''));
  let lastFbTrigger = null;
  dialog.querySelector('.artha-fb-head button').addEventListener('click', () => dialog.close());
  dialog.addEventListener('click', e => { if (e.target === dialog) dialog.close(); });
  dialog.addEventListener('close', () => { lastFbTrigger?.focus?.(); lastFbTrigger = null; });
  document.addEventListener('click', event => {
    const trigger = event.target.closest('[data-open-feedback]');
    if (!trigger) return;
    lastFbTrigger = trigger;
    // Password reset and verification URLs contain single-use tokens.
    const search = new URLSearchParams(location.search).has('token') ? '' : location.search;
    fields.page.value = (location.pathname + search).slice(0, 160);
    dialog.querySelector('.artha-fb-page').textContent = 'Page: ' + fields.page.value;
    fields.topic.value = topics.includes(trigger.dataset.topic) ? trigger.dataset.topic : defaultTopic;
    dialog.querySelector('.form-status').textContent = '';
    dialog.showModal();
  });
  const dock = document.getElementById('quick-compare-dock');
  if (dock) {
    const fab = document.getElementById('artha-fb-fab');
    new ResizeObserver(() => {
      fab.style.marginBottom = dock.hidden ? '' : `${dock.offsetHeight + 10}px`;
    }).observe(dock);
  }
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
      const res = await post(form.dataset.route, data);
      if (res?.requires2fa && res.challenge) return show2faPrompt(res.challenge);
      form.dispatchEvent(new CustomEvent('artha:auth-success'));
      if (!form.dataset.done) {
        const doneLabel = form.dataset.route === 'register' ? '✓ Account created' : form.dataset.route === 'signin' ? '✓ Signed in' : '✓ Updated';
        if (button) button.textContent = doneLabel;
        return setTimeout(() => location.assign('/'), 420);
      }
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

// Global top-bar live autocomplete search across all NSE stocks
(() => {
  const input = document.getElementById('global-nav-search');
  const dd = input?.closest('.nav-search')?.querySelector('.nav-search-dd');
  if (!input || !dd) return;
  let dir = null, hits = [], activeIdx = -1, fetching = false;

  async function ensureDirectory() {
    if (dir || fetching) return dir;
    fetching = true;
    try {
      const pageData = JSON.parse(document.getElementById('page-data')?.textContent || '{}');
      if (!pageData.registryPartial && Array.isArray(pageData.registry) && pageData.registry.length) {
        dir = pageData.registry.map(r => Array.isArray(r)
          ? { symbol: r[0], name: r[1], sector: r[2], subtype: r[3], coverage: Boolean(r[4]) }
          : r);
      } else {
        const cached = (() => {
          try {
            const raw = sessionStorage.getItem('artha-dir-v1');
            return raw ? JSON.parse(raw)?.v : null;
          } catch { return null; }
        })();
        if (Array.isArray(cached) && cached.length) {
          dir = cached;
        } else {
          const res = await fetch('/api/research/directory');
          if (res.ok) dir = await res.json();
        }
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

  // Instant Cmd+K / Ctrl+K Command Palette & hover prefetch for company links
  const QUICK_CMDS = [
    { name: 'Screener: Undervalued by Artha', meta: 'Preset', url: '/screener?preset=undervalued', kind: 'Preset' },
    { name: 'Screener: 52W Pullback Value', meta: 'Preset', url: '/screener?preset=pullback', kind: 'Preset' },
    { name: 'Screener: High ROE & Low Debt', meta: 'Preset', url: '/screener?preset=quality', kind: 'Preset' },
    { name: 'Screener: Quality Banks & Lenders', meta: 'Preset', url: '/screener?preset=banks', kind: 'Preset' },
    { name: 'Screener: Growth Leaders', meta: 'Preset', url: '/screener?preset=growth', kind: 'Preset' },
    { name: 'Sector Benchmarks & Valuation Hub', meta: 'Directory', url: '/sectors', kind: 'Page' },
    { name: 'My Watchlist & Portfolio X-Ray', meta: 'Portfolio', url: '/watchlist', kind: 'Page' },
    { name: 'Peer Side-by-Side Comparison', meta: 'Tool', url: '/compare', kind: 'Page' },
    { name: 'Artha REST API', meta: 'API keys, documentation, Excel & MCP', url: '/api-docs', kind: 'Page' },
  ];
  let dlg = null, cmdHits = [], cmdIdx = 0;
  const openCmdK = async () => {
    await ensureDirectory();
    if (!dlg) {
      dlg = document.createElement('dialog');
      dlg.className = 'ar-cmdk';
      dlg.setAttribute('aria-label', 'Artha Command Palette');
      dlg.innerHTML = '<div class="ar-cmdk-box"><div class="ar-cmdk-head"><input type="search" class="ar-cmdk-inp" placeholder="Jump to any NSE stock, screener preset, or page…" autocomplete="off"><kbd>ESC</kbd></div><ul class="ar-cmdk-list"></ul></div>';
      document.body.appendChild(dlg);
      const cInp = dlg.querySelector('.ar-cmdk-inp'), cList = dlg.querySelector('.ar-cmdk-list');
      const paint = () => {
        const q = cInp.value.trim().toLowerCase();
        const cmdMatches = QUICK_CMDS.filter(x => !q || `${x.name} ${x.meta}`.toLowerCase().includes(q)).slice(0, q ? 4 : 5);
        const coMatches = (dir || []).filter(c => !q ? c.coverage : `${c.symbol} ${c.name} ${c.sector}`.toLowerCase().includes(q))
          .sort((a, b) => Number(Boolean(b.coverage)) - Number(Boolean(a.coverage)) || (q && (a.symbol.toLowerCase().startsWith(q) ? -1 : 0) - (b.symbol.toLowerCase().startsWith(q) ? -1 : 0)) || a.name.localeCompare(b.name))
          .slice(0, 7)
          .map(c => ({ name: c.name, meta: `${c.symbol} · ${c.sector}`, url: `/companies/${encodeURIComponent(c.symbol)}`, kind: c.coverage ? 'Full' : 'Core' }));
        cmdHits = q ? [...coMatches, ...cmdMatches] : [...cmdMatches, ...coMatches.slice(0, 4)];
        if (cmdIdx >= cmdHits.length) cmdIdx = 0;
        cList.innerHTML = cmdHits.length
          ? cmdHits.map((h, i) => `<li><a class="nav-search-item" href="${h.url}" aria-selected="${i === cmdIdx}"><span><b>${esc(h.name)}</b><span style="opacity:.72;font-size:11.5px">${esc(h.meta)}</span></span><span class="nav-search-badge ${h.kind === 'Core' ? 'core' : ''}">${esc(h.kind)}</span></a></li>`).join('')
          : '<li style="padding:12px;font-size:13px;opacity:.7">No matching stock or view.</li>';
      };
      cInp.addEventListener('input', () => { cmdIdx = 0; paint(); });
      cInp.addEventListener('keydown', e => {
        if (e.key === 'ArrowDown' && cmdHits.length) { e.preventDefault(); cmdIdx = (cmdIdx + 1) % cmdHits.length; paint(); }
        else if (e.key === 'ArrowUp' && cmdHits.length) { e.preventDefault(); cmdIdx = (cmdIdx - 1 + cmdHits.length) % cmdHits.length; paint(); }
        else if (e.key === 'Enter' && cmdHits.length) { e.preventDefault(); location.assign(cmdHits[cmdIdx].url); }
        else if (e.key === 'Escape') { e.preventDefault(); dlg.close(); }
      });
      dlg.addEventListener('click', e => { if (e.target === dlg) dlg.close(); });
      dlg._paint = paint;
    }
    dlgIdxReset(dlg);
  };
  const dlgIdxReset = (d) => {
    cmdIdx = 0;
    const inp2 = d.querySelector('.ar-cmdk-inp');
    inp2.value = '';
    d._paint();
    d.showModal();
    inp2.focus();
  };
  document.addEventListener('keydown', e => {
    if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
      e.preventDefault();
      if (dlg?.open) dlg.close();
      else openCmdK();
    }
  });
  const prefetched = new Set();
  document.addEventListener('mouseover', e => {
    const a = e.target.closest?.('a[href^="/companies/"]');
    const href = a?.getAttribute('href');
    if (href && !prefetched.has(href) && prefetched.size < 12) {
      prefetched.add(href);
      const l = document.createElement('link');
      l.rel = 'prefetch';
      l.href = href;
      document.head.appendChild(l);
    }
  });
})();
