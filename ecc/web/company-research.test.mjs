import assert from 'node:assert/strict';
import test from 'node:test';
import {readFileSync} from 'node:fs';
import {renderSnapshotEvidence, renderOperatingLens, renderCompanyResearch, renderModelReconciliation,
  subsectorDriverTitles, subsectorEvidence, renderSubsectorLens, renderScenarioPolicy, renderScenarioComparison,
  mountResearchMotion, clearEditedScenario, renderShareholdingCard, renderPricesSection} from './company-research.js';
import {renderValuationBandsCard} from './research-charts.js';
import {buildValuationModel, calcValuation} from './research-engine.js';

test('historical equity scenarios cannot present a current-price comparison', () => {
  const comparison = renderScenarioComparison({upside:.1,price:100,priceDate:'2026-09-30',currentComparisonAvailable:false});
  assert.match(comparison,/Historical reference-date comparison/);
  assert.match(comparison,/2026-09-30/);
  assert.match(comparison,/Current-price comparison is unavailable/);
  const html = renderCompanyResearch(bank(),{kind:'Lender residual income',output:'lender_equity',
    currentComparisonAvailable:false,currentComparisonBlockedReason:'Later allotment proceeds are unreconciled.',
    baseResult:{value:110,price:100},exact:true},'');
  assert.match(html,/<h2>Historical equity scenario<\/h2>/);
  assert.match(html,/Later allotment proceeds/);
  assert.doesNotMatch(html,/<h2>Intrinsic value<\/h2>/);
  assert.match(renderScenarioComparison({upside:null,price:100}),/unavailable/);
});

test('reference quote dates remain visible and separate from the current chart', () => {
  const html=renderSnapshotEvidence(bank(),{kind:'IT FCFF',referenceDates:{quote:'2026-10-26',financial_statement:'2026-03-31'},
    note:'No stub-period bridge is modeled.'});
  assert.match(html,/Model reference quote: 2026-10-26/);
  assert.match(html,/Financial statement date: 2026-03-31/);
  assert.match(html,/No stub-period bridge/);
  const comparison=renderScenarioComparison({price:100,upside:.2,priceDate:'2026-10-26'});
  assert.match(comparison,/on 2026-10-26/);
  assert.doesNotMatch(renderScenarioComparison({price:100,upside:.2,priceDate:'<script>'}),/<script>/);
});

const bank = () => ({
  symbol: 'TESTBANK', name: 'Test bank', sector: 'Banks', family: 'Banks', basis: 'Standalone',
  sections: [{name: 'Sources', markdown: ''}, {name: 'Ratios', markdown: ''}],
  sourceDates: ['2026-10-30'], bars: [[Date.UTC(2026, 9, 30) / 1000, 98, 102, 97, 100, 1000]],
  annual: {'2025-03': {}, '2026-03': {}}, financialMetrics: [], strengths: [], risks: [],
  ratios: {'2026-03': {ROA: '1.40%', ROE: '12.78%', 'NIM (NII / avg total assets)': '3.21%',
    'Credit cost (provisions / average net advances)': '1.17%'}},
});

test('bank terminal recovery and accounting proxy do not imply capital feasibility', () => {
  const html=renderModelReconciliation({diagnostics:{terminal_contribution_to_dividend_value:1,
    minimum_accounting_capital_proxy:.009497,capital_feasibility_status:'unverified'}});
  assert.match(html,/Terminal contribution to dividend value/);
  assert.match(html,/100%/);
  assert.match(html,/Lowest projected book\/RWA proxy/);
  assert.match(html,/regulatory capital and funding feasibility unverified/);
  assert.match(html,/all dividend value depends on that terminal recovery/);
});

test('unavailable named valuation cases retain their actual reason', () => {
  const html=renderCompanyResearch(bank(),{kind:'Operating FCFF',exact:false,
    baseResult:{value:110,price:100},scenarioCases:[{label:'Base',value:110}],
    scenarioCaseErrors:[{label:'Bear',reason:'A loss terminal requires a recovery model <review>.'}]},'');
  assert.match(html,/Bear scenario unavailable/);
  assert.match(html,/recovery model &lt;review&gt;/);
});

