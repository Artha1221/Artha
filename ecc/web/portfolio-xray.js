// Client-side Portfolio X-Ray for /watchlist (uses cached screener index + local holdings).

const HOLDINGS_KEY = 'artha-holdings-v1';
const fmtCr = (v) => (Number.isFinite(v) ? `₹${Math.round(v).toLocaleString('en-IN')}` : '—');
const fmtPct = (v, s = false) => (Number.isFinite(v) ? `${s && v > 0 ? '+' : ''}${v.toFixed(1)}%` : '—');

function loadHoldings() {
  try {
    const raw = JSON.parse(localStorage.getItem(HOLDINGS_KEY));
    return raw && typeof raw === 'object' && !Array.isArray(raw) ? raw : {};
  } catch { return {}; }
}

function saveHoldings(map) {
  try { localStorage.setItem(HOLDINGS_KEY, JSON.stringify(map)); } catch {}
}

export async function renderPortfolioXRay({ host, watched, cachedApi, esc }) {
  const syms = watched();
  if (!syms.length) { host.innerHTML = ''; return; }

  host.innerHTML = '<section class="ar-card wl-xray"><div class="loading">Computing Portfolio X-Ray…</div></section>';
  let sc;
  try {
    sc = await cachedApi('artha-screener-v1', '/api/research/screener', 900000);
  } catch {
    host.innerHTML = '';
    return;
  }

  const bySym = new Map((sc?.rows || []).map((r) => [r.symbol, r]));
  const draw = () => {
    const holdings = loadHoldings();
    const curSyms = watched();
    if (!curSyms.length) { host.innerHTML = ''; return; }

    const items = curSyms.map((s) => {
      const r = bySym.get(s) || { symbol: s, name: s, sector: 'Other' };
      const h = holdings[s] || {};
      const qty = Number(h.qty) > 0 ? Number(h.qty) : 0;
      const avg = Number(h.avg) > 0 ? Number(h.avg) : 0;
      const val = qty > 0 && Number.isFinite(r.price) ? qty * r.price : 0;
      const cost = qty > 0 && avg > 0 ? qty * avg : 0;
      return { sym: s, r, qty, avg, val, cost };
    });

    const totalVal = items.reduce((a, x) => a + x.val, 0);
    const hasQty = totalVal > 0;
    const rows = items.map((x) => ({
      ...x,
      w: hasQty ? (x.val / totalVal) : (1 / items.length),
    }));

    const wUpside = (() => {
      const sub = rows.filter((x) => Number.isFinite(x.r.arthaUpside));
      const wSum = sub.reduce((a, x) => a + x.w, 0);
      return wSum > 0 ? sub.reduce((a, x) => a + x.r.arthaUpside * x.w, 0) / wSum : null;
    })();
    const wQual = (() => {
      const sub = rows.filter((x) => Number.isFinite(x.r.profScore) && Number.isFinite(x.r.solvScore));
      const wSum = sub.reduce((a, x) => a + x.w, 0);
      return wSum > 0 ? sub.reduce((a, x) => a + ((x.r.profScore + x.r.solvScore) / 2) * x.w, 0) / wSum : null;
    })();

    const totalCost = items.reduce((a, x) => a + (x.cost || 0), 0);
    const valWithCost = items.reduce((a, x) => a + (x.cost > 0 ? x.val : 0), 0);
    const pnlPct = totalCost > 0 ? ((valWithCost - totalCost) / totalCost) * 100 : null;

    const under = rows.filter((x) => (x.r.arthaUpside ?? 0) >= 10).length;
    const fair = rows.filter((x) => x.r.arthaUpside != null && x.r.arthaUpside > -10 && x.r.arthaUpside < 10).length;
    const over = rows.filter((x) => (x.r.arthaUpside ?? 0) <= -10).length;

    const secMap = new Map();
    for (const x of rows) {
      const sec = x.r.sector || 'Other';
      secMap.set(sec, (secMap.get(sec) || 0) + x.w * 100);
    }
    const sectors = [...secMap.entries()].sort((a, b) => b[1] - a[1]);
    const topSec = sectors[0];
    const concentrated = topSec && topSec[1] > 35 && rows.length >= 2;

    host.innerHTML = `
      <section class="ar-card wl-xray">
        <div class="wl-xray-head">
          <div>
            <span class="cr-eyebrow">PORTFOLIO X-RAY</span>
            <h2>${hasQty ? 'Holdings Valuation & Exposure' : 'Watchlist Equal-Weight X-Ray'}</h2>
          </div>
          ${concentrated ? `<span class="pill warn">High ${esc(topSec[0])} concentration (${topSec[1].toFixed(0)}%)</span>` : `<span class="pill good">${rows.length} holdings analyzed</span>`}
        </div>
        <div class="wl-xray-kpis">
          <div class="wl-kpi"><span>${hasQty ? 'Current Value' : 'Equal-Weight Mode'}</span><strong>${hasQty ? fmtCr(totalVal) : `${rows.length} stocks`}</strong><small>${pnlPct !== null ? `P&amp;L ${fmtPct(pnlPct, true)}` : 'Add Qty below for Rupee weights'}</small></div>
          <div class="wl-kpi"><span>Weighted Artha Upside</span><strong class="${(wUpside ?? 0) >= 8 ? 'sc-pos' : (wUpside ?? 0) <= -8 ? 'sc-neg' : ''}">${fmtPct(wUpside, true)}</strong><small>${under} Under · ${fair} Fair · ${over} Overvalued</small></div>
          <div class="wl-kpi"><span>Weighted Quality</span><strong>${wQual !== null ? `${Math.round(wQual)}/100` : '—'}</strong><small>Blended Profitability &amp; Solvency</small></div>
          <div class="wl-kpi"><span>Top Sector Weight</span><strong>${topSec ? `${topSec[1].toFixed(0)}%` : '—'}</strong><small>${esc(topSec?.[0] || '')}</small></div>
        </div>
        <div class="wl-sec-bars" aria-label="Sector exposure breakdown">
          ${sectors.slice(0, 6).map(([sec, pct]) => `
            <div class="wl-sec-row">
              <span>${esc(sec)}</span>
              <div class="wl-sec-track"><div class="wl-sec-fill ${pct > 35 ? 'warn' : ''}" style="width:${Math.min(100, pct).toFixed(1)}%"></div></div>
              <b class="mono">${pct.toFixed(1)}%</b>
            </div>`).join('')}
        </div>
        <details class="wl-hold-details">
          <summary>Edit Share Quantities &amp; Avg Cost (saved locally in browser)</summary>
          <div class="table-wrap" tabindex="0">
            <table class="peer-tbl wl-hold-tbl">
              <thead><tr><th>Stock</th><th>CMP</th><th>Artha Upside</th><th>Qty</th><th>Avg ₹</th><th>Value</th></tr></thead>
              <tbody>
                ${rows.map(({ sym, r, qty, avg, val }) => `
                  <tr>
                    <td><a href="/companies/${encodeURIComponent(sym)}"><b>${esc(sym)}</b></a></td>
                    <td class="mono">${Number.isFinite(r.price) ? fmtCr(r.price) : '—'}</td>
                    <td class="mono">${fmtPct(r.arthaUpside, true)}</td>
                    <td><input type="number" min="0" step="1" class="wl-num-inp" data-hold-sym="${esc(sym)}" data-hold-k="qty" value="${qty || ''}" placeholder="0" aria-label="Quantity for ${esc(sym)}"></td>
                    <td><input type="number" min="0" step="0.05" class="wl-num-inp" data-hold-sym="${esc(sym)}" data-hold-k="avg" value="${avg || ''}" placeholder="0" aria-label="Average cost for ${esc(sym)}"></td>
                    <td class="mono">${val > 0 ? fmtCr(val) : '—'}</td>
                  </tr>`).join('')}
              </tbody>
            </table>
          </div>
        </details>
      </section>`;

    let tmr;
    host.querySelectorAll('.wl-num-inp').forEach((inp) => {
      inp.addEventListener('input', () => {
        clearTimeout(tmr);
        const map = loadHoldings();
        const s = inp.dataset.holdSym;
        map[s] = { ...(map[s] || {}), [inp.dataset.holdK]: Number(inp.value) || 0 };
        saveHoldings(map);
        tmr = setTimeout(draw, 350);
      });
    });
  };
  draw();
}
