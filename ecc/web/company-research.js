import {
  definitions, metricValue, monetaryUnit, groupedChart, forecastBody, scenarioPoints,
} from './visual-research.js';
import {
  SECTOR_NUANCES, GLOSSARY, labelWithTip, infoTip, extractNuanceHighlights, mountInfoTips,
} from './glossary-nuances.js';
import {
  renderCandlestickCard, mountCandlestickChart, renderPriceEpsCard, mountPriceEpsChart,
} from './research-charts.js';
import {
  extractStatements, buildValuationModel, shiftParams, calcValuation, impliedGrowth, computeRealScores, periodLabel as enginePeriodLabel,
} from './research-engine.js';

const escape = value => String(value ?? '').replace(/[&<>"']/g, char => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
})[char]);
const format = value => Number(value).toLocaleString('en-IN', { maximumFractionDigits: 2 });
const rupees = value => '₹' + format(value);
const crFmt = value => `₹${Math.round(value).toLocaleString('en-IN')} Cr`;
const date = timestamp => new Date(timestamp * 1000).toLocaleDateString('en-GB', {
  day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC',
});
const section = (company, name) => company.sections?.find(item => item.name === name);
const button = (label, name) => `<button type="button" class="cr-link" data-open-research="${escape(name)}">${escape(label)} ↗</button>`;
const firstSentence = text => text?.match(/^.*?[.!?](?:\s|$)/)?.[0]?.trim() || text;
const isSensitivity = config => ['book_multiple', 'earnings_multiple'].includes(config?.output);

function heading(title, note = '') {
  return `<div class="cr-heading"><div><h2>${escape(title)}</h2></div>${note ? `<p>${escape(note)}</p>` : ''}</div>`;
}

export function renderSnapshotEvidence(company, config, now = new Date()) {
  const last = company.bars?.at(-1);
  const indiaClock = new Date(now.getTime() + 5.5 * 60 * 60 * 1000);
  const days = last && Number.isFinite(last[0])
    ? Math.floor((Date.UTC(indiaClock.getUTCFullYear(), indiaClock.getUTCMonth(), indiaClock.getUTCDate()) -
      new Date(last[0] * 1000).setUTCHours(0, 0, 0, 0)) / 86400000) : null;
  const latest = Object.keys(company.annual || {}).sort().at(-1);
  const sourceSection = ['Sources', 'Company documents', 'Research'].find(name => section(company, name));
  return `<section class="cr-evidence" aria-label="Research snapshot dates and basis">
    <div class="cr-evidence-head"><span class="cr-snapshot-badge">Saved snapshot</span>
      <p>Prices, financials and models retain their own dates.</p></div>
    <dl class="cr-evidence-grid">
      <div><dt>Price as of</dt><dd>${last ? escape(date(last[0])) : 'Not captured'}</dd>
        <small>${days === null ? 'No dated price series' : days < 0 ? 'Future-dated observation · verify source' : `${days} calendar day${days === 1 ? '' : 's'} old · NSE close`}</small></div>
      <div><dt>Latest complete annual period</dt><dd>${latest ? escape(enginePeriodLabel(latest)) : 'Not captured'}</dd>
        <small>${escape(company.basis || 'Reported')} · ${latest ? escape(latest) : 'See original filings'}</small></div>
      <div><dt>Valuation approach</dt><dd>${escape(config?.kind || 'Model unavailable')}</dd>
        <small>${config?.kind ? isSensitivity(config) ? 'Published per-share estimate × chosen multiple' : config.exact === false ? 'Reconstructed from rounded inputs' : 'Saved model assumptions' : 'Read the valuation research for limitations'}</small></div>
    </dl>
    <details class="cr-evidence-details"><summary>Source dates &amp; model basis</summary>
      <div><p>${company.sourceDates?.length ? `Dates captured in source notes: ${company.sourceDates.map(escape).join(', ')}.` : 'Source-note dates are not captured in a structured field; review the linked evidence.'}</p>
        ${config?.period ? `<p>Model basis: ${escape(config.period)}.</p>` : ''}
        ${config?.referenceDates ? `<p>Model reference quote: ${escape(config.referenceDates.quote || 'Not independently established')}. Financial statement date: ${escape(config.referenceDates.financial_statement || 'See original period notes')}.</p>` : ''}
        ${config?.kind === 'IT FCFF' && config.note ? `<p>${escape(config.note)}</p>` : ''}
        <p>A recent source date does not establish that every figure is current. The price history is a saved series.</p>
        ${sourceSection ? button('Review original sources', sourceSection) : ''}
        ${section(company, 'Reconciliation') ? button('Review data reconciliation', 'Reconciliation') : ''}</div>
    </details>
  </section>`;
}

export function renderOperatingLens(company, latest) {
  if (!latest) return '';
  const bank = company.family === 'Banks';
  const measures = bank ? [
    ['Return on assets', ['ROA'], '%'], ['Return on equity', ['ROE'], '%'],
    ['Net interest margin', ['NIM'], '%'], ['Credit cost', ['Credit cost'], '%'],
  ] : [
    ['Cash / positive net profit', ['CFO / positive PAT'], 'x'],
    ['Return on capital employed', ['ROCE %', 'ROCE'], '%'],
    ['Receivable days · year-end', ['Current trade-receivable days · year-end', 'Current receivable days'], 'days'],
    ['Cash conversion cycle', ['Cash Conversion Cycle'], 'days'],
  ];
  const metrics = measures.map(([label, aliases, unit]) => ({ label, unit, ...metricValue(company, latest, aliases) }))
    .filter(metric => Number.isFinite(metric.value));
  if (!metrics.length) return '';
  return `<div class="cr-panel ar-card cr-operating" style="margin-top:16px"><div class="cr-panel-head"><div><span class="cr-eyebrow">OPERATING LENS · ${escape(enginePeriodLabel(latest))}</span>
      <h3>${bank ? 'Returns, margins & credit cost' : 'Capital efficiency & cash discipline'}</h3></div>
      ${section(company, 'Ratios') ? button('Definitions & history', 'Ratios') : ''}</div>
    <dl class="cr-operating-grid">${metrics.map(metric => `<div><dt>${labelWithTip(metric.label)}</dt>
      <dd>${escape(metric.raw)}${metric.raw.endsWith(metric.unit) ? '' : `<span> ${escape(metric.unit)}</span>`}</dd>
      <small>${escape(metric.key)}</small></div>`).join('')}</dl>
    <p class="cr-note">Same annual period. Definitions follow the saved research; missing measures are omitted.</p></div>`;
}

export const subsectorDriverTitles = {
  PRIVATE_BANK: 'Funding, credit quality & capital', PSU_BANK: 'Funding, credit quality & capital',
  NBFC_HFC: 'Lending economics, credit quality & funding', LIFE_INSURANCE: 'New business, embedded value & renewals',
  GENERAL_INSURANCE: 'Premiums, claims & reserving', ASSET_MANAGEMENT: 'Assets, fee mix & investor flows',
  FINANCIAL_SERVICES: 'Clients, fee economics & capital', HOLDING_COMPANY: 'Portfolio value, liabilities & ownership',
  CONGLOMERATE: 'Segment economics & capital allocation', INTERNET_PLATFORM: 'Users, unit economics & cash deployment',
  GENERICS_FORMULATIONS: 'Products, markets & manufacturing', API_BULK: 'Product mix, capacity & customers',
  CDMO_CRAMS: 'Programmes, customer mix & capacity', HOSPITALS: 'Beds, occupancy & patient economics',
  DIAGNOSTICS: 'Patients, samples & network economics', MEDICAL_DEVICES: 'Devices, market mix & capacity',
  PHARMA_RND: 'Clinical pipeline, licensing & funding', IT_SERVICES: 'Delivery, demand & client economics',
  EPC_CONTRACTOR: 'Backlog, execution & project funding', ENGINEERING_SERVICES: 'Order mix, delivery & collections',
  CONCESSION_ASSETS: 'Asset ownership, tolls & concession life', RENEWABLE_EQUIPMENT: 'EPC backlog, capacity & collections',
  STEEL_INTEGRATED: 'Volumes, product mix & unit economics', ALUMINIUM: 'Shipments, segments & unit economics',
  ZINC_SILVER_MINING: 'By-products, reserves & mine life', COPPER_MINING: 'Mine scope, grade & copper economics',
  COAL_ORE_MINING: 'Mine economics, volumes & capital returns', METAL_PRODUCTS: 'Processing spreads, mix & capacity',
  DIVERSIFIED_RESOURCES: 'Retained businesses, ownership & debt',
};

const generalSections = new Set(['Profile and quote', 'Quarterly', 'Annual', 'Balance sheet', 'Cash flow', 'Ratios',
  'News', 'Sources', 'Research', 'Observations', 'Summary', 'Scenarios', 'Model assumptions', 'Valuation',
  'Reconciliation', 'Forecast', 'Peer screen', 'Reading guide', 'Prospects and risks', 'Regulation and policy',
  'Policy and trade', 'Company documents', 'Birlasoft', 'Zensar', 'eClerx']);