test('snapshot dates remain separate from source dates and show calendar age', () => {
  const html = renderSnapshotEvidence(bank(), {kind: 'Bank residual income', exact: true,
    period: 'FY26 balances · price 2026-10-26'}, new Date('2026-11-17T12:00:00Z'));
  assert.match(html, /30 Oct 2026/);
  assert.match(html, /18 calendar days old/);
  assert.match(html, /FY26/);
  assert.match(html, /price 2026-10-26/);
  assert.doesNotMatch(html, /live price|updated today|NaN|undefined/);
});

test('NSE quote age crosses midnight in India rather than the viewer or UTC zone', () => {
  const company={...bank(),bars:[[Date.UTC(2026,10,17)/1000,1,1,1,1,0]]};
  for(const [clock,age] of [['2026-11-17T18:29:59Z',0],['2026-11-17T18:30:00Z',1],['2026-11-18T00:00:00Z',1]]) {
    const html=renderSnapshotEvidence(company,{},new Date(clock));
    assert.match(html,new RegExp(`${age} calendar day${age===1?'':'s'} old`));
    assert.match(html,/17 Nov 2026/);
  }
});

test('missing prices/models and future observations are explicit', () => {
  const company = bank();
  company.bars = [];
  company.annual = {};
  const missing = renderSnapshotEvidence(company, null, new Date('2026-11-17T00:00:00Z'));
  assert.match(missing, /No dated price series/);
  assert.match(missing, /Model unavailable/);
  assert.doesNotMatch(missing, /NaN|undefined|₹0/);
  company.bars = bank().bars;
  assert.match(renderSnapshotEvidence(company, null, new Date('2026-10-29T00:00:00Z')), /Future-dated observation/);
});

test('operating lens preserves the ratio basis and never substitutes an older period', () => {
  const html = renderOperatingLens(bank(), '2026-03');
  assert.match(html, /1\.40%/);
  assert.match(html, /NIM \(NII \/ avg total assets\)/);
  assert.match(html, /1\.17%/);
  assert.equal(renderOperatingLens(bank(), '2027-03'), '');
  assert.equal(renderOperatingLens(bank()), '');
});

test('multiple sensitivities are not labelled intrinsic value', () => {
  const html = renderCompanyResearch(bank(), {output: 'earnings_multiple', kind: 'Published EPS × P/E sensitivity',
    baseResult: {value: 250, price: 100}, exact: true}, '');
  assert.match(html, /Valuation sensitivity/);
  assert.match(html, /does not reproduce the publisher/);
  assert.doesNotMatch(html, /<h2>Intrinsic value<\/h2>/);
});

test('negative equity values and untrusted text are preserved safely', () => {
  const company = bank();
  company.basis = '<img src=x onerror=alert(1)>';
  const html = renderCompanyResearch(company, {kind: 'Bank residual income', baseResult: {value: -20, price: 100}, exact: true}, '');
  assert.match(html, /₹-20/);
  assert.match(html, /negative equity value/);
  const evidence = renderSnapshotEvidence(company, {kind: '<script>alert(1)</script>'});
  assert.doesNotMatch(evidence, /<script>|<img/);
  assert.match(evidence, /&lt;script&gt;/);
});

test('bank reconciliation displays small differences without rounding them to zero', () => {
  const html = renderModelReconciliation({diagnostics: {residual_income_value_per_share: 250.004,
    ddm_value_per_share: 250, clean_surplus_difference_per_share: .004, shares: 382, shares_unit: 'crore'}});
  assert.match(html, /Dividend-discount value/);
  assert.match(html, /₹0\.004/);
  assert.match(html, /crore shares/);
  assert.match(html, /does not verify the source data/);
  const tiny = renderModelReconciliation({diagnostics: {clean_surplus_difference_per_share: 1e-10}});
  assert.match(tiny, /&lt; ₹0\.000001/);
});

