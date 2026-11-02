const config = await fetch('/api/site/config').then(r => r.ok ? r.json() : null).catch(() => null);
const post = async (route, data) => {
  const r = await fetch(`/api/site/${route}`, {method: 'POST', headers: {'Content-Type': 'application/json', 'X-CSRF-Token': config.csrf}, body: JSON.stringify(data)});
  const result = await r.json();
  if (!r.ok) throw new Error(result.error || 'Please try again later.');
  return result;
};
if (config?.user) document.querySelectorAll('[data-account-link]').forEach(a => a.textContent = 'My account');
const account = document.getElementById('account-status');
if (account && config) {
  if (config.user) {
    account.textContent = `Signed in as ${config.user.name || config.user.email}.`;
    const logout = document.getElementById('logout'); logout.hidden = false;
    logout.onclick = async () => { try { await post('logout', {}); location.reload(); } catch (e) { account.textContent = e.message; } };
  } else if (config.googleClientId) {
    const script = document.createElement('script'); script.src = 'https://accounts.google.com/gsi/client';
    script.onload = () => {
      google.accounts.id.initialize({client_id: config.googleClientId, nonce: config.csrf, callback: async response => {
        try { await post('login', {credential: response.credential}); location.reload(); } catch (e) { account.textContent = e.message; }
      }});
      google.accounts.id.renderButton(document.getElementById('google-signin'), {theme: 'outline', size: 'large', text: 'continue_with'});
    };
    script.onerror = () => { account.textContent = 'Google sign-in could not load. Please try again.'; };
    document.head.appendChild(script);
  }
}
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
  box.innerHTML = '<p>Allow optional analytics to help us understand how Artha is used? <a href="/privacy">Privacy policy</a></p><button data-value="granted">Allow analytics</button> <button data-value="denied">Decline</button>';
  if (!config?.analyticsId) box.innerHTML = '<p>Optional analytics is not currently enabled.</p><button>Close</button>';
  box.querySelectorAll('button').forEach(b => b.onclick = () => { if (b.dataset.value) { if (config?.analyticsId) window[`ga-disable-${config.analyticsId}`] = b.dataset.value !== 'granted'; choose(b.dataset.value); } box.remove(); });
  document.body.appendChild(box);
}
document.querySelectorAll('[data-cookie-settings]').forEach(b => b.onclick = consent);
if (config?.analyticsId) { if (cookieChoice() === 'granted') analytics(); else if (!cookieChoice()) consent(); }
