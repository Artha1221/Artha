import { sma, ema, bollinger, rsi, macd } from './indicators.js';

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

const escapeHtml = (value) => String(value ?? '').replace(/[&<>"']/g, (ch) => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
})[ch]);

const inr = (v) => (v < 0 ? '-₹' : '₹') + Math.abs(Math.round(v)).toLocaleString('en-IN');

function fmtDay(ts) {
  const d = new Date(ts * 1000);
  return `${String(d.getUTCDate()).padStart(2, '0')} ${MONTHS[d.getUTCMonth()]} ${String(d.getUTCFullYear()).slice(-2)}`;
}

function fmtVol(v) {
  if (!v) return '—';
  if (v >= 1e7) return `${(v / 1e7).toFixed(2)} Cr`;
  if (v >= 1e5) return `${(v / 1e5).toFixed(1)} L`;
  return Number(v).toLocaleString('en-IN');
}

function parseNum(raw) {
  if (typeof raw === 'number') return Number.isFinite(raw) ? raw : null;
  const s = String(raw ?? '').trim().replace(/,/g, '').replace(/−/g, '-');
  return /^[+-]?(?:\d+(?:\.\d*)?|\.\d+)$/.test(s) ? Number(s) : null;
}

export function normalizeBars(bars = []) {
  if (!Array.isArray(bars)) return [];
  return bars
    .filter((b) => Array.isArray(b) && b.length >= 5 && [b[0], b[1], b[2], b[3], b[4]].every(Number.isFinite))
    .map((b) => ({ ts: b[0], date: fmtDay(b[0]), o: b[1], h: b[2], l: b[3], c: b[4], v: Number.isFinite(b[5]) ? b[5] : 0 }));
}