test('enterprise bridge preserves units, negative values and terminal contributions above 100%', () => {
  const html = renderModelReconciliation({diagnostics: {enterprise_value_crore: 1000, equity_value_crore: 900,
    terminal_contribution_to_enterprise_value: 1.25, shares: 100, shares_unit: 'million',
    price_implied_usd_growth: .075}});
  assert.match(html, /₹-100/);
  assert.match(html, /INR crore/);
  assert.match(html, /million shares/);
  assert.match(html, /125%/);
  assert.match(html, /7\.5% per year/);
});

test('missing diagnostics are omitted and a null implied growth stays unavailable', () => {
  assert.equal(renderModelReconciliation({}), '');
  assert.equal(renderModelReconciliation({diagnostics: {}}), '');
  assert.equal(renderModelReconciliation({diagnostics: {shares: NaN, enterprise_value_crore: Infinity}}), '');
  const html = renderModelReconciliation({diagnostics: {price_implied_usd_growth: null}});
  assert.match(html, /Unavailable/);
  assert.match(html, /No solution within the tested growth range/);
  assert.doesNotMatch(html, /0%|null|undefined|NaN/);
});

test('subsector evidence preserves insurer periods, units, source links and different-length comparators', () => {
  const company = {...bank(), coverage: true, subtype: 'GENERAL_INSURANCE', sections: [{name: 'Sources', markdown: '', html: ''},
    {name: 'Premium retention and claims', markdown: '| Measure | H1 FY27 | FY26 full year | Source |\n|---|---|---|---|\n| Premium | ₹232bn | ₹405bn | Different-length periods; not YoY |',
      html: '<table><thead><tr><th>Measure</th><th>H1 FY27</th><th>FY26 full year</th></tr></thead><tbody><tr><td>Premium</td><td>₹232bn</td><td>₹405bn</td></tr></tbody></table><p>Different-length periods; not a YoY comparison. <a href="https://nseindia.com/issuer.pdf">Issuer source</a></p>'}]};
  const evidence = subsectorEvidence(company);
  assert.equal(evidence[0].status, 'captured_numeric');
  const html = renderSubsectorLens(company);
  for (const text of ['H1 FY27', 'FY26 full year', '₹232bn', '₹405bn', 'not a YoY comparison', 'https://nseindia.com/issuer.pdf', 'as-spark-card', 'ar-tip-btn']) assert.ok(html.includes(text), text);
  assert.doesNotMatch(html, /growth rate|NaN|undefined|Full disclosure &amp; context|Original company sources/);
});

test('missing operating inputs retain their actual reason and are not converted into zero', () => {
  const company = {...bank(), coverage: true, subtype: 'COAL_ORE_MINING', sections: [{name: 'Lignite economics and payout',
    markdown: 'No matched lignite sales volume and realisation were found. Do not invent a mine margin.\n\n| Measure | FY26 |\n|---|---|\n| PAT | ₹990.81 crore |',
    html: '<p>No matched lignite sales volume and realisation were found. Do not invent a mine margin.</p>'}]};
  assert.equal(subsectorEvidence(company)[0].status, 'partial_numeric');
  const html = renderSubsectorLens(company);
  assert.match(html, /Inputs not captured in this disclosure/);
  assert.match(html, /No matched lignite sales volume/);
  assert.doesNotMatch(html, /₹0|0 tonnes/);
});

test('narrative pipeline evidence remains qualitative and invalid selections safely reset', () => {
  const company = {...bank(), coverage: true, subtype: 'PHARMA_RND', sections: [{name: 'Pipeline',
    markdown: '| Molecule | Stage |\n|---|---|\n| SCD-153 | Phase Ib patient study |',
    html: '<p>Clinical phases reflect the January 2026 update, not completed outcomes.</p>'}]};
  assert.equal(subsectorEvidence(company)[0].status, 'source_narrative');
  assert.match(renderSubsectorLens(company, 999), /January 2026/);
  assert.match(renderSubsectorLens(company, NaN), /Source narrative/);
  assert.equal(renderSubsectorLens({...company, coverage: false}), '');
  assert.match(renderSubsectorLens({...company, sections: []}), /not captured in this research snapshot/);
});

