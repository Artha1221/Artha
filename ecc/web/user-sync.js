// Account-synced Watchlist & Alerts layer (shares /api/site/config CSRF cookie with site.js; guest localStorage fallback).

const ALERTS_KEY = 'artha-alerts-v1';
const retired = (rule) => rule.type === 'fair_value_upside';

function retiredAlert(rule) {
  return { ...rule, triggered: false, summary: 'Legacy model-threshold alert (retired)' };
}

export function localAlertRules() {
  try {
    const raw = JSON.parse(localStorage.getItem(ALERTS_KEY) || '[]');
    return Array.isArray(raw) ? raw : [];
  } catch {
    return [];
  }
}

export function saveLocalAlertRules(rules) {
  try {
    localStorage.setItem(ALERTS_KEY, JSON.stringify((rules || []).slice(0, 40)));
    return true;
  } catch {
    return false;
  }
}

export async function getSessionState() {
  const p = (window.__arthaConfigPromise ||= fetch('/api/site/config').then((r) => (r.ok ? r.json() : null)).catch(() => null));
  const cfg = await p;
  return cfg || { signedIn: false, accountsReady: false, emailReady: false, csrf: '', user: null };
}

async function sitePost(route, payload) {
  const cfg = await getSessionState();
  const r = await fetch(`/api/site/${route}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': cfg.csrf || '' },
    body: JSON.stringify(payload),
  });
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.error || 'Sync request failed.');
  return data;
}

export async function syncWatchlistOnLoad(localSymbols) {
  const cfg = await getSessionState();
  if (!cfg.signedIn) return { signedIn: false, symbols: localSymbols, cfg };
  try {
    const res = await sitePost('watchlist', { action: 'merge', symbols: localSymbols });
    return { signedIn: true, symbols: Array.isArray(res.symbols) ? res.symbols : localSymbols, cfg };
  } catch {
    return { signedIn: true, symbols: localSymbols, cfg };
  }
}

export async function pushWatchlist(symbols) {
  const cfg = await getSessionState();
  if (!cfg.signedIn) return null;
  try {
    return await sitePost('watchlist', { action: 'replace', symbols });
  } catch {
    return null;
  }
}

async function evaluateGuestRules(rules, api, cachedApi) {
  if (!rules.length) return [];
  const screener = cachedApi
    ? await cachedApi('artha-screener-v2', '/api/research/screener', 60000).catch(() => ({ rows: [] }))
    : await api('/api/research/screener').catch(() => ({ rows: [] }));
  const rowMap = new Map((screener.rows || []).map((r) => [r.symbol, r]));
  const filingSyms = [...new Set(rules.filter((r) => r.type === 'material_filing').map((r) => r.symbol))];
  const filingMap = new Map();
  if (filingSyms.length) {
    const feed = await api(`/api/research/feed?symbols=${encodeURIComponent(filingSyms.join(','))}&limit=60`).catch(() => ({ items: [] }));
    for (const it of feed.items || []) {
      if (it.symbol && !filingMap.has(it.symbol)) filingMap.set(it.symbol, it);
    }
  }
  const cutoff = new Date(Date.now() - 14 * 86400000).toISOString().slice(0, 10);

  return rules.map((r) => {
    if (retired(r)) return retiredAlert(r);
    const row = rowMap.get(r.symbol) || {};
    const price = row.price ?? null;
    const fv = row.arthaFv ?? null;
    const upside = row.arthaUpside ?? null;
    let triggered = false;
    let summary = '';
    let link = `/companies/${encodeURIComponent(r.symbol)}`;
    if (r.type === 'price_below' || r.type === 'price_above') {
      const below = r.type === 'price_below';
      triggered = Number.isFinite(price) && (below ? price <= r.threshold : price >= r.threshold);
      const close = Number.isFinite(price) ? `CMP ₹${price.toLocaleString('en-IN')} · ` : '';
      summary = `${close}Threshold ${below ? '≤' : '≥'} ₹${Number(r.threshold).toLocaleString('en-IN')}`;
    } else if (r.type === 'material_filing') {
      const f = filingMap.get(r.symbol);
      if (f) {
        link = f.url || link;
        triggered = String(f.date || '').slice(0, 10) >= cutoff;
        summary = `[${f.tag || 'Filing'}] ${f.headline || f.category || ''} (${String(f.date || '').slice(0, 10)})`;
      } else {
        summary = 'Watching for new non-routine filings';
      }
    }
    return {
      id: r.id,
      symbol: r.symbol,
      name: row.name || r.symbol,
      type: r.type,
      threshold: r.threshold,
      triggered,
      currentPrice: price,
      arthaFv: fv,
      arthaUpside: upside,
      summary,
      link,
    };
  });
}

function syncedAlerts(cfg, data) {
  const rules = [...(data.rules || []), ...localAlertRules().filter(retired)];
  // Older servers may still trigger retired rules, newer ones may omit their evaluations.
  const evaluated = (data.evaluated || []).filter((item) => !retired(item)).map((item) =>
    item.type === 'price_below' || item.type === 'price_above'
      ? { ...item, summary: item.summary?.replace(/\btarget\b/gi, 'threshold') }
      : item);
  return {
    signedIn: true,
    user: cfg.user,
    emailReady: Boolean(data.emailReady ?? cfg.emailReady),
    verified: Boolean(data.verified ?? cfg.user?.verified),
    emailDigest: Boolean(data.emailDigest),
    rules,
    evaluated: [...evaluated, ...rules.filter(retired).map(retiredAlert)],
  };
}

export async function loadAlerts({ api, cachedApi }) {
  const cfg = await getSessionState();
  const guestRules = localAlertRules();
  if (cfg.signedIn) {
    try {
      const active = guestRules.filter((rule) => !retired(rule));
      const data = active.length
        ? await sitePost('alerts', { action: 'merge', rules: active })
        : await fetch('/api/site/alerts').then((r) => r.json());
      if (active.length) saveLocalAlertRules(guestRules.filter(retired));
      return syncedAlerts(cfg, data);
    } catch {
      // Fallback to guest evaluation if store briefly unavailable
    }
  }
  const evaluated = await evaluateGuestRules(guestRules, api, cachedApi);
  return {
    signedIn: false,
    user: null,
    emailReady: Boolean(cfg.emailReady),
    verified: false,
    emailDigest: false,
    rules: guestRules,
    evaluated,
  };
}

export async function addAlertRule(rule, { api, cachedApi, registry }) {
  const sym = String(rule?.symbol || '').trim().toUpperCase();
  if (!registry.some((c) => c.symbol === sym)) throw new Error('Choose a listed NSE symbol.');
  const type = String(rule?.type || '');
  if (!['price_below', 'price_above', 'material_filing'].includes(type)) {
    throw new Error('Select a valid alert condition.');
  }
  let threshold = null;
  if (type !== 'material_filing') {
    const val = Number(rule.threshold);
    if (!Number.isFinite(val)) throw new Error('Enter a valid numeric threshold.');
    if (val < 0.01 || val > 500000) {
      throw new Error('Alert threshold price must be between ₹0.01 and ₹5,00,000.');
    }
    threshold = +val.toFixed(2);
  }

  const cfg = await getSessionState();
  if (cfg.signedIn) {
    const res = await sitePost('alerts', { action: 'add', rule: { symbol: sym, type, threshold } });
    return syncedAlerts(cfg, res);
  }
  const cur = localAlertRules().filter((r) => !(r.symbol === sym && r.type === type && r.threshold === threshold));
  cur.unshift({ id: `loc_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 6)}`, symbol: sym, type, threshold, createdAt: new Date().toISOString().slice(0, 10) });
  saveLocalAlertRules(cur);
  return loadAlerts({ api, cachedApi });
}

export async function deleteAlertRule(id, { api, cachedApi }) {
  const cfg = await getSessionState();
  const local = localAlertRules();
  if (cfg.signedIn && !local.some((r) => r.id === id && retired(r))) {
    const res = await sitePost('alerts', { action: 'delete', id });
    return syncedAlerts(cfg, res);
  }
  saveLocalAlertRules(local.filter((r) => r.id !== id));
  return loadAlerts({ api, cachedApi });
}

export async function setEmailDigest(enabled) {
  return sitePost('alerts', { action: 'prefs', emailDigest: Boolean(enabled) });
}

export async function sendTestDigest() {
  return sitePost('alerts', { action: 'send_test' });
}
