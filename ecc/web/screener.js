// Stock Screener UI: preset screens, archetype/ratio filters, sortable views, CSV export.

const PRESETS = [
  {
    id: 'undervalued',
    label: 'Undervalued by Artha',
    desc: 'Researched stocks trading ≥10% below Artha Fair Value',
    filters: { coverage: 'full', min_artha_upside: '10' },
    sort: 'arthaUpside',
    dir: 'desc',
  },
  {
    id: 'quality',
    label: 'High ROE & Low Debt',
    desc: 'ROE ≥15% with conservative leverage (D/E ≤0.5x)',
    filters: { coverage: 'full', min_roe: '15', max_de: '0.5' },
    sort: 'roe',
    dir: 'desc',
  },
  {
    id: 'cash',
    label: 'Strong Cash Generators',
    desc: 'CFO/PAT ≥0.85x and Profitability score ≥65',
    filters: { coverage: 'full', min_cfo_pat: '0.85', min_prof_score: '65' },
    sort: 'profScore',
    dir: 'desc',
  },
  {
    id: 'analyst',
    label: 'Analyst High-Upside',
    desc: 'Consensus target ≥15% above CMP with ≥5 analysts',
    filters: { coverage: 'full', min_analyst_upside: '15', min_analysts: '5' },
    sort: 'analystUpside',
    dir: 'desc',
  },
  {
    id: 'banks',
    label: 'Quality Banks & Lenders',
    desc: 'Financial Services with ROE ≥12% ranked by Artha upside',
    filters: { coverage: 'full', sector: 'Financial Services', min_roe: '12' },
    sort: 'arthaUpside',
    dir: 'desc',
  },
  {
    id: 'growth',
    label: 'Growth Leaders',
    desc: 'Revenue and PAT growth ≥15% YoY',
    filters: { coverage: 'full', min_rev_growth: '15', min_pat_growth: '15' },
    sort: 'revGrowth',
    dir: 'desc',
  },
  {
    id: 'pullback',
    label: '52W Pullback Value',
    desc: '≥15% below 52W high with Artha Fair Value upside ≥10%',
    filters: { coverage: 'full', max_from_52w_high: '-15', min_artha_upside: '10' },
    sort: 'arthaUpside',
    dir: 'desc',
  },
  {
    id: 'all',
    label: 'All NSE Stocks',
    desc: 'Complete universe sorted by market capitalization',
    filters: { coverage: 'all' },
    sort: 'marketCapCr',
    dir: 'desc',
  },
];

const NUM_FILTERS = [
  { key: 'min_artha_upside', field: 'arthaUpside', op: 'min', label: 'Artha Upside ≥ %', placeholder: 'e.g. 10', step: '1' },
  { key: 'min_analyst_upside', field: 'analystUpside', op: 'min', label: 'Analyst Upside ≥ %', placeholder: 'e.g. 15', step: '1' },
  { key: 'max_pe', field: 'pe', op: 'max', label: 'P/E ≤', placeholder: 'e.g. 25', step: '0.5' },
  { key: 'max_pb', field: 'pb', op: 'max', label: 'P/B ≤', placeholder: 'e.g. 4', step: '0.1' },
  { key: 'min_roe', field: 'roe', op: 'min', label: 'ROE ≥ %', placeholder: 'e.g. 15', step: '0.5' },
  { key: 'min_opm', field: 'opm', op: 'min', label: 'OPM ≥ %', placeholder: 'e.g. 15', step: '0.5' },
  { key: 'max_de', field: 'de', op: 'max', label: 'Debt / Equity ≤', placeholder: 'e.g. 0.5', step: '0.05' },
  { key: 'min_rev_growth', field: 'revGrowth', op: 'min', label: 'Rev Growth ≥ %', placeholder: 'e.g. 15', step: '1' },
  { key: 'min_rev_cagr_3y', field: 'revCagr3Y', op: 'min', label: '3Y Rev CAGR ≥ %', placeholder: 'e.g. 12', step: '1' },
  { key: 'max_from_52w_high', field: 'pctFrom52wHigh', op: 'max', label: 'From 52W High ≤ %', placeholder: 'e.g. -15', step: '1' },
  { key: 'min_promoter', field: 'promoterPct', op: 'min', label: 'Promoter ≥ %', placeholder: 'e.g. 50', step: '1' },
  { key: 'min_prof_score', field: 'profScore', op: 'min', label: 'Prof. Score ≥', placeholder: '0–100', step: '5' },
  { key: 'min_solv_score', field: 'solvScore', op: 'min', label: 'Solv. Score ≥', placeholder: '0–100', step: '5' },
];