test('all published companies across covered subtypes retain specialized evidence', () => {
  const registry = JSON.parse(readFileSync(new URL('./data/registry.json', import.meta.url), 'utf8'));
  const subtypes = new Set();
  let companies = 0;
  for (const row of registry.filter(row => row[4])) {
    const research = JSON.parse(readFileSync(new URL(`./data/research/${encodeURIComponent(row[0])}.json`, import.meta.url), 'utf8'));
    const company = {coverage: true, subtype: row[3], sections: research.sections};
    assert.ok(subsectorDriverTitles[row[3]], `${row[0]} subtype mapping`);
    assert.ok(subsectorEvidence(company).length > 0, `${row[0]} actual specialized sections`);
    assert.match(renderSubsectorLens(company), /Sector-Specific Operating Drivers/);
    subtypes.add(row[3]); companies++;
  }
  assert.ok(companies >= 300, `Expected >= 300 covered companies, got ${companies}`);
  assert.ok(subtypes.size >= 40, `Expected >= 40 covered subtypes, got ${subtypes.size}`);
});

test('a numerical year in the header or a programme name does not invent a numerical KPI', () => {
  const company = {...bank(), coverage: true, subtype: 'PHARMA_RND', sections: [{name: 'Pipeline',
    markdown: '| Programme | 2026 |\n|---|---|\n| 153 | Phase Ib initiated |', html: '<p>Phase Ib initiated.</p>'}]};
  assert.equal(subsectorEvidence(company)[0].status, 'source_narrative');
});

test('subsector selection preserves the selected hospital disclosure and original clinical scope', () => {
  const company = {...bank(), coverage: true, subtype: 'HOSPITALS', sections: [
    {name: 'Operating metrics', markdown: '| Metric | Q1 FY27 |\n|---|---|\n| Occupancy | 70% |', html: '<p>Owned hospital occupancy: 70%.</p>'},
    {name: 'Capacity additions', markdown: '| Metric | Q1 FY27 |\n|---|---|\n| Beds | 9,857 |', html: '<p>9,857 operational beds including managed hospitals and AHLL; a broader scope.</p>'}]};
  const html = renderSubsectorLens(company, 1);
  assert.match(html, /value="1" selected>Capacity additions/);
  assert.match(html, /including managed hospitals and AHLL/);
  assert.doesNotMatch(html, /Owned hospital occupancy: 70%/);
});

test('hypothetical lender funding constraints and starting assumptions are visible and escaped', () => {
  const policy = renderScenarioPolicy({note: 'Book-equity / loans is not regulatory capital or RWA.',
    assumptionPolicy: {discount_rate: '12% analyst assumption', capital_ratio: '<b>Accounting</b> capital density'}});
  assert.match(policy, /not regulatory capital or RWA/);
  assert.match(policy, /12% analyst assumption/);
  assert.match(policy, /&lt;b&gt;Accounting/);
  assert.equal(renderScenarioPolicy({}), '');
  const bridge = renderModelReconciliation({diagnostics: {shares: 10, shares_unit: 'crore'},
    capitalRows: [{year: 'Year 1', pat: 100, retained_earnings: 75, dividends: 25, loans: 500,
      unfunded_desired_loans: 20, book_equity_to_loans: .2}]});
  assert.match(bridge, /Amounts in INR crore/);
  assert.match(bridge, /Unfunded desired loans/);
  assert.match(bridge, /20%/);
  assert.match(bridge, /not regulatory capital, CRAR or risk-weighted assets/);
});

function motionFixture() {
  const classes = () => {
    const names = new Set();
    return {add: name => names.add(name), remove: name => names.delete(name), contains: name => names.has(name),
      toggle(name, force) { const enabled = force ?? !names.has(name); enabled ? names.add(name) : names.delete(name); return enabled; }};
  };
  const pause = {setAttribute(name, value) { this[name] = value; }}, replay = {};
  const sections = [{classList: classes()}, {classList: classes()}];
  const root = {classList: classes(), offsetWidth: 400, querySelectorAll: () => sections,
    querySelector: name => name === '[data-cr-pause]' ? pause : replay};
  return {root, pause, replay, sections};
}

