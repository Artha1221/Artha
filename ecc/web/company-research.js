import {
  definitions, metricValue, monetaryUnit, groupedChart, forecastBody, scenarioPoints,
} from './visual-research.js';
import {
  SECTOR_NUANCES, GLOSSARY, labelWithTip, labelWithContextTip, infoTip, extractNuanceHighlights, mountInfoTips,
} from './glossary-nuances.js';
import {
  renderCandlestickCard, mountCandlestickChart, renderPriceEpsCard, mountPriceEpsChart,
  renderValuationBandsCard, mountValuationBands,
} from './research-charts.js?v=ntm';
import {
  extractStatements, buildValuationModel, shiftParams, calcValuation, impliedGrowth, computeRealScores, computeAlphaSpreadMetrics, buildHistoricalFvSeries, parseMarkdownTables, periodLabel as enginePeriodLabel,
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
      <h3>${bank ? 'Returns, Margins & Asset Quality' : 'Capital Efficiency & Cash Conversion'}</h3></div>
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
  AUTO_OEM: 'Model launches, volume mix & operating leverage', CV_TRACTOR_OEM: 'Freight cycles, farm demand & utilisation',
  AUTO_ANCILLARY: 'OEM schedules, content per vehicle & exports', TYRES: 'Replacement share, rubber spreads & utilisation',
  FMCG_STAPLES: 'Volume growth, rural distribution & gross margin', ALCOBEV: 'Prestige mix, state excise & glass costs',
  AGRI_PROCESSING: 'Crushing spreads, procurement & inventory turns', CONSUMER_PRODUCTS: 'Channel reach, seasonality & premiumisation',
  RETAIL: 'Same-store growth, store rollout & working capital', HOTELS: 'Occupancy, ARR pricing & asset-light management',
  RESTAURANTS: 'SSSG, store unit economics & delivery mix', CONSUMER_SERVICES: 'Customer acquisition, repeat rate & unit margin',
  MEDIA: 'Ad cycle, subscription mix & content amortisation', TEXTILES: 'Export orders, cotton spreads & capacity utilisation',
  FOREST_MATERIALS: 'Pulp integration, packaging demand & paper spreads', SPECIALTY_CHEMICALS: 'Realisations, backward integration & capex turns',
  FERTILISERS_AGROCHEMICALS: 'Subsidy receivables, monsoon & inventory days', COMMODITY_TRADING: 'Trading spreads, counterparty risk & working capital',
  IT_HARDWARE: 'Product assembly mix, receivables & PLI incentives', TELECOM_OPERATOR: 'ARPU expansion, subscriber mix & spectrum capex',
  TELECOM_INFRA: 'Tenancy ratio, tower additions & energy pass-through', LOGISTICS: 'Container volumes, multimodal mix & terminal turns',
  AVIATION: 'Load factor, CASK-RASK spread & lease obligations', ROLLING_STOCK_CAPGOODS: 'Order backlog, execution cycle & working capital',
  POWER_EQUIPMENT: 'T&D tenders, commodity pass-through & advances', POWER_REGULATED: 'Regulated ROE, capitalisation & tariff recovery',
  POWER_MERCHANT: 'PLF utilisation, merchant tariffs & coal linkage', RENEWABLE_IPP: 'GW additions, PPA tariffs & receivable days',
  UPSTREAM_OIL_GAS: 'Crude realisations, reserve replacement & opex', REFINING_MARKETING: 'GRMs, marketing spreads & inventory gains',
  GAS_TRANSMISSION_LNG: 'Transmission volumes, tariff orders & take-or-pay', CITY_GAS: 'CNG/PNG volume growth, APM gas allocation & margins',
  OIL_SERVICES_LUBES: 'Additive spreads, retail channel & base oil costs', RESIDENTIAL_DEVELOPER: 'Pre-sales velocity, collections & net debt',
  DIVERSIFIED_DEVELOPER: 'Leasing occupancy, WALE & annuity cash flow', RETAIL_MALLS: 'Consumption growth, trading occupancy & rental yields',
  REIT: 'NDCF payout, portfolio occupancy & WALE', CEMENT: 'Capacity utilisation, EBITDA/tonne & power/fuel cost',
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

function parseSubsectorNumber(raw) {
  const txt = String(raw || '').replace(/,/g, '').trim();
  if (!txt || /^(?:—|-|na|n\/a|unavailable|not disclosed)$/i.test(txt)) return null;
  if (/^(?:fy\d+|q\d|h\d|\d{4}$)/i.test(txt)) return null;
  const m = txt.match(/^(?:~|about\s+|over\s+|more than\s+)?(?:[₹$€£]|INR\s*|USD\s*)?([−–+\-]?\d+(?:\.\d+)?)\s*(tn|bn|mn|cr|crore|lakh|%|x|bps)?/i);
  if (!m) return null;
  let n = Number(m[1].replace(/[−–]/g, '-'));
  if (!Number.isFinite(n)) return null;
  const unit = (m[2] || '').toLowerCase();
  const scale = unit === 'tn' ? 1e12 : unit === 'bn' ? 1e9 : (unit === 'cr' || unit === 'crore') ? 1e7 : unit === 'mn' ? 1e6 : unit === 'lakh' ? 1e5 : 1;
  return n * scale;
}

function isPeriodHeader(text) {
  const s = String(text || '').trim();
  return /^(?:FY\s*\d{2,4}|Q[1-4]\s*FY\s*\d{2,4}|H[12]\s*FY\s*\d{2,4}|9M\s*FY\s*\d{2,4}|(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+\d{4}|\d{4})$/i.test(s)
    || /\bfull\s*year\b|\bFY\s*\d{2}\b/i.test(s);
}

function periodKind(text) {
  const s = String(text || '').trim();
  if (/^FY\s*\d{2,4}$/i.test(s)) return 'fy';
  if (/^Q[1-4]\s*FY\s*\d{2,4}$/i.test(s)) return 'q';
  if (/^H[12]\s*FY\s*\d{2,4}$/i.test(s)) return 'h';
  if (/^(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+\d{4}$/i.test(s)) return 'mon';
  return 'mixed';
}

function periodSortKey(text) {
  const s = String(text || '').trim();
  let m = s.match(/^Q([1-4])\s*FY\s*(\d{2,4})$/i);
  if (m) {
    const q = Number(m[1]), fy = m[2].length === 2 ? 2000 + Number(m[2]) : Number(m[2]);
    // Indian FY runs Apr..Mar: Q1=Jun(6), Q2=Sep(9), Q3=Dec(12), Q4=Mar(3 of next cal year)
    return q === 4 ? (fy * 100 + 3) : ((fy - 1) * 100 + q * 3 + 3);
  }
  m = s.match(/^H([12])\s*FY\s*(\d{2,4})$/i);
  if (m) {
    const h = Number(m[1]), fy = m[2].length === 2 ? 2000 + Number(m[2]) : Number(m[2]);
    return h === 1 ? ((fy - 1) * 100 + 9) : (fy * 100 + 3);
  }
  m = s.match(/^FY\s*(\d{2,4})$/i);
  if (m) {
    const fy = m[1].length === 2 ? 2000 + Number(m[1]) : Number(m[1]);
    return fy * 100 + 3;
  }
  m = s.match(/^(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+(\d{4})$/i);
  if (m) {
    const mon = { jan: 1, feb: 2, mar: 3, apr: 4, may: 5, jun: 6, jul: 7, aug: 8, sep: 9, oct: 10, nov: 11, dec: 12 }[m[1].toLowerCase()];
    return Number(m[2]) * 100 + mon;
  }
  return null;
}

function measureUnitKind(raw) {
  const s = String(raw || '').replace(/,/g, '').trim().toLowerCase();
  if (!s) return null;
  if (/%/.test(s)) return 'pct';
  if (/bps\b/.test(s)) return 'bps';
  if (/(?:₹|inr\b).*(?:cr|crore)/.test(s)) return 'inr_cr';
  if (/(?:₹|inr\b).*bn/.test(s)) return 'inr_bn';
  if (/\$|usd\b/.test(s)) return 'usd';
  if (/\bdays?\b/.test(s)) return 'days';
  if (/\bx\b/.test(s)) return 'x';
  return 'num';
}

function renderInlineMarkdown(text) {
  let out = '';
  let last = 0;
  const src = String(text || '');
  const re = /\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)/g;
  for (const m of src.matchAll(re)) {
    out += escape(src.slice(last, m.index).replace(/[*_`]/g, ''));
    out += `<a href="${escape(m[2])}" target="_blank" rel="noopener noreferrer">${escape(m[1])}</a>`;
    last = m.index + m[0].length;
  }
  out += escape(src.slice(last).replace(/[*_`]/g, ''));
  return out;
}

function renderSubsectorVisuals(selected) {
  const plain = s => String(s || '').replace(/\[([^\]]+)\]\([^)]+\)/g, '$1').replace(/[*_`]/g, '').trim();
  const isContextCol = h => /what it means|read it as|context|why it matters|why it moves|definition|explanation|note|source|how the company competes|comment/i.test(h);

  // Extract safe prose commentary from HTML outside tables, or fallback to markdown prose lines
  let proseHtml = '';
  const rawHtml = String(selected.html || '');
  const withoutTables = rawHtml.replace(/<table[\s\S]*?<\/table>/gi, '').trim();
  if (/<(?:p|ul|ol|li)\b/i.test(withoutTables)) {
    proseHtml = `<div class="sub-prose">${withoutTables}</div>`;
  } else {
    const paras = String(selected.markdown || '')
      .split(/\n\s*\n/)
      .filter(b => b.trim() && !/^\s*[|#>]/.test(b))
      .map(b => `<p>${renderInlineMarkdown(b.trim())}</p>`);
    if (paras.length) proseHtml = `<div class="sub-prose">${paras.join('')}</div>`;
  }

  const tables = parseMarkdownTables(selected.markdown || '');
  if (!tables.length) {
    return proseHtml || '<p class="cr-note">Operating disclosure narrative is shown above.</p>';
  }

  const visualBlocks = tables.map(tbl => {
    const hdr = (tbl[0] || []).map(plain);
    const bodyRows = tbl.slice(1).filter(r => r.some(c => plain(c)));
    if (hdr.length < 2 || !bodyRows.length) return '';

    const ctxIdx = [];
    const valIdx = [];
    for (let i = 1; i < hdr.length; i++) {
      if (isContextCol(hdr[i])) ctxIdx.push(i);
      else valIdx.push(i);
    }

    const numCols = valIdx.filter(i => {
      let hits = 0;
      for (const r of bodyRows) {
        if (parseSubsectorNumber(plain(r[i])) !== null) hits++;
      }
      return hits > 0;
    });

    const periodCols = numCols.filter(i => isPeriodHeader(hdr[i]));
    const kinds = new Set(periodCols.map(i => periodKind(hdr[i])));
    const uniformPeriods = periodCols.length >= 2 && kinds.size === 1 && !kinds.has('mixed');

    // Case A: Multi-period series (>=2 numeric columns with mostly period headers or >=3 columns)
    if (periodCols.length >= 2 || (numCols.length >= 3 && ctxIdx.length <= 1)) {
      let cols = (periodCols.length >= 2 ? periodCols : numCols).slice();
      if (uniformPeriods && cols.length >= 2) {
        const firstKey = periodSortKey(hdr[cols[0]]);
        const lastKey = periodSortKey(hdr[cols.at(-1)]);
        if (firstKey !== null && lastKey !== null && firstKey > lastKey) {
          cols = [...cols].sort((a, b) => (periodSortKey(hdr[a]) ?? 0) - (periodSortKey(hdr[b]) ?? 0));
        }
      }
      const chartSeries = [];
      let chartUnit = null;
      const cards = bodyRows.slice(0, 12).map(row => {
        const label = plain(row[0]);
        const ctx = ctxIdx.map(ci => plain(row[ci])).filter(Boolean).join(' · ');
        const pts = cols.map(ci => {
          const raw = plain(row[ci]);
          return { p: hdr[ci], raw, num: parseSubsectorNumber(raw) };
        }).filter(x => x.raw && !/^(?:—|-|na|n\/a)$/i.test(x.raw));
        const numPts = pts.filter(x => Number.isFinite(x.num));
        if (!label || !pts.length) return '';
        const latest = numPts.at(-1) || pts.at(-1);
        const first = numPts[0];
        let deltaPill = '';
        if (uniformPeriods && numPts.length >= 2 && first && latest && Number.isFinite(first.num) && Number.isFinite(latest.num) && first.num !== 0) {
          const pct = ((latest.num - first.num) / Math.abs(first.num)) * 100;
          if (Math.abs(pct) < 500) {
            const adverseUp = /attrition|gnpa|nnpa|npa|slippage|credit cost|cost of fund|leverage|pledge|debt|churn/i.test(label);
            const cls = (pct >= 0) ? (adverseUp ? 'bad' : 'good') : (adverseUp ? 'good' : 'bad');
            deltaPill = `<span class="pill ${cls} mono" style="font-size:10.5px">${pct >= 0 ? '+' : ''}${pct.toFixed(1)}%</span>`;
          }
        }
        const rowUnit = measureUnitKind(latest?.raw);
        if (uniformPeriods && cols.length >= 3 && numPts.length === cols.length && chartSeries.length < 3) {
          if (!chartUnit && rowUnit) chartUnit = rowUnit;
          if (rowUnit && rowUnit === chartUnit) {
            const palette = ['revenue', 'profit', 'cash'];
            chartSeries.push({ key: palette[chartSeries.length], label, values: numPts.map(x => x.num) });
          }
        }
        const mx = Math.max(1, ...numPts.map(x => Math.abs(x.num)));
        const bars = numPts.length ? `<div class="as-spark-bars">${numPts.map(x => `<div class="as-spark-col" title="${escape(x.p)}: ${escape(x.raw)}" style="height:${x.num === 0 ? 4 : Math.max(8, Math.round((Math.abs(x.num) / mx) * 100))}%;background:var(--ar-${x.num >= 0 ? 'accent' : 'bad'})"></div>`).join('')}</div>` : '';
        const periodFooter = uniformPeriods && pts.length > 1
          ? `<div style="display:flex;justify-content:space-between;font-size:10px;color:var(--ar-muted)"><span>${escape(pts[0].p)}</span><span>${escape(pts.at(-1).p)}</span></div>`
          : `<div class="sub-period-chips">${pts.map(x => `<span><small>${escape(x.p)}</small><b class="mono">${escape(x.raw)}</b></span>`).join('')}</div>`;
        return `<div class="as-spark-card">
          <div class="as-spark-head"><small style="color:var(--ar-muted);font-weight:600">${labelWithContextTip(label, ctx)}</small>${deltaPill}</div>
          <strong class="mono" style="font-size:16px">${escape(latest.raw)}</strong>
          ${bars}
          ${periodFooter}
        </div>`;
      }).filter(Boolean);

      const multiChart = uniformPeriods && chartSeries.length >= 2
        ? `<div style="margin-bottom:12px">${groupedChart(cols.map(ci => hdr[ci]), chartSeries, `${selected.name} trend`, '')}</div>`
        : '';
      const headCards = cards.slice(0, 6).join('');
      const extraCards = cards.length > 6 ? `<details class="ar-snap-details" style="margin-top:12px;margin-bottom:0"><summary>View ${cards.length - 6} more operating indicators</summary><div class="as-spark-grid sub-kpi-grid" style="margin-top:10px">${cards.slice(6).join('')}</div></details>` : '';
      return multiChart + (headCards ? `<div class="as-spark-grid sub-kpi-grid">${headCards}</div>` : '') + extraCards;
    }

    // Case B: Key-value numeric KPIs (with optional YoY / % share / (i) context column)
    if (numCols.length >= 1) {
      const mainIdx = numCols[0];
      const auxCols = valIdx.filter(i => i !== mainIdx);
      const parsedVals = bodyRows.map(r => parseSubsectorNumber(plain(r[mainIdx]))).filter(Number.isFinite);
      const maxAbs = Math.max(1, ...parsedVals.map(Math.abs));
      const allPct = bodyRows.every(r => !plain(r[mainIdx]) || /%/.test(plain(r[mainIdx])));
      const cards = bodyRows.slice(0, 16).map(row => {
        const label = plain(row[0]);
        const valRaw = plain(row[mainIdx]) || auxCols.map(ci => plain(row[ci])).find(Boolean) || '';
        const ctxParts = [
          ...auxCols.filter(ci => !/change|yoy|share|growth|%/i.test(hdr[ci])).map(ci => `${hdr[ci]}: ${plain(row[ci])}`),
          ...ctxIdx.map(ci => plain(row[ci])),
        ].filter(x => x && !/: $/.test(x));
        const badgeCol = auxCols.find(ci => /change|yoy|share|growth|status|pro\s*\/\s*con/i.test(hdr[ci]) && plain(row[ci]));
        const badgeTxt = badgeCol !== undefined ? plain(row[badgeCol]) : '';
        const badgeCls = /^-|decline|down|weak|con\b/i.test(badgeTxt) ? 'bad' : /^\+|grow|up|gain|pro\b/i.test(badgeTxt) ? 'good' : '';
        const nVal = parseSubsectorNumber(valRaw);
        const showTrack = allPct && Number.isFinite(nVal) && nVal >= 0 && nVal <= 100;
        const barPct = showTrack ? Math.round(nVal) : 0;
        if (!label || !valRaw) return '';
        return `<div class="as-spark-card sub-kpi-card">
          <div class="as-spark-head"><small style="color:var(--ar-muted);font-weight:600">${labelWithContextTip(label, ctxParts.join(' · '))}</small>${badgeTxt ? `<span class="pill ${badgeCls} mono" style="font-size:10.5px">${escape(badgeTxt)}</span>` : ''}</div>
          <strong class="mono" style="font-size:16px">${escape(valRaw)}</strong>
          ${hdr[mainIdx] && hdr[mainIdx].toLowerCase() !== 'value' && hdr[mainIdx].toLowerCase() !== 'measure' ? `<span style="font-size:11px;color:var(--ar-muted)">${escape(hdr[mainIdx])}</span>` : ''}
          ${showTrack ? `<div class="shp-holder-track" style="margin-top:auto"><span style="width:${barPct}%;background:var(--ar-accent)"></span></div>` : ''}
        </div>`;
      }).filter(Boolean);
      const headCards = cards.slice(0, 6).join('');
      const extraCards = cards.length > 6 ? `<details class="ar-snap-details" style="margin-top:12px;margin-bottom:0"><summary>View ${cards.length - 6} more operating indicators</summary><div class="as-spark-grid sub-kpi-grid" style="margin-top:10px">${cards.slice(6).join('')}</div></details>` : '';
      if (headCards) return `<div class="as-spark-grid sub-kpi-grid">${headCards}</div>${extraCards}`;
    }

    // Case C: Qualitative / pipeline / strategy cards
    const narrCards = bodyRows.slice(0, 12).map(row => {
      const title = plain(row[0]);
      if (!title) return '';
      const badge = hdr.length >= 2 ? plain(row[1]) : '';
      const rest = hdr.slice(2).map((h, idx) => {
        const v = plain(row[idx + 2]);
        return v ? `<div><small>${escape(h)}:</small> <span>${escape(v)}</span></div>` : '';
      }).filter(Boolean).join('');
      const ctx = ctxIdx.map(ci => plain(row[ci])).filter(Boolean).join(' · ');
      return `<article class="sub-narr-card">
        <div class="sub-narr-head"><strong>${labelWithContextTip(title, ctx)}</strong>${badge ? `<span class="pill">${escape(badge)}</span>` : ''}</div>
        ${rest ? `<div class="sub-narr-body">${rest}</div>` : ''}
      </article>`;
    }).filter(Boolean);
    const headNarr = narrCards.slice(0, 4).join('');
    const extraNarr = narrCards.length > 4 ? `<details class="ar-snap-details" style="margin-top:12px;margin-bottom:0"><summary>View ${narrCards.length - 4} more disclosure notes</summary><div class="sub-narr-grid" style="margin-top:10px">${narrCards.slice(4).join('')}</div></details>` : '';
    return headNarr ? `<div class="sub-narr-grid">${headNarr}</div>${extraNarr}` : '';
  }).filter(Boolean).join('');

  return visualBlocks + (proseHtml ? `<details class="ar-snap-details" style="margin-top:14px;margin-bottom:0"><summary>Filing commentary &amp; sector context</summary><div style="margin-top:8px">${proseHtml}</div></details>` : '');
}

export function renderSubsectorLens(company, index = 0) {
  if (!company.coverage || !subsectorDriverTitles[company.subtype]) return '';
  const evidence = subsectorEvidence(company), selected = evidence[index] || evidence[0];
  const nuance = SECTOR_NUANCES[company.subtype];
  const highlights = extractNuanceHighlights(company, evidence);
  const watches = (nuance?.watchTerms || []).map(t => GLOSSARY[t] ? `<span class="chip">${escape(GLOSSARY[t].title.split(' · ')[0])} ${infoTip(t)}</span>` : '').filter(Boolean).join('');
  const sectorBrief = (nuance?.whyDifferent || watches) ? `<details class="ar-snap-details" style="margin-top:12px;margin-bottom:0">
    <summary>Why these sector drivers matter &amp; glossary</summary>
    ${nuance?.whyDifferent ? `<p class="ar-nuance-why" style="margin:8px 0 10px">${escape(nuance.whyDifferent)}</p>` : ''}
    ${watches ? `<div class="sr-watch-terms">${watches}</div>` : ''}
  </details>` : '';
  const hlGrid = highlights.length ? `<div class="ar-grid-4" style="margin-bottom:14px">${highlights.map(item => `<div class="stat-tile ar-nuance-item"><small>${labelWithTip(item.label)}</small><strong class="mono" style="font-size:16px">${escape(item.value)}</strong><span>${escape([item.period, item.sourceSection].filter(Boolean).join(' · '))}</span></div>`).join('')}</div>` : '';
  if (!selected) return `<div class="cr-panel ar-card cr-subsector ar-nuance-box">
    <div class="cr-panel-head"><div><span class="cr-eyebrow sr-only">SUBSECTOR OPERATING DRIVERS</span>
      <h2>Sector-Specific Operating Drivers</h2>
      <p style="margin:3px 0 0;font-size:13px;color:var(--ar-muted)">${escape(subsectorDriverTitles[company.subtype])}</p></div>
      <span class="pill good">${escape(company.sector || company.subtype)}</span></div>
    ${hlGrid}
    ${sectorBrief}
    <p class="cr-note" style="margin:10px 0 0">Subsector operating disclosures are not captured in this research snapshot.</p></div>`;
  const status = { captured_numeric: 'Visual & contextual', partial_numeric: 'Partial numerical disclosure', source_narrative: 'Source narrative' }[selected.status];
  const plain = text => text.replace(/\[([^\]]+)\]\([^)]+\)/g, '$1').replace(/[*_`]/g, '').trim();
  const pills = evidence.length > 1 ? `<div class="ar-nuance-pills" role="group" aria-label="Operating disclosures">${evidence.map((item, i) =>
    `<button type="button" class="ar-chip" data-cr-subsector-pill="${i}" aria-pressed="${item === selected}">${escape(item.title || item.name)}</button>`).join('')}</div>` : '';
  const selector = evidence.length > 1 ? `<label class="cr-subsector-select">Operating driver view<select data-cr-subsector>${evidence.map((item, i) =>
    `<option value="${i}" ${item === selected ? 'selected' : ''}>${escape(item.title || item.name)}</option>`).join('')}</select></label>` : '';
  return `<div class="cr-panel ar-card cr-subsector ar-nuance-box" data-subsector-status="${selected.status}">
    <div class="cr-panel-head"><div><span class="cr-eyebrow sr-only">SUBSECTOR OPERATING DRIVERS</span>
      <h2>Sector-Specific Operating Drivers</h2>
      <p style="margin:3px 0 0;font-size:13px;color:var(--ar-muted)">${escape(subsectorDriverTitles[company.subtype])}</p></div>
      <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center"><span class="pill good">${escape(company.sector || company.subtype)}</span><span class="cr-disclosure-status">${status}</span></div></div>
    ${hlGrid}
    ${pills}
    ${selector}
    ${selected.gaps.length ? `<details class="cr-source-gaps"><summary>Inputs not captured in this disclosure</summary>${selected.gaps.map(gap => `<p>${escape(plain(gap))}</p>`).join('')}</details>` : ''}
    <div class="cr-subsector-copy">${renderSubsectorVisuals(selected)}</div>
    ${sectorBrief}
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
    tiles.push(`<div class="stat-tile"><small>Artha Fair Value</small><strong class="mono" data-wb-snap-fv>${rupees(val.blended)}</strong><div style="display:flex;justify-content:space-between;align-items:center;margin-top:6px;gap:6px"><span class="pill ${cls}" data-wb-snap-pill>${escape(tag)}</span><a href="#valuation-overview" style="font-size:11.5px;font-weight:600;color:var(--ar-accent)">Adjust Model →</a></div></div>`);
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
  return `<section class="cr-panel ar-card" aria-label="Executive Summary">
    <div class="card-head"><h2>Executive Summary</h2><div style="display:flex;gap:6px;flex-wrap:wrap">${company.liveFundamentals?.updatedAt ? `<span class="pill good mono" title="Live TTM fundamentals refreshed">Live TTM · ${escape(company.liveFundamentals.updatedAt)}</span>` : ''}<span class="pill good">${escape(company.sector)}</span></div></div>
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

function renderCompBarHTML(baseVal, model) {
  const maxV = Math.max(baseVal.blended || 0, model.price || 0, 1);
  const fvW = ((baseVal.blended / maxV) * 100).toFixed(1);
  const pW = ((model.price / maxV) * 100).toFixed(1);
  const up = baseVal.upsidePct ?? 0;
  const cls = up >= 8 ? 'good' : up <= -8 ? 'bad' : 'warn';
  return `<div class="as-comp-wrap">
    <div class="as-bar-row"><span style="color:var(--ar-muted)">Intrinsic Value</span><div class="as-bar-track"><div class="as-bar-fill" style="width:${fvW}%;background:var(--ar-${cls})"></div></div><b class="mono" style="text-align:right">${rupees(baseVal.blended)}</b></div>
    <div class="as-bar-row"><span style="color:var(--ar-muted)">Market Price</span><div class="as-bar-track"><div class="as-bar-fill" style="width:${pW}%;background:var(--ar-muted);opacity:.6"></div></div><b class="mono" style="text-align:right">${rupees(model.price)}</b></div>
  </div>`;
}

function renderHistFvSvg(pts) {
  if (!pts || pts.length < 2) return '<p class="cr-note" style="margin:0">Insufficient price history for overlay.</p>';
  const w = 620, h = 160, pL = 52, pR = 14, pT = 16, pB = 26, pw = w - pL - pR, ph = h - pT - pB;
  const vals = pts.flatMap(x => [x.price, x.fv]);
  const lo = Math.min(...vals) * 0.92, hi = Math.max(...vals) * 1.06 || 1;
  const xOf = i => (pL + (i / (pts.length - 1)) * pw).toFixed(1);
  const yOf = v => (pT + ph - ((v - lo) / (hi - lo)) * ph).toFixed(1);
  const pPath = pts.map((x, i) => `${i ? 'L' : 'M'}${xOf(i)} ${yOf(x.price)}`).join(' ');
  const fvPath = pts.map((x, i) => `${i ? 'L' : 'M'}${xOf(i)} ${yOf(x.fv)}`).join(' ');
  const last = pts.at(-1);
  const col = last.fv >= last.price ? 'var(--ar-good)' : 'var(--ar-bad)';
  const d0 = date(pts[0].ts), d1 = date(last.ts);
  return `<svg viewBox="0 0 ${w} ${h}" style="width:100%;height:auto;display:block" role="img" aria-label="Historical price versus intrinsic value estimate">
    <line x1="${pL}" y1="${pT + ph}" x2="${w - pR}" y2="${pT + ph}" stroke="var(--ar-border)"/>
    <text x="${pL - 6}" y="${pT + 8}" text-anchor="end" font-size="10" fill="var(--ar-muted)" class="mono">₹${Math.round(hi)}</text>
    <text x="${pL - 6}" y="${pT + ph}" text-anchor="end" font-size="10" fill="var(--ar-muted)" class="mono">₹${Math.round(lo)}</text>
    <path d="${fvPath}" fill="none" stroke="var(--ar-accent)" stroke-width="1.8" stroke-dasharray="5 4"/>
    <path d="${pPath}" fill="none" stroke="${col}" stroke-width="2.2"/>
    <text x="${pL}" y="${h - 6}" font-size="10" fill="var(--ar-muted)">${escape(d0)}</text>
    <text x="${w - pR}" y="${h - 6}" text-anchor="end" font-size="10" fill="var(--ar-muted)">${escape(d1)}</text>
  </svg>
  <div style="display:flex;gap:14px;font-size:11.5px;color:var(--ar-muted);margin-top:4px">
    <span><b style="color:${col}">—</b> NSE Close (${rupees(last.price)})</span>
    <span><b style="color:var(--ar-accent)">--</b> Fundamental Fair Value (${rupees(last.fv)})</span>
  </div>`;
}

function renderWorkbenchMarkup(company, model, fin, histTf = '3y') {
  if (!model.available) {
    return `<div class="cr-panel ar-card">
      <div class="card-head"><h2>Valuation Model</h2><span class="pill warn">Limited Inputs</span></div>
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
  const histPts = buildHistoricalFvSeries(company, fin, model, baseVal.blended, histTf);

  return `<div class="cr-panel ar-card" data-wb-root>
    <div class="card-head">
      <div><h2>Intrinsic Valuation Model</h2><p>${escape(model.methodLabel)} · Interactive scenario analysis for Fair Value, Reverse-DCF, Historical Valuation &amp; Projections</p></div>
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
        <strong style="font-size:13px;display:block;margin-bottom:10px">Intrinsic Value vs. Market Price</strong>
        <div data-wb-compbar>${renderCompBarHTML(baseVal, model)}</div>
      </div>
      <div class="wb-side">
        <strong style="font-size:13px;display:block;margin-bottom:8px">Model Inputs &amp; Equity Bridge</strong>
        <div class="audit-grid" data-wb-audit></div>
      </div>
    </div>

    ${histPts.length >= 2 ? `<div class="wb-side" style="margin-top:14px">
      <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;margin-bottom:8px;flex-wrap:wrap">
        <strong style="font-size:13px">Historical Price vs. Fundamental Intrinsic Value</strong>
        <div style="display:inline-flex;gap:4px" role="group" aria-label="Historical horizon">
          ${['1y', '3y', '5y'].map(t => `<button type="button" class="chip" data-wb-histtf="${t}" aria-pressed="${histTf === t}">${t.toUpperCase()}</button>`).join('')}
        </div>
      </div>
      <div data-wb-histfv>${renderHistFvSvg(histPts)}</div>
    </div>` : ''}

    <div class="ar-grid-2" style="margin-top:16px">
      <div id="ar-peer-table-host"></div>
      <div id="ar-peer-scatter-host"></div>
    </div>
  </div>`;
}

function renderAuditHTML(model, p) {
  if (!model.available) return '';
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
  return auditItems.map(([k, v]) => `<div class="stat-tile" style="padding:10px"><small>${escape(k)}</small><strong class="mono" style="font-size:15px">${escape(v)}</strong></div>`).join('');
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
    <div class="card-head"><div><h3>Revenue Allocation Breakdown</h3><p>Per ₹100 of Operating Revenue · ${escape(row.label)}</p></div>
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

function renderMarginReturnGrid(alpha) {
  const renderRow = (title, items) => items?.length ? `<div style="margin-top:14px">
    <div style="font-size:11.5px;font-weight:700;letter-spacing:.05em;color:var(--ar-muted);text-transform:uppercase;margin-bottom:8px">${escape(title)}</div>
    <div class="ar-grid-4">${items.map(k => {
      const mx = Math.max(...k.bars.map(Math.abs), 1);
      return `<div class="stat-tile"><small>${labelWithTip(k.label)}</small><strong class="mono" style="color:var(--ar-${k.good ? 'good' : 'warn'})">${escape(k.val)}</strong><span>${escape(k.avgTxt || 'Current period')}</span>
      ${k.bars.length > 1 ? `<div class="as-spark-bars" style="height:24px">${k.bars.map(v => `<div class="as-spark-col" style="height:${Math.max(12, Math.round((Math.max(0, v) / mx) * 100))}%;background:var(--ar-${k.good ? 'good' : 'warn'})"></div>`).join('')}</div>` : ''}</div>`;
    }).join('')}</div></div>` : '';
  return renderRow('Margins vs Multi-Year Avg', alpha.marginKpis) + renderRow('Capital & Equity Returns', alpha.returnKpis);
}

function renderProfitabilityReport(company, fin, scores, alpha) {
  if (!scores.profBars.length) return '';
  const hist = fin.series.slice(-5);
  const liveTag = alpha.liveUpdatedAt ? ` · Live TTM ${escape(alpha.liveUpdatedAt)}` : '';
  return `<div class="cr-panel ar-card">
    <div class="card-head">
      <div><h2>Profitability Analysis</h2><p>Continuous 0–25 pt benchmark scoring across NSE sector norms · ${escape(fin.latest?.label || '')}${liveTag}</p></div>
      <div class="score-hero">
        <span class="score-big mono">${scores.prof}<span style="font-size:15px;color:var(--ar-muted)">/100</span></span>
        ${renderSegPips(scores.prof, 'Profitability Score')}
        <span class="pill ${scores.profColor}">${scores.prof >= 72 ? 'High Quality' : scores.prof >= 52 ? 'Moderate' : 'Watch'}</span>
      </div>
    </div>
    ${hist.length ? `<div class="ar-mgn-strip">${hist.map(r => `<div class="ar-mgn-pill"><small>${escape(r.label)}</small><b class="mono">${Number.isFinite(r.opm) ? r.opm.toFixed(1) + '%' : '—'}</b><span>${Number.isFinite(r.pat) ? crFmt(r.pat) : ''}</span></div>`).join('')}</div>` : ''}
    ${renderMarginReturnGrid(alpha)}
    <div class="ar-bm-list">${renderBmBars(scores.profBars)}</div>
  </div>${renderSankeyHTML(company, fin)}`;
}

function renderSolvencyReport(company, fin, scores, alpha) {
  const cfPeriods = fin.series.filter(x => Number.isFinite(x.cfo) && Number.isFinite(x.pat)).slice(-5);
  const cfChart = cfPeriods.length ? `<div class="cr-panel ar-card" style="margin-top:16px">
    <div class="card-head"><div><h3>Operating Cash Flow vs. Net Income</h3><p>Earnings quality assessment across ${escape(cfPeriods[0].label)}–${escape(cfPeriods.at(-1).label)}</p></div><div class="as-stack-legend" style="font-size:12px"><span><i style="background:var(--vr-profit, #176b61)"></i>Net Profit (PAT)</span><span><i style="background:var(--vr-cash, #a8752a)"></i>Operating Cash Flow</span></div></div>
    ${groupedChart(cfPeriods.map(x => x.period), [
      { key: 'profit', label: 'Net Profit (PAT)', values: cfPeriods.map(x => x.pat) },
      { key: 'cash', label: 'Operating Cash Flow', values: cfPeriods.map(x => x.cfo) },
    ], 'Cash generation vs net profit', '₹ crore')}
  </div>` : '';

  const sh = alpha.shareholderReturns;
  const shCard = `<div class="cr-panel ar-card" style="margin-top:16px">
    <div class="card-head"><div><h3>Shareholder Returns &amp; Capital Allocation</h3><p>Dividend Policy, Free Cash Flow Consistency &amp; Leverage Trajectory</p></div></div>
    <div class="as-sh-grid">
      <div class="stat-tile"><small>Dividend Yield</small><strong class="mono">${Number.isFinite(sh.divYield) ? sh.divYield.toFixed(2) + '%' : '0.00%'}</strong><span>Quoted snapshot</span></div>
      <div class="stat-tile"><small>Dividend Payout</small><strong class="mono">${Number.isFinite(sh.payout) ? Math.round(sh.payout) + '%' : '—'}</strong><span>Of Net Profit</span></div>
      <div class="stat-tile"><small>FCF Track Record</small><strong class="mono">${sh.fcfYears ? `${sh.fcfPosCount} / ${sh.fcfYears} yrs` : '—'}</strong><span>Positive free cash flow</span></div>
      <div class="stat-tile"><small>Annual Debt Change</small><strong class="mono" style="color:var(--ar-${(sh.debtDiff ?? 0) <= 0 ? 'good' : 'warn'})">${Number.isFinite(sh.debtDiff) ? `${sh.debtDiff <= 0 ? '-' : '+'}${crFmt(Math.abs(sh.debtDiff))}` : '—'}</strong><span>${Number.isFinite(sh.debtDiff) ? (sh.debtDiff <= 0 ? 'Debt paid down' : 'Net borrowing change') : 'Not disclosed'}</span></div>
    </div>
  </div>`;

  return `<div class="cr-panel ar-card">
    <div class="card-head">
      <div><h2>Solvency, Balance Sheet &amp; Forensic Analysis</h2><p>Capital resilience, Altman Z-Score, and ${labelWithTip('Forensic F-Score')} accounting verification</p></div>
      <div class="score-hero">
        <span class="score-big mono">${scores.solv}<span style="font-size:15px;color:var(--ar-muted)">/100</span></span>
        ${renderSegPips(scores.solv, 'Solvency Score')}
        <span class="pill ${scores.solvColor}">${scores.solv >= 72 ? 'Fortress' : scores.solv >= 52 ? 'Adequate' : 'Leveraged'}</span>
      </div>
    </div>
    ${alpha.ddBadges?.length ? `<div class="as-dd-grid">${alpha.ddBadges.map(b => `<span class="pill ${b.tone}">${escape(b.label)}</span>`).join('')}</div>` : ''}
    ${scores.solvBars.length ? `<div class="ar-bm-list">${renderBmBars(scores.solvBars)}</div>` : ''}
    ${scores.forensic.length ? `<div style="margin-top:16px;padding-top:14px;border-top:1px solid var(--ar-border)">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px">
        <strong style="font-size:13.5px">Statement Verification Checklist</strong>
        <span class="pill ${scores.fPass >= Math.ceil(scores.fTotal * 0.7) ? 'good' : 'warn'} mono">F-Score ${scores.fPass}/${scores.fTotal}</span>
      </div>
      <div class="ar-forensic-grid">${scores.forensic.map(f => `<div class="forensic-row"><div><strong style="font-size:13px">${escape(f.t)}</strong><div style="font-size:12px;color:var(--ar-muted);margin-top:2px">${escape(f.d)}</div></div><span class="pill ${f.ok ? 'good' : 'warn'} mono">${f.ok ? 'PASS' : 'WATCH'}</span></div>`).join('')}</div>
    </div>` : ''}
  </div>${shCard}${cfChart}`;
}

function renderBalanceSheetBarsCard(alpha) {
  const bs = alpha.bsPosition || { assets: [], funding: [], total: 1 };
  if (!bs.assets.length && !bs.funding.length) return '';
  const renderStack = (title, parts) => parts.length ? `<div>
    <div style="font-size:12.5px;font-weight:700;margin-bottom:6px">${title}</div>
    <div class="as-stack-bar">${parts.map(x => `<div class="as-stack-seg" style="width:${((x.val / bs.total) * 100).toFixed(1)}%;background:${x.color}" title="${escape(x.label)}: ${crFmt(x.val)}"></div>`).join('')}</div>
    <div class="as-stack-legend" style="margin-top:6px">${parts.map(x => `<span><i style="background:${x.color}"></i>${escape(x.label)} <b class="mono">${((x.val / bs.total) * 100).toFixed(0)}%</b></span>`).join('')}</div>
  </div>` : '';
  return `<div class="wb-side" style="margin-bottom:16px">
    <div style="font-size:13px;font-weight:700;margin-bottom:10px">Balance Sheet Structure · Total ${escape(crFmt(bs.total))}</div>
    <div class="ar-grid-2">${renderStack('Asset Composition', bs.assets)}${renderStack('Capital & Liability Structure', bs.funding)}</div>
  </div>`;
}

function renderCashFlowSummaryCard(fin) {
  const hist = fin.series.filter(x => Number.isFinite(x.cfo) || Number.isFinite(x.fcf)).slice(-5);
  if (!hist.length) return '';
  const s = hist.at(-1);
  return `<div class="cr-panel ar-card" style="margin-bottom:16px">
    <div class="card-head">
      <div><h3>Cash Flow Profile</h3><p>Operating, investing, financing &amp; free cash generation · ${escape(s.label)}</p></div>
      <div class="as-stack-legend" style="font-size:12px"><span><i style="background:var(--vr-profit, #176b61)"></i>Operating Cash Flow</span><span><i style="background:var(--vr-cash, #a8752a)"></i>Free Cash Flow</span></div>
    </div>
    <div class="ar-grid-4" style="margin-bottom:14px">
      <div class="stat-tile"><small>Operating Cash Flow</small><strong class="mono">${Number.isFinite(s.cfo) ? crFmt(s.cfo) : '—'}</strong><span>${escape(s.label)}</span></div>
      <div class="stat-tile"><small>Investing Cash Flow</small><strong class="mono">${Number.isFinite(s.cfi) ? crFmt(s.cfi) : '—'}</strong><span>Capex &amp; investments</span></div>
      <div class="stat-tile"><small>Financing Cash Flow</small><strong class="mono">${Number.isFinite(s.cff) ? crFmt(s.cff) : '—'}</strong><span>Debt &amp; dividends</span></div>
      <div class="stat-tile"><small>Free Cash Flow</small><strong class="mono">${Number.isFinite(s.fcf) ? crFmt(s.fcf) : '—'}</strong><span>CFO minus capex</span></div>
    </div>
    ${groupedChart(hist.map(x => x.period), [
      { key: 'profit', label: 'Operating Cash Flow', values: hist.map(x => x.cfo ?? 0) },
      { key: 'cash', label: 'Free Cash Flow', values: hist.map(x => x.fcf ?? 0) },
    ], 'Operating cash flow versus free cash flow', '₹ crore')}
  </div>`;
}

function renderFinancialsVisualHeader(alpha) {
  const sp = alpha.sparkCards || [];
  const sparkHtml = sp.length ? `<div class="as-spark-grid">${sp.map(c => {
    const mx = Math.max(...c.pts.map(x => Math.abs(x.v)), 1);
    const valTxt = c.unit === '₹' ? `₹${c.latest.toFixed(2)}` : crFmt(c.latest);
    const yCls = c.yoy === null ? '' : c.yoy >= 0 ? 'good' : 'bad';
    return `<div class="as-spark-card">
      <div class="as-spark-head"><small style="color:var(--ar-muted);font-weight:600">${labelWithTip(c.label)}</small>${c.yoy !== null ? `<span class="pill ${yCls}" style="font-size:10.5px">${c.yoy >= 0 ? '+' : ''}${c.yoy.toFixed(1)}% YoY</span>` : ''}</div>
      <strong class="mono" style="font-size:17px">${escape(valTxt)}</strong>
      <div class="as-spark-bars">${c.pts.map(x => `<div class="as-spark-col" title="${escape(x.yr)}: ${x.v.toLocaleString('en-IN')}" style="height:${Math.max(10, Math.round((Math.abs(x.v) / mx) * 100))}%;background:var(--ar-${x.v >= 0 ? 'good' : 'bad'})"></div>`).join('')}</div>
      <div style="display:flex;justify-content:space-between;font-size:10px;color:var(--ar-muted)"><span>${escape(c.pts[0].yr)}</span><span>${escape(c.pts.at(-1).yr)}</span></div>
    </div>`;
  }).join('')}</div>` : '';

  return sparkHtml + renderBalanceSheetBarsCard(alpha);
}

function renderFinancialsCard(company, fin, alpha) {
  return `<div class="cr-panel ar-card" data-ar-fin-box>
    <div class="card-head">
      <div><h2>Financial Overview &amp; Capital Structure</h2><p>${escape(company.basis || 'Reported')} · Graphical summary of key performance metrics and balance sheet structure</p></div>
    </div>
    ${renderFinancialsVisualHeader(alpha)}
  </div>`;
}

export function renderFinancialStatementsView(company, fin, alpha, state = {}) {
  const tabKey = state.tab || 'income';
  const freq = state.freq || 'annual';
  const mode = state.mode || 'val';
  const expandedRow = Number.isInteger(state.expandedRow) ? state.expandedRow : null;
  const sankeyIdx = Number.isInteger(state.sankeyIdx) ? state.sankeyIdx : -1;

  const pack = fin.statements?.[tabKey] || {};
  const data = pack[freq] || fin.tabs?.[tabKey] || { periods: [], rows: [] };
  const periods = data.periods || [];
  const rows = data.rows || [];

  const incPack = fin.statements?.income?.[freq] || fin.tabs?.income || { periods: [], rows: [] };
  const incAnnualPack = fin.statements?.income?.annual || fin.tabs?.income || { periods: [], rows: [] };
  const bsPack = fin.statements?.bs?.[freq] || fin.tabs?.bs || { periods: [], rows: [] };
  const revRow = incPack.rows?.find(r => /sales|revenue|net interest income/i.test(r[0]));
  const revAnnRow = incAnnualPack.rows?.find(r => /sales|revenue|net interest income/i.test(r[0]));
  const assetRow = bsPack.rows?.find(r => /total assets|total liabilities/i.test(r[0]));
  const baseByPeriod = new Map();
  if (tabKey === 'bs') {
    periods.forEach((p, idx) => { if (assetRow && Number.isFinite(assetRow[idx + 1])) baseByPeriod.set(p, assetRow[idx + 1]); });
  } else {
    (incAnnualPack.periods || []).forEach((p, idx) => { if (revAnnRow && Number.isFinite(revAnnRow[idx + 1])) baseByPeriod.set(p, revAnnRow[idx + 1]); });
    (incPack.periods || []).forEach((p, idx) => { if (revRow && Number.isFinite(revRow[idx + 1])) baseByPeriod.set(p, revRow[idx + 1]); });
    const ttmRev = company?.liveFundamentals?.totalRevenueCr ?? (revRow ? revRow.slice(1).filter(Number.isFinite).at(-1) : null);
    if (Number.isFinite(ttmRev)) baseByPeriod.set('TTM', ttmRev);
  }

  const stmtTitles = { income: 'Income Statement', bs: 'Balance Sheet', cf: 'Cash Flow Statement' };
  const freqLabels = { annual: 'Annual', quarterly: 'Quarterly', ttm: 'Last 12 Months (TTM)' };

  let visualBand = '';
  if (tabKey === 'income') visualBand = renderSankeyHTML(company, fin, sankeyIdx);
  else if (tabKey === 'bs') visualBand = renderBalanceSheetBarsCard(alpha);
  else if (tabKey === 'cf') visualBand = renderCashFlowSummaryCard(fin);

  const body = rows.length ? `<div class="tbl-wrap" tabindex="0" role="region" aria-label="${escape(stmtTitles[tabKey])} table"><table class="fin">
    <thead><tr><th>₹ crore (unless noted)</th>${periods.map((p, i) => `<th class="${i === periods.length - 1 ? 'latest' : ''}">${escape(p)}</th>`).join('')}</tr></thead>
    <tbody>${rows.map((r, rIdx) => {
      const label = r[0], vals = r.slice(1);
      const isPctRow = /%|eps|ratio|coverage/i.test(label);
      const isOpen = expandedRow === rIdx;
      const cells = vals.map((v, i) => {
        const cls = i === periods.length - 1 ? ' class="latest mono"' : ' class="mono"';
        if (!Number.isFinite(v)) return `<td${cls}>—</td>`;
        if (mode === 'yoy') {
          if (i === 0 || !Number.isFinite(vals[i - 1]) || vals[i - 1] === 0) return `<td${cls}>—</td>`;
          const g = ((v - vals[i - 1]) / Math.abs(vals[i - 1])) * 100;
          return `<td${cls} style="color:var(--ar-${g >= 0 ? 'good' : 'bad'})">${g >= 0 ? '+' : ''}${g.toFixed(1)}%</td>`;
        }
        const denom = baseByPeriod.get(periods[i]);
        if (mode === 'pct' && !isPctRow && Number.isFinite(denom) && denom !== 0) {
          return `<td${cls}>${((v / denom) * 100).toFixed(1)}%</td>`;
        }
        return `<td${cls}>${v.toLocaleString('en-IN', { maximumFractionDigits: isPctRow ? 2 : 0 })}</td>`;
      }).join('');
      const mainRow = `<tr><td><button type="button" class="fs-row-btn text-btn" data-fs-row="${rIdx}" aria-expanded="${isOpen}"><span class="fs-row-caret">${isOpen ? '▾' : '▸'}</span>${labelWithTip(label)}</button></td>${cells}</tr>`;
      if (!isOpen) return mainRow;
      const finVals = vals.filter(Number.isFinite);
      const mx = Math.max(1, ...finVals.map(Math.abs));
      const spark = `<tr class="fs-trend-row"><td colspan="${periods.length + 1}">
        <div class="fs-trend-inner">
          <div style="font-size:12px;font-weight:700;color:var(--ar-ink);min-width:160px">${escape(label)} Trend</div>
          <div class="fs-trend-bars">${vals.map((v, i) => {
            if (!Number.isFinite(v)) return `<div class="fs-tbar"><small>${escape(periods[i])}</small><span>—</span></div>`;
            const pctH = Math.max(10, Math.round((Math.abs(v) / mx) * 100));
            return `<div class="fs-tbar" title="${escape(periods[i])}: ${v.toLocaleString('en-IN')}"><div class="fs-tbar-fill" style="height:${pctH}%;background:var(--ar-${v >= 0 ? 'good' : 'bad'})"></div><small>${escape(periods[i])}</small><span class="mono">${isPctRow ? v.toFixed(1) : Math.round(v).toLocaleString('en-IN')}</span></div>`;
          }).join('')}</div>
        </div>
      </td></tr>`;
      return mainRow + spark;
    }).join('')}</tbody>
  </table></div>` : '<p class="cr-note">Statement table unavailable for this selection.</p>';

  return `<section class="fs-window" aria-label="Financial Statements">
    <div class="fs-topbar">
      <div class="fs-tabs" role="tablist" aria-label="Financial statement type">
        ${[['income', 'Income Statement'], ['bs', 'Balance Sheet'], ['cf', 'Cash Flow Statement']].map(([k, lbl]) =>
          `<button type="button" role="tab" class="chip" data-fs-tab="${k}" aria-selected="${tabKey === k}" aria-pressed="${tabKey === k}">${lbl}</button>`).join('')}
      </div>
      <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
        <div class="fs-freq" role="group" aria-label="Reporting frequency">
          ${[['annual', 'Annual'], ['quarterly', 'Quarterly'], ['ttm', 'Last 12 Months']].map(([k, lbl]) =>
            `<button type="button" class="chip" data-fs-freq="${k}" aria-pressed="${freq === k}">${lbl}</button>`).join('')}
        </div>
        <button type="button" class="chip" data-close-fin-window>← Overview</button>
      </div>
    </div>
    ${visualBand}
    <div class="cr-panel ar-card">
      <div class="card-head">
        <div>
          <h2>${escape(stmtTitles[tabKey])}</h2>
          <p>${escape(company.basis || 'Reported')} · ${escape(freqLabels[freq])} · ₹ crore (unless noted)${data.note ? ` · ${escape(data.note)}` : ''}</p>
        </div>
        <div class="fs-mode-bar" role="group" aria-label="Display mode">
          ${[['val', 'Values'], ['yoy', 'Growth'], ['pct', 'Common Size']].map(([k, lbl]) =>
            `<button type="button" class="chip" data-fs-mode="${k}" aria-pressed="${mode === k}">${lbl}</button>`).join('')}
        </div>
      </div>
      ${body}
      <p class="cr-note" style="margin:10px 0 0">Click any line item above to inspect its multi-period trend chart. Values follow exchange filings.</p>
    </div>
  </section>`;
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
    <div class="card-head"><div><h2>Financial Projections &amp; Estimates</h2><p>Dynamic multi-year trajectory linked to valuation assumptions</p></div></div>
    <div data-wb-forecast>${dcfBlock}</div>
    <details style="margin-top:10px"><summary style="cursor:pointer;font-weight:600;font-size:13px;color:var(--ar-accent)">Published Brokerage &amp; Consensus Estimates</summary>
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
    <div class="ar-nuance-head"><h3>${escape(nuance?.title || `Key Sector Considerations: ${company.sector || company.name}`)}</h3><span class="pill good">${escape(company.sector || company.subtype)}</span></div>
    ${nuance?.whyDifferent ? `<p class="ar-nuance-why">${escape(nuance.whyDifferent)}</p>` : ''}
    ${watches ? `<div class="sr-watch-terms" style="margin-bottom:${highlights.length ? '12px' : '0'}">${watches}</div>` : ''}
    ${highlights.length ? `<div class="ar-grid-4">${highlights.map(item => `<div class="stat-tile ar-nuance-item"><small>${labelWithTip(item.label)}</small><strong class="mono" style="font-size:16px">${escape(item.value)}</strong><span>${escape([item.period, item.sourceSection].filter(Boolean).join(' · '))}</span></div>`).join('')}</div>` : ''}
  </div>`;
}

function getFallbackPapers(company) {
  if (Array.isArray(company.researchPapers) && company.researchPapers.length) return company.researchPapers;
  const sec = section(company, 'Research');
  if (!sec?.markdown) return [];
  const out = [];
  for (const block of sec.markdown.split(/(?=^###\s+)/m)) {
    const hdr = block.match(/^###\s+(.+)$/m);
    if (!hdr) continue;
    const tbl = parseMarkdownTables(block)[0] || [];
    const kv = Object.fromEntries(tbl.slice(1).map(r => [(r[0] || '').toLowerCase(), r[1] || '']));
    const urlM = (kv['original source'] || block).match(/https?:\/\/[^)\s]+/);
    out.push({
      kind: kv.label || 'Research Report',
      publisher: kv.publisher || hdr[1].replace(/^.*?:\s*/, ''),
      title: (kv.title || hdr[1]).replace(/\[|\]/g, ''),
      date: kv.date || '',
      url: urlM ? urlM[0] : '',
      target: null,
      stance: 'Report',
      thesis: (kv.thesis || '').slice(0, 260),
    });
  }
  return out;
}

function renderForecastFanSvg(company, price, low, mean, high) {
  const histRaw = (company.bars || []).slice(-252);
  const step = Math.max(1, Math.floor(histRaw.length / 80));
  const pts = histRaw.filter((_, i) => i % step === 0 || i === histRaw.length - 1);
  if (!pts.length && Number.isFinite(price)) pts.push([Math.floor(Date.now() / 1000) - 86400 * 180, price, price, price, price], [Math.floor(Date.now() / 1000), price, price, price, price]);
  const w = 680, h = 252, pL = 58, xMid = 300, xEnd = 515, pT = 24, pB = 220, ph = pB - pT;
  const allVals = [...pts.map(b => b[4]).filter(Number.isFinite), price, low, mean, high].filter(Number.isFinite);
  const vMin = Math.min(...allVals) * 0.94, vMax = Math.max(...allVals) * 1.06 || 1;
  const yOf = v => +(pT + ph - ((v - vMin) / Math.max(vMax - vMin, 1)) * ph).toFixed(1);
  const xHist = i => +(pL + (i / Math.max(pts.length - 1, 1)) * (xMid - pL)).toFixed(1);
  const histPath = pts.map((b, i) => `${i ? 'L' : 'M'}${xHist(i)} ${yOf(b[4])}`).join(' ');

  const ticks = [0, 0.33, 0.67, 1].map(t => Math.round(vMin + (vMax - vMin) * t));
  const yNow = yOf(price), yHigh = yOf(high), yMean = yOf(mean), yLow = yOf(low);
  const single = high <= low + 1;

  // Resolve right-side callout label y-positions without overlapping (>= 32px apart)
  const rawTargets = single
    ? [{ lbl: 'Target', val: mean, yRaw: yMean, col: '#2563eb', bold: true }]
    : [
        { lbl: 'Highest', val: high, yRaw: yHigh, col: 'var(--ar-muted)', bold: false },
        { lbl: 'Average', val: mean, yRaw: yMean, col: '#2563eb', bold: true },
        { lbl: 'Lowest', val: low, yRaw: yLow, col: 'var(--ar-muted)', bold: false },
      ].sort((a, b) => a.yRaw - b.yRaw);
  const placed = rawTargets.map(t => ({ ...t, yText: Math.max(pT + 8, Math.min(pB - 10, t.yRaw)) }));
  for (let i = 1; i < placed.length; i++) {
    if (placed[i].yText - placed[i - 1].yText < 32) placed[i].yText = Math.min(pB - 4, placed[i - 1].yText + 32);
  }
  for (let i = placed.length - 2; i >= 0; i--) {
    if (placed[i + 1].yText - placed[i].yText < 32) placed[i].yText = Math.max(pT + 4, placed[i + 1].yText - 32);
  }

  const d0 = pts.length ? date(pts[0][0]) : '1Y Ago';
  const dEnd = (() => {
    const dt = pts.length ? new Date(pts.at(-1)[0] * 1000) : new Date();
    dt.setFullYear(dt.getFullYear() + 1);
    return dt.toLocaleDateString('en-US', { month: 'short', year: 'numeric' });
  })();

  const pillW = 74, pillX = Math.max(pL + 4, Math.min(xMid - pillW / 2, xMid - 37));
  const pillY = Math.max(4, yNow - 30);

  return `<svg viewBox="0 0 ${w} ${h}" style="width:100%;height:auto;display:block" role="img" aria-label="12-month analyst price forecast fan chart">
    <rect x="${xMid}" y="${pT}" width="${xEnd - xMid}" height="${ph}" rx="4" fill="rgba(59,130,246,0.06)"/>
    <text x="${xMid + 10}" y="${pT + 15}" font-size="11" font-weight="600" fill="var(--ar-muted)">12 Month Forecast</text>
    ${ticks.map(v => `<line x1="${pL}" y1="${yOf(v)}" x2="${xEnd}" y2="${yOf(v)}" stroke="var(--ar-border)" stroke-dasharray="3 3"/><text x="${pL - 8}" y="${yOf(v) + 3.5}" text-anchor="end" font-size="10.5" fill="var(--ar-muted)" class="mono">₹${v.toLocaleString('en-IN')}</text>`).join('')}
    ${!single ? `<polygon points="${xMid},${yNow} ${xEnd},${yHigh} ${xEnd},${yLow}" fill="rgba(59,130,246,0.14)"/>` : ''}
    <line x1="${xMid}" y1="${pT}" x2="${xMid}" y2="${pB}" stroke="var(--ar-border-strong)" stroke-dasharray="4 4"/>
    <path d="${histPath}" fill="none" stroke="var(--ar-muted)" stroke-width="1.8" opacity="0.8"/>
    ${!single ? `<line x1="${xMid}" y1="${yNow}" x2="${xEnd}" y2="${yHigh}" stroke="var(--ar-muted)" stroke-width="1.5" stroke-dasharray="4 4"/><line x1="${xMid}" y1="${yNow}" x2="${xEnd}" y2="${yLow}" stroke="var(--ar-muted)" stroke-width="1.5" stroke-dasharray="4 4"/>` : ''}
    <line x1="${xMid}" y1="${yNow}" x2="${xEnd}" y2="${yMean}" stroke="#2563eb" stroke-width="2.4" stroke-dasharray="5 4"/>
    <circle cx="${xMid}" cy="${yNow}" r="4.5" fill="#2563eb" stroke="var(--ar-surface)" stroke-width="1.5"/>
    <rect x="${pillX}" y="${pillY}" width="${pillW}" height="20" rx="5" fill="var(--ar-ink)"/>
    <text x="${pillX + pillW / 2}" y="${pillY + 13.5}" text-anchor="middle" font-size="10.5" font-weight="700" fill="var(--ar-bg)" class="mono">${rupees(price)}</text>
    ${placed.map(t => {
      const pct = ((t.val - price) / price) * 100;
      const tone = pct >= 0 ? 'var(--ar-good)' : 'var(--ar-bad)';
      const bg = t.bold ? 'rgba(37,99,235,0.15)' : (pct >= 0 ? 'rgba(16,185,129,0.14)' : 'rgba(239,68,68,0.14)');
      const badgeTxt = `${pct >= 0 ? '+' : ''}${Math.round(pct)}%`;
      const lx = xEnd + 8;
      return `<line x1="${xEnd}" y1="${t.yRaw}" x2="${lx - 2}" y2="${t.yText}" stroke="var(--ar-border)" stroke-width="1"/>
        <circle cx="${xEnd}" cy="${t.yRaw}" r="${t.bold ? 4.5 : 3.5}" fill="${t.col}"/>
        <rect x="${lx}" y="${t.yText - 10}" width="44" height="17" rx="4" fill="${bg}"/>
        <text x="${lx + 22}" y="${t.yText + 2}" text-anchor="middle" font-size="10" font-weight="700" fill="${t.bold ? '#3b82f6' : tone}" class="mono">${badgeTxt}</text>
        <text x="${lx + 50}" y="${t.yText - 2}" font-size="10" fill="var(--ar-muted)">${escape(t.lbl)}</text>
        <text x="${lx + 50}" y="${t.yText + 11}" font-size="11.5" font-weight="${t.bold ? 700 : 600}" fill="${t.bold ? 'var(--ar-ink)' : 'var(--ar-ink)'}" class="mono">${rupees(t.val)}</text>`;
    }).join('')}
    <text x="${pL}" y="${h - 8}" font-size="10.5" fill="var(--ar-muted)">${escape(d0)}</text>
    <polygon points="${xMid},${pB + 4} ${xMid - 4},${pB + 11} ${xMid + 4},${pB + 11}" fill="var(--ar-ink)"/>
    <text x="${xMid}" y="${h - 8}" text-anchor="middle" font-size="11" font-weight="700" fill="var(--ar-ink)">Today</text>
    <text x="${xEnd}" y="${h - 8}" text-anchor="end" font-size="10.5" fill="var(--ar-muted)">${escape(dEnd)}</text>
  </svg>`;
}

function renderAnalystRatingCard(symbol, ac, mean, price) {
  const key = (ac?.recommendationKey || '').toLowerCase();
  const r = ac?.ratings || null;
  const totalRatings = r ? Object.values(r).reduce((a, b) => a + b, 0) : 0;
  let scoreIdx = 0; // 0 = no rating, 1..5 = Strong sell .. Strong buy
  let label = 'No rating';
  if (key === 'strong_buy') { scoreIdx = 5; label = 'Strong Buy'; }
  else if (key === 'buy') { scoreIdx = 4; label = 'Buy'; }
  else if (key === 'hold') { scoreIdx = 3; label = 'Hold'; }
  else if (key === 'underperform' || key === 'sell') { scoreIdx = 2; label = 'Sell'; }
  else if (key === 'strong_sell') { scoreIdx = 1; label = 'Strong Sell'; }
  else if (Number.isFinite(mean) && Number.isFinite(price)) {
    const u = ((mean - price) / price) * 100;
    if (u >= 20) { scoreIdx = 5; label = 'Strong Buy'; }
    else if (u >= 8) { scoreIdx = 4; label = 'Buy'; }
    else if (u >= -8) { scoreIdx = 3; label = 'Hold'; }
    else { scoreIdx = 2; label = 'Sell'; }
  }
  const segCols = ['#ef4444', '#f97316', '#f59e0b', '#22c55e', '#10b981'];
  const cx = 110, cy = 104, rad = 76;
  const arc = (a1Deg, a2Deg) => {
    const a1 = (a1Deg * Math.PI) / 180, a2 = (a2Deg * Math.PI) / 180;
    return `M ${(cx + rad * Math.cos(a1)).toFixed(1)} ${(cy + rad * Math.sin(a1)).toFixed(1)} A ${rad} ${rad} 0 0 1 ${(cx + rad * Math.cos(a2)).toFixed(1)} ${(cy + rad * Math.sin(a2)).toFixed(1)}`;
  };
  const segs = [0, 1, 2, 3, 4].map(i => {
    const start = 180 + i * 36 + 2.5, end = 180 + (i + 1) * 36 - 2.5;
    const active = scoreIdx > 0 && i < scoreIdx;
    return `<path d="${arc(start, end)}" fill="none" stroke="${active ? segCols[i] : 'var(--ar-border)'}" stroke-width="11" stroke-linecap="round"/>`;
  }).join('');

  const barsHtml = totalRatings > 0 ? `<div class="as-rating-bars">${[
    ['Strong Buy', r.strongBuy || 0, '#10b981'],
    ['Buy', r.buy || 0, '#22c55e'],
    ['Hold', r.hold || 0, '#f59e0b'],
    ['Sell', (r.sell || 0) + (r.strongSell || 0), '#ef4444'],
  ].map(([nm, cnt, col]) => `<div class="as-rbar-row"><span>${nm}</span><div class="as-rbar-track"><div style="width:${((cnt / totalRatings) * 100).toFixed(0)}%;background:${col}"></div></div><b class="mono">${cnt}</b></div>`).join('')}</div>`
    : `<p class="cr-note" style="text-align:center;margin:8px 0 0">${ac?.analysts ? `Consensus based on ${ac.analysts} latest-quarter estimates.` : `Detailed rating split unavailable for ${escape(symbol)}.`}</p>`;

  return `<div class="as-fc-card">
    <div><strong style="font-size:15px">${escape(symbol)} Analyst Rating</strong><div style="font-size:12px;color:var(--ar-muted);margin-top:2px">${ac?.analysts ? `Based on ${ac.analysts} analysts` : 'Consensus snapshot'}</div></div>
    <svg viewBox="0 0 220 124" style="width:100%;max-width:230px;margin:6px auto 0;display:block" role="img" aria-label="Analyst rating consensus gauge">
      ${segs}
      <text x="${cx}" y="94" text-anchor="middle" font-size="16" font-weight="800" fill="${scoreIdx >= 4 ? 'var(--ar-good)' : scoreIdx === 3 ? 'var(--ar-warn)' : scoreIdx > 0 ? 'var(--ar-bad)' : 'var(--ar-muted)'}">${escape(label)}</text>
      <text x="20" y="119" font-size="10" fill="var(--ar-muted)">Strong sell</text>
      <text x="200" y="119" text-anchor="end" font-size="10" fill="var(--ar-muted)">Strong buy</text>
    </svg>
    ${barsHtml}
  </div>`;
}

export function renderPricesSection(company, model, blendedFv, view = 'targets') {
  const allPapers = getFallbackPapers(company);
  const ac = company.analystConsensus || null;
  const price = model?.price ?? company.bars?.at(-1)?.[4];
  const activeView = view === 'reports' ? 'reports' : 'targets';

  const targeted = allPapers.filter(p => Number.isFinite(p.target) && p.target > 0);
  const mean = Number.isFinite(ac?.mean) ? ac.mean : (targeted.length ? targeted.reduce((a, b) => a + b.target, 0) / targeted.length : null);
  const low = Number.isFinite(ac?.low) ? ac.low : (targeted.length ? Math.min(...targeted.map(p => p.target)) : mean);
  const high = Number.isFinite(ac?.high) ? ac.high : (targeted.length ? Math.max(...targeted.map(p => p.target)) : mean);
  const analystCount = ac?.analysts || targeted.length;

  let bodyHtml = '';
  if (activeView === 'targets') {
    if (Number.isFinite(mean) && mean > 0 && Number.isFinite(price)) {
      const upPct = ((mean - price) / price) * 100;
      const upCls = upPct >= 0 ? 'good' : 'bad';
      const arthaFv = Number.isFinite(blendedFv) ? blendedFv : mean;
      const spreadPct = ((arthaFv - mean) / mean) * 100;
      bodyHtml = `<div class="as-forecast-grid">
        <div class="as-fc-card">
          <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:8px;flex-wrap:wrap">
            <div><strong style="font-size:15px">${escape(company.symbol)} Price Forecast</strong><div style="font-size:12px;color:var(--ar-muted);margin-top:2px">Based on ${analystCount} analyst${analystCount === 1 ? '' : 's'} · Latest quarter consensus</div></div>
            <span class="pill ${Math.abs(spreadPct) > 20 ? 'warn' : 'good'} mono">Artha FV ${rupees(arthaFv)} (${spreadPct >= 0 ? '+' : ''}${spreadPct.toFixed(0)}%)</span>
          </div>
          <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin:10px 0 6px">
            <strong class="mono" style="font-size:28px;line-height:1">${rupees(mean)}</strong>
            <span class="pill ${upCls} mono">${upPct >= 0 ? '↗ +' : '↘ '}${Math.abs(upPct).toFixed(1)}% ${upPct >= 0 ? 'Upside' : 'Downside'}</span>
            <span style="font-size:13px;color:var(--ar-muted)">from <b class="mono" style="color:var(--ar-ink)">${rupees(price)}</b> today</span>
          </div>
          ${renderForecastFanSvg(company, price, low, mean, high)}
          <p style="margin:6px 0 0;font-size:12px;color:var(--ar-muted);line-height:1.45">${escape(company.name)} (${escape(company.symbol)}) has a 12-month consensus target of <b class="mono">${rupees(mean)}</b> (Low ${rupees(low)} · High ${rupees(high)}) across ${analystCount} analysts in the latest quarter.</p>
        </div>
        ${renderAnalystRatingCard(company.symbol, ac, mean, price)}
      </div>`;
    } else {
      const arthaRange = Number.isFinite(blendedFv) && blendedFv > 0
        ? `<div style="margin-top:8px;display:flex;gap:8px;flex-wrap:wrap;align-items:center"><span class="pill good mono">Artha Model Fair Value: ${rupees(blendedFv)}</span>${Number.isFinite(price) ? `<span class="mono" style="font-size:12px;color:var(--ar-muted)">NSE Close ${rupees(price)}</span>` : ''}</div>`
        : '';
      bodyHtml = `<div class="as-fc-card">
        <div>
          <strong style="font-size:14.5px">Analyst Consensus Target Unavailable</strong>
          <p class="cr-note" style="margin:4px 0 0">No published multi-analyst consensus target or broker vote breakdown is currently available for ${escape(company.symbol)}.${allPapers.length ? ' Switch to Research Reports from the Prices menu above to browse indexed reports.' : ''}</p>
          ${arthaRange}
        </div>
      </div>`;
    }
  } else {
    bodyHtml = allPapers.length ? `<div class="paper-grid">
      ${allPapers.map(p => {
        const hasTp = Number.isFinite(p.target) && p.target > 0 && Number.isFinite(price);
        const up = hasTp ? (((p.target - price) / price) * 100).toFixed(1) : null;
        const stTone = p.stance === 'Buy' ? 'good' : p.stance === 'Sell' ? 'bad' : 'warn';
        const safeUrl = /^https?:\/\//i.test(p.url || '') ? p.url : '';
        return `<article class="paper-card">
          <div>
            <div class="paper-top">
              <div><strong style="font-size:14px">${escape(p.publisher)}</strong><div class="mono" style="font-size:11px;color:var(--ar-muted);margin-top:2px">${escape(p.date || p.horizon || p.kind)} · ${escape(p.kind)}</div></div>
              <span class="pill ${hasTp ? stTone : 'good'} mono">${hasTp ? `${escape(p.stance || 'Target')} · ${rupees(p.target)}` : escape(p.stance || p.kind)}</span>
            </div>
            <div style="font-size:12.5px;font-weight:600;margin-top:8px">${escape(p.title)}</div>
            ${p.thesis ? `<p style="margin:6px 0 0;font-size:12.5px;line-height:1.5;color:var(--ar-muted)">${escape(p.thesis)}</p>` : ''}
          </div>
          <div class="paper-foot">
            <span class="mono">${up !== null ? `Target vs NSE: <b>${+up >= 0 ? '+' : ''}${up}%</b>` : escape(p.horizon || 'Published research')}</span>
            ${safeUrl ? `<a class="chip" href="${escape(safeUrl)}" target="_blank" rel="noopener noreferrer" style="text-decoration:none">Read report ↗</a>` : `<span style="font-size:11px;color:var(--ar-muted)">Direct link unavailable</span>`}
          </div>
        </article>`;
      }).join('')}
    </div>` : `<p class="cr-note" style="margin:0">No external brokerage research reports are indexed for ${escape(company.symbol)} yet.</p>`;
  }

  return `<div class="cr-panel ar-card" data-wb-papers-root data-prices-view="${activeView}">
    <div class="card-head">
      <div>
        <h2>${activeView === 'reports' ? 'Research Reports' : 'Target Price'}</h2>
        <p>${activeView === 'reports' ? 'Indexed brokerage notes, target prices &amp; source links' : '12-month consensus target range, implied upside &amp; rating distribution'}</p>
      </div>
    </div>
    ${bodyHtml}
  </div>`;
}

function renderNewsPanelHtml(company, nState = { filter: 'all', showAll: false }) {
  const sym = encodeURIComponent(company.symbol || '');
  const all = Array.isArray(company.news) ? company.news : [];
  const curated = all.filter(n => !n.isNoise);
  const basePool = curated.length ? curated : all;
  const hiddenNoise = all.length - curated.length;
  const hasMarketNews = basePool.some(n => (n.sourceType || 'filing') === 'news');
  const newsCount = basePool.filter(n => (n.sourceType || 'filing') === 'news').length;
  const filingCount = basePool.length - newsCount;
  const tagCounts = new Map();
  for (const n of basePool) {
    const t = n.tag || n.category || 'Filing';
    if (t) tagCounts.set(t, (tagCounts.get(t) || 0) + 1);
  }
  const activeFilter = nState.filter || 'all';
  let pool = basePool;
  if (activeFilter === 'noise:all') pool = all;
  else if (activeFilter === 'src:news') pool = basePool.filter(n => (n.sourceType || 'filing') === 'news');
  else if (activeFilter === 'src:filing') pool = basePool.filter(n => (n.sourceType || 'filing') !== 'news');
  else if (activeFilter.startsWith('tag:')) {
    const want = activeFilter.slice(4);
    pool = basePool.filter(n => (n.tag || n.category || 'Filing') === want);
    if (!pool.length) pool = basePool;
  }
  const shown = nState.showAll ? pool : pool.slice(0, 12);

  const filterSelectHtml = all.length ? `<label class="ar-news-filter-wrap">
    <span class="sr-only">Filter news and regulatory filings</span>
    <select class="ar-news-select" data-ar-news-filter aria-label="Filter news and regulatory filings">
      <option value="all"${activeFilter === 'all' ? ' selected' : ''}>All curated signals (${basePool.length})</option>
      ${hasMarketNews ? `<optgroup label="By Source">
        <option value="src:news"${activeFilter === 'src:news' ? ' selected' : ''}>Market News (${newsCount})</option>
        <option value="src:filing"${activeFilter === 'src:filing' ? ' selected' : ''}>NSE Filings (${filingCount})</option>
      </optgroup>` : ''}
      ${tagCounts.size > 1 ? `<optgroup label="By Topic">
        ${[...tagCounts.entries()].map(([t, cnt]) => `<option value="tag:${escape(t)}"${activeFilter === `tag:${t}` ? ' selected' : ''}>${escape(t)} (${cnt})</option>`).join('')}
      </optgroup>` : ''}
      ${hiddenNoise > 0 ? `<optgroup label="Procedural Disclosures">
        <option value="noise:all"${activeFilter === 'noise:all' ? ' selected' : ''}>All filings incl. routine (+${hiddenNoise})</option>
      </optgroup>` : ''}
    </select>
  </label>` : '';

  const tagTone = (it) => {
    if (it.isNoise) return '';
    if (it.tag === 'Market News' || it.tag === 'Earnings' || it.tag === 'Deals & Orders') return 'good';
    if (it.signal === 'high') return 'good';
    return 'warn';
  };

  return `<div class="cr-panel ar-card">
    <div class="card-head">
      <div>
        <h2>Signal News &amp; Regulatory Filings</h2>
        <p>${pool.length ? `${pool.length} signal${pool.length === 1 ? '' : 's'}${hiddenNoise > 0 && activeFilter !== 'noise:all' ? ` · ${hiddenNoise} routine procedural filtered` : ''}` : 'Official NSE archives &amp; corporate disclosures'}</p>
      </div>
      ${filterSelectHtml}
    </div>
    <div class="ar-doc-strip-grid">
      <div class="doc-card"><div><strong style="font-size:13.5px">Annual Reports</strong><div style="font-size:12px;color:var(--ar-muted);margin-top:3px">NSE audited annual archive</div></div><a class="chip" href="https://www.nseindia.com/companies-listing/corporate-filings-annual-reports?symbol=${sym}" target="_blank" rel="noopener noreferrer">Open on NSE ↗</a></div>
      <div class="doc-card"><div><strong style="font-size:13.5px">Financial Results</strong><div style="font-size:12px;color:var(--ar-muted);margin-top:3px">Quarterly XBRL &amp; outcomes</div></div><a class="chip" href="https://www.nseindia.com/companies-listing/corporate-filings-financial-results?symbol=${sym}" target="_blank" rel="noopener noreferrer">Open on NSE ↗</a></div>
      <div class="doc-card"><div><strong style="font-size:13.5px">Corporate Announcements</strong><div style="font-size:12px;color:var(--ar-muted);margin-top:3px">Reg 30 &amp; NSE disclosures</div></div><a class="chip" href="https://www.nseindia.com/companies-listing/corporate-filings-announcements?symbol=${sym}" target="_blank" rel="noopener noreferrer">Open on NSE ↗</a></div>
    </div>
    ${shown.length ? `<div class="ar-news-grid">${shown.map(item => {
      const link = item.url || item.pdf || '';
      const tag = item.tag || item.category || 'Filing';
      const src = item.publisher || (item.sourceType === 'news' ? 'Market News' : 'NSE Filing');
      const isNews = item.sourceType === 'news';
      const tone = tagTone(item);
      return `<article class="ar-news-card${item.isNoise ? ' is-noise' : ''}">
        <div class="ar-news-meta">
          <div class="ar-news-badges">
            <span class="pill ${tone}">${escape(tag)}</span>
            <span class="ar-news-source">${escape(src)}</span>
          </div>
          <time class="mono">${escape(item.date || '')}</time>
        </div>
        <h3>${escape(item.headline || item.title || item.category || tag)}</h3>
        <p class="news-sum">${escape(String(item.summary || item.text || '').slice(0, 260))}</p>
        ${link ? `<a href="${escape(link)}" target="_blank" rel="noopener noreferrer">${isNews ? 'Read article ↗' : 'Open filing PDF ↗'}</a>` : ''}
      </article>`;
    }).join('')}</div>` : `<p class="ar-empty">No recent exchange announcements cached in this snapshot.</p>`}
    ${pool.length > 12 ? `<div style="margin-top:12px;text-align:center"><button type="button" class="chip" data-ar-nmore="${nState.showAll ? '0' : '1'}">${nState.showAll ? 'Show top 12 updates ↑' : `Show all ${pool.length} updates ↓`}</button></div>` : ''}
  </div>`;
}

function renderNewsSection(company) {
  return `<section id="news-overview" class="cr-section cr-reveal">${renderNewsPanelHtml(company)}</section>`;
}

export function renderShareholdingCard(company) {
  const shp = company?.shareholding;
  const quarters = Array.isArray(shp?.quarters) ? shp.quarters : [];
  if (!quarters.length) {
    if (!company?.coverage) return '';
    return `<div class="cr-panel ar-card" style="margin-top:16px">
      <div class="card-head"><div><h2>Shareholding Pattern</h2><p>Promoters, FIIs, DIIs &amp; Public ownership</p></div></div>
      <p class="cr-note" style="margin:0">Quarterly shareholding pattern is not captured in this snapshot.</p>
    </div>`;
  }
  const latest = shp.latest || quarters.at(-1);
  const prev = quarters.length >= 2 ? quarters.at(-2) : null;
  const deltas = shp.deltas || {};
  const hasGovt = quarters.some(q => (q.govt || 0) > 0);
  const cats = [
    ['Promoters', 'promoters', 'var(--shp-prom)'],
    ['FIIs', 'fiis', 'var(--shp-fii)'],
    ['DIIs', 'diis', 'var(--shp-dii)'],
    ...(hasGovt ? [['Government', 'govt', 'var(--shp-gov)']] : []),
    ['Public', 'public', 'var(--shp-pub)'],
  ];

  const shpScale = q => {
    const sum = Number(q?.promoters || 0) + Number(q?.fiis || 0) + Number(q?.diis || 0) + Number(q?.govt || 0) + Number(q?.public || 0);
    return sum > 500 && sum <= 10500 ? 0.01 : 1;
  };
  const barsHtml = quarters.map(q => {
    const sc = shpScale(q);
    const segs = cats.map(([lbl, key, col]) => {
      const val = Number(q[key] || 0) * sc;
      return val > 0 ? `<div class="shp-seg" style="width:${Math.min(100, val).toFixed(2)}%;background:${col}" title="${escape(q.label)} · ${lbl}: ${val.toFixed(2)}%"></div>` : '';
    }).join('');
    return `<div class="shp-qrow">
      <span class="mono shp-qlabel">${escape(q.label)}</span>
      <div class="shp-bar" role="img" aria-label="${escape(q.label)} ownership mix">${segs}</div>
      <span class="mono shp-qmeta">${(Number(q.promoters || 0) * sc).toFixed(1)}% / ${((Number(q.fiis || 0) + Number(q.diis || 0)) * sc).toFixed(1)}%</span>
    </div>`;
  }).join('');

  const fmtDelta = (val) => {
    if (!Number.isFinite(val)) return '<span class="mono" style="color:var(--ar-muted)">—</span>';
    const cls = Math.abs(val) < 0.05 ? '' : val > 0 ? 'good' : 'bad';
    return `<span class="${cls ? `pill ${cls} ` : ''}mono">${val > 0 ? '+' : ''}${val.toFixed(2)} pp</span>`;
  };

  const curSc = shpScale(latest), prevSc = shpScale(prev);
  const rowsHtml = cats.map(([lbl, key, col]) => {
    const curVal = Number(latest[key] ?? 0) * curSc;
    const prevVal = prev ? Number(prev[key] ?? 0) * prevSc : null;
    const dVal = Number.isFinite(deltas[key]) ? deltas[key] : (prevVal !== null ? +(curVal - prevVal).toFixed(2) : null);
    return `<tr>
      <td><span class="shp-dot" style="background:${col}"></span>${escape(lbl)}</td>
      <td class="mono"><b>${curVal.toFixed(2)}%</b></td>
      <td class="mono" style="color:var(--ar-muted)">${prevVal !== null ? `${prevVal.toFixed(2)}%` : '—'}</td>
      <td>${fmtDelta(dVal)}</td>
    </tr>`;
  }).join('');

  const pledgeCur = Number.isFinite(latest.pledge) ? `${latest.pledge.toFixed(2)}%` : 'Not disclosed';
  const pledgePrev = prev && Number.isFinite(prev.pledge) ? `${prev.pledge.toFixed(2)}%` : '—';
  const pledgeDelta = Number.isFinite(deltas.pledge) ? fmtDelta(deltas.pledge) : '<span class="mono" style="color:var(--ar-muted)">—</span>';

  const holderMeta = {
    promoter: ['Promoter', 'var(--shp-prom)'],
    founder: ['Founder / Dir', 'var(--shp-prom)'],
    dii: ['DII / Fund', 'var(--shp-dii)'],
    fii: ['FII / FPI', 'var(--shp-fii)'],
    govt: ['Govt', 'var(--shp-gov)'],
    public: ['Public / Corp', 'var(--shp-pub)'],
  };
  const holders = Array.isArray(shp.holders) ? shp.holders.filter(h => h?.name && Number.isFinite(h?.pct) && h.pct > 0) : [];
  const renderHolderRow = (h) => {
    const [lbl, col] = holderMeta[h.group] || holderMeta.public;
    const pledgeTag = Number.isFinite(h.pledge) && h.pledge > 0
      ? `<span class="pill warn mono shp-pledge-tag">Pledged ${h.pledge.toFixed(1)}%</span>`
      : '';
    return `<div class="shp-holder-row">
      <div class="shp-holder-main">
        <span class="shp-cat-tag" style="--shp-c:${col}">${escape(lbl)}</span>
        <span class="shp-holder-name" title="${escape(h.name)}">${escape(h.name)}</span>
        ${pledgeTag}
      </div>
      <div class="shp-holder-right">
        <span class="shp-holder-track"><span style="width:${Math.min(100, h.pct).toFixed(2)}%;background:${col}"></span></span>
        <strong class="mono">${h.pct.toFixed(2)}%</strong>
      </div>
    </div>`;
  };
  const holdersHtml = holders.length ? `<div class="shp-holders">
    <div class="shp-holders-head">
      <div><strong>Major Shareholders</strong><span>NSE XBRL · ${escape(shp.holdersDate || latest.label)}</span></div>
      <span class="pill mono">${holders.length} disclosed</span>
    </div>
    <div class="shp-holders-list">${holders.slice(0, 8).map(renderHolderRow).join('')}</div>
    ${holders.length > 8 ? `<details class="shp-more"><summary>Show all ${holders.length} disclosed holders</summary><div class="shp-holders-list">${holders.slice(8).map(renderHolderRow).join('')}</div></details>` : ''}
  </div>` : '';

  return `<div class="cr-panel ar-card" style="margin-top:16px">
    <div class="card-head">
      <div>
        <h2>Shareholding Pattern</h2>
        <p>${escape(latest.label)}${Number.isFinite(latest.shareholders) ? ` · ${Number(latest.shareholders).toLocaleString('en-IN')} shareholders` : ''} · Quarterly trend &amp; QoQ shifts</p>
      </div>
      <div class="shp-legend">
        ${cats.map(([lbl, , col]) => `<span><i class="shp-dot" style="background:${col}"></i>${escape(lbl)}</span>`).join('')}
      </div>
    </div>
    <div class="ar-grid-2 shp-grid" style="align-items:start">
      <div class="wb-side">
        <div class="shp-bar-head"><span>Quarter</span><span>Ownership Mix</span><span>Prom / Inst</span></div>
        <div class="shp-bars">${barsHtml}</div>
      </div>
      <div class="wb-side">
        <div class="tbl-wrap">
          <table class="peer-tbl shp-tbl">
            <thead><tr><th>Category</th><th>${escape(latest.label)}</th><th>${prev ? escape(prev.label) : 'Prev Q'}</th><th>QoQ Δ</th></tr></thead>
            <tbody>
              ${rowsHtml}
              <tr>
                <td>Promoter Pledge %</td>
                <td class="mono">${escape(pledgeCur)}</td>
                <td class="mono" style="color:var(--ar-muted)">${escape(pledgePrev)}</td>
                <td>${pledgeDelta}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>
    ${holdersHtml}
    ${shp.takeaway ? `<p class="shp-takeaway">${escape(shp.takeaway)}</p>` : ''}
  </div>`;
}

function renderCoreFundamentalsCard(company) {
  const lf = company.liveFundamentals || {};
  const cons = company.analystConsensus || {};
  const cmp = company.bars?.at(-1)?.[4];
  const tiles = [];
  const addTile = (lbl, valStr, sub) => {
    if (tiles.length < 8 && valStr) {
      tiles.push(`<div class="stat-tile"><small>${escape(lbl)}</small><strong class="mono">${escape(valStr)}</strong><span>${escape(sub)}</span></div>`);
    }
  };
  if (Number.isFinite(lf.marketCapCr)) addTile('Market Cap', crFmt(lf.marketCapCr), 'Exchange capitalization');
  if (Number.isFinite(lf.trailingPe)) addTile('Trailing P/E', `${lf.trailingPe.toFixed(1)}x`, 'TTM price / earnings');
  else if (Number.isFinite(lf.forwardPe)) addTile('Forward P/E', `${lf.forwardPe.toFixed(1)}x`, 'Forward consensus multiple');
  if (Number.isFinite(lf.priceToBook)) addTile('Price / Book', `${lf.priceToBook.toFixed(2)}x`, 'Market value / book');
  if (Number.isFinite(lf.roePct)) addTile('ROE', `${lf.roePct.toFixed(1)}%`, 'Return on equity (TTM)');
  if (Number.isFinite(lf.operatingMarginPct)) addTile('Operating Margin', `${lf.operatingMarginPct.toFixed(1)}%`, 'TTM EBIT margin');
  if (Number.isFinite(lf.deRatio)) addTile('Debt / Equity', `${lf.deRatio.toFixed(2)}x`, 'Total debt / equity');
  if (Number.isFinite(lf.revenueGrowthPct)) addTile('Revenue Growth', `${lf.revenueGrowthPct > 0 ? '+' : ''}${lf.revenueGrowthPct.toFixed(1)}%`, 'YoY sales growth');
  if (Number.isFinite(cons.mean)) {
    const up = Number.isFinite(cmp) && cmp > 0 ? ((cons.mean / cmp) - 1) * 100 : null;
    const cls = up != null ? (up >= 8 ? 'good' : up <= -8 ? 'bad' : 'warn') : '';
    const badge = up != null ? `<span class="pill ${cls}">${up >= 0 ? '+' : ''}${Math.round(up)}%</span>` : '';
    const sub = cons.analysts ? `${cons.analysts} ${cons.analysts === 1 ? 'analyst' : 'analysts'}` : 'Consensus target';
    tiles.push(`<div class="stat-tile"><small>Analyst Target</small><strong class="mono">${rupees(cons.mean)}</strong><div style="display:flex;justify-content:space-between;align-items:center;margin-top:6px;gap:6px"><span>${escape(sub)}</span>${badge}</div></div>`);
  }
  if (!tiles.length) return '';
  return `<section class="cr-panel ar-card" aria-label="TTM Fundamentals" style="margin-top:16px">
    <div class="card-head"><h2>TTM Fundamentals &amp; Snapshot</h2><div style="display:flex;gap:6px;flex-wrap:wrap">${lf.updatedAt ? `<span class="pill good mono" title="Live TTM fundamentals refreshed">Live TTM · ${escape(lf.updatedAt)}</span>` : ''}<span class="pill good">${escape(company.sector || 'NSE Listing')}</span></div></div>
    <div class="ar-grid-4">${tiles.join('')}</div>
  </section>`;
}

function extractObservationPoints(company) {
  const obs = section(company, 'Observations');
  const pros = (company.strengths || []).map(x => ({ ...x }));
  const cons = (company.risks || []).map(x => ({ ...x }));
  if (!obs?.markdown) return { pros, cons };
  const plain = s => String(s || '').replace(/\[([^\]]+)\]\([^)]+\)/g, '$1').replace(/[*_`]/g, '').trim();
  for (const tbl of parseMarkdownTables(obs.markdown)) {
    const hdr = (tbl[0] || []).map(h => h.toLowerCase());
    const idxProCon = hdr.findIndex(h => /pro\s*\/\s*con/.test(h));
    if (idxProCon < 0) continue;
    for (const row of tbl.slice(1)) {
      const kind = plain(row[idxProCon]).toLowerCase();
      const title = plain(row[0]);
      const number = plain(row[2] || '');
      const detail = plain(row[3] || '');
      const context = plain(row[4] || '');
      if (!title || !detail) continue;
      const target = kind.includes('con') ? cons : pros;
      const existing = target.find(x => x.title?.toLowerCase() === title.toLowerCase());
      if (existing) {
        if (!existing.number && number) existing.number = number;
        if (!existing.context && context) existing.context = context;
        if (detail.length > (existing.detail || '').length) existing.detail = detail;
      } else {
        target.push({ title, detail, number, context });
      }
    }
  }
  return { pros: pros.slice(0, 4), cons: cons.slice(0, 4) };
}

function buildBusinessNarrative(company, fin) {
  const plain = s => String(s || '').replace(/\[([^\]]+)\]\([^)]+\)/g, '$1').replace(/[*_`#]/g, '').replace(/\s+/g, ' ').trim();
  const skip = p => /^(?:Data as of\b|Descriptive research only\b|Price (?:is|reflects) the official NSE close\b|Figures are (?:standalone|consolidated)\b|Amounts in ₹ crore\b)/i.test(p);
  const paras = [];
  const seen = new Set();
  const pushPara = raw => {
    const txt = plain(raw);
    if (!txt || txt.length < 35 || skip(txt)) return;
    const key = txt.slice(0, 64).toLowerCase();
    if (seen.has(key)) return;
    seen.add(key);
    paras.push(txt);
  };
  if (company.intro) pushPara(company.intro);
  for (const secName of ['Summary', 'Observations', 'Prospects and risks']) {
    const sec = section(company, secName);
    if (!sec?.markdown) continue;
    for (const block of sec.markdown.split(/\n\s*\n/)) {
      const b = block.trim();
      if (!b || /^[|#>`*]/.test(b) || /^-\s/.test(b)) continue;
      pushPara(b);
      if (paras.length >= 4) break;
    }
    if (paras.length >= 4) break;
  }
  const totalLen = paras.join(' ').length;
  if (totalLen < 260) {
    const nuance = SECTOR_NUANCES[company.subtype];
    if (nuance?.whyDifferent) pushPara(nuance.whyDifferent);
    const s = fin?.latest;
    const lf = company.liveFundamentals || {};
    if (s && Number.isFinite(s.rev) && Number.isFinite(s.pat)) {
      const npmStr = Number.isFinite(s.npm) ? ` (${s.npm.toFixed(1)}% net margin)` : '';
      const roeStr = Number.isFinite(lf.roePct) ? ` with TTM ROE of ${lf.roePct.toFixed(1)}%` : '';
      pushPara(`In ${s.label || s.period}, ${company.name} reported revenue of ${crFmt(s.rev)} and net profit of ${crFmt(s.pat)}${npmStr}${roeStr}, evaluated on a ${company.basis || 'reported'} accounting basis.`);
    }
  }
  return paras.slice(0, 4);
}

function renderBusinessOverviewCard(company, fin) {
  const paras = buildBusinessNarrative(company, fin);
  const lf = company.liveFundamentals || {};
  const s = fin?.latest;
  const facts = [];
  if (Number.isFinite(lf.marketCapCr)) facts.push(['Market Capitalization', crFmt(lf.marketCapCr), 'Exchange valuation']);
  if (s && Number.isFinite(s.rev)) facts.push(['Annual Revenue', crFmt(s.rev), s.label || s.period]);
  if (s && Number.isFinite(s.pat)) facts.push(['Net Profit (PAT)', crFmt(s.pat), Number.isFinite(s.npm) ? `${s.npm.toFixed(1)}% net margin` : (s.label || s.period)]);
  facts.push(['Industry Archetype', company.subtype ? company.subtype.replaceAll('_', ' ') : (company.sector || 'NSE Equity'), company.basis || 'Reported basis']);

  const { pros, cons } = extractObservationPoints(company);
  const thesisCols = (pros.length || cons.length) ? `<div class="ar-grid-2" style="margin-top:14px">${[['Key Investment Merits', pros, 'good'], ['Key Investment Risks', cons, 'warn']].map(([lbl, items, cls]) =>
    `<div class="wb-side"><span class="pill ${cls}" style="margin-bottom:10px">${lbl}</span>${items.length ? items.map(it => `<div class="biz-merit-item">
      <div class="biz-merit-head"><strong>${escape(it.title)}</strong>${it.number ? `<span class="pill ${cls} mono">${escape(it.number)}</span>` : ''}</div>
      <p>${escape(it.detail)}</p>
      ${it.context ? `<small class="biz-merit-ctx">${escape(it.context)}</small>` : ''}
    </div>`).join('') : '<p class="cr-note">No structured signals captured.</p>'}</div>`).join('')}</div>` : '';

  return `<div class="cr-panel ar-card">
    <div class="card-head"><div><h2>Business Overview &amp; Investment Thesis</h2><p>${escape(company.sector || '')}${company.basis ? ` · ${escape(company.basis)}` : ''}</p></div></div>
    ${facts.length ? `<div class="ar-grid-4" style="margin-bottom:14px">${facts.slice(0, 4).map(([lbl, val, sub]) => `<div class="stat-tile"><small>${escape(lbl)}</small><strong class="mono">${escape(val)}</strong><span>${escape(sub)}</span></div>`).join('')}</div>` : ''}
    <div class="biz-narrative">${paras.length ? paras.map(p => `<p>${escape(p)}</p>`).join('') : '<p>Primary exchange filings and operating history are summarized across the sections above.</p>'}</div>
    ${thesisCols}
  </div>`;
}

export function renderCompanyResearch(company, config, priceTools) {
  const intro = company.intro || '';

  // Preserve exact contract for uncovered / synthetic test-fixture stocks
  if (!company.coverage) {
    const valTitle = Number.isFinite(config?.baseResult?.value)
      ? config.currentComparisonAvailable === false ? 'Historical equity scenario' : isSensitivity(config) ? 'Valuation sensitivity' : 'Intrinsic value'
      : 'Valuation research';
    return `<div class="cr-content">
      <section id="market-overview" class="cr-section cr-reveal">
        <div data-ar-candle-host>${company.bars?.length > 1 ? renderCandlestickCard(company, config) : '<div class="cr-panel"><p>Price history is unavailable in this snapshot.</p></div>'}</div>
        <div data-ar-exec-host>${renderCoreFundamentalsCard(company)}</div>
      </section>
      <section id="valuation-overview" class="cr-section cr-reveal">
        ${heading(valTitle)}${valuationFallback(company, config)}
      </section>
      <section id="business-overview" class="cr-section cr-reveal">
        ${heading('Business Overview')}<div class="cr-panel cr-business"><div><h3>${escape(company.name)}</h3><p>${escape(intro || 'Company filings and available research are summarized above.')}</p></div></div>
      </section>
    </div>`;
  }

  const fin = extractStatements(company);
  const model = buildValuationModel(company, config);
  const scores = computeRealScores(company, fin, model);
  const alpha = computeAlphaSpreadMetrics(company, fin, model);
  const baseVal = model.available ? calcValuation(model, 'Base') : null;
  const chartConfig = baseVal && config?.currentComparisonAvailable !== false
    ? { ...config, baseResult: { ...(config?.baseResult || {}), value: baseVal.blended }, currentComparisonAvailable: true }
    : config;
  const subItems = subsectorEvidence(company);
  const subsectorHtml = renderSubsectorLens(company);
  const nuanceFallback = subsectorHtml ? '' : renderNuanceCard(company, subItems);
  const contractAlert = (!model.available || config?.currentComparisonAvailable === false || isSensitivity(config))
    ? `<div class="cr-panel ar-card" style="margin-top:12px">${heading(config?.currentComparisonAvailable === false ? 'Historical equity scenario' : isSensitivity(config) ? 'Valuation sensitivity' : 'Model diagnostics')}${valuationFallback(company, config)}</div>` : '';
  const pricesHtml = renderPricesSection(company, model, baseVal?.blended, 'targets');

  return `<div class="cr-content" data-cr-overview>
    <section id="market-overview" class="cr-section cr-reveal">
      <div data-ar-candle-host>${company.bars?.length > 1 ? renderCandlestickCard(company, chartConfig) : '<div class="cr-panel"><p>Price history is unavailable in this snapshot.</p></div>'}</div>
      <div data-ar-exec-host>${renderExecutiveSnapshot(company, model, fin, scores)}</div>
    </section>

    <section id="valuation-overview" class="cr-section cr-reveal">
      ${renderWorkbenchMarkup(company, model, fin, '3y')}
      ${contractAlert}
      <div data-ar-vbands-host>${renderValuationBandsCard(company)}</div>
    </section>

    <section id="profitability-overview" class="cr-section cr-reveal">
      ${renderProfitabilityReport(company, fin, scores, alpha)}
    </section>

    <section id="solvency-overview" class="cr-section cr-reveal">
      ${renderSolvencyReport(company, fin, scores, alpha)}
      ${renderOperatingLens(company, fin.latest?.period)}
      <div data-ar-peps-host style="margin-top:16px">${renderPriceEpsCard(company)}</div>
    </section>

    <section id="financial-overview" class="cr-section cr-reveal" data-ar-fin-host>
      ${renderFinancialsCard(company, fin, alpha)}
    </section>

    <section id="forward-overview" class="cr-section cr-reveal" data-ar-forecast-host>
      ${renderForecastSection(company, model)}
    </section>

    <section id="papers-overview" class="cr-section cr-reveal" data-wb-papers-host>${pricesHtml}</section>

    ${(subsectorHtml || nuanceFallback) ? `<section id="sector-overview" class="cr-section cr-reveal">
      ${subsectorHtml || nuanceFallback}
    </section>` : ''}
  </div>
  <div id="ar-fin-window" class="cr-content" hidden></div>
  <div id="ar-news-window" class="cr-content subview-window" hidden>
    <div class="fs-topbar subview-topbar">
      <button type="button" class="chip" data-close-subview>← Back to Research Overview</button>
      <div class="subview-actions">
        <button type="button" class="chip" data-open-subview="business">Business &amp; Shareholding</button>
        <button type="button" class="chip" data-open-subview="financials">Financial Statements</button>
      </div>
    </div>
    <section id="news-overview" class="cr-section cr-seen">${renderNewsPanelHtml(company)}</section>
  </div>
  <div id="ar-biz-window" class="cr-content subview-window" hidden>
    <div class="fs-topbar subview-topbar">
      <button type="button" class="chip" data-close-subview>← Back to Research Overview</button>
      <div class="subview-actions">
        <button type="button" class="chip" data-open-subview="news">News &amp; Filings</button>
        <button type="button" class="chip" data-open-subview="financials">Financial Statements</button>
      </div>
    </div>
    <section id="business-overview" class="cr-section cr-seen">
      ${renderBusinessOverviewCard(company, fin)}
      <div data-ar-shareholding-host>${renderShareholdingCard(company)}</div>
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
  let model = buildValuationModel(company, config);
  let alpha = computeAlphaSpreadMetrics(company, fin, model);
  let activeParams = model.available ? { ...model.defaults } : null;
  let editedSliders = false;
  let histTf = '3y', pricesView = 'targets';
  const newsState = { filter: 'all', showAll: false };
  const fsState = { open: false, tab: 'income', freq: 'annual', mode: 'val', expandedRow: null, sankeyIdx: -1 };
  const overviewWrap = root.querySelector('[data-cr-overview]');
  const finWin = root.querySelector('#ar-fin-window');
  const newsWin = root.querySelector('#ar-news-window');
  const bizWin = root.querySelector('#ar-biz-window');
  let activeSubview = 'overview';

  function setSubview(view = 'overview', opts = {}) {
    if (!overviewWrap) return;
    const target = (view === 'financials' && finWin) ? 'financials'
      : (view === 'news' && newsWin) ? 'news'
      : (view === 'business' && bizWin) ? 'business'
      : 'overview';
    activeSubview = target;
    if (opts.tab) { fsState.tab = opts.tab; fsState.expandedRow = null; }
    fsState.open = target === 'financials';
    overviewWrap.hidden = target !== 'overview';
    if (finWin) {
      finWin.hidden = target !== 'financials';
      if (target === 'financials') {
        finWin.innerHTML = renderFinancialStatementsView(company, fin, alpha, fsState);
        mountInfoTips(finWin);
      }
    }
    if (newsWin) newsWin.hidden = target !== 'news';
    if (bizWin) bizWin.hidden = target !== 'business';
    if (target !== 'overview' || opts.scrollTop) {
      globalThis.scrollTo?.({ top: 0, behavior: 'smooth' });
    }
    root.dispatchEvent(new CustomEvent('artha:fin-state', { detail: { open: fsState.open, tab: fsState.tab } }));
    root.dispatchEvent(new CustomEvent('artha:subview-state', { detail: { view: target, skipHistory: Boolean(opts.skipHistory) } }));
  }

  function setFinWindow(open, tab = null) {
    setSubview(open ? 'financials' : 'overview', { tab, scrollTop: !open });
  }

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
      pins[1].style.left = pos(model.price) + '%'; pins[1].querySelector('.spec-lbl').textContent = `CMP ${rupees(model.price)}`;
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

    // Comparison Bar, Historical FV Chart, Audit, Forecasts & Papers Artha FV sync
    const cbEl = root.querySelector('[data-wb-compbar]'); if (cbEl) cbEl.innerHTML = renderCompBarHTML(base, model);
    const hvEl = root.querySelector('[data-wb-histfv]'); if (hvEl) hvEl.innerHTML = renderHistFvSvg(buildHistoricalFvSeries(company, fin, model, base.blended, histTf));
    const audEl = root.querySelector('[data-wb-audit]'); if (audEl) audEl.innerHTML = renderAuditHTML(model, activeParams);
    const fcEl = root.querySelector('[data-wb-forecast]');
    if (fcEl && base.schedule.length) {
      const fWrap = renderForecastSection(company, model, activeParams);
      const tmp = document.createElement('div');
      tmp.innerHTML = fWrap;
      const inner = tmp.querySelector('[data-wb-forecast]')?.innerHTML;
      if (inner) fcEl.innerHTML = inner;
    }
    const pHost = root.querySelector('[data-wb-papers-host]');
    if (pHost) pHost.innerHTML = renderPricesSection(company, model, base.blended, pricesView);
  }

  if (model.available) {
    const audEl = root.querySelector('[data-wb-audit]'); if (audEl) audEl.innerHTML = renderAuditHTML(model, activeParams);
  }

  root.addEventListener('input', event => {
    const sl = event.target.closest?.('[data-wb-sl]');
    if (!sl || !activeParams) return;
    const k = sl.dataset.wbSl;
    editedSliders = true;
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
    if (event.target.matches('[data-ar-news-filter]')) {
      newsState.filter = event.target.value || 'all';
      newsState.showAll = false;
      const host = root.querySelector('#news-overview');
      if (host) host.innerHTML = renderNewsPanelHtml(company, newsState);
      return;
    }
    if (event.target.matches('[data-ar-sankey-year]')) {
      const idx = Number(event.target.value);
      if (finWin && finWin.contains(event.target)) {
        fsState.sankeyIdx = idx;
        finWin.innerHTML = renderFinancialStatementsView(company, fin, alpha, fsState);
        mountInfoTips(finWin);
      } else {
        const card = event.target.closest('.ar-card');
        if (card) card.outerHTML = renderSankeyHTML(company, fin, idx);
      }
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
      editedSliders = caseBtn.dataset.wbCase !== 'Base';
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
      const zone = alertBtn.closest('[data-ar-buyzone]');
      const fv = Number(zone?.dataset.fv || 0);
      const mos = Number(zone?.querySelector('[data-ar-mos-preset][aria-pressed="true"]')?.dataset.arMosPreset || 20);
      const buyTarget = Number.isFinite(fv) && fv > 0 ? +(fv * (1 - mos / 100)).toFixed(2) : null;
      alertBtn.textContent = '✓ Buy Alert Pinned';
      alertBtn.setAttribute('aria-pressed', 'true');
      if (buyTarget && company.symbol) {
        root.dispatchEvent(new CustomEvent('artha:pin-alert', {
          bubbles: true,
          detail: { symbol: company.symbol, type: 'price_below', threshold: buyTarget },
        }));
      }
      return;
    }
    const openSubBtn = event.target.closest?.('[data-open-subview]');
    if (openSubBtn) {
      setSubview(openSubBtn.dataset.openSubview || 'overview');
      return;
    }
    if (event.target.closest?.('[data-close-subview]')) {
      setSubview('overview', { scrollTop: true });
      return;
    }
    const openWinBtn = event.target.closest?.('[data-open-fin-window]');
    if (openWinBtn) {
      setFinWindow(true, openWinBtn.dataset.openFinWindow || 'income');
      return;
    }
    if (event.target.closest?.('[data-close-fin-window]')) {
      setFinWindow(false);
      root.querySelector('#financial-overview')?.scrollIntoView?.({ behavior: 'smooth', block: 'start' });
      return;
    }
    const fsTabBtn = event.target.closest?.('[data-fs-tab]');
    if (fsTabBtn && finWin) {
      fsState.tab = fsTabBtn.dataset.fsTab;
      fsState.expandedRow = null;
      finWin.innerHTML = renderFinancialStatementsView(company, fin, alpha, fsState);
      mountInfoTips(finWin);
      return;
    }
    const fsFreqBtn = event.target.closest?.('[data-fs-freq]');
    if (fsFreqBtn && finWin) {
      fsState.freq = fsFreqBtn.dataset.fsFreq;
      fsState.expandedRow = null;
      finWin.innerHTML = renderFinancialStatementsView(company, fin, alpha, fsState);
      mountInfoTips(finWin);
      return;
    }
    const fsModeBtn = event.target.closest?.('[data-fs-mode]');
    if (fsModeBtn && finWin) {
      fsState.mode = fsModeBtn.dataset.fsMode;
      finWin.innerHTML = renderFinancialStatementsView(company, fin, alpha, fsState);
      mountInfoTips(finWin);
      return;
    }
    const fsRowBtn = event.target.closest?.('[data-fs-row]');
    if (fsRowBtn && finWin) {
      const idx = Number(fsRowBtn.dataset.fsRow);
      fsState.expandedRow = fsState.expandedRow === idx ? null : idx;
      finWin.innerHTML = renderFinancialStatementsView(company, fin, alpha, fsState);
      mountInfoTips(finWin);
      return;
    }
    const histBtn = event.target.closest?.('[data-wb-histtf]');
    if (histBtn) {
      histTf = histBtn.dataset.wbHisttf;
      histBtn.closest('.wb-side')?.querySelectorAll('[data-wb-histtf]').forEach(b => b.setAttribute('aria-pressed', String(b === histBtn)));
      const curFv = activeParams ? calcValuation(model, 'Custom', activeParams).blended : null;
      const hvEl = root.querySelector('[data-wb-histfv]');
      if (hvEl && curFv) hvEl.innerHTML = renderHistFvSvg(buildHistoricalFvSeries(company, fin, model, curFv, histTf));
      return;
    }
    const nmore = event.target.closest?.('[data-ar-nmore]');
    if (nmore) {
      newsState.showAll = nmore.dataset.arNmore === '1';
      const host = root.querySelector('#news-overview');
      if (host) host.innerHTML = renderNewsPanelHtml(company, newsState);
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

  let baseVal = model.available ? calcValuation(model, 'Base') : null;
  let chartConfig = baseVal && config?.currentComparisonAvailable !== false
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

  root.addEventListener('artha:fin-window', event => {
    const { open, tab } = event.detail || {};
    setFinWindow(Boolean(open), tab || null);
  });

  root.addEventListener('artha:subview', event => {
    const { view, skipHistory } = event.detail || {};
    setSubview(view || 'overview', { skipHistory });
  });

  root.addEventListener('artha:prices-view', event => {
    pricesView = event.detail?.view === 'reports' ? 'reports' : 'targets';
    const curFv = activeParams ? calcValuation(model, 'Custom', activeParams).blended : null;
    const pHost = root.querySelector('[data-wb-papers-host]');
    if (pHost) pHost.innerHTML = renderPricesSection(company, model, curFv, pricesView);
  });

  root.addEventListener('artha:live-refresh', event => {
    const fresh = event.detail?.company || event.detail;
    if (!fresh || typeof fresh !== 'object') return;
    const barsUpdated = Array.isArray(fresh.bars) && fresh.bars.length > 0;
    const fundUpdated = Boolean(fresh.liveFundamentals);
    const consUpdated = Boolean(fresh.analystConsensus || Array.isArray(fresh.researchPapers));
    if (barsUpdated) company.bars = fresh.bars;
    if (fresh.liveFundamentals) company.liveFundamentals = fresh.liveFundamentals;
    if (fresh.analystConsensus) company.analystConsensus = fresh.analystConsensus;
    if (Array.isArray(fresh.researchPapers)) company.researchPapers = fresh.researchPapers;
    if (fresh.valuationBands) company.valuationBands = fresh.valuationBands;
    if (fresh.shareholding) company.shareholding = fresh.shareholding;
    if (fresh.priceDate) company.priceDate = fresh.priceDate;
    if (fresh.asOfDate) company.asOfDate = fresh.asOfDate;

    if (barsUpdated || fundUpdated || consUpdated) {
      model = buildValuationModel(company, config);
      alpha = computeAlphaSpreadMetrics(company, fin, model);
      if (model.available && (!activeParams || !editedSliders)) activeParams = { ...model.defaults };
      baseVal = model.available ? calcValuation(model, 'Base') : null;
      chartConfig = baseVal && config?.currentComparisonAvailable !== false
        ? { ...config, baseResult: { ...(config?.baseResult || {}), value: baseVal.blended }, currentComparisonAvailable: true }
        : config;
      const scores = company.coverage ? computeRealScores(company, fin, model) : null;
      const execHost = root.querySelector('[data-ar-exec-host]');
      if (execHost) {
        execHost.innerHTML = company.coverage
          ? renderExecutiveSnapshot(company, model, fin, scores)
          : renderCoreFundamentalsCard(company);
      }
      const snapHost = root.querySelector('[data-ar-snap-evidence-host]');
      if (snapHost) snapHost.innerHTML = renderSnapshotEvidence(company, config);
      if (barsUpdated) {
        mountCandlestickChart(root, company, chartConfig);
        const pepsHost = root.querySelector('[data-ar-peps-host]');
        if (pepsHost && !pepsHost.querySelector('[data-ar-peps-wrap]')) {
          pepsHost.innerHTML = renderPriceEpsCard(company);
        }
        mountPriceEpsChart(root, company);
      }
      syncWorkbench();
      if (consUpdated && !model.available) {
        const fcHost = root.querySelector('[data-ar-forecast-host]');
        if (fcHost) fcHost.innerHTML = renderForecastSection(company, model);
      }
      mountInfoTips(root);
    }
    if (fresh.valuationBands) {
      const vbHost = root.querySelector('[data-ar-vbands-host]');
      if (vbHost && !vbHost.querySelector('[data-ar-vbands-wrap]')) {
        vbHost.innerHTML = renderValuationBandsCard(company);
      }
      mountValuationBands(root, company);
    }
    if (fresh.shareholding) {
      const shpHost = root.querySelector('[data-ar-shareholding-host]');
      if (shpHost) shpHost.innerHTML = renderShareholdingCard(company);
    }
    if (Array.isArray(fresh.news)) {
      company.news = fresh.news;
      const host = root.querySelector('#news-overview');
      if (host) host.innerHTML = renderNewsPanelHtml(company, newsState);
    }
  });

  const initialSub = root.dataset.initialSubview || globalThis.document?.body?.dataset?.initialSubview || '';
  if (initialSub === 'news' || initialSub === 'business') {
    setSubview(initialSub, { skipHistory: true });
  }
  mountCandlestickChart(root, company, chartConfig);
  mountPriceEpsChart(root, company);
  mountValuationBands(root, company);
  mountInfoTips(root);
  mountResearchMotion(root);
}