const EXTRA_BOUNDS = {
  min_mcap: { field: 'marketCapCr', op: 'min', label: 'MCap ≥' },
  max_mcap: { field: 'marketCapCr', op: 'max', label: 'MCap ≤' },
  min_pat_growth: { field: 'patGrowth', op: 'min', label: 'PAT Growth ≥' },
  min_cfo_pat: { field: 'cfoPat', op: 'min', label: 'CFO/PAT ≥' },
  min_analysts: { field: 'analystCount', op: 'min', label: 'Analysts ≥' },
};

const fmtInr = (v, d = 1) => (v == null ? '—' : `₹${Number(v).toLocaleString('en-IN', { maximumFractionDigits: d })}`);
const fmtCr = (v) => (v == null ? '—' : `₹${Math.round(v).toLocaleString('en-IN')} Cr`);
const fmtPct = (v, signed = false) => (v == null ? '—' : `${signed && v > 0 ? '+' : ''}${Number(v).toFixed(1)}%`);
const fmtX = (v, d = 1) => (v == null ? '—' : `${Number(v).toFixed(d)}x`);

const pillUpside = (v) => {
  if (v == null) return '<span class="sc-na">—</span>';
  const cls = v >= 10 ? 'good' : v <= -10 ? 'bad' : 'warn';
  return `<span class="sc-badge ${cls}">${v > 0 ? '+' : ''}${v.toFixed(1)}%</span>`;
};
const pillScore = (v) => {
  if (v == null) return '<span class="sc-na">—</span>';
  const cls = v >= 72 ? 'good' : v >= 52 ? 'warn' : 'bad';
  return `<span class="sc-score ${cls}">${Math.round(v)}</span>`;
};

const COLUMNS = {
  price: { label: 'Price', field: 'price', fmt: (r) => fmtInr(r.price, 2) },
  chg1d: { label: '1D %', field: 'chg1d', fmt: (r) => (r.chg1d == null ? '—' : `<span class="${r.chg1d >= 0 ? 'sc-pos' : 'sc-neg'}">${fmtPct(r.chg1d, true)}</span>`) },
  chg1y: { label: '1Y %', field: 'chg1y', fmt: (r) => (r.chg1y == null ? '—' : `<span class="${r.chg1y >= 0 ? 'sc-pos' : 'sc-neg'}">${fmtPct(r.chg1y, true)}</span>`) },
  pctFrom52wHigh: { label: 'vs 52W High', field: 'pctFrom52wHigh', fmt: (r) => (r.pctFrom52wHigh == null ? '—' : `<span class="${r.pctFrom52wHigh >= -5 ? 'sc-pos' : 'sc-neg'}">${fmtPct(r.pctFrom52wHigh, true)}</span>`) },
  marketCapCr: { label: 'MCap', field: 'marketCapCr', fmt: (r) => fmtCr(r.marketCapCr) },
  arthaFv: { label: 'Artha Value', field: 'arthaFv', fmt: (r) => fmtInr(r.arthaFv, 0) },
  arthaUpside: { label: 'Artha Upside', field: 'arthaUpside', fmt: (r) => pillUpside(r.arthaUpside) },
  analystTarget: { label: 'Analyst Target', field: 'analystTarget', fmt: (r) => fmtInr(r.analystTarget, 0) },
  analystUpside: { label: 'Target Upside', field: 'analystUpside', fmt: (r) => pillUpside(r.analystUpside) },
  analystCount: { label: 'Analysts', field: 'analystCount', fmt: (r) => (r.analystCount == null ? '—' : r.analystCount) },
  pe: { label: 'P/E', field: 'pe', fmt: (r) => fmtX(r.pe, 1) },
  fwdPe: { label: 'Fwd P/E', field: 'fwdPe', fmt: (r) => fmtX(r.fwdPe, 1) },
  pb: { label: 'P/B', field: 'pb', fmt: (r) => fmtX(r.pb, 2) },
  roe: { label: 'ROE %', field: 'roe', fmt: (r) => fmtPct(r.roe) },
  roce: { label: 'ROCE %', field: 'roce', fmt: (r) => fmtPct(r.roce) },
  opm: { label: 'OPM %', field: 'opm', fmt: (r) => fmtPct(r.opm) },
  netMargin: { label: 'NPM %', field: 'netMargin', fmt: (r) => fmtPct(r.netMargin) },
  de: { label: 'D/E', field: 'de', fmt: (r) => fmtX(r.de, 2) },
  cfoPat: { label: 'CFO/PAT', field: 'cfoPat', fmt: (r) => fmtX(r.cfoPat, 2) },
  revGrowth: { label: 'Rev Growth', field: 'revGrowth', fmt: (r) => fmtPct(r.revGrowth, true) },
  patGrowth: { label: 'PAT Growth', field: 'patGrowth', fmt: (r) => fmtPct(r.patGrowth, true) },
  revCagr3Y: { label: '3Y Rev CAGR', field: 'revCagr3Y', fmt: (r) => fmtPct(r.revCagr3Y, true) },
  promoterPct: { label: 'Promoter %', field: 'promoterPct', fmt: (r) => fmtPct(r.promoterPct) },
  fcfCr: { label: 'FCF', field: 'fcfCr', fmt: (r) => fmtCr(r.fcfCr) },
  profScore: { label: 'Prof.', field: 'profScore', fmt: (r) => pillScore(r.profScore) },
  solvScore: { label: 'Solv.', field: 'solvScore', fmt: (r) => pillScore(r.solvScore) },
};