test('reduced motion suppresses replay and preference changes preserve a manual pause', () => {
  const oldObserver = globalThis.IntersectionObserver;
  let observed = 0;
  globalThis.IntersectionObserver = class {observe() { observed++; } disconnect() {} unobserve() {}};
  try {
    const f = motionFixture(), preference = {matches: true, addEventListener(name, callback) { this.change = callback; }};
    mountResearchMotion(f.root, preference);
    assert.equal(f.pause.textContent, 'Reduced motion on');
    assert.equal(f.pause.disabled, true);
    assert.equal(f.replay.disabled, true);
    f.replay.onclick();
    assert.equal(observed, 0);
    assert.ok(f.sections.every(section => section.classList.contains('cr-seen')));
    preference.matches = false; preference.change();
    assert.equal(f.pause.disabled, false);
    assert.equal(f.replay.disabled, false);
    assert.equal(observed, 2);
    f.pause.onclick();
    assert.equal(f.pause.textContent, 'Resume motion');
    assert.equal(f.replay.disabled, true);
    preference.matches = true; preference.change();
    preference.matches = false; preference.change();
    assert.equal(f.pause.textContent, 'Resume motion');
    assert.equal(f.pause['aria-pressed'], 'true');
    f.pause.onclick();
    assert.equal(f.pause['aria-pressed'], 'false');
  } finally { globalThis.IntersectionObserver = oldObserver; }
});

test('content remains visible when the browser has no intersection observer', () => {
  const oldObserver = globalThis.IntersectionObserver;
  globalThis.IntersectionObserver = undefined;
  try {
    const f = motionFixture();
    mountResearchMotion(f.root, {matches: false});
    assert.ok(f.sections.every(section => section.classList.contains('cr-seen')));
    assert.equal(f.pause.disabled, false);
  } finally { globalThis.IntersectionObserver = oldObserver; }
});

test('editing a scenario removes stale results, sensitivities and error state', () => {
  const controls = {'#calculate': {disabled: true, textContent: 'Calculating.'}, '#scenario-error': {textContent: 'Old validation error'},
    '#scenario-result': {textContent: 'Old scenario ₹500'}, '#sensitivity': {replaceChildren() { this.cleared = true; }}};
  clearEditedScenario({querySelector: key => controls[key]});
  assert.equal(controls['#calculate'].disabled, false);
  assert.equal(controls['#scenario-error'].textContent, '');
  assert.equal(controls['#scenario-result'].textContent, 'Calculate to apply these assumptions.');
  assert.equal(controls['#sensitivity'].cleared, true);
  assert.doesNotThrow(() => clearEditedScenario({querySelector: () => null}));
});

test('5Y historical valuation bands render metric tabs, stats, and hide EV/EBITDA for banks', () => {
  const sample = (label) => ({
    label,
    series: [['2022-01', 20], ['2023-01', 24], ['2024-01', 28], ['2025-01', 25], ['2026-01', 30], ['2026-12', 26]],
    current: 26, median: 25.5, mean: 25.5, std: 3.1, plus1sd: 28.6, minus1sd: 22.4,
    min: 20, max: 30, percentile: 67, zone: 'Fair',
  });
  const opHtml = renderValuationBandsCard({
    valuationBands: {
      windowYears: 5, skipEvEbitda: false, available: ['pe', 'pb', 'ev_ebitda'],
      metrics: { pe: sample('P/E'), pb: sample('P/B'), ev_ebitda: sample('EV/EBITDA') },
    },
  });
  assert.match(opHtml, /5Y Historical Valuation Bands/);
  assert.match(opHtml, /data-ar-vb-metric="ev_ebitda"/);
  assert.match(opHtml, /5Y Median 25\.5x/);
  assert.match(opHtml, /67th percentile/);

  const bankHtml = renderValuationBandsCard({
    valuationBands: {
      windowYears: 5, skipEvEbitda: true, available: ['pb', 'pe'],
      metrics: { pb: sample('P/B'), pe: sample('P/E') },
    },
  });
  assert.doesNotMatch(bankHtml, /data-ar-vb-metric="ev_ebitda"/);
  assert.match(bankHtml, /omitted for financial institutions/);
  assert.equal(renderValuationBandsCard({}), '');
});