export function extractEpsHistory(company) {
  const periods = Object.keys(company?.annual || {}).sort();
  if (periods.length) {
    const pts = [];
    for (const p of periods) {
      const row = company.annual[p] || {};
      const key = Object.keys(row).find((k) => /^(?:Basic\s+|Diluted\s+)?EPS\b|Earnings per share/i.test(k));
      if (!key) continue;
      const val = parseNum(row[key]);
      if (val !== null) pts.push({ period: p, label: (p.endsWith('-12') ? 'CY' : 'FY') + p.slice(2, 4), val });
    }
    if (pts.length) return pts;
  }
  const annualSec = (company?.sections || []).find((s) => s.name === 'Annual');
  if (!annualSec?.markdown) return [];
  const rows = [];
  for (const line of annualSec.markdown.split('\n')) {
    if (!line.trim().startsWith('|')) continue;
    const cells = line.trim().replace(/^\|/, '').replace(/\|$/, '').split('|').map((c) => c.replace(/[*_`]/g, '').trim());
    if (!cells.every((c) => /^[:\-\s]+$/.test(c || '-'))) rows.push(cells);
  }
  if (rows.length < 2) return [];
  const hdr = rows[0];
  const epsRow = rows.slice(1).find((r) => /^(?:Basic\s+|Diluted\s+)?EPS\b/i.test(r[0]));
  if (!epsRow) return [];
  const out = [];
  for (let i = 1; i < hdr.length; i++) {
    if (/TTM/i.test(hdr[i])) continue;
    const val = parseNum(epsRow[i]);
    if (val !== null) out.push({ period: hdr[i], label: hdr[i], val });
  }
  return out;
}

function ohlcHudText(d) {
  const dp = +(((d.c - d.o) / (d.o || 1)) * 100).toFixed(1);
  return `${d.date} · O ₹${d.o.toLocaleString('en-IN')} · H ₹${d.h.toLocaleString('en-IN')} · L ₹${d.l.toLocaleString('en-IN')} · C ₹${d.c.toLocaleString('en-IN')} (${dp >= 0 ? '+' : ''}${dp}%) · Vol ${fmtVol(d.v)}`;
}

function sliceBars(days, tf) {
  if (tf === '1m') return days.slice(-22);
  if (tf === '3m') return days.slice(-63);
  if (tf === '6m') return days.slice(-126);
  if (tf === '1y') return days.slice(-252);
  return days;
}

function modelFairValue(config) {
  const val = config?.baseResult?.value;
  if (!Number.isFinite(val) || val <= 0 || config?.currentComparisonAvailable === false) return null;
  return val;
}

const DEFAULT_IND = { sma20: true, sma50: false, ema20: false, bb: false, rsi: false, macd: false };
const IND_SPECS = [
  ['sma20', 'SMA 20', '#38bdf8'],
  ['sma50', 'SMA 50', '#f59e0b'],
  ['ema20', 'EMA 20', '#a78bfa'],
  ['bb', 'Bollinger (20,2)', '#94a3b8'],
  ['rsi', 'RSI (14)', '#22d3ee'],
  ['macd', 'MACD (12,26,9)', '#60a5fa'],
];

function indState(state) {
  return { ...DEFAULT_IND, ...(state?.indicators || {}) };
}

function linePath(vals, xOf, yOf) {
  let d = '', open = false;
  for (let i = 0; i < vals.length; i++) {
    const v = vals[i];
    if (!Number.isFinite(v)) { open = false; continue; }
    d += `${open ? ' L' : 'M'}${xOf(i).toFixed(1)} ${yOf(v).toFixed(1)}`;
    open = true;
  }
  return d;
}

function computeCandleModel(allDays, config, state) {
  const tf = state?.tf || '6m';
  const days = sliceBars(allDays, tf);
  const offset = allDays.length - days.length;
  const closes = allDays.map((d) => d.c);
  const ind = indState(state);
  const ov = {};
  if (ind.sma20) ov.sma20 = sma(closes, 20).slice(offset);
  if (ind.sma50) ov.sma50 = sma(closes, 50).slice(offset);
  if (ind.ema20) ov.ema20 = ema(closes, 20).slice(offset);
  if (ind.bb) {
    const b = bollinger(closes, 20, 2);
    ov.bb = { upper: b.upper.slice(offset), mid: b.mid.slice(offset), lower: b.lower.slice(offset) };
  }
  const rsiSer = ind.rsi ? rsi(closes, 14).slice(offset) : null;
  const macdSer = ind.macd ? (() => {
    const m = macd(closes, 12, 26, 9);
    return { macd: m.macd.slice(offset), signal: m.signal.slice(offset), hist: m.hist.slice(offset) };
  })() : null;

  const fv = modelFairValue(config);
  const showFv = Boolean(fv && state?.showFv !== false);
  const highs = days.map((d) => d.h);
  const lows = days.map((d) => d.l);
  if (showFv) { highs.push(fv); lows.push(fv); }
  for (const arr of [ov.sma20, ov.sma50, ov.ema20, ov.bb?.upper, ov.bb?.lower]) {
    if (!arr) continue;
    for (const v of arr) {
      if (Number.isFinite(v)) { highs.push(v); lows.push(v); }
    }
  }
  const lo = Math.min(...lows) * 0.96;
  const hi = Math.max(...highs) * 1.03;
  return { days, ind, ov, rsiSer, macdSer, fv, showFv, lo, hi };
}

function hudWithIndicators(d, idx, model) {
  const parts = [ohlcHudText(d)];
  if (Number.isFinite(model.ov.sma20?.[idx])) parts.push(`SMA20 ₹${model.ov.sma20[idx].toFixed(1)}`);
  if (Number.isFinite(model.ov.sma50?.[idx])) parts.push(`SMA50 ₹${model.ov.sma50[idx].toFixed(1)}`);
  if (Number.isFinite(model.ov.ema20?.[idx])) parts.push(`EMA20 ₹${model.ov.ema20[idx].toFixed(1)}`);
  if (Number.isFinite(model.rsiSer?.[idx])) parts.push(`RSI ${model.rsiSer[idx].toFixed(1)}`);
  if (Number.isFinite(model.macdSer?.macd?.[idx])) parts.push(`MACD ${model.macdSer.macd[idx].toFixed(1)}`);
  return parts.join(' · ');
}

function renderRsiPane(rsiSer, xOf, w, pL, pR) {
  if (!rsiSer || !rsiSer.some(Number.isFinite)) return '';
  const h = 92, pT = 14, pB = 12, ph = h - pT - pB;
  const yOf = (v) => pT + ph - (Math.max(0, Math.min(100, v)) / 100) * ph;
  const latest = [...rsiSer].reverse().find(Number.isFinite);
  const zone = latest >= 70 ? 'Overbought' : latest <= 30 ? 'Oversold' : 'Neutral';
  const tone = latest >= 70 ? 'bad' : latest <= 30 ? 'good' : 'warn';
  return `<div class="ar-subpane">
    <div class="ar-subpane-head"><span>RSI (14)</span>${Number.isFinite(latest) ? `<span class="mono"><b>${latest.toFixed(1)}</b> · <span style="color:var(--ar-${tone})">${zone}</span></span>` : ''}</div>
    <svg viewBox="0 0 ${w} ${h}" style="width:100%;height:auto;display:block" role="img" aria-label="RSI 14 momentum oscillator">
      <rect x="${pL}" y="${yOf(70).toFixed(1)}" width="${w - pL - pR}" height="${(yOf(30) - yOf(70)).toFixed(1)}" fill="rgba(34,211,238,0.06)"/>
      ${[70, 50, 30].map((lv) => `<line x1="${pL}" y1="${yOf(lv).toFixed(1)}" x2="${w - pR}" y2="${yOf(lv).toFixed(1)}" stroke="var(--ar-border)" stroke-dasharray="${lv === 50 ? '2 4' : '3 3'}"/><text x="${w - pR + 8}" y="${(yOf(lv) + 3.5).toFixed(1)}" font-size="10" fill="var(--ar-muted)" class="mono">${lv}</text>`).join('')}
      <path d="${linePath(rsiSer, xOf, yOf)}" fill="none" stroke="#22d3ee" stroke-width="1.6"/>
    </svg>
  </div>`;
}

function renderMacdPane(macdSer, daysLen, xOf, xSpan, w, pL, pR) {
  if (!macdSer || !macdSer.macd.some(Number.isFinite)) return '';
  const h = 100, pT = 14, pB = 12, ph = h - pT - pB;
  const vals = [...macdSer.macd, ...macdSer.signal, ...macdSer.hist].filter(Number.isFinite);
  const absMax = Math.max(0.5, ...vals.map(Math.abs)) * 1.15;
  const yOf = (v) => pT + ph / 2 - (v / absMax) * (ph / 2);
  const yZero = yOf(0);
  const bw = Math.max(1.2, Math.min(10, (xSpan / Math.max(1, daysLen)) * 0.56));
  const bars = macdSer.hist.map((v, i) => {
    if (!Number.isFinite(v)) return '';
    const yV = yOf(v);
    return `<rect x="${(xOf(i) - bw / 2).toFixed(1)}" y="${Math.min(yV, yZero).toFixed(1)}" width="${bw.toFixed(1)}" height="${Math.max(1.2, Math.abs(yV - yZero)).toFixed(1)}" fill="var(--ar-${v >= 0 ? 'good' : 'bad'})" opacity="0.52"/>`;
  }).join('');
  const lastM = [...macdSer.macd].reverse().find(Number.isFinite);
  const lastS = [...macdSer.signal].reverse().find(Number.isFinite);
  const lastH = [...macdSer.hist].reverse().find(Number.isFinite);
  return `<div class="ar-subpane">
    <div class="ar-subpane-head"><span>MACD (12, 26, 9)</span>${Number.isFinite(lastM) ? `<span class="mono">MACD ${lastM.toFixed(1)} · Signal ${Number.isFinite(lastS) ? lastS.toFixed(1) : '—'} · Hist ${Number.isFinite(lastH) ? lastH.toFixed(1) : '—'}</span>` : ''}</div>
    <svg viewBox="0 0 ${w} ${h}" style="width:100%;height:auto;display:block" role="img" aria-label="MACD 12 26 9 oscillator">
      <line x1="${pL}" y1="${yZero.toFixed(1)}" x2="${w - pR}" y2="${yZero.toFixed(1)}" stroke="var(--ar-border-strong)"/>
      <text x="${w - pR + 8}" y="${(yZero + 3.5).toFixed(1)}" font-size="10" fill="var(--ar-muted)" class="mono">0</text>
      ${bars}
      <path d="${linePath(macdSer.macd, xOf, yOf)}" fill="none" stroke="#60a5fa" stroke-width="1.5"/>
      <path d="${linePath(macdSer.signal, xOf, yOf)}" fill="none" stroke="#f59e0b" stroke-width="1.35"/>
    </svg>
  </div>`;
}

export function renderCandlestickCard(company, config, state = { tf: '6m', showFv: true, anchor: null, indicators: DEFAULT_IND }) {
  const allDays = normalizeBars(company?.bars);
  if (allDays.length < 2) {
    return '<div class="cr-panel"><div class="ar-card-head"><h2>Daily NSE Price History</h2></div><p class="cr-empty">Daily OHLC price history is unavailable in this snapshot.</p></div>';
  }
  const { days, ind, ov, rsiSer, macdSer, fv, showFv, lo, hi } = computeCandleModel(allDays, config, state);
  const w = 960, h = 250, pL = 18, pR = 68, pT = 18, pB = 30, pw = w - pL - pR, ph = h - pT - pB;
  const xL = pL + 10, xSpan = Math.max(40, pw - 20);
  const xOf = (i) => xL + (i / Math.max(1, days.length - 1)) * xSpan;
  const yOf = (v) => pT + ph - ((v - lo) / (hi - lo || 1)) * ph;

  const gridLines = [0, 1, 2, 3].map((step) => {
    const frac = step / 3;
    const y = pT + ph * (1 - frac);
    const val = lo + (hi - lo) * frac;
    return `<line x1="${pL}" y1="${y.toFixed(1)}" x2="${w - pR}" y2="${y.toFixed(1)}" stroke="var(--ar-border)" stroke-dasharray="3 3"/><text x="${w - pR + 8}" y="${(y + 4).toFixed(1)}" text-anchor="start" fill="var(--ar-muted)" font-size="11" class="mono">${Math.round(val).toLocaleString('en-IN')}</text>`;
  }).join('');

  const maxV = Math.max(1, ...days.map((d) => d.v));
  const cw = Math.max(1.2, Math.min(13, (xSpan / Math.max(1, days.length)) * 0.68));
  const candles = days.map((d, i) => {
    const x = xOf(i), yH = yOf(d.h), yL = yOf(d.l), yO = yOf(d.o), yC = yOf(d.c);
    const cCol = d.c >= d.o ? 'var(--ar-good)' : 'var(--ar-bad)';
    const yBody = Math.min(yO, yC), hBody = Math.max(1.4, Math.abs(yC - yO));
    const vh = d.v ? Math.max(2, (d.v / maxV) * (ph * 0.16)) : 0;
    const vol = vh ? `<rect x="${(x - cw / 2).toFixed(1)}" y="${(pT + ph - vh).toFixed(1)}" width="${cw.toFixed(1)}" height="${vh.toFixed(1)}" fill="${cCol}" opacity="0.16"/>` : '';
    return `${vol}<line x1="${x.toFixed(1)}" y1="${yH.toFixed(1)}" x2="${x.toFixed(1)}" y2="${yL.toFixed(1)}" stroke="${cCol}" stroke-width="1"/><rect x="${(x - cw / 2).toFixed(1)}" y="${yBody.toFixed(1)}" width="${cw.toFixed(1)}" height="${hBody.toFixed(1)}" fill="${cCol}" rx="0.6"/>`;
  }).join('');

  let overlaysSvg = '';
  if (ov.bb) {
    const ptsU = [], ptsL = [];
    for (let i = 0; i < days.length; i++) {
      if (Number.isFinite(ov.bb.upper[i]) && Number.isFinite(ov.bb.lower[i])) {
        ptsU.push(`${xOf(i).toFixed(1)},${yOf(ov.bb.upper[i]).toFixed(1)}`);
        ptsL.unshift(`${xOf(i).toFixed(1)},${yOf(ov.bb.lower[i]).toFixed(1)}`);
      }
    }
    if (ptsU.length > 1) overlaysSvg += `<polygon points="${ptsU.concat(ptsL).join(' ')}" fill="rgba(148,163,184,0.10)"/>`;
    overlaysSvg += `<path d="${linePath(ov.bb.upper, xOf, yOf)}" fill="none" stroke="#94a3b8" stroke-width="1" stroke-dasharray="3 2"/>`;
    overlaysSvg += `<path d="${linePath(ov.bb.mid, xOf, yOf)}" fill="none" stroke="#94a3b8" stroke-width="1" opacity="0.7"/>`;
    overlaysSvg += `<path d="${linePath(ov.bb.lower, xOf, yOf)}" fill="none" stroke="#94a3b8" stroke-width="1" stroke-dasharray="3 2"/>`;
  }
  if (ov.sma20) overlaysSvg += `<path d="${linePath(ov.sma20, xOf, yOf)}" fill="none" stroke="#38bdf8" stroke-width="1.5"/>`;
  if (ov.sma50) overlaysSvg += `<path d="${linePath(ov.sma50, xOf, yOf)}" fill="none" stroke="#f59e0b" stroke-width="1.5"/>`;
  if (ov.ema20) overlaysSvg += `<path d="${linePath(ov.ema20, xOf, yOf)}" fill="none" stroke="#a78bfa" stroke-width="1.5" stroke-dasharray="4 2"/>`;

  const fvY = showFv ? yOf(fv) : 0;
  const fvCol = 'var(--ar-accent)';
  const pinIdx = state?.anchor !== null && state?.anchor !== undefined && days[state.anchor] ? state.anchor : null;
  const tickCount = Math.min(6, days.length);
  const xTicks = Array.from({ length: tickCount }, (_, t) => Math.round((t / Math.max(1, tickCount - 1)) * (days.length - 1)))
    .filter((idx, t, arr) => arr.indexOf(idx) === t)
    .map((idx) => `<text x="${xOf(idx).toFixed(1)}" y="${h - 8}" text-anchor="middle" fill="var(--ar-muted)" font-size="11">${days[idx].date}</text>`).join('');

  const buckets = Math.min(60, days.length);
  const regime = showFv ? `<div class="regime-bar" aria-label="Closing price relative to Scenario Reference">${Array.from({ length: buckets }, (_, b) => {
    const d = days[Math.min(days.length - 1, Math.round((b / Math.max(1, buckets - 1)) * (days.length - 1)))];
    return `<div class="regime-seg" style="background:var(--ar-${d.c <= fv ? 'accent' : 'muted'})" title="${d.date} · ₹${d.c.toLocaleString('en-IN')}"></div>`;
  }).join('')}</div><div class="regime-legend"><span><b style="color:var(--ar-accent)">■</b> At or below Scenario Reference &nbsp; <b style="color:var(--ar-muted)">■</b> Above Scenario Reference (${inr(fv)})</span><span>${days.length} trading days · Select two dates to measure period return</span></div>` : `<div class="regime-legend"><span>${days.length} trading days · Hover to inspect daily OHLCV · Select two dates to measure period return</span></div>`;

  const tfLabels = [['1m', '1M'], ['3m', '3M'], ['6m', '6M'], ['1y', '1Y'], ['2y', '2Y']];
  const indBar = `<div class="ar-ind-row" role="group" aria-label="Technical indicators">
    ${IND_SPECS.map(([key, label, dot]) => `<button type="button" class="ar-ind-chip" data-ar-ind="${key}" aria-pressed="${Boolean(ind[key])}"><span class="ar-ind-dot" style="background:${dot}"></span>${label}</button>`).join('')}
  </div>`;

  return `<div class="cr-panel ar-card" data-ar-candle-wrap>
    <div class="ar-card-head">
      <div>
        <h2>Daily NSE Price &amp; Technical Analysis</h2>
        <p class="mono ar-hud" id="ar-sum-hud">${escapeHtml(hudWithIndicators(days.at(-1), days.length - 1, { ov, rsiSer, macdSer }))}</p>
      </div>
      <div class="ar-filter-row">
        <div class="ar-seg">${tfLabels.map(([k, l]) => `<button type="button" data-ar-tf="${k}" aria-pressed="${(state?.tf || '6m') === k}">${l}</button>`).join('')}</div>
        ${fv ? `<button type="button" class="ar-chip" data-ar-fv="1" aria-pressed="${showFv}">Scenario Reference</button>` : ''}
        ${pinIdx !== null ? `<button type="button" class="ar-chip" data-ar-clear-pin="1" aria-pressed="true">Clear pin ✕</button>` : ''}
      </div>
    </div>
    ${indBar}
    <svg viewBox="0 0 ${w} ${h}" id="ar-sum-chart" style="width:100%;height:auto;display:block" role="img" aria-label="${escapeHtml(company.name)} daily NSE candlestick chart with technical indicators">
      ${gridLines}
      <rect id="ar-sum-range-box" x="0" y="${pT}" width="0" height="${ph}" fill="var(--ar-accent)" opacity="0.10" visibility="hidden" pointer-events="none"/>
      ${candles}
      ${overlaysSvg}
      ${showFv ? `<line x1="${pL}" y1="${fvY.toFixed(1)}" x2="${w - pR}" y2="${fvY.toFixed(1)}" stroke="${fvCol}" stroke-width="1.35" stroke-dasharray="5 4"/><text x="${w - pR - 6}" y="${(fvY - 5).toFixed(1)}" text-anchor="end" fill="${fvCol}" paint-order="stroke" stroke="var(--ar-surface)" stroke-width="4" stroke-linejoin="round" font-size="11" font-weight="600" class="mono">Scenario Reference ${inr(fv)}</text>` : ''}
      ${pinIdx !== null ? `<line x1="${xOf(pinIdx).toFixed(1)}" y1="${pT}" x2="${xOf(pinIdx).toFixed(1)}" y2="${pT + ph}" stroke="var(--ar-accent)" stroke-width="1.5" stroke-dasharray="4 3" pointer-events="none"/><circle cx="${xOf(pinIdx).toFixed(1)}" cy="${yOf(days[pinIdx].c).toFixed(1)}" r="4.5" fill="var(--ar-accent)" stroke="var(--ar-surface)" stroke-width="2" pointer-events="none"/>` : ''}
      ${xTicks}
      <line id="ar-sum-xhair" x1="0" y1="${pT}" x2="0" y2="${pT + ph}" stroke="var(--ar-ink)" stroke-opacity="0.52" stroke-width="1.15" stroke-dasharray="3 3" visibility="hidden" pointer-events="none"/>
      <line id="ar-sum-yhair" x1="${pL}" y1="0" x2="${w - pR}" y2="0" stroke="var(--ar-ink)" stroke-opacity="0.34" stroke-width="1.1" stroke-dasharray="3 3" visibility="hidden" pointer-events="none"/>
      <circle id="ar-sum-dot" cx="0" cy="0" r="3.8" fill="var(--ar-ink)" stroke="var(--ar-surface)" stroke-width="1.5" visibility="hidden" pointer-events="none"/>
      <g id="ar-sum-date-pill" visibility="hidden" pointer-events="none"><rect x="-38" y="${pT + ph + 4}" width="76" height="20" rx="4" fill="var(--ar-surface)" stroke="var(--ar-border-strong)"/><text id="ar-sum-date-txt" x="0" y="${pT + ph + 17.5}" text-anchor="middle" fill="var(--ar-ink)" font-size="10.5" font-weight="600" class="mono"></text></g>
      <g id="ar-sum-price-pill" visibility="hidden" pointer-events="none"><rect x="${w - pR + 3}" y="-9" width="60" height="18" rx="4" fill="var(--ar-ink)"/><text id="ar-sum-price-txt" x="${w - pR + 33}" y="3.5" text-anchor="middle" fill="var(--ar-bg)" font-size="10.5" font-weight="700" class="mono"></text></g>
      <rect id="ar-sum-overlay" x="${pL}" y="${pT}" width="${pw}" height="${ph}" fill="transparent" style="cursor:crosshair"/>
    </svg>
    ${renderRsiPane(rsiSer, xOf, w, pL, pR)}
    ${renderMacdPane(macdSer, days.length, xOf, xSpan, w, pL, pR)}
    ${regime}
  </div>`;
}

function indexFromEvent(svg, event, meta) {
  const r = svg.getBoundingClientRect();
  const sx = ((event.clientX - r.left) / (r.width || 1)) * meta.w;
  const frac = (sx - meta.xL) / (meta.xSpan || 1);
  return Math.max(0, Math.min(meta.days.length - 1, Math.round(frac * (meta.days.length - 1))));
}

export function mountCandlestickChart(root, company, config) {
  const host = root.querySelector?.('[data-ar-candle-host]') || root.querySelector?.('[data-ar-candle-wrap]')?.parentElement;
  if (!host) return;
  if (host._arCandleCtx) {
    host._arCandleCtx.company = company;
    host._arCandleCtx.config = config;
    const days = normalizeBars(company?.bars);
    if (days.length >= 2) host._arCandleRedraw?.();
    else host.innerHTML = renderCandlestickCard(company, config, host._arCandleCtx.state);
    return;
  }
  const allDaysCheck = normalizeBars(company?.bars);
  if (allDaysCheck.length < 2) return;
  const ctx = { company, config, state: { tf: '6m', showFv: true, anchor: null, indicators: { ...DEFAULT_IND } } };
  host._arCandleCtx = ctx;

  const bindSvg = () => {
    const allDays = normalizeBars(ctx.company?.bars);
    if (allDays.length < 2) return;
    const model = computeCandleModel(allDays, ctx.config, ctx.state);
    const { days, lo, hi } = model;
    const w = 960, pL = 18, pR = 68, pT = 18, pB = 30, pw = w - pL - pR, ph = hOf(250, pT, pB);
    const xL = pL + 10, xSpan = Math.max(40, pw - 20);
    const meta = {
      days, w, pT, ph, xL, xSpan,
      xOf: (i) => xL + (i / Math.max(1, days.length - 1)) * xSpan,
      yOf: (v) => pT + ph - ((v - lo) / (hi - lo || 1)) * ph,
    };
    const svg = host.querySelector('#ar-sum-chart');
    const ov = host.querySelector('#ar-sum-overlay');
    const hud = host.querySelector('#ar-sum-hud');
    if (!svg || !ov || !hud) return;
    const defaultHud = hudWithIndicators(days.at(-1), days.length - 1, model);
    ov.onmousemove = (event) => {
      const idx = indexFromEvent(svg, event, meta), d = days[idx];
      const x = meta.xOf(idx), py = meta.yOf(d.c);
      const xh = svg.querySelector('#ar-sum-xhair'), yh = svg.querySelector('#ar-sum-yhair'), dp = svg.querySelector('#ar-sum-dot');
      const pill = svg.querySelector('#ar-sum-date-pill'), ptxt = svg.querySelector('#ar-sum-date-txt');
      const pp = svg.querySelector('#ar-sum-price-pill'), ppt = svg.querySelector('#ar-sum-price-txt');
      const rb = svg.querySelector('#ar-sum-range-box');
      if (xh) { xh.setAttribute('x1', x); xh.setAttribute('x2', x); xh.setAttribute('visibility', 'visible'); }
      if (yh) { yh.setAttribute('y1', py); yh.setAttribute('y2', py); yh.setAttribute('visibility', 'visible'); }
      if (dp) { dp.setAttribute('cx', x); dp.setAttribute('cy', py); dp.setAttribute('visibility', 'visible'); }
      if (pill && ptxt) { pill.setAttribute('transform', `translate(${Math.max(48, Math.min(846, x)).toFixed(1)}, 0)`); pill.setAttribute('visibility', 'visible'); ptxt.textContent = d.date; }
      if (pp && ppt) { pp.setAttribute('transform', `translate(0, ${Math.max(pT + 9, Math.min(pT + ph - 9, py)).toFixed(1)})`); pp.setAttribute('visibility', 'visible'); ppt.textContent = `₹${Math.round(d.c).toLocaleString('en-IN')}`; }
      if (ctx.state.anchor !== null && days[ctx.state.anchor]) {
        const ax = meta.xOf(ctx.state.anchor), a = days[ctx.state.anchor];
        if (rb) { rb.setAttribute('x', Math.min(ax, x)); rb.setAttribute('width', Math.abs(x - ax)); rb.setAttribute('visibility', 'visible'); }
        const pct = (((d.c - a.c) / a.c) * 100).toFixed(1), abs = Math.round(d.c - a.c);
        hud.textContent = `${a.date} → ${d.date} · ${+pct >= 0 ? '+' : ''}${pct}% (${abs >= 0 ? '+₹' : '-₹'}${Math.abs(abs).toLocaleString('en-IN')}) · ${Math.abs(idx - ctx.state.anchor)} trading days`;
      } else {
        hud.textContent = hudWithIndicators(d, idx, model);
      }
    };
    ov.onclick = (event) => {
      const idx = indexFromEvent(svg, event, meta);
      ctx.state.anchor = ctx.state.anchor === idx ? null : idx;
      redraw();
    };
    ov.onmouseleave = () => {
      ['#ar-sum-xhair', '#ar-sum-yhair', '#ar-sum-dot', '#ar-sum-date-pill', '#ar-sum-price-pill', '#ar-sum-range-box'].forEach((id) => svg.querySelector(id)?.setAttribute('visibility', 'hidden'));
      hud.textContent = ctx.state.anchor !== null && days[ctx.state.anchor]
        ? `Pinned ${days[ctx.state.anchor].date} (₹${days[ctx.state.anchor].c.toLocaleString('en-IN')}) · Hover date to measure`
        : defaultHud;
    };
  };
  const redraw = () => {
    host.innerHTML = renderCandlestickCard(ctx.company, ctx.config, ctx.state);
    bindSvg();
  };
  host._arCandleRedraw = redraw;
  host.addEventListener('click', (event) => {
    const tf = event.target.closest?.('[data-ar-tf]');
    if (tf) { ctx.state.tf = tf.dataset.arTf; ctx.state.anchor = null; redraw(); return; }
    const indBtn = event.target.closest?.('[data-ar-ind]');
    if (indBtn) {
      const k = indBtn.dataset.arInd;
      ctx.state.indicators[k] = !ctx.state.indicators[k];
      redraw();
      return;
    }
    if (event.target.closest?.('[data-ar-fv]')) { ctx.state.showFv = !ctx.state.showFv; redraw(); return; }
    if (event.target.closest?.('[data-ar-clear-pin]')) { ctx.state.anchor = null; redraw(); }
  });
  bindSvg();
}

function hOf(h, pT, pB) { return h - pT - pB; }

function epsBarSlots(epsList, days) {
  if (!epsList.length || !days.length) return [];
  const k = epsList.length;
  return epsList.map((item, b) => {
    const startDay = Math.floor((b * days.length) / k);
    const endDay = Math.max(startDay, Math.min(days.length - 1, Math.floor(((b + 1) * days.length) / k) - 1));
    return { val: item.val, label: item.label, startDay, endDay, centerDay: Math.round((startDay + endDay) / 2) };
  });
}

export function renderPriceEpsCard(company, state = { tf: '2y', pinnedBar: null }) {
  const allDays = normalizeBars(company?.bars);
  if (allDays.length < 2) return '';
  const days = sliceBars(allDays, state.tf);
  const epsList = extractEpsHistory(company);
  const bars = epsBarSlots(epsList, days);
  const bIdx = bars.length ? (state.pinnedBar !== null && bars[state.pinnedBar] ? state.pinnedBar : bars.length - 1) : null;
  const activeDay = state.pinnedBar !== null && bIdx !== null ? bars[bIdx].centerDay : days.length - 1;
  const curDate = days[activeDay].date, curPrice = days[activeDay].c, curEps = bIdx !== null ? bars[bIdx].val : null;
  const peText = curEps !== null ? (curEps > 0 ? `${(curPrice / curEps).toFixed(1)}x` : 'N/M') : '—';

  const vals = days.map((d) => d.c);
  const lo = Math.min(...vals) * 0.90, hi = Math.max(...vals) * 1.08;
  const col = days.at(-1).c >= days[0].c ? 'var(--ar-good)' : 'var(--ar-bad)';
  const w = 960, h = 280, pL = 18, pR = 68, pT = 26, pB = 34, pw = w - pL - pR, ph = h - pT - pB;
  const xL = pL + 16, xSpan = Math.max(40, pw - 32);
  const xOf = (i) => xL + (i / Math.max(1, days.length - 1)) * xSpan;
  const yOf = (v) => pT + ph - ((v - lo) / (hi - lo || 1)) * ph;

  const gridLines = [0, 1, 2, 3].map((step) => {
    const frac = step / 3, y = pT + ph * (1 - frac), val = lo + (hi - lo) * frac;
    return `<line x1="${pL}" y1="${y.toFixed(1)}" x2="${w - pR}" y2="${y.toFixed(1)}" stroke="var(--ar-border)" stroke-dasharray="3 3"/><text x="${w - pR + 8}" y="${(y + 4).toFixed(1)}" text-anchor="start" fill="var(--ar-muted)" font-size="11" class="mono">${Math.round(val).toLocaleString('en-IN')}</text>`;
  }).join('');

  let epsSvg = '';
  if (bars.length) {
    const epsVals = bars.map((b) => b.val);
    const hasNeg = epsVals.some((v) => v < 0);
    const bw = Math.min(36, Math.max(14, (xSpan / bars.length) * 0.42));
    if (hasNeg) {
      const eMax = Math.max(1, ...epsVals) * 1.2, eMin = Math.min(-1, ...epsVals) * 1.18;
      const eyOf = (v) => pT + 22 + ((eMax - v) / (eMax - eMin || 1)) * (ph - 44);
      const yZero = eyOf(0);
      epsSvg = bars.map((b, i) => {
        const yV = eyOf(b.val), yTop = Math.min(yV, yZero), bh = Math.max(3, Math.abs(yV - yZero));
        const bx = xOf(b.centerDay), yLbl = b.val < 0 ? yTop + bh + 12 : yTop - 6;
        const lblTxt = b.val.toFixed(Math.abs(b.val) < 10 ? 2 : 1).replace(/\.0$/, '');
        return `<rect class="eps-bar" data-bi="${i}" x="${(bx - bw / 2).toFixed(1)}" y="${yTop.toFixed(1)}" width="${bw.toFixed(1)}" height="${bh.toFixed(1)}" rx="3" fill="${b.val < 0 ? 'var(--ar-bad)' : 'url(#ar-peps-pos)'}" fill-opacity="${b.val < 0 ? '0.48' : '0.40'}"/><text class="eps-lbl mono" data-bi="${i}" x="${bx.toFixed(1)}" y="${yLbl.toFixed(1)}" text-anchor="middle" fill="var(--ar-muted)" font-size="10.5" paint-order="stroke" stroke="var(--ar-surface)" stroke-width="3" stroke-linejoin="round">${lblTxt}</text>`;
      }).join('');
    } else {
      const eMax = Math.max(1, ...epsVals) * 1.08, yBase = pT + ph;
      epsSvg = bars.map((b, i) => {
        const bh = Math.max(4, (b.val / eMax) * (ph * 0.68)), yTop = yBase - bh, bx = xOf(b.centerDay);
        const lblTxt = b.val.toFixed(b.val < 10 ? 2 : 1).replace(/\.0$/, '');
        return `<rect class="eps-bar" data-bi="${i}" x="${(bx - bw / 2).toFixed(1)}" y="${yTop.toFixed(1)}" width="${bw.toFixed(1)}" height="${bh.toFixed(1)}" rx="3" fill="url(#ar-peps-pos)" fill-opacity="0.34"/><text class="eps-lbl mono" data-bi="${i}" x="${bx.toFixed(1)}" y="${(yTop - 6).toFixed(1)}" text-anchor="middle" fill="var(--ar-muted)" font-size="10.5" paint-order="stroke" stroke="var(--ar-surface)" stroke-width="3" stroke-linejoin="round">${lblTxt}</text>`;
      }).join('');
    }
  }

  const dPath = days.map((pt, i) => `${i ? 'L' : 'M'}${xOf(i).toFixed(1)} ${yOf(pt.c).toFixed(1)}`).join(' ');
  const tickCount = Math.min(6, days.length);
  const xTicks = Array.from({ length: tickCount }, (_, t) => Math.round((t / Math.max(1, tickCount - 1)) * (days.length - 1)))
    .filter((idx, t, arr) => arr.indexOf(idx) === t)
    .map((idx) => `<text x="${xOf(idx).toFixed(1)}" y="${h - 10}" text-anchor="middle" fill="var(--ar-muted)" font-size="11">${days[idx].date}</text>`).join('');

  const tfLabels = [['1m', '1M'], ['6m', '6M'], ['1y', '1Y'], ['2y', '2Y']];
  const tfBtns = tfLabels.map(([k, l]) => {
    const sl = sliceBars(allDays, k);
    const ret = Math.round(((sl.at(-1).c - sl[0].c) / (sl[0].c || 1)) * 100);
    return `<button type="button" class="tf-pill" data-ar-ptf="${k}" aria-pressed="${state.tf === k}"><span>${l}</span><span class="mono tf-ret ${ret >= 0 ? 'good' : 'bad'}">${ret >= 0 ? '+' : ''}${ret}%</span></button>`;
  }).join('');

  return `<div class="cr-panel ar-card" id="ar-peps-card" data-ar-peps-wrap>
    <div class="pe-head">
      <div>
        <h2 style="margin:0;font-size:19px">Price vs. Earnings Per Share (EPS) · ${escapeHtml(company.name)}</h2>
        <div class="mono" id="ar-peps-sub" style="font-size:12px;color:var(--ar-muted);margin-top:2px">NSE:${escapeHtml(company.symbol)} · ${curDate}</div>
      </div>
      <div class="pe-kpis">
        <div class="pe-kpi"><small><span>PRICE</span><span class="mono" id="ar-ro-pe">P/E ${peText}</span></small><strong class="mono" id="ar-ro-price">₹${curPrice.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}</strong></div>
        <div class="pe-kpi"><small><span>EPS</span>${bars.length > 1 ? '<span class="pe-step-row"><button type="button" class="pe-step" data-ar-pstep="-1" aria-label="Previous EPS period">←</button><button type="button" class="pe-step" data-ar-pstep="1" aria-label="Next EPS period">→</button></span>' : '<span class="mono">Annual</span>'}</small><strong class="mono" id="ar-ro-eps" style="color:${curEps !== null && curEps < 0 ? 'var(--ar-bad)' : 'var(--ar-ink)'}">${curEps !== null ? `₹${curEps.toFixed(2)}` : 'N/A'}</strong></div>
      </div>
    </div>
    <svg viewBox="0 0 ${w} ${h}" id="ar-peps-chart" style="width:100%;height:auto;display:block" role="img" aria-label="${escapeHtml(company.name)} daily Price vs EPS chart">
      <defs>
        <linearGradient id="ar-peps-area" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="${col}" stop-opacity="0.22"/><stop offset="100%" stop-color="${col}" stop-opacity="0"/></linearGradient>
        <linearGradient id="ar-peps-pos" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="var(--ar-eps-bar)" stop-opacity="0.95"/><stop offset="100%" stop-color="var(--ar-eps-bar)" stop-opacity="0.18"/></linearGradient>
      </defs>
      ${gridLines}
      ${epsSvg}
      <path d="${dPath} L${xOf(days.length - 1).toFixed(1)} ${pT + ph} L${xL} ${pT + ph} Z" fill="url(#ar-peps-area)"/>
      <path d="${dPath}" fill="none" stroke="${col}" stroke-width="1.9" stroke-linejoin="round" stroke-linecap="round"/>
      ${xTicks}
      <line id="ar-peps-xhair" x1="0" y1="${pT}" x2="0" y2="${pT + ph}" stroke="var(--ar-ink)" stroke-opacity="0.48" stroke-width="1.25" stroke-dasharray="3 3" visibility="hidden" pointer-events="none"/>
      <circle id="ar-peps-ring" cx="0" cy="0" r="8" fill="${col}" fill-opacity="0.22" visibility="hidden" pointer-events="none"/>
      <circle id="ar-peps-dot" cx="0" cy="0" r="4" fill="${col}" stroke="var(--ar-surface)" stroke-width="2" visibility="hidden" pointer-events="none"/>
      <g id="ar-peps-date-pill" visibility="hidden" pointer-events="none"><rect x="-38" y="${pT + ph + 4}" width="76" height="20" rx="4" fill="var(--ar-surface)" stroke="var(--ar-border-strong)"/><text id="ar-peps-date-txt" x="0" y="${pT + ph + 17.5}" text-anchor="middle" fill="var(--ar-ink)" font-size="10.5" font-weight="600" class="mono"></text></g>
      <g id="ar-peps-price-pill" visibility="hidden" pointer-events="none"><rect x="${w - pR + 3}" y="-9" width="60" height="18" rx="4" fill="var(--ar-ink)"/><text id="ar-peps-price-txt" x="${w - pR + 33}" y="3.5" text-anchor="middle" fill="var(--ar-bg)" font-size="10.5" font-weight="700" class="mono"></text></g>
      <rect id="ar-peps-overlay" x="${pL}" y="${pT}" width="${pw}" height="${ph}" fill="transparent" style="cursor:crosshair"/>
    </svg>
    <div class="pe-foot">
      <div class="tf-strip">${tfBtns}</div>
      ${bars.length ? `<span class="mono" style="font-size:11.5px;color:var(--ar-muted)">${bars.map((b) => b.label).join(' · ')}</span>` : '<span style="font-size:12px;color:var(--ar-muted)">Annual EPS series unavailable in snapshot</span>'}
    </div>
  </div>`;
}

export function mountPriceEpsChart(root, company) {
  const host = root.querySelector?.('[data-ar-peps-wrap]')?.parentElement;
  if (!host) return;
  if (host._arPepsCtx) {
    host._arPepsCtx.company = company;
    const allDays = normalizeBars(company?.bars);
    if (allDays.length >= 2) host._arPepsRedraw?.();
    return;
  }
  const allDaysInit = normalizeBars(company?.bars);
  if (allDaysInit.length < 2) return;
  const ctx = { company, state: { tf: '2y', pinnedBar: null } };
  host._arPepsCtx = ctx;

  const bindSvg = () => {
    const allDays = normalizeBars(ctx.company?.bars);
    if (allDays.length < 2) return;
    const epsList = extractEpsHistory(ctx.company);
    const days = sliceBars(allDays, ctx.state.tf);
    const bars = epsBarSlots(epsList, days);
    const vals = days.map((d) => d.c), lo = Math.min(...vals) * 0.90, hi = Math.max(...vals) * 1.08;
    const w = 960, pL = 18, pR = 68, pT = 26, pB = 34, pw = w - pL - pR, ph = hOf(280, pT, pB);
    const xL = pL + 16, xSpan = Math.max(40, pw - 32);
    const meta = {
      days, bars, w, pT, ph, xL, xSpan,
      xOf: (i) => xL + (i / Math.max(1, days.length - 1)) * xSpan,
      yOf: (v) => pT + ph - ((v - lo) / (hi - lo || 1)) * ph,
    };
    const svg = host.querySelector('#ar-peps-chart'), ov = host.querySelector('#ar-peps-overlay');
    if (!svg || !ov) return;
    const focusDay = (dayIdx) => {
      const d = days[dayIdx];
      if (!d) return;
      const x = meta.xOf(dayIdx), py = meta.yOf(d.c);
      const bIdx = bars.length ? Math.min(bars.length - 1, Math.floor((dayIdx * bars.length) / days.length)) : null;
      const eps = bIdx !== null ? bars[bIdx].val : null;
      const xh = svg.querySelector('#ar-peps-xhair'), dr = svg.querySelector('#ar-peps-ring'), dp = svg.querySelector('#ar-peps-dot');
      const pill = svg.querySelector('#ar-peps-date-pill'), ptxt = svg.querySelector('#ar-peps-date-txt');
      const pp = svg.querySelector('#ar-peps-price-pill'), ppt = svg.querySelector('#ar-peps-price-txt');
      if (xh) { xh.setAttribute('x1', x); xh.setAttribute('x2', x); xh.setAttribute('visibility', 'visible'); }
      if (dr) { dr.setAttribute('cx', x); dr.setAttribute('cy', py); dr.setAttribute('visibility', 'visible'); }
      if (dp) { dp.setAttribute('cx', x); dp.setAttribute('cy', py); dp.setAttribute('visibility', 'visible'); }
      if (pill && ptxt) { pill.setAttribute('transform', `translate(${Math.max(48, Math.min(846, x)).toFixed(1)}, 0)`); pill.setAttribute('visibility', 'visible'); ptxt.textContent = d.date; }
      if (pp && ppt) { pp.setAttribute('transform', `translate(0, ${Math.max(pT + 9, Math.min(pT + ph - 9, py)).toFixed(1)})`); pp.setAttribute('visibility', 'visible'); ppt.textContent = `₹${Math.round(d.c).toLocaleString('en-IN')}`; }
      svg.querySelectorAll('.is-hot').forEach((el) => el.classList.remove('is-hot'));
      if (bIdx !== null) svg.querySelectorAll(`[data-bi="${bIdx}"]`).forEach((el) => el.classList.add('is-hot'));
      host.querySelector('#ar-peps-sub').textContent = `NSE:${ctx.company.symbol} · ${d.date}`;
      host.querySelector('#ar-ro-price').textContent = `₹${d.c.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
      const re = host.querySelector('#ar-ro-eps'), rp = host.querySelector('#ar-ro-pe');
      if (re) { re.textContent = eps !== null ? `₹${eps.toFixed(2)}` : 'N/A'; re.style.color = eps !== null && eps < 0 ? 'var(--ar-bad)' : 'var(--ar-ink)'; }
      if (rp) rp.textContent = eps !== null ? (eps > 0 ? `P/E ${(d.c / eps).toFixed(1)}x` : 'P/E N/M') : 'P/E —';
    };
    if (ctx.state.pinnedBar !== null && bars[ctx.state.pinnedBar]) focusDay(bars[ctx.state.pinnedBar].centerDay);
    ov.onmousemove = (event) => focusDay(indexFromEvent(svg, event, meta));
    ov.onmouseleave = () => {
      if (ctx.state.pinnedBar !== null && bars[ctx.state.pinnedBar]) { focusDay(bars[ctx.state.pinnedBar].centerDay); return; }
      svg.querySelectorAll('.is-hot').forEach((el) => el.classList.remove('is-hot'));
      ['#ar-peps-xhair', '#ar-peps-ring', '#ar-peps-dot', '#ar-peps-date-pill', '#ar-peps-price-pill'].forEach((id) => svg.querySelector(id)?.setAttribute('visibility', 'hidden'));
      const d = days.at(-1), eps = bars.length ? bars.at(-1).val : null;
      host.querySelector('#ar-peps-sub').textContent = `NSE:${ctx.company.symbol} · ${d.date}`;
      host.querySelector('#ar-ro-price').textContent = `₹${d.c.toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
      const re = host.querySelector('#ar-ro-eps'), rp = host.querySelector('#ar-ro-pe');
      if (re) { re.textContent = eps !== null ? `₹${eps.toFixed(2)}` : 'N/A'; re.style.color = eps !== null && eps < 0 ? 'var(--ar-bad)' : 'var(--ar-ink)'; }
      if (rp) rp.textContent = eps !== null ? (eps > 0 ? `P/E ${(d.c / eps).toFixed(1)}x` : 'P/E N/M') : 'P/E —';
    };
    host._focusBar = (delta) => {
      if (!bars.length) return;
      const base = ctx.state.pinnedBar === null ? bars.length - 1 : ctx.state.pinnedBar;
      ctx.state.pinnedBar = Math.max(0, Math.min(bars.length - 1, base + delta));
      focusDay(bars[ctx.state.pinnedBar].centerDay);
    };
  };
  const redraw = () => {
    host.innerHTML = renderPriceEpsCard(ctx.company, ctx.state);
    bindSvg();
  };
  host._arPepsRedraw = redraw;
  host.addEventListener('click', (event) => {
    const ptf = event.target.closest?.('[data-ar-ptf]');
    if (ptf) { ctx.state.tf = ptf.dataset.arPtf; ctx.state.pinnedBar = null; redraw(); return; }
    const ps = event.target.closest?.('[data-ar-pstep]');
    if (ps) host._focusBar?.(Number(ps.dataset.arPstep));
  });
  bindSvg();
}

function fmtYm(ym) {
  const [y, m] = String(ym || '').split('-');
  const mo = MONTHS[Number(m) - 1];
  return mo ? `${mo} '${y.slice(-2)}` : String(ym || '');
}

function zoneTone(zone) {
  if (zone === 'Cheap' || zone === 'Below Median') return 'good';
  if (zone === 'Expensive') return 'bad';
  if (zone === 'Above Median') return 'warn';
  return 'accent';
}

export function renderValuationBandsCard(company, metricKey = null) {
  const vb = company?.valuationBands;
  if (!vb?.available?.length || !vb?.metrics) return '';
  const key = metricKey && vb.metrics[metricKey] ? metricKey : vb.available[0];
  const m = vb.metrics[key];
  if (!m?.series?.length) return '';
  const series = m.series;
  const w = 960, h = 232, pL = 18, pR = 66, pT = 20, pB = 30, pw = w - pL - pR, ph = h - pT - pB;
  const xL = pL + 10, xSpan = Math.max(40, pw - 20);
  const allVals = series.map((pt) => pt[1]).concat([m.plus1sd, m.minus1sd, m.median, m.current]).filter(Number.isFinite);
  const lo = Math.max(0, Math.min(...allVals) * 0.88);
  const hi = Math.max(...allVals) * 1.08 || 1;
  const xOf = (i) => xL + (i / Math.max(1, series.length - 1)) * xSpan;
  const yOf = (v) => pT + ph - ((v - lo) / (hi - lo || 1)) * ph;

  const yPlus = yOf(m.plus1sd), yMinus = yOf(m.minus1sd), yMed = yOf(m.median);
  const bandY = Math.min(yPlus, yMinus), bandH = Math.max(2, Math.abs(yMinus - yPlus));
  const pathD = series.map((pt, i) => `${i ? 'L' : 'M'}${xOf(i).toFixed(1)} ${yOf(pt[1]).toFixed(1)}`).join(' ');
  const areaD = `${pathD} L${xOf(series.length - 1).toFixed(1)} ${(pT + ph).toFixed(1)} L${xL.toFixed(1)} ${(pT + ph).toFixed(1)} Z`;
  const lastIdx = series.length - 1;
  const curX = xOf(lastIdx), curY = yOf(m.current);
  const tone = zoneTone(m.zone);
  const toneVar = tone === 'accent' ? 'var(--ar-accent)' : `var(--ar-${tone})`;
  const pillCls = tone === 'accent' ? 'warn' : tone;

  const gridLines = [0, 1, 2, 3].map((step) => {
    const frac = step / 3, y = pT + ph * (1 - frac), val = lo + (hi - lo) * frac;
    return `<line x1="${pL}" y1="${y.toFixed(1)}" x2="${w - pR}" y2="${y.toFixed(1)}" stroke="var(--ar-border)" stroke-dasharray="3 3"/><text x="${w - pR + 8}" y="${(y + 4).toFixed(1)}" font-size="11" fill="var(--ar-muted)" class="mono">${val.toFixed(1)}x</text>`;
  }).join('');

  const tickCount = Math.min(6, series.length);
  const xTicks = Array.from({ length: tickCount }, (_, t) => Math.round((t / Math.max(1, tickCount - 1)) * (series.length - 1)))
    .filter((idx, t, arr) => arr.indexOf(idx) === t)
    .map((idx) => `<text x="${xOf(idx).toFixed(1)}" y="${h - 8}" text-anchor="middle" fill="var(--ar-muted)" font-size="11">${escapeHtml(fmtYm(series[idx][0]))}</text>`).join('');

  const vsMed = m.median > 0 ? ((m.current - m.median) / m.median) * 100 : 0;
  const hudDefault = `${fmtYm(series[lastIdx][0])} · Current ${m.label} ${m.current.toFixed(1)}x (${vsMed >= 0 ? '+' : ''}${vsMed.toFixed(1)}% vs 5Y median ${m.median.toFixed(1)}x)`;

  const tabs = vb.available.map((k) => {
    const item = vb.metrics[k];
    return `<button type="button" data-ar-vb-metric="${escapeHtml(k)}" aria-pressed="${k === key}">${escapeHtml(item.label)}</button>`;
  }).join('');

  return `<div class="cr-panel ar-card" style="margin-top:16px" data-ar-vbands-wrap data-vb-active="${escapeHtml(key)}">
    <div class="ar-card-head">
      <div>
        <h2>5Y Historical Valuation Bands · ${escapeHtml(m.label)}</h2>
        <p class="mono ar-hud" id="ar-vbands-hud">${escapeHtml(hudDefault)}</p>
      </div>
      <div class="ar-filter-row">
        <div class="ar-seg" role="group" aria-label="Valuation band multiple">${tabs}</div>
      </div>
    </div>
    <div class="vb-chips">
      <div class="vb-chip"><small>Current ${escapeHtml(m.label)}</small><strong class="mono">${m.current.toFixed(1)}x</strong><span class="pill ${pillCls}">${escapeHtml(m.zone)}</span></div>
      <div class="vb-chip"><small>5Y Median</small><strong class="mono">${m.median.toFixed(1)}x</strong><span>Mean ${m.mean.toFixed(1)}x</span></div>
      <div class="vb-chip"><small>−1σ to +1σ Band</small><strong class="mono">${m.minus1sd.toFixed(1)}x – ${m.plus1sd.toFixed(1)}x</strong><span>σ = ${m.std.toFixed(1)}x</span></div>
      <div class="vb-chip"><small>5Y Range</small><strong class="mono">${m.min.toFixed(1)}x – ${m.max.toFixed(1)}x</strong><span>${m.percentile}th percentile</span></div>
    </div>
    <svg viewBox="0 0 ${w} ${h}" id="ar-vbands-chart" style="width:100%;height:auto;display:block" role="img" aria-label="5-year historical ${escapeHtml(m.label)} valuation band chart">
      <defs>
        <linearGradient id="ar-vbands-fill" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="var(--ar-accent)" stop-opacity="0.16"/><stop offset="100%" stop-color="var(--ar-accent)" stop-opacity="0.01"/></linearGradient>
      </defs>
      ${gridLines}
      <rect x="${pL}" y="${bandY.toFixed(1)}" width="${pw}" height="${bandH.toFixed(1)}" fill="var(--ar-accent)" fill-opacity="0.09"/>
      <line x1="${pL}" y1="${yPlus.toFixed(1)}" x2="${w - pR}" y2="${yPlus.toFixed(1)}" stroke="var(--ar-muted)" stroke-width="1" stroke-dasharray="3 4" opacity="0.65"/>
      <text x="${pL + 6}" y="${(yPlus - 4).toFixed(1)}" font-size="10" fill="var(--ar-muted)" class="mono">+1σ ${m.plus1sd.toFixed(1)}x</text>
      <line x1="${pL}" y1="${yMinus.toFixed(1)}" x2="${w - pR}" y2="${yMinus.toFixed(1)}" stroke="var(--ar-muted)" stroke-width="1" stroke-dasharray="3 4" opacity="0.65"/>
      <text x="${pL + 6}" y="${(yMinus + 11).toFixed(1)}" font-size="10" fill="var(--ar-muted)" class="mono">−1σ ${m.minus1sd.toFixed(1)}x</text>
      <line x1="${pL}" y1="${yMed.toFixed(1)}" x2="${w - pR}" y2="${yMed.toFixed(1)}" stroke="var(--ar-ink)" stroke-width="1.35" stroke-dasharray="6 4" opacity="0.62"/>
      <text x="${pL + 6}" y="${(yMed - 5).toFixed(1)}" text-anchor="start" font-size="10.5" font-weight="600" fill="var(--ar-ink)" paint-order="stroke" stroke="var(--ar-surface)" stroke-width="4" class="mono">5Y Median ${m.median.toFixed(1)}x</text>
      <path d="${areaD}" fill="url(#ar-vbands-fill)"/>
      <path d="${pathD}" fill="none" stroke="var(--ar-accent)" stroke-width="2.1" stroke-linejoin="round" stroke-linecap="round"/>
      <circle cx="${curX.toFixed(1)}" cy="${curY.toFixed(1)}" r="5" fill="${toneVar}" stroke="var(--ar-surface)" stroke-width="2"/>
      ${xTicks}
      <line id="ar-vbands-xhair" x1="0" y1="${pT}" x2="0" y2="${pT + ph}" stroke="var(--ar-ink)" stroke-opacity="0.45" stroke-width="1.15" stroke-dasharray="3 3" visibility="hidden" pointer-events="none"/>
      <circle id="ar-vbands-dot" cx="0" cy="0" r="4.2" fill="var(--ar-ink)" stroke="var(--ar-surface)" stroke-width="1.6" visibility="hidden" pointer-events="none"/>
      <g id="ar-vbands-pill" visibility="hidden" pointer-events="none"><rect x="-36" y="${pT + ph + 4}" width="72" height="20" rx="4" fill="var(--ar-surface)" stroke="var(--ar-border-strong)"/><text id="ar-vbands-pill-txt" x="0" y="${pT + ph + 17.5}" text-anchor="middle" fill="var(--ar-ink)" font-size="10.5" font-weight="600" class="mono"></text></g>
      <g id="ar-vbands-ypill" visibility="hidden" pointer-events="none"><rect x="${w - pR + 3}" y="-9" width="58" height="18" rx="4" fill="var(--ar-ink)"/><text id="ar-vbands-ypill-txt" x="${w - pR + 32}" y="3.5" text-anchor="middle" fill="var(--ar-bg)" font-size="10.5" font-weight="700" class="mono"></text></g>
      <rect id="ar-vbands-overlay" x="${pL}" y="${pT}" width="${pw}" height="${ph}" fill="transparent" style="cursor:crosshair"/>
    </svg>
    <div class="regime-legend">
      <span>Shaded zone: ±1σ around 5Y mean · Dashed line: 5Y median${vb.skipEvEbitda ? ' · EV/EBITDA omitted for financial institutions' : ''}</span>
      <span>${series.length} monthly observations · Hover or tap to inspect</span>
    </div>
  </div>`;
}

export function mountValuationBands(root, company) {
  const host = root.querySelector?.('[data-ar-vbands-host]');
  if (!host) return;
  if (host._arVbandsCtx) {
    host._arVbandsCtx.company = company;
    host._arVbandsRedraw?.();
    return;
  }
  const ctx = { company, metricKey: null };
  host._arVbandsCtx = ctx;

  const bindSvg = () => {
    const vb = ctx.company?.valuationBands;
    if (!vb?.available?.length) return;
    const key = ctx.metricKey && vb.metrics[ctx.metricKey] ? ctx.metricKey : vb.available[0];
    ctx.metricKey = key;
    const m = vb.metrics[key];
    const series = m?.series || [];
    if (!series.length) return;
    const svg = host.querySelector('#ar-vbands-chart');
    const ov = host.querySelector('#ar-vbands-overlay');
    const hud = host.querySelector('#ar-vbands-hud');
    if (!svg || !ov || !hud) return;

    const w = 960, pL = 18, pR = 66, pT = 20, pB = 30, pw = w - pL - pR, ph = hOf(232, pT, pB);
    const xL = pL + 10, xSpan = Math.max(40, pw - 20);
    const allVals = series.map((pt) => pt[1]).concat([m.plus1sd, m.minus1sd, m.median, m.current]).filter(Number.isFinite);
    const lo = Math.max(0, Math.min(...allVals) * 0.88);
    const hi = Math.max(...allVals) * 1.08 || 1;
    const xOf = (i) => xL + (i / Math.max(1, series.length - 1)) * xSpan;
    const yOf = (v) => pT + ph - ((v - lo) / (hi - lo || 1)) * ph;
    const meta = { days: series, w, xL, xSpan };
    const defaultHud = hud.textContent;

    const focusPoint = (event) => {
      const idx = indexFromEvent(svg, event, meta);
      const pt = series[idx];
      if (!pt) return;
      const x = xOf(idx), py = yOf(pt[1]);
      const xh = svg.querySelector('#ar-vbands-xhair'), dp = svg.querySelector('#ar-vbands-dot');
      const xp = svg.querySelector('#ar-vbands-pill'), xpt = svg.querySelector('#ar-vbands-pill-txt');
      const yp = svg.querySelector('#ar-vbands-ypill'), ypt = svg.querySelector('#ar-vbands-ypill-txt');
      if (xh) { xh.setAttribute('x1', x); xh.setAttribute('x2', x); xh.setAttribute('visibility', 'visible'); }
      if (dp) { dp.setAttribute('cx', x); dp.setAttribute('cy', py); dp.setAttribute('visibility', 'visible'); }
      if (xp && xpt) { xp.setAttribute('transform', `translate(${Math.max(48, Math.min(846, x)).toFixed(1)}, 0)`); xp.setAttribute('visibility', 'visible'); xpt.textContent = fmtYm(pt[0]); }
      if (yp && ypt) { yp.setAttribute('transform', `translate(0, ${Math.max(pT + 9, Math.min(pT + ph - 9, py)).toFixed(1)})`); yp.setAttribute('visibility', 'visible'); ypt.textContent = `${pt[1].toFixed(1)}x`; }
      const diff = m.median > 0 ? ((pt[1] - m.median) / m.median) * 100 : 0;
      hud.textContent = `${fmtYm(pt[0])} · ${m.label} ${pt[1].toFixed(1)}x (${diff >= 0 ? '+' : ''}${diff.toFixed(1)}% vs 5Y median ${m.median.toFixed(1)}x)`;
    };
    ov.onmousemove = focusPoint;
    ov.onclick = focusPoint;
    ov.onmouseleave = () => {
      ['#ar-vbands-xhair', '#ar-vbands-dot', '#ar-vbands-pill', '#ar-vbands-ypill'].forEach((id) => svg.querySelector(id)?.setAttribute('visibility', 'hidden'));
      hud.textContent = defaultHud;
    };
  };

  const redraw = () => {
    host.innerHTML = renderValuationBandsCard(ctx.company, ctx.metricKey);
    bindSvg();
  };
  host._arVbandsRedraw = redraw;
  host.addEventListener('click', (event) => {
    const btn = event.target.closest?.('[data-ar-vb-metric]');
    if (!btn) return;
    ctx.metricKey = btn.dataset.arVbMetric;
    redraw();
  });
  bindSvg();
}