export function subsectorEvidence(company) {
  if (!company.coverage || !subsectorDriverTitles[company.subtype]) return [];
  return (company.sections || []).filter(item => !generalSections.has(item.name) &&
    !/input reconciliation|valuation sensitivity/i.test(item.name)).map(item => {
    const paragraphs = (item.markdown || '').split(/\n\s*\n/).filter(part => !/^\s*[|#]/.test(part));
    const gaps = paragraphs.filter(part => /\bunavailable\b|\bnot (?:captured|disclosed|found|separately disclosed)\b|\bno matched\b|\bdoes not disclose\b/i.test(part));
    let numerical = false, header = true;
    for (const line of (item.markdown || '').split('\n')) {
      if (!line.trim().startsWith('|')) { header = true; continue; }
      if (header) { header = false; continue; }
      const values = line.trim().replace(/^\||\|$/g, '').split('|').slice(1);
      numerical ||= values.some(cell => /^\s*(?:(?:approximately|about|over|more than)\s+)?(?:[₹$€£]|INR\s+|USD\s+)?[−–+\-]?\d[\d,.]*(?:\s|%|(?:crore|lakh|cr|bn|mn|million|billion|bps|GW|MT|tonnes|days)\b|$)/i.test(cell));
    }
    return { ...item, gaps, status: numerical ? gaps.length ? 'partial_numeric' : 'captured_numeric' : 'source_narrative' };
  });
}

export function renderSubsectorLens(company, index = 0) {
  if (!company.coverage || !subsectorDriverTitles[company.subtype]) return '';
  const evidence = subsectorEvidence(company), selected = evidence[index] || evidence[0];
  if (!selected) return `<div class="cr-panel cr-subsector"><h3>${escape(subsectorDriverTitles[company.subtype])}</h3>
    <p>Subsector operating disclosures are not captured in this research snapshot. Review the original company documents before using a numerical driver.</p>
    ${section(company, 'Sources') ? button('Review original sources', 'Sources') : ''}</div>`;
  const status = { captured_numeric: 'Figures & definitions', partial_numeric: 'Partial numerical disclosure', source_narrative: 'Source narrative' }[selected.status];
  const plain = text => text.replace(/\[([^\]]+)\]\([^)]+\)/g, '$1').replace(/[*_`]/g, '').trim();
  const content = (selected.html || '').replace(/<table>/g, `<div class="table-wrap" tabindex="0" role="region" aria-label="${escape(selected.name)} source table; scroll horizontally"><table>`)
    .replace(/<\/table>/g, '</table></div>').replace(/<th>/g, '<th scope="col">');
  const nuance = SECTOR_NUANCES[company.subtype];
  const pills = evidence.length > 1 ? `<div class="ar-nuance-pills" role="group" aria-label="Operating disclosures">${evidence.map((item, i) =>
    `<button type="button" class="ar-chip" data-cr-subsector-pill="${i}" aria-pressed="${item === selected}">${escape(item.title || item.name)}</button>`).join('')}</div>` : '';
  return `<div class="cr-panel ar-card cr-subsector" data-subsector-status="${selected.status}" style="margin-top:16px">
    <div class="cr-panel-head"><div><span class="cr-eyebrow">SUBSECTOR OPERATING DRIVERS</span>
      <h3>${escape(subsectorDriverTitles[company.subtype])}</h3></div>
      <span class="cr-disclosure-status">${status}</span></div>
    ${nuance ? `<p class="ar-nuance-why">${escape(nuance.whyDifferent)}</p>` : ''}
    ${pills}
    <label class="cr-subsector-select">Company-specific disclosure<select data-cr-subsector>${evidence.map((item, i) =>
      `<option value="${i}" ${item === selected ? 'selected' : ''}>${escape(item.title || item.name)}</option>`).join('')}</select></label>
    <p class="cr-note">Read each figure with its original period, units and operating scope. Different-length periods and different business definitions are not combined.</p>
    ${selected.gaps.length ? `<details class="cr-source-gaps"><summary>Inputs not captured in this disclosure</summary>${selected.gaps.map(gap => `<p>${escape(plain(gap))}</p>`).join('')}</details>` : ''}
    <div class="cr-subsector-copy research-copy">${content || '<p>Rendered evidence is unavailable. Open the full disclosure to read the saved text.</p>'}</div>
    <div class="cr-subsector-actions">${button('Full disclosure & context', selected.name)}
      ${section(company, 'Sources') ? button('Original company sources', 'Sources') : section(company, 'Company documents') ? button('Original company documents', 'Company documents') : ''}</div>
  </div>`;
}

export function renderModelReconciliation(result) {
  const diagnostics = result?.diagnostics;
  if (!diagnostics || typeof diagnostics !== 'object') return '';
  const rows = [];
  const add = (label, value, unit = '') => rows.push(`<div><dt>${labelWithTip(label)}</dt><dd>${escape(value)}${unit ? `<small>${escape(unit)}</small>` : ''}</dd></div>`);
  const finite = Number.isFinite;
  const { enterprise_value_crore: enterprise, equity_value_crore: equity,
    residual_income_value_per_share: residual, ddm_value_per_share: dividends,
    clean_surplus_difference_per_share: difference } = diagnostics;
  if (finite(residual)) add('Residual-income value', rupees(residual), 'INR per share');
  if (finite(dividends)) add('Dividend-discount value', rupees(dividends), 'INR per share');
  if (finite(difference)) add('Absolute arithmetic difference', Math.abs(difference) > 0 && Math.abs(difference) < .000001
    ? '< ₹0.000001' : '₹' + Math.abs(difference).toLocaleString('en-IN', { maximumFractionDigits: 6 }), 'INR per share');
  if (finite(enterprise)) add('Enterprise value', rupees(enterprise), 'INR crore');
  if (finite(enterprise) && finite(equity)) add('Net adjustment to equity', (equity - enterprise >= 0 ? '+' : '') + rupees(equity - enterprise), 'INR crore · cash, debt & other saved adjustments');
  if (finite(equity)) add('Equity value', rupees(equity), 'INR crore');
  if (finite(diagnostics.shares) && diagnostics.shares > 0 && ['million', 'crore'].includes(diagnostics.shares_unit))
    add('Shares outstanding', format(diagnostics.shares), `${diagnostics.shares_unit} shares`);
  if (finite(diagnostics.terminal_contribution_to_enterprise_value))
    add('Terminal contribution to enterprise value', `${format(diagnostics.terminal_contribution_to_enterprise_value * 100)}%`, 'Discounted terminal value / enterprise value');
  if (finite(diagnostics.terminal_contribution_to_dividend_value))
    add('Terminal contribution to dividend value', `${format(diagnostics.terminal_contribution_to_dividend_value * 100)}%`,
      'Discounted terminal dividends / total dividend-discount value');
  if (finite(diagnostics.minimum_accounting_capital_proxy))
    add('Lowest projected book/RWA proxy', `${format(diagnostics.minimum_accounting_capital_proxy * 100)}%`,
      'Accounting proxy; regulatory capital and funding feasibility unverified');
  if (Object.hasOwn(diagnostics, 'price_implied_usd_growth')) {
    const growth = diagnostics.price_implied_usd_growth;
    if (finite(growth)) add('Price-implied revenue growth in USD', `${format(growth * 100)}% per year`, 'Other assumptions held fixed · model reference price');
    else if (growth === null) add('Price-implied revenue growth in USD', 'Unavailable', 'No solution within the tested growth range');
  }
  if (!rows.length) return '';
  const capital = Array.isArray(result.capitalRows) && result.capitalRows.length ? `<details class="cr-capital-bridge"><summary>Retained equity &amp; funded loan growth</summary>
    <p class="cr-note">Amounts in INR crore. The book-equity / loans constraint is an accounting funding scenario, not regulatory capital, CRAR or risk-weighted assets.</p>
    <div class="table-wrap" tabindex="0" role="region" aria-label="Lender equity funding scenario; scroll horizontally"><table><caption>Five-year accounting equity and loan-funding scenario</caption>
      <thead><tr>${['Year', 'Net profit', 'Retained earnings', 'Dividends', 'Funded loans', 'Unfunded desired loans', 'Book equity / loans'].map(label => `<th scope="col">${label}</th>`).join('')}</tr></thead>
      <tbody>${result.capitalRows.map(row => `<tr><th scope="row">${escape(row.year)}</th>${['pat', 'retained_earnings', 'dividends', 'loans', 'unfunded_desired_loans'].map(key => `<td>${finite(row[key]) ? format(row[key]) : 'Unavailable'}</td>`).join('')}
        <td>${finite(row.book_equity_to_loans) ? format(row.book_equity_to_loans * 100) + '%' : 'Unavailable'}</td></tr>`).join('')}</tbody></table></div></details>` : '';
  return `<details class="cr-reconciliation"><summary>Model reconciliation</summary>
    <p class="cr-note">These figures explain the current scenario. Arithmetic consistency does not verify the source data or establish that the assumptions are accurate.</p>
    <dl>${rows.join('')}</dl>
    ${finite(residual) && finite(dividends) ? '<p class="cr-note">The two bank approaches use the same forecasts, capital needs and terminal assumptions. A small difference checks their arithmetic relationship.</p>' : ''}
    ${finite(diagnostics.terminal_contribution_to_enterprise_value) ? '<p class="cr-note">The terminal contribution shows how much of enterprise value comes from cash flows beyond the explicit forecast. It can exceed 100% or be negative when forecast cash flows or enterprise value are negative.</p>' : ''}
    ${finite(diagnostics.terminal_contribution_to_dividend_value) ? '<p class="cr-note">Terminal dividends assume the chosen long-run return and payout. A 100% contribution means all dividend value depends on that terminal recovery; arithmetic agreement does not verify the recovery or capital feasibility.</p>' : ''}
    ${capital}
  </details>`;
}

export function renderScenarioComparison(result) {
  if (!Number.isFinite(result?.upside) || !Number.isFinite(result?.price))
    return '<p class="cr-note">A supported reference-price comparison is unavailable.</p>';
  const change = `${result.upside >= 0 ? '+' : ''}${format(result.upside * 100)}%`;
  return result.currentComparisonAvailable === false
    ? `<p class="cr-note">Historical reference-date comparison: ${change} against ${rupees(result.price)} on ${escape(result.priceDate)}. Current-price upside is unavailable.</p>`
    : `<p class="delta ${result.upside < 0 ? 'negative' : ''}">${change} vs model reference price ${rupees(result.price)}${result.priceDate ? ` on ${escape(result.priceDate)}` : ''}</p>`;
}

export function renderScenarioPolicy(config) {
  if (!config?.note && !config?.assumptionPolicy) return '';
  const policies = config.assumptionPolicy && typeof config.assumptionPolicy === 'object'
    ? Object.values(config.assumptionPolicy).filter(value => typeof value === 'string') : [];
  return `${config.note ? `<p class="banner cr-scenario-policy">${escape(config.note)}</p>` : ''}
    ${policies.length ? `<details class="cr-assumption-policy"><summary>How the starting assumptions were chosen</summary><ul>${policies.map(value => `<li>${escape(value)}</li>`).join('')}</ul></details>` : ''}`;
}

// Compute real scores for both covered companies and workspace header badges
export function computeCompanyQuality(company) {
  const fin = extractStatements(company);
  const model = buildValuationModel(company, null);
  const scores = computeRealScores(company, fin, model);
  return {
    profPct: scores.prof,
    solvPct: scores.solv,
    qualityPct: scores.comp,
    scores,
    fin,
    model,
  };
}

function renderSegPips(pct, label) {
  const filled = Math.round((pct ?? 0) / 10);
  const tone = pct >= 72 ? 'good' : pct >= 52 ? 'warn' : 'bad';
  return `<div class="ar-seg-pips" role="img" aria-label="${escape(label)} ${pct}/100">${Array.from({ length: 10 }, (_, idx) => `<span class="seg-pip ${idx < filled ? `on ${tone}` : ''}"></span>`).join('')}</div>`;
}

function valuationFallback(company, config) {
  const initial = config?.baseResult?.value;
  const price = config?.baseResult?.price ?? config?.price;
  if (!Number.isFinite(initial)) {
    const message = config?.output === 'execution'
      ? 'Explore the operating cash and funding sensitivities in the valuation model.'
      : 'A saved per-share model is unavailable for this company.';
    return `<div class="cr-panel cr-empty">${message} ${button('Open valuation research', 'Valuation')}</div>`;
  }
  const cases = Array.isArray(config.scenarioCases) ? config.scenarioCases :
    scenarioPoints(company).filter(item => ['Bear', 'Base', 'Bull'].includes(item.label))
      .map(item => ({ ...item, value: item.value * (config.shareBasisFactor ?? 1) }));
  return `<div class="cr-value-board"><div class="cr-value-copy"><span class="cr-eyebrow">${config.currentComparisonAvailable === false ? 'HISTORICAL EQUITY SCENARIO' : isSensitivity(config) ? 'ILLUSTRATIVE SOURCE SENSITIVITY' : 'ILLUSTRATIVE ARTHA MODEL'}</span>
    <strong class="cr-model-number" data-cr-model aria-live="polite">${rupees(initial)}</strong>
    <span data-cr-model-label>Per share${config.exact === false ? ' · rounded input reconstruction' : ''}</span>
    <p class="cr-model-note" ${initial < 0 ? '' : 'hidden'}>The model produces negative equity value under these assumptions.</p>
    ${cases.length ? `<div class="cr-cases" role="group" aria-label="Saved valuation scenario">${cases.map(item =>
      `<button type="button" data-cr-case="${escape(item.label)}" data-value="${item.value}" aria-pressed="${item.label === 'Base'}">${escape(item.label)}</button>`).join('')}</div>` : ''}
    </div><div class="cr-value-visual"><p>${escape(config.period || config.kind || '')}${Number.isFinite(price) ? ` · Ref ${rupees(price)}` : ''}</p>
    <p>${isSensitivity(config) ? 'Published estimate × chosen multiple. This does not reproduce the publisher’s valuation method.' : 'Hypothetical sensitivities. No probabilities assigned.'}</p>
    ${(config.scenarioCaseErrors || []).map(item => `<p class="cr-note">${escape(item.label)} scenario unavailable: ${escape(item.reason)}</p>`).join('')}
    ${config.currentComparisonAvailable === false ? `<p class="cr-note">${escape(config.currentComparisonBlockedReason)}</p>` : ''}
    ${button('Valuation research', 'Valuation')}</div></div>`;
}

function renderExecutiveSnapshot(company, model, fin, scores) {
  const s = fin.latest;
  const val = model.available ? calcValuation(model, 'Base') : null;
  const tiles = [];
  if (val && Number.isFinite(val.blended)) {
    const u = val.upsidePct ?? 0;
    const cls = u >= 8 ? 'good' : u <= -8 ? 'bad' : 'warn';
    const tag = u >= 8 ? `${Math.round(u)}% Undervalued` : u <= -8 ? `${Math.abs(Math.round(u))}% Overvalued` : 'Near Fair Value';
    tiles.push(`<div class="stat-tile"><small>Artha Fair Value</small><strong class="mono" data-wb-snap-fv>${rupees(val.blended)}</strong><div style="display:flex;justify-content:space-between;align-items:center;margin-top:6px;gap:6px"><span class="pill ${cls}" data-wb-snap-pill>${escape(tag)}</span><a href="#valuation-overview" style="font-size:11.5px;font-weight:600;color:var(--ar-accent)">Tune →</a></div></div>`);
  }
  const addTile = (lbl, valStr, sub) => {
    if (tiles.length < 4 && valStr) tiles.push(`<div class="stat-tile"><small>${labelWithTip(lbl)}</small><strong class="mono">${escape(valStr)}</strong><span>${escape(sub)}</span></div>`);
  };
  if (fin.isBank) {
    if (Number.isFinite(s?.roa)) addTile('ROA', `${s.roa.toFixed(2)}%`, `${s.label} · Standalone`);
    if (Number.isFinite(s?.nim)) addTile('NIM', `${s.nim.toFixed(2)}%`, `${s.label} · Avg Assets`);
    if (Number.isFinite(s?.nnpa)) addTile('NNPA', `${s.nnpa.toFixed(2)}%`, `${s.label} · Net NPA`);
    if (Number.isFinite(s?.roe) && tiles.length < 4) addTile('ROE', `${s.roe.toFixed(1)}%`, `${s.label} · Book Return`);
  } else {
    if (Number.isFinite(s?.roce)) addTile('ROCE %', `${s.roce.toFixed(1)}%`, `${s.label} · Capital Return`);
    else if (Number.isFinite(s?.roe)) addTile('ROE %', `${s.roe.toFixed(1)}%`, `${s.label} · Equity Return`);
    if (Number.isFinite(s?.opm)) addTile('OPM %', `${s.opm.toFixed(1)}%`, `${s.label} · Operating Margin`);
    if (Number.isFinite(s?.cfoPat)) addTile('CFO / positive PAT', `${s.cfoPat.toFixed(2)}x`, `${s.label} · Cash Conversion`);
    else if (Number.isFinite(s?.pat)) addTile('Net Profit', crFmt(s.pat), `${s.label} · ${company.basis || 'Reported'}`);
  }
  if (!tiles.length) return '';
  return `<section class="cr-panel ar-card" aria-label="Executive snapshot">
    <div class="card-head"><h2>Executive snapshot</h2><span class="pill good">${escape(company.sector)}</span></div>
    <div class="ar-grid-4">${tiles.join('')}</div>
    <div class="comp-strip">
      <div class="score-hero">
        <span style="font-size:12.5px;font-weight:700;color:var(--ar-ink-2)">Artha Quality Score</span>
        <strong class="mono" style="font-size:20px">${scores.comp}/100</strong>
        ${renderSegPips(scores.comp, 'Artha Quality Score')}
        <span class="pill ${scores.compColor}">${scores.comp >= 72 ? 'Strong Fundamentals' : scores.comp >= 52 ? 'Mixed Profile' : 'Watch Fundamentals'}</span>
      </div>
      <div style="display:flex;gap:12px;align-items:center;font-size:12px;color:var(--ar-muted)">
        <span>Prof <b class="mono" style="color:var(--ar-ink)">${scores.prof}</b>/100</span>
        <span>·</span>
        <span>Solvency <b class="mono" style="color:var(--ar-ink)">${scores.solv}</b>/100</span>
        <a href="#profitability-overview" class="chip" style="text-decoration:none">Reports →</a>
      </div>
    </div>
  </section>`;
}

function renderWorkbenchMarkup(company, model) {
  if (!model.available) {
    return `<div class="cr-panel ar-card">
      <div class="card-head"><h2>Valuation model</h2><span class="pill warn">Limited Inputs</span></div>
      <p class="cr-note">Per-share interactive DCF inputs could not be derived automatically for ${escape(company.name)}. Check financial statements or NSE source tables.</p>
    </div>`;
  }
  const baseVal = calcValuation(model, 'Base');
  const bearVal = calcValuation(model, 'Bear');
  const bullVal = calcValuation(model, 'Bull');
  const revG = impliedGrowth(model, 'Base');
  const defs = model.defaults;

  const minS = Math.min(bearVal.blended, model.price) * 0.85;
  const maxS = Math.max(bullVal.blended, model.price) * 1.15 || 1;
  const posPct = v => Math.max(4, Math.min(96, ((v - minS) / (maxS - minS)) * 100)).toFixed(1);
  const up = baseVal.upsidePct ?? 0;
  const vCls = up >= 8 ? 'good' : up <= -8 ? 'bad' : 'warn';
  const vLbl = up >= 8 ? `Undervalued ${Math.round(up)}%` : up <= -8 ? `Overvalued ${Math.abs(Math.round(up))}%` : 'Near Fair Value';
  const buyAt20 = baseVal.blended * 0.8;
  const gap20 = ((model.price - buyAt20) / buyAt20) * 100;

  return `<div class="cr-panel ar-card" data-wb-root>
    <div class="card-head">
      <div><h2>Intrinsic value workbench</h2><p>${escape(model.methodLabel)} · Live sliders recalculate Fair Value, Reverse-DCF, Sensitivity &amp; Forecasts</p></div>
      <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
        <div style="display:inline-flex;gap:4px" role="group" aria-label="Valuation scenario presets">
          <button type="button" class="chip" data-wb-case="Bear" aria-pressed="false">Bear</button>
          <button type="button" class="chip" data-wb-case="Base" aria-pressed="true">Base</button>
          <button type="button" class="chip" data-wb-case="Bull" aria-pressed="false">Bull</button>
        </div>
        <button type="button" class="chip" data-wb-reset>Reset</button>
      </div>
    </div>

    <div class="wb-grid">
      <div class="sl-grid">
        ${model.sliders.map(sl => `<div class="sl-item">
          <label for="wb-sl-${sl.k}"><span>${labelWithTip(sl.lbl)}</span><b class="mono" data-wb-val="${sl.k}">${defs[sl.k]}${sl.unit === '₹' ? '' : sl.unit}</b></label>
          <input id="wb-sl-${sl.k}" type="range" data-wb-sl="${sl.k}" min="${sl.min}" max="${sl.max}" step="${sl.step}" value="${defs[sl.k]}">
        </div>`).join('')}
      </div>

      <div class="wb-side">
        <div class="ar-grid-3" style="gap:8px;margin-bottom:14px">
          <div class="stat-tile" style="padding:10px"><small>${model.mode === 'bank' ? 'Residual Income' : 'DCF Value'}</small><strong class="mono" style="font-size:16px" data-wb-dcf>${rupees(baseVal.dcf)}</strong></div>
          <div class="stat-tile" style="padding:10px"><small>${model.mode === 'bank' ? 'Peer P/B Value' : (model.isEvEbitda ? 'Peer EV/EBITDA' : 'Peer P/E Value')}</small><strong class="mono" style="font-size:16px" data-wb-rel>${rupees(baseVal.rel)}</strong></div>
          <div class="stat-tile" style="padding:10px;border-color:var(--ar-accent)"><small>Blended Fair Value</small><strong class="mono" style="font-size:17px" data-wb-blended>${rupees(baseVal.blended)}</strong><span class="pill ${vCls}" style="margin-top:4px;font-size:10.5px" data-wb-pill>${escape(vLbl)}</span></div>
        </div>

        <div data-wb-spectrum>
          <div style="display:flex;justify-content:space-between;font-size:11.5px;color:var(--ar-muted);font-weight:600">
            <span>Valuation Confidence Spectrum</span><span class="mono">Bear ${rupees(bearVal.blended)} · Bull ${rupees(bullVal.blended)}</span>
          </div>
          <div class="spectrum">
            <div class="spec-pin" style="left:${posPct(bearVal.blended)}%"><div class="spec-dot" style="background:var(--ar-bad)"></div><div class="spec-lbl">Bear ${rupees(Math.round(bearVal.blended))}</div></div>
            <div class="spec-pin" style="left:${posPct(model.price)}%"><div class="spec-dot" style="background:var(--ar-ink)"></div><div class="spec-lbl bot">CMP ${rupees(model.price)}</div></div>
            <div class="spec-pin" style="left:${posPct(bullVal.blended)}%"><div class="spec-dot" style="background:var(--ar-good)"></div><div class="spec-lbl">Bull ${rupees(Math.round(bullVal.blended))}</div></div>
          </div>
        </div>

        <div class="rev-dcf" data-wb-revdcf>
          <span>${labelWithTip('Reverse-DCF implied growth')}</span>
          <strong class="mono" data-wb-revg>${revG !== null ? `${revG.toFixed(1)}% / yr` : 'Unavailable'}</strong>
          <span style="font-size:11.5px;color:var(--ar-muted);width:100%" data-wb-revnote>Market price (${rupees(model.price)}) implies ~${revG !== null ? revG.toFixed(1) : '—'}% 5Y CAGR vs your ${defs.growth}% assumption.</span>
        </div>

        <div class="cr-buyzone" style="margin-top:12px;padding-top:12px;border-top:1px solid var(--ar-border)" data-ar-buyzone data-fv="${baseVal.blended}" data-close="${model.price}">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:8px">
            <strong style="font-size:12.5px">${labelWithTip('Margin of safety')}</strong>
            <div class="ar-filter-row" style="gap:4px">
              ${[10, 20, 30, 40].map(m => `<button type="button" class="chip" data-ar-mos-preset="${m}" aria-pressed="${m === 20}">${m}%</button>`).join('')}
              <button type="button" class="chip" data-ar-pin-alert style="border-color:var(--ar-accent);color:var(--ar-accent)">☆ Pin Buy Alert</button>
            </div>
          </div>
          <div class="ar-hud" style="font-size:12.5px" data-ar-mos-readout>At <b>20%</b> MoS → Buy Target <b class="mono">${rupees(buyAt20)}</b> · <strong class="mono" style="color:var(--ar-${gap20 <= 0 ? 'good' : 'bad'})">${gap20 <= 0 ? `In buy zone (${Math.abs(gap20).toFixed(1)}% below target)` : `Above target (+${gap20.toFixed(1)}%)`}</strong></div>
        </div>
      </div>
    </div>

    <div class="ar-grid-2" style="margin-top:18px">
      <div class="wb-side">
        <strong style="font-size:13px;display:block;margin-bottom:8px">${model.mode === 'bank' ? 'Sensitivity Matrix (Cost of Equity × ROE)' : 'Sensitivity Matrix (WACC × Revenue Growth)'}</strong>
        <div class="tbl-wrap" data-wb-matrix></div>
      </div>
      <div class="wb-side">
        <strong style="font-size:13px;display:block;margin-bottom:8px">Model Inputs &amp; Equity Bridge</strong>
        <div class="audit-grid" data-wb-audit></div>
      </div>
    </div>

    <div id="ar-peer-table-host" style="margin-top:18px"></div>
  </div>`;
}

function renderMatrixAndAuditHTML(model, p) {
  if (!model.available) return { mat: '', audit: '' };
  let mat = '';
  if (model.mode === 'bank') {
    const rSteps = [-1.5, 0, 1.5], cSteps = [-1, 0, 1];
    mat = `<table class="mat"><thead><tr><th>Ke \\ ROE</th>${rSteps.map(dr => `<th>${(p.roe + dr).toFixed(1)}%</th>`).join('')}</tr></thead><tbody>` +
      cSteps.map(dc => `<tr><th>${(p.coe + dc).toFixed(2)}%</th>${rSteps.map(dr => {
        const v = calcValuation(model, 'Custom', { ...p, roe: p.roe + dr, coe: p.coe + dc }).blended;
        return `<td class="mono${dc === 0 && dr === 0 ? ' base-cell' : ''}">${rupees(Math.round(v))}</td>`;
      }).join('')}</tr>`).join('') + '</tbody></table>';
  } else {
    const gSteps = [-2.5, 0, 2.5], wSteps = [-1, 0, 1];
    mat = `<table class="mat"><thead><tr><th>WACC \\ Growth</th>${gSteps.map(dg => `<th>${(p.growth + dg).toFixed(1)}%</th>`).join('')}</tr></thead><tbody>` +
      wSteps.map(dw => `<tr><th>${(p.wacc + dw).toFixed(2)}%</th>${gSteps.map(dg => {
        const v = calcValuation(model, 'Custom', { ...p, growth: p.growth + dg, wacc: p.wacc + dw }).blended;
        return `<td class="mono${dw === 0 && dg === 0 ? ' base-cell' : ''}">${rupees(Math.round(v))}</td>`;
      }).join('')}</tr>`).join('') + '</tbody></table>';
  }

  const auditItems = model.mode === 'bank' ? [
    ['Book Value / Share', rupees(model.bvps)],
    ['Shares Outstanding', `${model.sharesCr.toFixed(2)} Cr`],
    ['Subsidiaries SOTP', rupees(p.subs || 0) + ' / sh'],
    ['RI Weight / P/B', `${p.weight}% RI / ${100 - p.weight}% P/B`],
  ] : [
    ['Base Revenue (TTM/FY)', crFmt(model.rev)],
    ['Net Debt / (Cash)', `${model.netDebt < 0 ? '-' : ''}${crFmt(Math.abs(model.netDebt))}`],
    ['Shares Outstanding', `${model.sharesCr.toFixed(2)} Cr`],
    ['DCF vs Multiple Wt', `${p.weight}% DCF / ${100 - p.weight}% ${model.isEvEbitda ? 'EV/EBITDA' : 'P/E'}`],
  ];
  const audit = auditItems.map(([k, v]) => `<div class="stat-tile" style="padding:10px"><small>${escape(k)}</small><strong class="mono" style="font-size:15px">${escape(v)}</strong></div>`).join('');
  return { mat, audit };
}

function renderBmBars(bars) {
  return bars.map(b => {
    const tone = b.good ? 'var(--ar-good)' : 'var(--ar-bad)';
    return `<div class="bm-row">
      <div class="bm-top"><strong>${labelWithTip(b.name)}</strong><span class="mono"><b>${escape(b.val)}</b> <small style="color:${tone};font-weight:700">(${b.pts.toFixed(1)}/25 pts)</small></span></div>
      <div class="bm-track"><div class="bm-fill" style="width:${b.pct.toFixed(1)}%;background:${tone};opacity:0.85"></div><div class="bm-med" style="left:${b.medPct.toFixed(1)}%" title="Sector norm ${escape(b.med)}"></div></div>
      <div class="bm-foot"><span>Norm: <b class="mono">${escape(b.med)}</b></span><span class="mono">${b.good ? 'Above norm' : 'Watch'}</span></div>
    </div>`;
  }).join('');
}

function renderSankeyHTML(company, fin, yearIdx = -1) {
  const valid = fin.series.filter(x => Number.isFinite(x.rev) && x.rev > 0 && Number.isFinite(x.exp));
  if (!valid.length) return '';
  const row = yearIdx >= 0 && valid[yearIdx] ? valid[yearIdx] : valid.at(-1);
  const rev = row.rev, opex = Math.max(0, row.exp), ebit = Math.max(0, (row.ebitda ?? (rev - opex)) - (row.da ?? 0)), pat = Math.max(0, row.pat ?? 0);
  const w1 = Math.max(10, Math.min(82, (opex / rev) * 90)), w2 = Math.max(8, Math.min(60, (Math.max(1, rev - opex) / rev) * 90));
  const opts = valid.map((r, i) => `<option value="${i}" ${r === row ? 'selected' : ''}>${escape(r.label)}</option>`).join('');
  return `<div class="cr-panel ar-card" style="margin-top:16px">
    <div class="card-head"><div><h3>Where every ₹100 of revenue goes</h3><p>Interactive flow breakdown · ${escape(row.label)}</p></div>
      <label style="font-size:12.5px;color:var(--ar-muted)">Period <select data-ar-sankey-year>${opts}</select></label></div>
    <div class="stream-stage">
      <svg viewBox="0 0 820 240" style="width:100%;height:auto;display:block" role="img" aria-label="Revenue flow breakdown for ${escape(row.label)}">
        <path d="M180 95 C340 95 400 52 570 52" fill="none" stroke="rgba(239,68,68,.24)" stroke-width="${w1}" data-tip="Operating Expenses: ${crFmt(opex)} (${((opex / rev) * 100).toFixed(1)}%)"/>
        <path class="flow-dash" d="M180 95 C340 95 400 52 570 52" fill="none" stroke="var(--ar-bad)" stroke-width="2.5"/>
        <path d="M180 145 C340 145 400 160 570 160" fill="none" stroke="rgba(16,185,129,.28)" stroke-width="${w2}" data-tip="Operating Margin &amp; Profit: PAT ${crFmt(pat)} (${((pat / rev) * 100).toFixed(1)}%)"/>
        <path class="flow-dash" d="M180 145 C340 145 400 160 570 160" fill="none" stroke="var(--ar-good)" stroke-width="2.5"/>
        <rect x="24" y="64" width="156" height="112" rx="10" fill="var(--ar-surface-2)" stroke="var(--ar-border-strong)"/>
        <text x="38" y="92" fill="var(--ar-muted)" font-size="11" font-weight="700">REVENUE / NII</text>
        <text x="38" y="122" fill="var(--ar-ink)" font-size="18" font-weight="700">${escape(crFmt(rev))}</text>
        <text x="38" y="145" fill="var(--ar-muted)" font-size="11">${escape(row.label)}</text>
        <rect x="570" y="16" width="225" height="74" rx="10" fill="var(--ar-surface-2)" stroke="var(--ar-border)"/>
        <text x="586" y="42" fill="var(--ar-muted)" font-size="11" font-weight="700">OPERATING EXPENSES</text>
        <text x="586" y="68" fill="var(--ar-bad)" font-size="16" font-weight="700">${escape(crFmt(opex))} (${((opex / rev) * 100).toFixed(1)}%)</text>
        <rect x="570" y="120" width="225" height="86" rx="10" fill="var(--ar-surface-2)" stroke="var(--ar-border)"/>
        <text x="586" y="146" fill="var(--ar-muted)" font-size="11" font-weight="700">NET PROFIT (PAT)</text>
        <text x="586" y="172" fill="var(--ar-good)" font-size="16" font-weight="700">${escape(crFmt(pat))} (${((pat / rev) * 100).toFixed(1)}%)</text>
        <text x="586" y="192" fill="var(--ar-muted)" font-size="11">EBIT ${escape(crFmt(ebit))}</text>
      </svg>
      <div class="stream-tip" data-stream-tip></div>
    </div>
  </div>`;
}

function renderProfitabilityReport(company, fin, scores) {
  if (!scores.profBars.length) return '';
  const hist = fin.series.slice(-5);
  return `<div class="cr-panel ar-card">
    <div class="card-head">
      <div><h2>Profitability report</h2><p>Continuous 0–25 pts per pillar vs NSE sector norms · ${escape(fin.latest?.label || '')}</p></div>
      <div class="score-hero">
        <span class="score-big mono">${scores.prof}<span style="font-size:15px;color:var(--ar-muted)">/100</span></span>
        ${renderSegPips(scores.prof, 'Profitability Score')}
        <span class="pill ${scores.profColor}">${scores.prof >= 72 ? 'High Quality' : scores.prof >= 52 ? 'Moderate' : 'Watch'}</span>
      </div>
    </div>
    ${hist.length ? `<div class="ar-mgn-strip">${hist.map(r => `<div class="ar-mgn-pill"><small>${escape(r.label)}</small><b class="mono">${Number.isFinite(r.opm) ? r.opm.toFixed(1) + '%' : '—'}</b><span>${Number.isFinite(r.pat) ? crFmt(r.pat) : ''}</span></div>`).join('')}</div>` : ''}
    <div class="ar-bm-list">${renderBmBars(scores.profBars)}</div>
  </div>${renderSankeyHTML(company, fin)}`;
}

function renderSolvencyReport(company, fin, scores) {
  const cfPeriods = fin.series.filter(x => Number.isFinite(x.cfo) && Number.isFinite(x.pat)).slice(-5);
  const cfChart = cfPeriods.length ? `<div class="cr-panel ar-card" style="margin-top:16px">
    <div class="card-head"><div><h3>Cash flow vs Net profit</h3><p>Earnings quality across ${escape(cfPeriods[0].label)}–${escape(cfPeriods.at(-1).label)}</p></div></div>
    ${groupedChart(cfPeriods.map(x => x.period), [
      { key: 'profit', label: 'Net Profit (PAT)', values: cfPeriods.map(x => x.pat) },
      { key: 'cash', label: 'Operating Cash Flow', values: cfPeriods.map(x => x.cfo) },
    ], 'Cash generation vs net profit', '₹ crore')}
  </div>` : '';

  return `<div class="cr-panel ar-card">
    <div class="card-head">
      <div><h2>Solvency, Cash Quality &amp; ${labelWithTip('Forensic F-Score')}</h2><p>Continuous balance sheet resilience &amp; accounting cash verification</p></div>
      <div class="score-hero">
        <span class="score-big mono">${scores.solv}<span style="font-size:15px;color:var(--ar-muted)">/100</span></span>
        ${renderSegPips(scores.solv, 'Solvency Score')}
        <span class="pill ${scores.solvColor}">${scores.solv >= 72 ? 'Fortress' : scores.solv >= 52 ? 'Adequate' : 'Leveraged'}</span>
      </div>
    </div>
    ${scores.solvBars.length ? `<div class="ar-bm-list">${renderBmBars(scores.solvBars)}</div>` : ''}
    ${scores.forensic.length ? `<div style="margin-top:16px;padding-top:14px;border-top:1px solid var(--ar-border)">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px">
        <strong style="font-size:13.5px">Statement Verification Checklist</strong>
        <span class="pill ${scores.fPass >= Math.ceil(scores.fTotal * 0.7) ? 'good' : 'warn'} mono">F-Score ${scores.fPass}/${scores.fTotal}</span>
      </div>
      <div class="ar-forensic-grid">${scores.forensic.map(f => `<div class="forensic-row"><div><strong style="font-size:13px">${escape(f.t)}</strong><div style="font-size:12px;color:var(--ar-muted);margin-top:2px">${escape(f.d)}</div></div><span class="pill ${f.ok ? 'good' : 'warn'} mono">${f.ok ? 'PASS' : 'WATCH'}</span></div>`).join('')}</div>
    </div>` : ''}
  </div>${cfChart}`;
}

function renderFinancialsCard(company, fin, tabKey = 'income', mode = 'val') {
  const data = fin.tabs?.[tabKey] || { periods: [], rows: [] };
  const periods = data.periods || [];
  const rows = data.rows || [];
  const revRow = fin.tabs.income.rows.find(r => /sales|revenue|net interest income/i.test(r[0]));
  const assetRow = fin.tabs.bs.rows.find(r => /total assets/i.test(r[0]));
  const baseRow = tabKey === 'bs' ? assetRow : revRow;

  const body = rows.length ? `<div class="tbl-wrap" tabindex="0" role="region" aria-label="Financial statements"><table class="fin">
    <thead><tr><th>₹ crore (unless noted)</th>${periods.map((p, i) => `<th class="${i === periods.length - 1 ? 'latest' : ''}">${escape(p)}</th>`).join('')}</tr></thead>
    <tbody>${rows.map(r => {
      const label = r[0], vals = r.slice(1);
      const isPctRow = /%|eps/i.test(label);
      return `<tr><td>${labelWithTip(label)}</td>${vals.map((v, i) => {
        const cls = i === periods.length - 1 ? ' class="latest mono"' : ' class="mono"';
        if (!Number.isFinite(v)) return `<td${cls}>—</td>`;
        if (mode === 'yoy') {
          if (i === 0 || !Number.isFinite(vals[i - 1]) || vals[i - 1] === 0) return `<td${cls}>—</td>`;
          const g = ((v - vals[i - 1]) / Math.abs(vals[i - 1])) * 100;
          return `<td${cls} style="color:var(--ar-${g >= 0 ? 'good' : 'bad'})">${g >= 0 ? '+' : ''}${g.toFixed(1)}%</td>`;
        }
        if (mode === 'pct' && !isPctRow && baseRow && Number.isFinite(baseRow[i + 1]) && baseRow[i + 1] !== 0) {
          return `<td${cls}>${((v / baseRow[i + 1]) * 100).toFixed(1)}%</td>`;
        }
        return `<td${cls}>${v.toLocaleString('en-IN', { maximumFractionDigits: isPctRow ? 2 : 0 })}</td>`;
      }).join('')}</tr>`;
    }).join('')}</tbody>
  </table></div>` : '<p class="cr-note">Statement table unavailable for this tab.</p>';

  return `<div class="cr-panel ar-card" data-ar-fin-box>
    <div class="card-head">
      <div><h2>Financial statements</h2><p>${escape(company.basis || 'Reported')} · Switch Income, Balance Sheet &amp; Cash Flow</p></div>
      <div style="display:flex;gap:8px;flex-wrap:wrap">
        <div style="display:inline-flex;gap:4px" role="group" aria-label="Statement tab">
          ${[['income', 'Income'], ['bs', 'Balance Sheet'], ['cf', 'Cash Flow']].map(([k, l]) =>
            `<button type="button" class="chip" data-ar-ftab="${k}" aria-pressed="${tabKey === k}">${l}</button>`).join('')}
        </div>
        <div style="display:inline-flex;gap:4px" role="group" aria-label="Display mode">
          ${[['val', 'Values'], ['pct', 'Common Size %'], ['yoy', 'YoY %']].map(([k, l]) =>
            `<button type="button" class="chip" data-ar-fmode="${k}" aria-pressed="${mode === k}">${l}</button>`).join('')}
        </div>
      </div>
    </div>
    ${body}
    <div style="margin-top:12px">${section(company, 'Annual') ? button('Full annual statements', 'Annual') : ''}</div>
  </div>`;
}

function renderForecastSection(company, model, p = null) {
  const val = model.available ? calcValuation(model, 'Base', p) : null;
  const sched = val?.schedule || [];
  const dcfBlock = sched.length ? `<div class="ar-grid-2" style="margin-bottom:16px">
    <div class="wb-side">
      <strong style="font-size:13px;display:block;margin-bottom:8px">${model.mode === 'bank' ? 'Projected Net Profit & BVPS Trajectory' : 'Projected Revenue vs Free Cash Flow (₹ Cr)'}</strong>
      ${groupedChart(sched.slice(0, 6).map(x => x.yr), [
        { key: 'revenue', label: model.mode === 'bank' ? 'Est. PAT (Cr)' : 'Projected Revenue', values: sched.slice(0, 6).map(x => x.a) },
        { key: 'cash', label: model.mode === 'bank' ? 'Book Value / Sh (₹)' : 'Free Cash Flow', values: sched.slice(0, 6).map(x => x.b) },
      ], 'Live model projection', model.mode === 'bank' ? 'INR Cr / ₹' : '₹ Cr')}
    </div>
    <div class="tbl-wrap"><table class="fin">
      <thead><tr><th>Year</th><th>${model.mode === 'bank' ? 'Est. PAT (Cr)' : 'Revenue (Cr)'}</th><th class="latest">${model.mode === 'bank' ? 'BVPS (₹)' : 'FCFF (Cr)'}</th></tr></thead>
      <tbody>${sched.slice(0, 6).map(r => `<tr><td>${escape(r.yr)}</td><td class="mono">${r.a.toLocaleString('en-IN')}</td><td class="latest mono">${r.b.toLocaleString('en-IN')}</td></tr>`).join('')}</tbody>
    </table></div>
  </div>` : '';
  return `<div class="cr-panel ar-card">
    <div class="card-head"><div><h2>Forecasts &amp; trajectory</h2><p>Updates live as you adjust valuation assumptions</p></div></div>
    <div data-wb-forecast>${dcfBlock}</div>
    <details style="margin-top:10px"><summary style="cursor:pointer;font-weight:600;font-size:13px;color:var(--ar-accent)">Published analyst &amp; source estimates</summary>
      <div class="vr-overview" style="margin-top:12px" data-cr-forecast>${forecastBody(company)}</div>
    </details>
  </div>`;
}

function renderNuanceCard(company, subItems) {
  const nuance = SECTOR_NUANCES[company.subtype];
  const highlights = extractNuanceHighlights(company, subItems);
  const watches = (nuance?.watchTerms || []).map(t => GLOSSARY[t] ? `<span class="chip">${escape(GLOSSARY[t].title.split(' · ')[0])} ${infoTip(t)}</span>` : '').filter(Boolean).join('');
  if (!nuance && !highlights.length) return '';
  return `<div class="ar-card ar-nuance-box">
    <div class="ar-nuance-head"><h3>${escape(nuance?.title || `What matters for ${company.sector || company.name}`)}</h3><span class="pill good">${escape(company.sector || company.subtype)}</span></div>
    ${nuance?.whyDifferent ? `<p class="ar-nuance-why">${escape(nuance.whyDifferent)}</p>` : ''}
    ${watches ? `<div class="sr-watch-terms" style="margin-bottom:${highlights.length ? '12px' : '0'}">${watches}</div>` : ''}
    ${highlights.length ? `<div class="ar-grid-4">${highlights.map(item => `<div class="stat-tile ar-nuance-item"><small>${labelWithTip(item.label)}</small><strong class="mono" style="font-size:16px">${escape(item.value)}</strong><span>${escape([item.period, item.sourceSection].filter(Boolean).join(' · '))}</span></div>`).join('')}</div>` : ''}
  </div>`;
}

function renderNewsSection(company) {
  const sym = encodeURIComponent(company.symbol || '');
  const news = Array.isArray(company.news) ? company.news.slice(0, 6) : [];
  const cats = ['All', ...new Set(news.map(n => n.category || n.group || 'Filing').filter(Boolean))].slice(0, 5);
  return `<section id="news-overview" class="cr-section cr-reveal">
    <div class="cr-panel ar-card">
      <div class="card-head">
        <h2>NSE filings &amp; latest news</h2>
        ${cats.length > 2 ? `<div class="ar-filter-row" role="group" aria-label="Filter filings by category">${cats.map((c, i) => `<button type="button" class="chip" data-ar-ncat="${escape(c)}" aria-pressed="${i === 0}">${escape(c)}</button>`).join('')}</div>` : ''}
      </div>
      <div class="ar-doc-strip-grid">
        <div class="doc-card"><div><strong style="font-size:13.5px">Annual Reports</strong><div style="font-size:12px;color:var(--ar-muted);margin-top:3px">NSE audited annual archive</div></div><a class="chip" href="https://www.nseindia.com/companies-listing/corporate-filings-annual-reports?symbol=${sym}" target="_blank" rel="noopener noreferrer">Open on NSE ↗</a></div>
        <div class="doc-card"><div><strong style="font-size:13.5px">Financial Results</strong><div style="font-size:12px;color:var(--ar-muted);margin-top:3px">Quarterly XBRL &amp; outcomes</div></div><a class="chip" href="https://www.nseindia.com/companies-listing/corporate-filings-financial-results?symbol=${sym}" target="_blank" rel="noopener noreferrer">Open on NSE ↗</a></div>
        <div class="doc-card"><div><strong style="font-size:13.5px">Corporate Announcements</strong><div style="font-size:12px;color:var(--ar-muted);margin-top:3px">Reg 30 &amp; NSE disclosures</div></div><a class="chip" href="https://www.nseindia.com/companies-listing/corporate-filings-announcements?symbol=${sym}" target="_blank" rel="noopener noreferrer">Open on NSE ↗</a></div>
      </div>
      ${news.length ? `<div class="ar-news-grid">${news.map(item => {
        const link = item.pdf || item.url || '';
        const cat = item.category || item.group || 'Filing';
        return `<article class="ar-news-card" data-ar-news-cat="${escape(cat)}">
          <div class="ar-news-meta"><span class="pill good">${escape(cat)}</span><time class="mono">${escape(item.date || '')}</time></div>
          <h3>${escape(item.title || cat)}</h3>
          <p class="news-sum">${escape(String(item.text || item.summary || '').slice(0, 220))}</p>
          ${link ? `<a href="${escape(link)}" target="_blank" rel="noopener noreferrer">Read original filing ↗</a>` : ''}
        </article>`;
      }).join('')}</div>` : '<p class="ar-empty">No recent exchange announcements cached in this snapshot.</p>'}
    </div>
  </section>`;
}

export function renderCompanyResearch(company, config, priceTools) {
  const businessSection = ['Summary', 'Observations', 'Profile and quote'].find(name => section(company, name));
  const intro = firstSentence(company.intro);

  // Preserve exact contract for uncovered / synthetic test-fixture stocks
  if (!company.coverage) {
    const valTitle = Number.isFinite(config?.baseResult?.value)
      ? config.currentComparisonAvailable === false ? 'Historical equity scenario' : isSensitivity(config) ? 'Valuation sensitivity' : 'Intrinsic value'
      : 'Valuation research';
    return `<div class="cr-content">
      <section id="valuation-overview" class="cr-section cr-reveal">
        ${heading(valTitle)}${valuationFallback(company, config)}
      </section>
      <section id="market-overview" class="cr-market cr-reveal">
        <div><h2>Price history</h2><p>${escape(intro || 'Company filings and available research are in the research library.')}</p>
          ${businessSection ? button('Read company context', businessSection) : ''}</div>
        <div>${company.bars?.length > 1 ? renderCandlestickCard(company, config) : '<p>Price history is unavailable in this snapshot.</p>'}</div>
      </section>
      <section id="business-overview" class="cr-section cr-reveal">
        ${heading('Business')}<div class="cr-panel cr-business"><div><h3>${escape(company.name)}</h3><p>${escape(intro || 'See the company profile for listing and source details.')}</p>${businessSection ? button('Full business research', businessSection) : ''}</div></div>
      </section>
    </div>`;
  }

  const fin = extractStatements(company);
  const model = buildValuationModel(company, config);
  const scores = computeRealScores(company, fin, model);
  const baseVal = model.available ? calcValuation(model, 'Base') : null;
  const chartConfig = baseVal && config?.currentComparisonAvailable !== false
    ? { ...config, baseResult: { ...(config?.baseResult || {}), value: baseVal.blended }, currentComparisonAvailable: true }
    : config;
  const subItems = subsectorEvidence(company);
  const subsectorHtml = renderSubsectorLens(company);
  const nuanceCard = renderNuanceCard(company, subItems);
  const contractAlert = (!model.available || config?.currentComparisonAvailable === false || isSensitivity(config))
    ? `<div class="cr-panel ar-card" style="margin-top:12px">${heading(config?.currentComparisonAvailable === false ? 'Historical equity scenario' : isSensitivity(config) ? 'Valuation sensitivity' : 'Model diagnostics')}${valuationFallback(company, config)}</div>` : '';

  return `<div class="cr-content">
    <section id="market-overview" class="cr-section cr-reveal">
      ${company.bars?.length > 1 ? `<div data-ar-candle-host>${renderCandlestickCard(company, chartConfig)}</div>` : '<div class="cr-panel"><p>Price history is unavailable in this snapshot.</p></div>'}
      ${renderExecutiveSnapshot(company, model, fin, scores)}
      ${company.bars?.length > 1 && priceTools ? `<details class="cr-price-tools"><summary>Period returns &amp; technical snapshot</summary>${priceTools}</details>` : ''}
    </section>

    <section id="valuation-overview" class="cr-section cr-reveal">
      ${renderWorkbenchMarkup(company, model)}
      ${contractAlert}
    </section>

    <section id="profitability-overview" class="cr-section cr-reveal">
      ${renderProfitabilityReport(company, fin, scores)}
    </section>

    <section id="solvency-overview" class="cr-section cr-reveal">
      ${renderSolvencyReport(company, fin, scores)}
      ${renderOperatingLens(company, fin.latest?.period)}
      ${renderPriceEpsCard(company) ? `<div style="margin-top:16px">${renderPriceEpsCard(company)}</div>` : ''}
    </section>

    <section id="financial-overview" class="cr-section cr-reveal" data-ar-fin-host>
      ${renderFinancialsCard(company, fin, 'income', 'val')}
    </section>

    <section id="forward-overview" class="cr-section cr-reveal">
      ${renderForecastSection(company, model)}
    </section>

    ${(nuanceCard || subsectorHtml) ? `<section id="sector-overview" class="cr-section cr-reveal">
      <div class="cr-panel ar-card">${heading('Sector Factors & Unique Nuances', `${company.sector || ''} · Specialized metrics that standard screeners miss`)}</div>
      ${nuanceCard}
      ${subsectorHtml}
    </section>` : ''}

    ${renderNewsSection(company)}

    <section id="business-overview" class="cr-section cr-reveal">
      <div class="cr-panel ar-card">
        <div class="card-head"><div><h2>Business &amp; Research Thesis</h2><p>${escape(company.sector)} · ${escape(company.basis || '')}</p></div>${businessSection ? button('Full business research', businessSection) : ''}</div>
        <p style="font-size:13.5px;line-height:1.6;margin:0 0 14px">${escape(intro || 'See the full research library for segment disclosures and filings.')}</p>
        ${(company.strengths?.length || company.risks?.length) ? `<div class="ar-grid-2">${[['What supports the case', company.strengths || [], 'good'], ['What needs watching', company.risks || [], 'warn']].map(([lbl, items, cls]) =>
          `<div class="wb-side"><span class="pill ${cls}" style="margin-bottom:10px">${lbl}</span>${items.length ? items.map(it => `<div style="padding:8px 0;border-bottom:1px solid var(--ar-border)"><strong style="font-size:13px;display:block">${escape(it.title)}</strong><span style="font-size:12.5px;color:var(--ar-muted)">${escape(firstSentence(it.detail))}</span></div>`).join('') : '<p class="cr-note">No structured signals captured.</p>'}</div>`).join('')}</div>` : ''}
      </div>
    </section>
  </div>`;
}

export function mountResearchMotion(root, preference = globalThis.matchMedia?.('(prefers-reduced-motion: reduce)')) {
  const sections = [...root.querySelectorAll('.cr-reveal')];
  const pause = root.querySelector('[data-cr-pause]');
  const replayButton = root.querySelector('[data-cr-replay]');
  let manuallyPaused = false;
  const observer = typeof IntersectionObserver === 'function' ? new IntersectionObserver(entries => {
    entries.forEach(entry => {
      if (!entry.isIntersecting) return;
      entry.target.classList.add('cr-seen');
      observer.unobserve(entry.target);
    });
  }, { rootMargin: '80px' }) : null;
  function replay() {
    if (preference?.matches || manuallyPaused) return;
    observer?.disconnect();
    sections.forEach(item => item.classList.remove('cr-seen'));
    void root.offsetWidth;
    sections.forEach(item => observer ? observer.observe(item) : item.classList.add('cr-seen'));
  }
  function syncState() {
    const reduced = preference?.matches === true;
    root.classList.toggle('cr-paused', reduced || manuallyPaused);
    if (pause) {
      pause.disabled = reduced;
      pause.textContent = reduced ? 'Reduced motion on' : manuallyPaused ? 'Resume motion' : 'Pause motion';
      pause.setAttribute('aria-pressed', String(reduced || manuallyPaused));
    }
    if (replayButton) replayButton.disabled = reduced || manuallyPaused;
    if (reduced || manuallyPaused) {
      observer?.disconnect();
      sections.forEach(item => item.classList.add('cr-seen'));
    } else replay();
  }
  if (pause) pause.onclick = () => { manuallyPaused = !manuallyPaused; syncState(); };
  if (replayButton) replayButton.onclick = replay;
  preference?.addEventListener?.('change', syncState);
  syncState();
}

export function clearEditedScenario(root, buttonLabel = 'Calculate scenario') {
  const q = sel => root?.querySelector(sel);
  const btn = q('#calculate');
  if (btn) { btn.disabled = false; btn.textContent = buttonLabel; }
  const error = q('#scenario-error');
  if (error) error.textContent = '';
  const result = q('#scenario-result');
  if (result) result.textContent = 'Calculate to apply these assumptions.';
  q('#sensitivity')?.replaceChildren();
}

export function mountCompanyResearch(root, company, config) {
  const fin = extractStatements(company);
  const model = buildValuationModel(company, config);
  let activeParams = model.available ? { ...model.defaults } : null;
  let finTab = 'income', finMode = 'val';

  function syncWorkbench() {
    if (!model.available || !activeParams) return;
    const base = calcValuation(model, 'Custom', activeParams);
    const bear = calcValuation(model, 'Custom', shiftParams(activeParams, 'Bear'));
    const bull = calcValuation(model, 'Custom', shiftParams(activeParams, 'Bull'));
    const revG = impliedGrowth(model, 'Custom', activeParams);

    const set = (sel, txt) => { const el = root.querySelector(sel); if (el) el.textContent = txt; };
    set('[data-wb-dcf]', rupees(base.dcf));
    set('[data-wb-rel]', rupees(base.rel));
    set('[data-wb-blended]', rupees(base.blended));
    set('[data-wb-snap-fv]', rupees(base.blended));

    const u = base.upsidePct ?? 0;
    const cls = u >= 8 ? 'good' : u <= -8 ? 'bad' : 'warn';
    const lbl = u >= 8 ? `Undervalued ${Math.round(u)}%` : u <= -8 ? `Overvalued ${Math.abs(Math.round(u))}%` : 'Near Fair Value';
    const pill = root.querySelector('[data-wb-pill]');
    if (pill) { pill.className = `pill ${cls}`; pill.textContent = lbl; }
    const sPill = root.querySelector('[data-wb-snap-pill]');
    if (sPill) { sPill.className = `pill ${cls}`; sPill.textContent = `${u >= 0 ? '+' : ''}${Math.round(u)}% vs NSE`; }
    const headPill = document.querySelector('#ar-head-verdict');
    if (headPill) { headPill.className = `pill ${cls}`; headPill.textContent = lbl; }

    // Spectrum update
    const minS = Math.min(bear.blended, model.price) * 0.85;
    const maxS = Math.max(bull.blended, model.price) * 1.15 || 1;
    const pos = v => Math.max(4, Math.min(96, ((v - minS) / (maxS - minS)) * 100)).toFixed(1);
    const pins = root.querySelectorAll('.spec-pin');
    if (pins.length === 3) {
      pins[0].style.left = pos(bear.blended) + '%'; pins[0].querySelector('.spec-lbl').textContent = `Bear ${rupees(Math.round(bear.blended))}`;
      pins[1].style.left = pos(model.price) + '%';
      pins[2].style.left = pos(bull.blended) + '%'; pins[2].querySelector('.spec-lbl').textContent = `Bull ${rupees(Math.round(bull.blended))}`;
    }

    set('[data-wb-revg]', revG !== null ? `${revG.toFixed(1)}% / yr` : 'Unavailable');
    set('[data-wb-revnote]', `Market price (${rupees(model.price)}) implies ~${revG !== null ? revG.toFixed(1) : '—'}% 5Y CAGR vs your ${activeParams.growth}% assumption.`);

    // Buy zone update
    const zone = root.querySelector('[data-ar-buyzone]');
    if (zone) {
      zone.dataset.fv = String(base.blended);
      const activeMos = Number(zone.querySelector('[data-ar-mos-preset][aria-pressed="true"]')?.dataset.arMosPreset || 20);
      const tgt = base.blended * (1 - activeMos / 100);
      const gap = ((model.price - tgt) / tgt) * 100;
      const out = zone.querySelector('[data-ar-mos-readout]');
      if (out) out.innerHTML = `At <b>${activeMos}%</b> MoS → Buy Target <b class="mono">${rupees(tgt)}</b> · <strong class="mono" style="color:var(--ar-${gap <= 0 ? 'good' : 'bad'})">${gap <= 0 ? `In buy zone (${Math.abs(gap).toFixed(1)}% below target)` : `Above target (+${gap.toFixed(1)}%)`}</strong>`;
    }

    // Matrix, Audit & Forecast schedule
    const { mat, audit } = renderMatrixAndAuditHTML(model, activeParams);
    const matEl = root.querySelector('[data-wb-matrix]'); if (matEl) matEl.innerHTML = mat;
    const audEl = root.querySelector('[data-wb-audit]'); if (audEl) audEl.innerHTML = audit;
    const fcEl = root.querySelector('[data-wb-forecast]');
    if (fcEl && base.schedule.length) {
      const fWrap = renderForecastSection(company, model, activeParams);
      const tmp = document.createElement('div');
      tmp.innerHTML = fWrap;
      const inner = tmp.querySelector('[data-wb-forecast]')?.innerHTML;
      if (inner) fcEl.innerHTML = inner;
    }
  }

  if (model.available) {
    const { mat, audit } = renderMatrixAndAuditHTML(model, activeParams);
    const matEl = root.querySelector('[data-wb-matrix]'); if (matEl) matEl.innerHTML = mat;
    const audEl = root.querySelector('[data-wb-audit]'); if (audEl) audEl.innerHTML = audit;
  }

  root.addEventListener('input', event => {
    const sl = event.target.closest?.('[data-wb-sl]');
    if (!sl || !activeParams) return;
    const k = sl.dataset.wbSl;
    activeParams[k] = Number(sl.value);
    const meta = model.sliders.find(x => x.k === k);
    const valEl = root.querySelector(`[data-wb-val="${k}"]`);
    if (valEl) valEl.textContent = meta?.unit === '₹' ? rupees(activeParams[k]) : `${activeParams[k]}${meta?.unit || ''}`;
    root.querySelectorAll('[data-wb-case]').forEach(b => b.setAttribute('aria-pressed', 'false'));
    syncWorkbench();
  });

  root.addEventListener('change', event => {
    if (event.target.matches('[data-cr-subsector]')) {
      event.target.closest('.cr-subsector').outerHTML = renderSubsectorLens(company, Number(event.target.value));
      mountInfoTips(root);
      return;
    }
    if (event.target.matches('[data-ar-sankey-year]')) {
      const card = event.target.closest('.ar-card');
      if (card) card.outerHTML = renderSankeyHTML(company, fin, Number(event.target.value));
      return;
    }
    const forecast = root.querySelector('[data-cr-forecast]');
    if (forecast && event.target.matches('[data-vr-forecast-source]')) {
      forecast.innerHTML = forecastBody(company, Number(event.target.value));
    }
  });

  root.addEventListener('click', event => {
    const caseBtn = event.target.closest?.('[data-wb-case]');
    if (caseBtn && model.available) {
      activeParams = shiftParams(model.defaults, caseBtn.dataset.wbCase);
      model.sliders.forEach(sl => {
        const el = root.querySelector(`[data-wb-sl="${sl.k}"]`);
        if (el) el.value = activeParams[sl.k];
        const vEl = root.querySelector(`[data-wb-val="${sl.k}"]`);
        if (vEl) vEl.textContent = sl.unit === '₹' ? rupees(activeParams[sl.k]) : `${activeParams[sl.k]}${sl.unit}`;
      });
      root.querySelectorAll('[data-wb-case]').forEach(b => b.setAttribute('aria-pressed', String(b === caseBtn)));
      syncWorkbench();
      return;
    }
    if (event.target.closest?.('[data-wb-reset]') && model.available) {
      root.querySelector('[data-wb-case="Base"]')?.click();
      return;
    }
    const mosBtn = event.target.closest?.('[data-ar-mos-preset]');
    if (mosBtn) {
      mosBtn.closest('[data-ar-buyzone]')?.querySelectorAll('[data-ar-mos-preset]').forEach(b => b.setAttribute('aria-pressed', String(b === mosBtn)));
      syncWorkbench();
      return;
    }
    const alertBtn = event.target.closest?.('[data-ar-pin-alert]');
    if (alertBtn) {
      alertBtn.textContent = '✓ Buy Alert Pinned';
      alertBtn.setAttribute('aria-pressed', 'true');
      return;
    }
    const fTabBtn = event.target.closest?.('[data-ar-ftab]');
    if (fTabBtn) {
      finTab = fTabBtn.dataset.arFtab;
      const host = root.querySelector('[data-ar-fin-host]');
      if (host) { host.innerHTML = renderFinancialsCard(company, fin, finTab, finMode); mountInfoTips(host); }
      return;
    }
    const fModeBtn = event.target.closest?.('[data-ar-fmode]');
    if (fModeBtn) {
      finMode = fModeBtn.dataset.arFmode;
      const host = root.querySelector('[data-ar-fin-host]');
      if (host) { host.innerHTML = renderFinancialsCard(company, fin, finTab, finMode); mountInfoTips(host); }
      return;
    }
    const ncat = event.target.closest?.('[data-ar-ncat]');
    if (ncat) {
      const card = ncat.closest('#news-overview');
      const val = ncat.dataset.arNcat;
      card?.querySelectorAll('[data-ar-ncat]').forEach(b => b.setAttribute('aria-pressed', String(b === ncat)));
      card?.querySelectorAll('.ar-news-card').forEach(el => { el.hidden = val !== 'All' && el.dataset.arNewsCat !== val; });
      return;
    }
    const subPill = event.target.closest?.('[data-cr-subsector-pill]');
    if (subPill) {
      subPill.closest('.cr-subsector').outerHTML = renderSubsectorLens(company, Number(subPill.dataset.crSubsectorPill));
      mountInfoTips(root);
      return;
    }
    const navLink = event.target.closest?.('.top-tabs a');
    if (navLink) {
      root.querySelectorAll('.top-tabs a').forEach(a => a.removeAttribute('aria-current'));
      navLink.setAttribute('aria-current', 'location');
    }
    const forecast = root.querySelector('[data-cr-forecast]');
    const estBtn = event.target.closest?.('[data-vr-forecast-metric]');
    if (estBtn && forecast) {
      const src = Number(forecast.querySelector('[data-vr-forecast-source]')?.value || 0);
      forecast.innerHTML = forecastBody(company, src, Number(estBtn.dataset.vrForecastMetric));
    }
  });

  const baseVal = model.available ? calcValuation(model, 'Base') : null;
  const chartConfig = baseVal && config?.currentComparisonAvailable !== false
    ? { ...config, baseResult: { ...(config?.baseResult || {}), value: baseVal.blended }, currentComparisonAvailable: true }
    : config;

  root.addEventListener('mousemove', event => {
    const seg = event.target.closest?.('.stream-stage [data-tip]');
    const stage = event.target.closest?.('.stream-stage');
    const tip = stage?.querySelector('[data-stream-tip]');
    if (!tip) return;
    if (!seg) { tip.style.opacity = '0'; return; }
    const rect = stage.getBoundingClientRect();
    tip.textContent = seg.dataset.tip || '';
    tip.style.left = Math.min(rect.width - 180, Math.max(8, event.clientX - rect.left + 12)) + 'px';
    tip.style.top = Math.max(8, event.clientY - rect.top - 28) + 'px';
    tip.style.opacity = '1';
  });
  root.addEventListener('mouseleave', event => {
    const tip = event.target?.querySelector?.('[data-stream-tip]');
    if (tip) tip.style.opacity = '0';
  }, true);

  mountCandlestickChart(root, company, chartConfig);
  mountPriceEpsChart(root, company);
  mountInfoTips(root);
  mountResearchMotion(root);
}