test('shareholding pattern renders quarters, QoQ deltas, and graceful fallback', () => {
  const html = renderShareholdingCard({
    coverage: true,
    shareholding: {
      quarters: [
        {date: '2026-06', label: 'Jun 2026', promoters: 54.48, fiis: 14.54, diis: 22.06, govt: 0.11, public: 8.81, shareholders: 710246},
        {date: '2026-09', label: 'Sep 2026', promoters: 52.68, fiis: 14.36, diis: 22.27, govt: 0.0, public: 10.70, pledge: null, shareholders: 714266},
      ],
      deltas: {promoters: -1.80, fiis: -0.18, diis: 0.21, govt: -0.11, public: 1.89, pledge: null},
      takeaway: 'DIIs increased stake (+0.21 pp QoQ) <script>alert(1)</script>',
    },
  });
  assert.match(html, /Shareholding Pattern/);
  assert.match(html, /7,14,266 shareholders/);
  assert.match(html, /Promoter Pledge %/);
  assert.match(html, /\+0\.21 pp/);
  assert.match(html, /-1\.80 pp/);
  assert.doesNotMatch(html, /<script>/);
  assert.match(renderShareholdingCard({coverage: true}), /not captured in this snapshot/);
  assert.equal(renderShareholdingCard({coverage: false}), '');

  const full = renderCompanyResearch({
    ...bank(),
    coverage: true,
    valuationBands: {
      windowYears: 5, skipEvEbitda: true, available: ['pb'],
      metrics: { pb: { label: 'P/B', series: [['2022-01', 2.1], ['2026-12', 2.4]], current: 2.4, median: 2.3, mean: 2.3, std: 0.2, plus1sd: 2.5, minus1sd: 2.1, min: 2.0, max: 2.8, percentile: 70, zone: 'Fair' } },
    },
    shareholding: {
      quarters: [{date: '2026-09', label: 'Sep 2026', promoters: 0, fiis: 40, diis: 43, govt: 0, public: 17}],
      deltas: {promoters: 0, fiis: -1.5, diis: 1.5, govt: 0, public: 0, pledge: null},
      takeaway: 'DIIs increased stake.',
    },
  }, {}, '');
  assert.match(full, /data-ar-vbands-host/);
  assert.match(full, /data-ar-shareholding-host/);
  assert.match(full, /data-ar-peps-host/);
  assert.match(full, /data-ar-exec-host/);
});

test('core listings render full-width chart and TTM fundamentals card when present', () => {
  const withTtm = renderCompanyResearch({
    symbol: 'AXISCADES',
    name: 'AXISCADES Technologies Ltd.',
    sector: 'Capital Goods',
    coverage: false,
    bars: [[1733184000, 1880, 1920, 1875, 1902, 10000], [1733270400, 1900, 1925, 1890, 1902, 12000]],
    liveFundamentals: {
      marketCapCr: 8128,
      trailingPe: 48.2,
      priceToBook: 6.4,
      roePct: 2.4,
      operatingMarginPct: 14.1,
      deRatio: 0.42,
      revenueGrowthPct: 18.5,
      updatedAt: '2026-12-04',
    },
    analystConsensus: { mean: 2150, analysts: 4 },
  }, {}, '');
  assert.match(withTtm, /<section id="market-overview" class="cr-section cr-reveal">/);
  assert.match(withTtm, /data-ar-candle-host/);
  assert.match(withTtm, /TTM Fundamentals &amp; Snapshot/);
  assert.match(withTtm, /Market Cap/);
  assert.match(withTtm, /Trailing P\/E/);
  assert.match(withTtm, /48\.2x/);
  assert.match(withTtm, /Analyst Target/);
  assert.match(withTtm, /\+13%/);

  const bare = renderCompanyResearch({
    symbol: 'BARECO',
    name: 'Bare Co Ltd.',
    sector: 'Services',
    coverage: false,
    bars: [],
  }, {}, '');
  assert.doesNotMatch(bare, /TTM Fundamentals &amp; Snapshot/);
});

