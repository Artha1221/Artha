// In-app Watchlist Alerts, Sync status, and Daily 3:45 PM IST Email Digest controls.

import { addAlertRule, deleteAlertRule, loadAlerts, sendTestDigest, setEmailDigest } from './user-sync.js';

const TYPE_LABELS = {
  price_below: 'Price drops below',
  price_above: 'Price rises above',
  fair_value_upside: 'Artha Upside ≥',
  material_filing: 'New material filing',
};

function ruleDesc(r) {
  if (r.type === 'material_filing') return 'New material filing (14d)';
  if (r.type === 'fair_value_upside') return `Artha Fair Value upside ≥ ${Number(r.threshold).toFixed(1)}%`;
  const arrow = r.type === 'price_below' ? '≤' : '≥';
  return `Price ${arrow} ₹${Number(r.threshold).toLocaleString('en-IN')}`;
}

export async function renderAlertsPanel({ host, registry, watched, api, cachedApi, esc, toast }) {
  host.innerHTML = `<div class="al-panel"><div class="al-empty" role="status">Evaluating watchlist alerts…</div></div>`;
  let state = await loadAlerts({ api, cachedApi });

  function draw() {
    const wSyms = watched();
    const sortedOpts = [
      ...wSyms.map((s) => registry.find((r) => r.symbol === s)).filter(Boolean),
      ...registry.filter((r) => !wSyms.includes(r.symbol)),
    ];
    const triggered = (state.evaluated || []).filter((x) => x.triggered);
    const syncBar = state.signedIn
      ? `<div class="al-sync-bar is-synced"><span>✓ Synced to your Artha account${state.user?.email ? ` (<b>${esc(state.user.email)}</b>)` : ''}</span><a href="/account">Account settings →</a></div>`
      : `<div class="al-sync-bar"><span>Saved on this device · Alerts evaluate locally right now.</span><a class="wf-btn" href="/account">Sign in to sync &amp; get 3:45 PM IST emails →</a></div>`;

    const digestCtrl = state.signedIn
      ? (state.emailReady
        ? `<div class="al-digest-bar">
            <label class="al-toggle">
              <input type="checkbox" id="al-digest-cb" ${state.emailDigest ? 'checked' : ''}>
              <span>Send daily post-3:45 PM IST email digest when alerts trigger</span>
            </label>
            <button type="button" class="wf-btn" id="al-send-test" ${!state.rules.length ? 'disabled' : ''}>Send preview email</button>
          </div>`
        : `<div class="al-digest-bar"><span>Daily email digest will unlock automatically once SMTP email delivery is configured.</span></div>`)
      : '';

    const triggeredHtml = triggered.length
      ? `<div class="al-triggered">
          <div class="al-trig-head"><strong>${triggered.length} Triggered Alert${triggered.length === 1 ? '' : 's'}</strong><span>Matched latest NSE close / filings</span></div>
          <div class="al-trig-list">
            ${triggered.map((it) => `<div class="al-trig-item">
              <div class="al-trig-left">
                <a class="wf-sym" href="/companies/${encodeURIComponent(it.symbol)}">${esc(it.symbol)}</a>
                <span class="pill good">Triggered</span>
                <span class="al-trig-msg">${esc(it.summary)}</span>
              </div>
              <a class="al-open-link" href="${esc(it.link || `/companies/${encodeURIComponent(it.symbol)}`)}" ${String(it.link || '').startsWith('http') ? 'target="_blank" rel="noopener noreferrer"' : ''}>Inspect ↗</a>
            </div>`).join('')}
          </div>
        </div>`
      : '';

    const rulesHtml = (state.evaluated || []).length
      ? `<div class="al-rules">${state.evaluated.map((it) => `<div class="al-rule-row">
          <div class="al-rule-main">
            <a class="wf-sym" href="/companies/${encodeURIComponent(it.symbol)}">${esc(it.symbol)}</a>
            <div>
              <strong>${esc(ruleDesc(it))}</strong>
              <small>${esc(it.summary || it.name)}</small>
            </div>
          </div>
          <div class="al-rule-right">
            <span class="pill ${it.triggered ? 'good' : ''}">${it.triggered ? 'Triggered' : 'Watching'}</span>
            <button type="button" class="al-del-btn" data-al-del="${esc(it.id)}" aria-label="Remove alert for ${esc(it.symbol)}">×</button>
          </div>
        </div>`).join('')}</div>`
      : `<div class="al-empty">No alerts configured yet. Add a price target, Artha Fair Value upside threshold, or material filing alert above.</div>`;

    host.innerHTML = `<div class="al-panel">
      <div class="al-head">
        <div>
          <span class="cr-eyebrow">IN-APP &amp; POST-CLOSE ALERTS · 3:45 PM IST</span>
          <h2>Watchlist Sync &amp; Price / Filing Alerts</h2>
        </div>
        <span class="al-count">${state.rules.length} active rule${state.rules.length === 1 ? '' : 's'}</span>
      </div>
      ${syncBar}
      ${digestCtrl}
      ${triggeredHtml}
      <form class="al-form" id="al-form">
        <label>Ticker
          <input id="al-sym" list="al-sym-list" placeholder="e.g. SUNPHARMA" value="${esc(wSyms[0] || '')}" autocomplete="off" required>
          <datalist id="al-sym-list">${sortedOpts.map((c) => `<option value="${esc(c.symbol)}">${esc(c.name)}</option>`).join('')}</datalist>
        </label>
        <label>Condition
          <select id="al-type">
            ${Object.entries(TYPE_LABELS).map(([k, v]) => `<option value="${esc(k)}">${esc(v)}</option>`).join('')}
          </select>
        </label>
        <label id="al-thresh-wrap">Target (<span id="al-unit">₹</span>)
          <input id="al-thresh" type="number" step="0.01" placeholder="e.g. 1800" required>
        </label>
        <button type="submit" class="wf-btn al-add-btn" id="al-submit">+ Add alert</button>
      </form>
      <p class="al-err" id="al-err" role="alert"></p>
      ${rulesHtml}
    </div>`;

    const symEl = host.querySelector('#al-sym');
    const typeEl = host.querySelector('#al-type');
    const threshWrap = host.querySelector('#al-thresh-wrap');
    const threshEl = host.querySelector('#al-thresh');
    const unitEl = host.querySelector('#al-unit');
    const errEl = host.querySelector('#al-err');

    const syncThreshField = () => {
      const t = typeEl.value;
      const isFiling = t === 'material_filing';
      threshWrap.hidden = isFiling;
      threshEl.required = !isFiling;
      if (t === 'fair_value_upside') {
        unitEl.textContent = '%';
        threshEl.step = '0.5';
        threshEl.placeholder = 'e.g. 15';
      } else {
        unitEl.textContent = '₹';
        threshEl.step = '0.01';
        threshEl.placeholder = 'e.g. 1800';
      }
    };
    typeEl.onchange = syncThreshField;
    syncThreshField();

    host.querySelector('#al-form').onsubmit = async (e) => {
      e.preventDefault();
      errEl.textContent = '';
      const btn = host.querySelector('#al-submit');
      btn.disabled = true;
      try {
        state = await addAlertRule(
          { symbol: symEl.value, type: typeEl.value, threshold: threshEl.value },
          { api, cachedApi, registry },
        );
        toast(`Alert added for ${symEl.value.trim().toUpperCase()}.`);
        draw();
      } catch (err) {
        errEl.textContent = err.message || 'Could not add alert.';
        btn.disabled = false;
      }
    };

    host.querySelectorAll('[data-al-del]').forEach((b) => {
      b.onclick = async () => {
        b.disabled = true;
        try {
          state = await deleteAlertRule(b.dataset.alDel, { api, cachedApi });
          toast('Alert removed.');
          draw();
        } catch (err) {
          toast(err.message || 'Could not remove alert.');
          b.disabled = false;
        }
      };
    });

    host.querySelector('#al-digest-cb')?.addEventListener('change', async (e) => {
      const cb = e.target;
      cb.disabled = true;
      try {
        const res = await setEmailDigest(cb.checked);
        state.emailDigest = Boolean(res.emailDigest);
        toast(state.emailDigest ? 'Daily 3:45 PM IST email digest enabled.' : 'Daily email digest paused.');
      } catch (err) {
        cb.checked = !cb.checked;
        toast(err.message || 'Unable to save preference.');
      } finally {
        cb.disabled = false;
      }
    });

    host.querySelector('#al-send-test')?.addEventListener('click', async (e) => {
      const b = e.target;
      b.disabled = true;
      try {
        await sendTestDigest();
        toast(`Preview digest sent to ${state.user?.email || 'your email'}.`);
      } catch (err) {
        toast(err.message || 'Could not send preview email.');
      } finally {
        b.disabled = false;
      }
    });
  }

  draw();
}