const VIEW_COLS = {
  overview: ['price', 'marketCapCr', 'arthaFv', 'arthaUpside', 'analystUpside', 'pe', 'roe', 'pctFrom52wHigh', 'profScore', 'solvScore'],
  valuation: ['price', 'pctFrom52wHigh', 'arthaFv', 'arthaUpside', 'analystTarget', 'analystUpside', 'pe', 'fwdPe', 'pb'],
  fundamentals: ['marketCapCr', 'roe', 'roce', 'opm', 'netMargin', 'de', 'cfoPat', 'revCagr3Y', 'promoterPct', 'fcfCr'],
};

const PAGE_SIZE = 25;

export const SCREENER_CSV_COLS = [
  'symbol', 'name', 'sector', 'price', 'marketCapCr', 'arthaFv', 'arthaUpside',
  'analystTarget', 'analystUpside', 'pe', 'pb', 'roe', 'roce', 'opm', 'de',
  'cfoPat', 'revGrowth', 'patGrowth', 'profScore', 'solvScore',
];

export function csvCell(value) {
  if (value == null) return '';
  if (typeof value === 'number') return Number.isFinite(value) ? String(value) : '';
  let s = String(value);
  if (typeof value === 'string' && /^[=+\-@\t\r]/.test(s)) s = "'" + s;
  return /[,"\r\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
}

export function buildScreenerCsv(rows, cols = SCREENER_CSV_COLS) {
  const lines = [cols.map(csvCell).join(',')];
  for (const row of rows) lines.push(cols.map((col) => csvCell(row[col])).join(','));
  return lines.join('\r\n');
}

function applyFilters(rows, state) {
  const q = (state.q || '').trim().toLowerCase();
  const cov = state.coverage || 'all';
  const activeBounds = [];
  for (const nf of NUM_FILTERS) {
    const raw = state[nf.key];
    if (raw !== '' && raw != null && Number.isFinite(Number(raw))) {
      activeBounds.push([nf.field, nf.op, Number(raw)]);
    }
  }
  for (const [k, def] of Object.entries(EXTRA_BOUNDS)) {
    const raw = state[k];
    if (raw !== '' && raw != null && Number.isFinite(Number(raw))) {
      activeBounds.push([def.field, def.op, Number(raw)]);
    }
  }

  const out = rows.filter((r) => {
    if (cov === 'full' && !r.coverage) return false;
    if (cov === 'core' && r.coverage) return false;
    if (state.sector && r.sector !== state.sector) return false;
    if (q && !`${r.symbol} ${r.name} ${r.sector}`.toLowerCase().includes(q)) return false;
    for (const [field, op, val] of activeBounds) {
      const rv = r[field];
      if (rv == null || (op === 'min' && rv < val) || (op === 'max' && rv > val)) return false;
    }
    return true;
  });

  const sortField = state.sort || 'marketCapCr';
  const asc = state.dir === 'asc';
  out.sort((a, b) => {
    const av = a[sortField];
    const bv = b[sortField];
    if (av == null && bv == null) return a.symbol.localeCompare(b.symbol);
    if (av == null) return 1;
    if (bv == null) return -1;
    if (typeof av === 'string') return asc ? av.localeCompare(bv) : bv.localeCompare(av);
    return asc ? av - bv : bv - av;
  });
  return out;
}

function emptyState(defaultPreset = 'all') {
  const p = PRESETS.find((x) => x.id === defaultPreset) || PRESETS[0];
  return {
    preset: p.id,
    q: '',
    coverage: 'full',
    sector: '',
    min_mcap: '',
    max_mcap: '',
    min_pat_growth: '',
    min_cfo_pat: '',
    min_analysts: '',
    ...Object.fromEntries(NUM_FILTERS.map((f) => [f.key, ''])),
    ...p.filters,
    sort: p.sort,
    dir: p.dir,
    view: 'overview',
    page: 0,
  };
}

export async function renderScreener({ main, api, cachedApi, esc, updateSave, updateComparisonButtons, toast }) {
  main.innerHTML = '<div class="loading" role="status">Loading Artha equity screener…</div>';
  const data = await api('/api/research/screener');
  const rows = data.rows || [];

  const params = new URLSearchParams(location.search);
  const hasCustom = [...params.keys()].some((k) => k !== 'preset' && k !== 'view');
  let state = emptyState(params.get('preset') || (hasCustom ? 'all' : 'undervalued'));
  if (hasCustom) {
    state.preset = params.get('preset') || '';
    state.coverage = params.get('coverage') || 'all';
    for (const [k, v] of params.entries()) {
      if (k in state && k !== 'page') state[k] = v;
    }
  } else if (params.get('view') && VIEW_COLS[params.get('view')]) {
    state.view = params.get('view');
  }

  const presetCounts = PRESETS.map((p) => {
    const s = { ...emptyState('all'), coverage: 'all', ...p.filters };
    return [p.id, applyFilters(rows, s).length];
  });

  main.innerHTML = `
    <div class="cr-page sc-page">
      <header class="sc-head">
        <div>
          <span class="cr-eyebrow">EQUITY SCREENER · ${data.covered} FULL RESEARCH · ${data.total} NSE COMPANIES</span>
          <h1>Indian Stock Screener</h1>
          <p class="sc-sub">Filter NSE companies by Artha Fair Value upside, profitability &amp; solvency scores, analyst targets, and audited fundamentals.</p>
        </div>
        <div class="sc-meta">
          <strong>${data.updatedAt || 'Latest'}</strong>
          <span>Snapshot close date</span>
        </div>
      </header>

      <section class="sc-presets" aria-label="Preset screens">
        ${PRESETS.map((p) => {
          const cnt = presetCounts.find(([id]) => id === p.id)?.[1] ?? 0;
          return `<button type="button" class="sc-preset" data-preset="${esc(p.id)}" aria-pressed="false" title="${esc(p.desc)}">
            <span class="sc-preset-top"><b>${esc(p.label)}</b><span class="sc-preset-cnt">${cnt}</span></span>
            <small>${esc(p.desc)}</small>
          </button>`;
        }).join('')}
      </section>

      <section class="sc-panel sc-filters-wrap" aria-label="Screener filters">
        <div class="sc-filters-head">
          <div class="sc-filters-title">
            <strong>Filters</strong>
            <div class="sc-seg" role="group" aria-label="Research coverage">
              <button type="button" data-cov="full" aria-pressed="true">Researched (${data.covered})</button>
              <button type="button" data-cov="all" aria-pressed="false">All NSE (${data.total})</button>
            </div>
          </div>
          <div class="sc-filters-actions">
            <button type="button" class="sc-btn sc-mobile-toggle" id="sc-toggle-filters" aria-expanded="true">Hide filters</button>
            <button type="button" class="sc-btn" id="sc-copy-link">Copy link</button>
            <button type="button" class="sc-btn" id="sc-export-csv">Export CSV</button>
            <button type="button" class="sc-btn sc-btn-quiet" id="sc-reset">Reset</button>
          </div>
        </div>

        <div id="sc-filter-body" class="sc-filter-body">
          <div class="sc-row-primary">
            <label>Search ticker or company
              <input id="sc-q" type="search" placeholder="e.g. SUNPHARMA, HDFC, pharma, banks..." autocomplete="off">
            </label>
            <label>Sector
              <select id="sc-sector">
                <option value="">All sectors (${(data.sectors || []).length})</option>
                ${(data.sectors || []).map((s) => `<option value="${esc(s)}">${esc(s)}</option>`).join('')}
              </select>
            </label>
          </div>

          <div class="sc-mcap-row">
            <span class="sc-lbl">Market Cap:</span>
            <div class="sc-mcap-pills" role="group" aria-label="Market capitalization tier">
              <button type="button" class="sc-pill" data-mcap="any">Any</button>
              <button type="button" class="sc-pill" data-mcap="large">Large ≥ ₹20k Cr</button>
              <button type="button" class="sc-pill" data-mcap="mid">Mid ₹5k–20k Cr</button>
              <button type="button" class="sc-pill" data-mcap="small">Small &lt; ₹5k Cr</button>
            </div>
          </div>

          <div class="sc-num-grid">
            ${NUM_FILTERS.map((f) => `<label>${esc(f.label)}
              <input type="number" step="${f.step}" data-nf="${esc(f.key)}" placeholder="${esc(f.placeholder)}">
            </label>`).join('')}
          </div>
        </div>

        <div class="sc-bar">
          <div class="sc-bar-left">
            <span id="sc-match-count" class="sc-count" role="status" aria-live="polite"></span>
            <div id="sc-active-chips" class="sc-chips"></div>
          </div>
          <div class="sc-seg" role="group" aria-label="Table column preset">
            <button type="button" data-view="overview" aria-pressed="true">Overview</button>
            <button type="button" data-view="valuation" aria-pressed="false">Valuation</button>
            <button type="button" data-view="fundamentals" aria-pressed="false">Fundamentals</button>
          </div>
        </div>

        <div id="sc-table-host" class="sc-table-wrap" tabindex="0" role="region" aria-label="Screener results"></div>

        <div class="sc-pag">
          <span id="sc-page-info"></span>
          <div class="sc-pag-btns">
            <button type="button" class="sc-btn" id="sc-prev">← Previous</button>
            <button type="button" class="sc-btn" id="sc-next">Next →</button>
          </div>
        </div>
      </section>
    </div>
  `;

  const q = (s) => main.querySelector(s);
  const qq = (s) => [...main.querySelectorAll(s)];

  function syncUrl() {
    const qs = new URLSearchParams();
    if (state.preset) qs.set('preset', state.preset);
    if (state.view && state.view !== 'overview') qs.set('view', state.view);
    if (state.coverage && state.coverage !== 'full') qs.set('coverage', state.coverage);
    for (const k of ['q', 'sector', 'sort', 'dir', ...NUM_FILTERS.map((f) => f.key), ...Object.keys(EXTRA_BOUNDS)]) {
      const val = state[k];
      if (val !== '' && val != null && !(k === 'dir' && val === 'desc')) qs.set(k, val);
    }
    const nextUrl = `${location.pathname}${qs.toString() ? `?${qs.toString()}` : ''}`;
    history.replaceState(null, '', nextUrl);
  }

  function syncControlsFromState() {
    q('#sc-q').value = state.q || '';
    q('#sc-sector').value = state.sector || '';
    for (const f of NUM_FILTERS) {
      const el = q(`[data-nf="${f.key}"]`);
      if (el) el.value = state[f.key] ?? '';
    }
    qq('[data-cov]').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.cov === state.coverage)));
    qq('[data-view]').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.view === state.view)));
    qq('[data-preset]').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.preset === state.preset)));

    const mcapTier = state.min_mcap === '20000' && !state.max_mcap ? 'large'
      : state.min_mcap === '5000' && state.max_mcap === '20000' ? 'mid'
      : !state.min_mcap && state.max_mcap === '5000' ? 'small'
      : !state.min_mcap && !state.max_mcap ? 'any' : '';
    qq('[data-mcap]').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.mcap === mcapTier)));
  }

  function activeChips() {
    const chips = [];
    if (state.q) chips.push(['q', `Search: “${state.q}”`]);
    if (state.sector) chips.push(['sector', `Sector: ${state.sector}`]);
    for (const f of NUM_FILTERS) {
      if (state[f.key] !== '' && state[f.key] != null) chips.push([f.key, `${f.label} ${state[f.key]}`]);
    }
    for (const [k, def] of Object.entries(EXTRA_BOUNDS)) {
      if (state[k] !== '' && state[k] != null) chips.push([k, `${def.label} ${state[k]}`]);
    }
    q('#sc-active-chips').innerHTML = chips.map(([k, lbl]) =>
      `<button type="button" class="sc-chip" data-clear-key="${esc(k)}">${esc(lbl)} <span aria-hidden="true">×</span></button>`
    ).join('');
  }

  let currentMatched = [];

  function renderTable() {
    currentMatched = applyFilters(rows, state);
    const totalPages = Math.max(1, Math.ceil(currentMatched.length / PAGE_SIZE));
    state.page = Math.max(0, Math.min(state.page, totalPages - 1));
    const slice = currentMatched.slice(state.page * PAGE_SIZE, (state.page + 1) * PAGE_SIZE);
    const cols = VIEW_COLS[state.view] || VIEW_COLS.overview;

    q('#sc-match-count').textContent = `${currentMatched.length} ${currentMatched.length === 1 ? 'company' : 'companies'} matched`;
    activeChips();

    if (!slice.length) {
      q('#sc-table-host').innerHTML = `<div class="sc-empty">
        <h3>No stocks match these filters</h3>
        <p>Try widening one of your valuation or fundamental thresholds, or switch to All NSE Stocks.</p>
        <button type="button" class="sc-btn sc-btn-primary" id="sc-empty-reset">Reset to Undervalued Screen</button>
      </div>`;
      q('#sc-empty-reset').onclick = () => { state = emptyState('undervalued'); renderAll(); };
      q('#sc-page-info').textContent = '0 results';
      q('#sc-prev').disabled = true;
      q('#sc-next').disabled = true;
      syncUrl();
      return;
    }

    const thSort = (key, label, isText = false) => {
      const active = state.sort === key;
      const arrow = active ? (state.dir === 'asc' ? ' ▲' : ' ▼') : '';
      return `<th scope="col" class="${isText ? 'sc-th-text' : 'sc-th-num'}">
        <button type="button" class="sc-sort-btn ${active ? 'is-sorted' : ''}" data-sort="${esc(key)}">${esc(label)}${arrow}</button>
      </th>`;
    };

    q('#sc-table-host').innerHTML = `<table class="sc-table">
      <thead><tr>
        ${thSort('name', 'Company', true)}
        ${cols.map((ck) => thSort(ck, COLUMNS[ck].label, COLUMNS[ck].text)).join('')}
        <th scope="col" class="sc-th-act">Actions</th>
      </tr></thead>
      <tbody>
        ${slice.map((r) => `<tr>
          <td class="sc-col-sticky">
            <a class="sc-co-link" href="/companies/${encodeURIComponent(r.symbol)}">
              <span class="sc-co-title"><b>${esc(r.name)}</b>${r.coverage ? '<span class="sc-dot-full" title="Full research available"></span>' : ''}</span>
              <small>${esc(r.symbol)} · ${esc(r.sector)}</small>
            </a>
          </td>
          ${cols.map((ck) => `<td class="${COLUMNS[ck].text ? 'sc-td-text' : 'sc-td-num'}">${COLUMNS[ck].fmt(r, esc)}</td>`).join('')}
          <td class="sc-td-act">
            <div class="row-actions">
              <button type="button" class="icon-btn" data-watch="${esc(r.symbol)}" aria-label="Save ${esc(r.symbol)} to watchlist">☆</button>
              <button type="button" data-compare="${esc(r.symbol)}" aria-label="Compare ${esc(r.symbol)}"><span>+</span></button>
            </div>
          </td>
        </tr>`).join('')}
      </tbody>
    </table>`;

    const start = state.page * PAGE_SIZE + 1;
    const end = Math.min((state.page + 1) * PAGE_SIZE, currentMatched.length);
    q('#sc-page-info').textContent = `Showing ${start}–${end} of ${currentMatched.length}`;
    q('#sc-prev').disabled = state.page === 0;
    q('#sc-next').disabled = end >= currentMatched.length;

    updateSave();
    updateComparisonButtons();
    syncUrl();
  }

  function renderAll() {
    syncControlsFromState();
    renderTable();
  }

  // Event wiring
  qq('[data-preset]').forEach((btn) => {
    btn.onclick = () => {
      const keepView = state.view;
      state = emptyState(btn.dataset.preset);
      state.view = keepView;
      renderAll();
    };
  });

  qq('[data-cov]').forEach((btn) => {
    btn.onclick = () => {
      state.coverage = btn.dataset.cov;
      state.preset = '';
      state.page = 0;
      renderAll();
    };
  });

  qq('[data-view]').forEach((btn) => {
    btn.onclick = () => {
      state.view = btn.dataset.view;
      syncControlsFromState();
      renderTable();
    };
  });

  qq('[data-mcap]').forEach((btn) => {
    btn.onclick = () => {
      const t = btn.dataset.mcap;
      state.min_mcap = t === 'large' ? '20000' : t === 'mid' ? '5000' : '';
      state.max_mcap = t === 'mid' ? '20000' : t === 'small' ? '5000' : '';
      state.preset = '';
      state.page = 0;
      renderAll();
    };
  });

  let searchTm;
  q('#sc-q').oninput = (e) => {
    clearTimeout(searchTm);
    state.q = e.target.value;
    state.preset = '';
    state.page = 0;
    searchTm = setTimeout(() => { qq('[data-preset]').forEach((b) => b.setAttribute('aria-pressed', 'false')); renderTable(); }, 100);
  };
  q('#sc-sector').onchange = (e) => { state.sector = e.target.value; state.preset = ''; state.page = 0; renderAll(); };

  let numTm;
  qq('[data-nf]').forEach((inp) => {
    inp.oninput = () => {
      clearTimeout(numTm);
      state[inp.dataset.nf] = inp.value;
      state.preset = '';
      state.page = 0;
      numTm = setTimeout(() => { qq('[data-preset]').forEach((b) => b.setAttribute('aria-pressed', 'false')); renderTable(); }, 120);
    };
  });

  q('#sc-active-chips').onclick = (e) => {
    const btn = e.target.closest('[data-clear-key]');
    if (!btn) return;
    state[btn.dataset.clearKey] = '';
    state.preset = '';
    state.page = 0;
    renderAll();
  };

  q('#sc-table-host').onclick = (e) => {
    const sb = e.target.closest('[data-sort]');
    if (!sb) return;
    const key = sb.dataset.sort;
    if (state.sort === key) state.dir = state.dir === 'desc' ? 'asc' : 'desc';
    else { state.sort = key; state.dir = COLUMNS[key]?.text ? 'asc' : 'desc'; }
    state.page = 0;
    renderTable();
  };

  q('#sc-prev').onclick = () => { if (state.page > 0) { state.page--; renderTable(); } };
  q('#sc-next').onclick = () => { state.page++; renderTable(); };

  q('#sc-reset').onclick = () => {
    state = emptyState('undervalued');
    renderAll();
  };

  q('#sc-toggle-filters').onclick = () => {
    const body = q('#sc-filter-body');
    const hidden = body.hidden;
    body.hidden = !hidden;
    q('#sc-toggle-filters').setAttribute('aria-expanded', String(hidden));
    q('#sc-toggle-filters').textContent = hidden ? 'Hide filters' : 'Show filters';
  };

  q('#sc-copy-link').onclick = async () => {
    try {
      await navigator.clipboard.writeText(location.href);
      toast('Screener link copied to clipboard.');
    } catch {
      toast('Copy the URL from your browser address bar.');
    }
  };

  q('#sc-export-csv').onclick = () => {
    const csv = buildScreenerCsv(currentMatched);
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = 'artha-screener.csv';
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
    toast(`Exported ${currentMatched.length} rows to CSV.`);
  };

  renderAll();
}