test('insurers unlock Residual Income + P/B valuation using liveFundamentals market cap and premium revenue', () => {
  const insurer = {
    symbol: 'LICI',
    name: 'Life Insurance Corporation of India',
    sector: 'Financial Services',
    subtype: 'LIFE_INSURANCE',
    coverage: true,
    bars: [[1733184000, 400, 410, 398, 405, 10000]],
    liveFundamentals: { marketCapCr: 256415, trailingPe: 8.3, priceToBook: 3.04, roePct: 40.6 },
    annual: {
      '2025-03': { 'Gross premium income': '850000', 'Net profit': '40000', 'Total equity': '85000' },
      '2026-03': { 'Gross premium income': '900000', 'Net profit': '45000', 'Total equity': '110000' },
    },
    ratios: {},
    sections: [
      { name: 'Profile and quote', markdown: '| Metric | Value |\n|---|---|\n| Face Value | ₹10 |' },
      { name: 'Annual', markdown: '| ₹ crore | Mar 2025 | Mar 2026 |\n|---|---|\n| Gross premium income | 850000 | 900000 |\n| Net profit | 40000 | 45000 |' },
      { name: 'Balance sheet', markdown: '| ₹ crore | Mar 2025 | Mar 2026 |\n|---|---|\n| Total equity | 85000 | 110000 |' },
    ],
  };
  const model = buildValuationModel(insurer, null);
  assert.equal(model.available, true);
  assert.equal(model.methodLabel, 'Residual Income + P/B (Insurer)');
  const val = calcValuation(model, 'Base');
  assert.ok(Number.isFinite(val.blended) && val.blended > 0);
  const html = renderCompanyResearch(insurer, {}, '');
  assert.match(html, /Model Output \(Illustrative\)/);
  assert.match(html, /Model vs\. CMP: [+-]?\d+\.\d% \(illustrative\)/);
  assert.match(html, /☆ Pin Price Alert/);
  assert.match(html, /Discounted Input Level/);
  assert.match(html, /Profitability score \(formula\)/);
  assert.match(html, /Solvency score \(formula\)/);
});

test('renderShareholdingCard renders major named holders, escapes HTML, and collapses >8 rows', () => {
  const html = renderShareholdingCard({
    coverage: true,
    shareholding: {
      quarters: [{ date: '2026-09', label: 'Sep 2026', promoters: 44.3, fiis: 26.2, diis: 11.3, govt: 0, public: 18.2, pledge: 12.25 }],
      deltas: { promoters: 0, fiis: 0, diis: 0, govt: 0, public: 0, pledge: 0 },
      holdersDate: 'Sep 2026',
      holders: [
        { name: 'Promoter Co <script>x</script>', group: 'promoter', pct: 25.5, pledge: 10.2 },
        { name: 'Deepinder Goyal', group: 'founder', pct: 4.4 },
        { name: 'SBI Mutual Fund', group: 'dii', pct: 4.1 },
        { name: 'Vanguard Fund', group: 'fii', pct: 3.5 },
        { name: 'President of India', group: 'govt', pct: 2.1 },
        { name: 'Holder 6', group: 'public', pct: 1.9 },
        { name: 'Holder 7', group: 'public', pct: 1.7 },
        { name: 'Holder 8', group: 'public', pct: 1.5 },
        { name: 'Holder 9 Hidden', group: 'public', pct: 1.2 },
      ],
    },
  });
  assert.match(html, /Major Shareholders/);
  assert.match(html, /NSE XBRL · Sep 2026/);
  assert.match(html, /Promoter Co &lt;script&gt;x&lt;\/script&gt;/);
  assert.doesNotMatch(html, /<script>x<\/script>/);
  assert.match(html, /Founder \/ Dir/);
  assert.match(html, /Pledged 10\.2%/);
  assert.match(html, /<details class="shp-more"><summary>Show all 9 disclosed holders<\/summary>/);
  assert.match(html, /Holder 9 Hidden/);
});

test('Prices section supports Target Price vs Research Reports views, empty consensus fallback, and elaborate Business Overview', () => {
  const reports = Array.from({ length: 7 }, (_, i) => ({
    kind: 'Broker Report',
    publisher: `Broker ${i + 1}`,
    title: `Initiation Note ${i + 1}`,
    date: '2026-12-01',
    url: `https://example.com/r${i + 1}`,
    target: 200 + i * 10,
    stance: 'Buy',
    thesis: `Thesis ${i + 1}`,
  }));
  const co = {
    ...bank(),
    coverage: true,
    intro: 'First sentence of business profile. Second sentence with market position details.',
    strengths: [{ title: 'Deposit Franchise', detail: 'Granular retail deposits. CASA ratio stays resilient across cycles.' }],
    risks: [{ title: 'Margin Pressure', detail: 'Funding cost normalization. Credit growth lags deposit repricing.' }],
    researchPapers: reports,
  };
  const defHtml = renderCompanyResearch(co, {}, '');
  assert.match(defHtml, /<h2>Target Price<\/h2>/);
  assert.match(defHtml, /12 Month Forecast/);
  assert.doesNotMatch(defHtml, /Prices ·|data-ar-pview|data-ar-pfresh|data-ar-pstance|data-ar-nsrc|data-ar-ncat|Full Business Profile|Broker 7/);
  assert.match(defHtml, /Second sentence with market position details/);
  assert.match(defHtml, /CASA ratio stays resilient across cycles/);
  assert.match(defHtml, /Reported Strengths &amp; Risks \(from filings\)/);
  assert.match(defHtml, /No consensus rating/);

  const repHtml = renderPricesSection(co, { price: 100 }, 120, 'reports');
  assert.match(repHtml, /<h2>Research Reports<\/h2>/);
  assert.doesNotMatch(repHtml, /Prices ·|Latest Quarter|All Reports|data-ar-pstance|data-ar-pfresh/);
  assert.match(repHtml, /Broker 7/);

  const noConsCo = {
    ...co,
    researchPapers: [{ publisher: 'Credit Desk', title: 'Update', date: '2026-12-01', stance: 'Report', kind: 'Filing' }],
    news: [
      { sourceType: 'news', tag: 'Market News', headline: 'Q3 Margin Beat', date: '2026-12-01', summary: 'Strong quarter.' },
      { sourceType: 'filing', tag: 'Earnings', headline: 'Financial Results', date: '2026-11-30', summary: 'Filed XBRL.' },
      { sourceType: 'filing', tag: 'Procedural', isNoise: true, headline: 'Trading Window Closure', date: '2026-11-28', summary: 'Routine.' },
    ],
  };
  const noConsHtml = renderCompanyResearch(noConsCo, {}, '');
  assert.match(noConsHtml, /Analyst Consensus Target Unavailable/);
  assert.match(noConsHtml, /No consensus rating/);
  assert.doesNotMatch(noConsHtml, /data-ar-pview/);
  assert.match(noConsHtml, /data-ar-news-filter/);
  assert.match(noConsHtml, /All curated signals \(2\)/);
  assert.match(noConsHtml, /By Source/);
  assert.match(noConsHtml, /By Topic/);
  assert.match(noConsHtml, /All filings incl\. routine \(\+1\)/);
  assert.match(defHtml, /id="ar-news-window"[^>]*hidden/);
  assert.match(defHtml, /id="ar-biz-window"[^>]*hidden/);
  const descCo = {
    ...bank(),
    coverage: true,
    subtype: 'IT_SERVICES',
    sections: [{
      name: 'Talent and delivery',
      markdown: '| Metric | Q2 FY27 | Q1 FY27 | Q2 FY26 |\n|---|---|---|---|\n| Headcount | 11,142 | 11,057 | 11,892 |',
      html: '',
    }],
  };
  const lensDesc = renderSubsectorLens(descCo);
  assert.match(lensDesc, /<strong[^>]*>11,142<\/strong>/);
  assert.match(lensDesc, /<span>Q2 FY26<\/span><span>Q2 FY27<\/span>/);
});
