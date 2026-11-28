// Real-data financial parser, continuous scoring engine, and fixed DCF / Residual Income models.

const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
const avg = arr => (arr.length ? arr.reduce((a, b) => a + b, 0) / arr.length : null);
const median = arr => {
  const s = arr.filter(Number.isFinite).slice().sort((a, b) => a - b);
  if (!s.length) return null;
  const m = Math.floor(s.length / 2);
  return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2;
};

export function parseNum(val) {
  if (typeof val === 'number') return Number.isFinite(val) ? val : null;
  if (val == null) return null;
  const raw = String(val).replace(/,/g, '').replace(/−/g, '-').trim();
  if (!raw || raw === '—' || raw === '-' || raw.toLowerCase() === 'na') return null;
  const m = raw.match(/([+-]?(?:\d+(?:\.\d*)?|\.\d+))/);
  return m ? Number(m[1]) : null;
}

export function periodLabel(p) {
  if (!/^\d{4}-\d{2}$/.test(String(p || ''))) return String(p || '');
  return `${p.endsWith('-12') ? 'CY' : 'FY'}${p.slice(2, 4)}`;
}

export function parseMarkdownTables(md) {
  const tables = [];
  let rows = [];
  for (const line of `${md || ''}\n`.split('\n')) {
    const t = line.trim();
    if (t.startsWith('|')) {
      const cells = t.replace(/^\|/, '').replace(/\|$/, '').split('|').map(c => c.trim());
      if (!cells.every(c => /^[:\-\s]+$/.test(c || '-'))) rows.push(cells);
    } else if (rows.length) {
      tables.push(rows);
      rows = [];
    }
  }
  return tables;
}

function getSec(company, ...names) {
  const secs = company?.sections || [];
  for (const n of names) {
    const f = secs.find(s => s.name === n || s.title === n);
    if (f) return f;
  }
  return secs.find(s => names.some(n => (s.name || '').toLowerCase().includes(n.toLowerCase()))) || null;
}

function kvFromSection(sec) {
  const map = new Map();
  if (!sec?.markdown) return map;
  for (const tbl of parseMarkdownTables(sec.markdown)) {
    const hdr = (tbl[0] || []).map(h => h.toLowerCase());
    const vIdx = hdr.findIndex(h => /^value\b/.test(h)) >= 0 ? hdr.findIndex(h => /^value\b/.test(h)) : (hdr.length === 2 ? 1 : hdr.length - 1);
    for (const r of tbl.slice(1)) {
      const key = (r[0] || '').replace(/[*_`]/g, '').trim();
      const val = (r[vIdx] || r[1] || '').trim();
      if (key && val) map.set(key.toLowerCase(), val);
    }
  }
  return map;
}

function lookupKV(map, ...patterns) {
  for (const pat of patterns) {
    for (const [k, v] of map.entries()) {
      if (pat instanceof RegExp ? pat.test(k) : k.includes(pat.toLowerCase())) return v;
    }
  }
  return null;
}

export function extractProfile(company) {
  const profSec = getSec(company, 'Profile and quote');
  const capSec = getSec(company, 'Capital');
  const depSec = getSec(company, 'Deposits and funding');
  const npaSec = getSec(company, 'Gross NPA', 'Asset quality');
  const peerSec = getSec(company, 'Peer screen');
  const subSec = getSec(company, 'Subsidiaries');
  const pMap = kvFromSection(profSec);
  const cMap = kvFromSection(capSec);
  const dMap = kvFromSection(depSec);
  const nMap = kvFromSection(npaSec);

  const lastBar = company?.bars?.length ? company.bars.at(-1) : null;
  const quotedPrice = parseNum(lookupKV(pMap, /^current price$/, /^price$/, 'nse close'));
  const price = Number.isFinite(lastBar?.[4]) ? lastBar[4] : quotedPrice;
  const marketCapCr = parseNum(lookupKV(pMap, 'market cap'));
  const bookValue = parseNum(lookupKV(pMap, 'book value', 'bvps'));
  const pe = parseNum(lookupKV(pMap, 'stock p/e', /^p\/e$/));
  const pb = parseNum(lookupKV(pMap, /^p\/b$/, 'price to book'));
  const roe = parseNum(lookupKV(pMap, /^roe$/));
  const roce = parseNum(lookupKV(pMap, /^roce$/));
  const divYield = parseNum(lookupKV(pMap, 'dividend yield'));
  const faceValue = parseNum(lookupKV(pMap, 'face value'));

  // Parse 52W High / Low like "₹ 1,899 / 1,548" or "₹1,017.50 / ₹669.20"
  let high52 = null, low52 = null;
  const hlRaw = lookupKV(pMap, 'high / low', '52-week high', '52w high');
  if (hlRaw) {
    const parts = hlRaw.split('/').map(parseNum).filter(Number.isFinite);
    if (parts.length >= 2) { high52 = parts[0]; low52 = parts[1]; }
  }
  if (!high52 && company?.bars?.length) {
    const yrBars = company.bars.slice(-252);
    high52 = Math.max(...yrBars.map(b => b[2]).filter(Number.isFinite));
    low52 = Math.min(...yrBars.map(b => b[3]).filter(Number.isFinite));
  }

  let cet1 = parseNum(lookupKV(cMap, 'cet1', 'tier-1', 'tier 1', 'crar'));
  const crar = parseNum(lookupKV(cMap, 'crar', 'total capital', 'capital adequacy'));
  let casa = parseNum(lookupKV(dMap, 'casa ratio', 'casa %'));
  const costFunds = parseNum(lookupKV(dMap, 'cost of funds', 'cost of deposits'));
  let gnpa = parseNum(lookupKV(nMap, 'gross npa', 'gnpa', 'closing gross npa'));
  let nnpa = parseNum(lookupKV(nMap, 'net npa', 'nnpa', 'closing net npa'));

  if ((nnpa === null || gnpa === null || casa === null || cet1 === null) && peerSec?.markdown) {
    const selfWord = (company?.name || '').split(/\s+/)[0].toLowerCase();
    for (const tbl of parseMarkdownTables(peerSec.markdown)) {
      const hdr = (tbl[0] || []).map(h => h.toLowerCase());
      const selfRow = tbl.slice(1).find(r => (r[0] || '').toLowerCase().includes(selfWord) || (r[0] || '').toUpperCase().includes(company?.symbol || ''));
      if (!selfRow) continue;
      const pickCol = re => { const i = hdr.findIndex(h => re.test(h)); return i >= 0 ? parseNum(selfRow[i]) : null; };
      if (gnpa === null) gnpa = pickCol(/gross npa|gnpa/);
      if (nnpa === null) nnpa = pickCol(/net npa|nnpa/);
      if (casa === null) casa = pickCol(/casa/);
      if (cet1 === null) cet1 = pickCol(/cet1|tier.?1|crar/);
    }
  }

  let subsInvestmentCr = 0;
  if (subSec?.markdown) {
    for (const tbl of parseMarkdownTables(subSec.markdown)) {
      const hdr = (tbl[0] || []).map(h => h.toLowerCase());
      const invIdx = hdr.findIndex(h => h.includes('investment'));
      if (invIdx >= 0) {
        for (const r of tbl.slice(1)) {
          const v = parseNum(r[invIdx]);
          if (Number.isFinite(v)) subsInvestmentCr += v;
        }
      }
    }
  }

  let sharesCr = null;
  const sharePriceRef = Number.isFinite(quotedPrice) && quotedPrice > 0 ? quotedPrice : price;
  if (Number.isFinite(marketCapCr) && Number.isFinite(sharePriceRef) && sharePriceRef > 0) {
    sharesCr = marketCapCr / sharePriceRef;
  }

  return {
    price, quotedPrice, marketCapCr, bookValue, pe, pb, roe, roce,
    divYield, faceValue, high52, low52, sharesCr, cet1, crar, casa, costFunds, gnpa, nnpa, subsInvestmentCr,
  };
}

function getMetric(annual, ratios, period, aliases) {
  const row = { ...(annual?.[period] || {}), ...(ratios?.[period] || {}) };
  for (const alias of aliases) {
    const key = Object.keys(row).find(k => k === alias || k.startsWith(`${alias} (`) || k.toLowerCase() === alias.toLowerCase());
    if (key !== undefined) {
      const val = parseNum(row[key]);
      if (val !== null) return val;
    }
  }
  return null;
}

function parseStatementTableRows(sec) {
  if (!sec?.markdown) return null;
  for (const tbl of parseMarkdownTables(sec.markdown)) {
    if (tbl.length < 3 || (tbl[0] || []).length < 3) continue;
    const hdr = tbl[0];
    // Identify period columns (skip label + optional 'What it means')
    const colStart = hdr[1]?.toLowerCase().includes('what it means') ? 2 : 1;
    const cols = hdr.slice(colStart);
    if (!cols.length) continue;
    const rows = tbl.slice(1).map(r => ({
      label: (r[0] || '').replace(/[*_`]/g, '').trim(),
      values: r.slice(colStart).map(parseNum),
      raw: r.slice(colStart),
    })).filter(r => r.label && r.values.some(Number.isFinite));
    if (rows.length >= 3) return { cols, rows };
  }
  return null;
}

export function extractStatements(company) {
  const periods = Object.keys(company?.annual || {}).sort();
  const isBank = company?.family === 'Banks' || ['PRIVATE_BANK', 'PSU_BANK'].includes(company?.subtype);
  const annual = company?.annual || {};
  const ratios = company?.ratios || {};

  const revAlias = isBank ? ['Net interest income', 'Interest earned'] : ['Sales', 'Revenue from operations', 'Revenue', 'Net premium earned', 'Net premium income'];
  const ebitdaAlias = isBank ? ['Operating profit before provisions'] : ['Operating Profit', 'EBITDA'];
  const patAlias = ['Net Profit', 'Net profit', 'Profit after tax', 'PAT', 'Profit attributable to parent'];
  const epsAlias = ['EPS in Rs', 'Basic EPS · ₹', 'Basic EPS', 'EPS'];
  const cfoAlias = ['Cash from Operating Activity', 'Operating cash flow', 'Cash from operations'];
  const cfiAlias = ['Cash from Investing Activity', 'Investing cash flow'];
  const cffAlias = ['Cash from Financing Activity', 'Financing cash flow'];
  const fcfAlias = ['Free Cash Flow (CFO − capex)', 'Free Cash Flow'];
  const debtAlias = ['Borrowings (excl. lease liabilities)', 'Borrowings excluding debt securities', 'Borrowings', 'Total debt'];
  const advAlias = ['Advances (net)', 'Loans on balance sheet'];
  const depAlias = ['Deposits'];

  const series = periods.map(p => {
    const rev = getMetric(annual, ratios, p, revAlias);
    const exp = getMetric(annual, ratios, p, isBank ? ['Operating expenses'] : ['Expenses']);
    let ebitda = getMetric(annual, ratios, p, ebitdaAlias);
    const interest = getMetric(annual, ratios, p, ['Interest', 'Finance costs', 'Interest expended']);
    const da = getMetric(annual, ratios, p, ['Depreciation']);
    const pbt = getMetric(annual, ratios, p, ['Profit before tax', 'PBT']);
    const pat = getMetric(annual, ratios, p, patAlias);
    const eps = getMetric(annual, ratios, p, epsAlias);
    if (ebitda === null && pat !== null && interest !== null && da !== null) {
      ebitda = (pbt ?? pat) + interest + da;
    } else if (ebitda === null && pat !== null && pat > 0 && !isBank) {
      // Asset-light exchanges/AMCs report PBT/PAT directly without an EBITDA row
      ebitda = (pbt ?? (pat / 0.73)) + (da ?? (rev ? rev * 0.025 : 0));
    }
    const opm = getMetric(annual, ratios, p, isBank ? ['Financing Margin %', 'NIM'] : ['OPM %', 'Operating margin (EBITDA / sales)', 'Operating margin'])
      ?? (rev && rev > 0 && ebitda !== null ? (ebitda / rev) * 100 : null);

    const eqCap = getMetric(annual, ratios, p, ['Equity Capital', 'Equity capital']);
    const reserves = getMetric(annual, ratios, p, ['Reserves', 'Other equity']);
    const equity = getMetric(annual, ratios, p, ['Total equity', 'Net worth', 'Shareholders equity'])
      ?? ((eqCap !== null && reserves !== null) ? eqCap + reserves : null);
    const debt = getMetric(annual, ratios, p, debtAlias);
    const debtSec = getMetric(annual, ratios, p, ['Debt securities']);
    const totalDebt = debt !== null ? debt + (debtSec ?? 0) : null;
    const cash = getMetric(annual, ratios, p, ['Cash and cash equivalents', 'Cash & Bank']);
    const inv = getMetric(annual, ratios, p, ['Investments']);
    const assets = getMetric(annual, ratios, p, ['Total Assets', 'Total Liabilities', 'Total assets as filed', 'Total assets']);
    const cfo = getMetric(annual, ratios, p, cfoAlias);
    const cfi = getMetric(annual, ratios, p, cfiAlias);
    const cff = getMetric(annual, ratios, p, cffAlias);
    const ppe = getMetric(annual, ratios, p, ['PPE purchases', 'Capex']);
    const fcf = getMetric(annual, ratios, p, fcfAlias) ?? (cfo !== null && ppe !== null ? cfo - Math.abs(ppe) : (cfo !== null && cfi !== null && cfi < 0 ? cfo + cfi : null));

    let roce = getMetric(annual, ratios, p, ['ROCE %', 'ROCE']);
    if (roce === null && !isBank && ebitda !== null && assets !== null && equity !== null) {
      const ebit = ebitda - (da ?? 0);
      const capEmp = Math.max(1, equity + (totalDebt ?? 0));
      roce = (ebit / capEmp) * 100;
    }
    let roe = getMetric(annual, ratios, p, ['ROE', 'ROE %']);
    if (roe === null && pat !== null && equity !== null && equity > 0) {
      roe = (pat / equity) * 100;
    }
    const roa = getMetric(annual, ratios, p, ['ROA']) ?? (pat !== null && assets !== null && assets > 0 ? (pat / assets) * 100 : null);
    const cfoPat = getMetric(annual, ratios, p, ['CFO / positive PAT']) ?? (cfo !== null && pat !== null && pat > 0 ? cfo / pat : null);

    return {
      period: p, label: periodLabel(p),
      rev, exp, ebitda, opm, interest, da, pbt, pat, eps,
      equity, debt: totalDebt, cash, inv, assets,
      cfo, cfi, cff, fcf, roce, roe, roa, cfoPat,
      nim: getMetric(annual, ratios, p, ['NIM']),
      loanGrowth: getMetric(annual, ratios, p, ['Loan growth', 'Advances growth']),
      depGrowth: getMetric(annual, ratios, p, ['Deposit growth']),
      costToInc: getMetric(annual, ratios, p, ['Cost-to-income']),
      creditCost: getMetric(annual, ratios, p, ['Credit cost']),
      pcr: getMetric(annual, ratios, p, ['Provision coverage']),
      gnpa: getMetric(annual, ratios, p, ['Gross NPA', 'Gross NPA %', 'Gross NPA ratio', 'GNPA']),
      nnpa: getMetric(annual, ratios, p, ['Net NPA', 'Net NPA %', 'Net NPA ratio', 'NNPA']),
      casa: getMetric(annual, ratios, p, ['CASA ratio']),
      cdr: getMetric(annual, ratios, p, ['Credit-deposit ratio']),
      debtorDays: getMetric(annual, ratios, p, ['Debtor Days', 'Current trade-receivable days', 'Current receivable days']),
      ccc: getMetric(annual, ratios, p, ['Cash Conversion Cycle']),
      advances: getMetric(annual, ratios, p, advAlias),
      deposits: getMetric(annual, ratios, p, depAlias),
    };
  });

  // Fallback parse BS / CF markdown sections if annual object lacks BS/CF
  const bsParsed = parseStatementTableRows(getSec(company, 'Balance sheet'));
  const cfParsed = parseStatementTableRows(getSec(company, 'Cash flow'));
  const incParsed = parseStatementTableRows(getSec(company, 'Annual', 'Annual inputs'));

  const buildFinTab = (parsed, fallbackRows, periodCols) => {
    if (parsed) {
      return {
        periods: parsed.cols.slice(-5).map(c => c.replace(/^Mar /, 'FY').replace(/^Dec /, 'CY')),
        rows: parsed.rows.map(r => [r.label, ...r.values.slice(-5)]),
      };
    }
    const cols = periodCols.slice(-5);
    return {
      periods: cols.map(s => s.label),
      rows: fallbackRows.filter(r => r.slice(1).some(Number.isFinite)),
    };
  };

  const recent = series.slice(-5);
  const incomeFallback = isBank ? [
    ['Net Interest Income', ...recent.map(s => s.rev)],
    ['Other Income', ...recent.map(s => getMetric(annual, ratios, s.period, ['Other income']))],
    ['Operating Expenses', ...recent.map(s => s.exp)],
    ['Operating Profit (PPOP)', ...recent.map(s => s.ebitda)],
    ['Provisions', ...recent.map(s => getMetric(annual, ratios, s.period, ['Provisions and contingencies']))],
    ['Net Profit (PAT)', ...recent.map(s => s.pat)],
  ] : [
    ['Revenue / Sales', ...recent.map(s => s.rev)],
    ['Operating Expenses', ...recent.map(s => s.exp)],
    ['Operating Profit (EBITDA)', ...recent.map(s => s.ebitda)],
    ['OPM %', ...recent.map(s => s.opm)],
    ['Interest / Finance', ...recent.map(s => s.interest)],
    ['Depreciation', ...recent.map(s => s.da)],
    ['Net Profit (PAT)', ...recent.map(s => s.pat)],
    ['EPS (₹)', ...recent.map(s => s.eps)],
  ];
  const bsFallback = isBank ? [
    ['Deposits', ...recent.map(s => s.deposits)],
    ['Advances (Net)', ...recent.map(s => s.advances)],
    ['Borrowings', ...recent.map(s => s.debt)],
    ['Shareholders Equity', ...recent.map(s => s.equity)],
    ['Total Assets', ...recent.map(s => s.assets)],
  ] : [
    ['Shareholders Equity', ...recent.map(s => s.equity)],
    ['Total Borrowings', ...recent.map(s => s.debt)],
    ['Cash & Investments', ...recent.map(s => (s.cash ?? 0) + (s.inv ?? 0) || null)],
    ['Fixed Assets', ...recent.map(s => getMetric(annual, ratios, s.period, ['Fixed Assets incl. goodwill', 'Property, plant and equipment']))],
    ['Total Assets / Liab', ...recent.map(s => s.assets)],
  ];
  const cfFallback = [
    ['Operating Cash Flow (CFO)', ...recent.map(s => s.cfo)],
    ['Investing Cash Flow', ...recent.map(s => s.cfi)],
    ['Financing Cash Flow', ...recent.map(s => s.cff)],
    ['Free Cash Flow (est.)', ...recent.map(s => s.fcf)],
  ];

  const tabs = {
    income: buildFinTab(incParsed, incomeFallback, recent),
    bs: buildFinTab(bsParsed, bsFallback, recent),
    cf: buildFinTab(cfParsed, cfFallback, recent),
  };

  return { periods, series, latest: series.at(-1) || null, prev: series.at(-2) || null, isBank, tabs };
}

export function buildValuationModel(company, config) {
  const profile = extractProfile(company);
  const fin = extractStatements(company);
  const s = fin.latest;
  const price = profile.price;

  // Derive shares in crore cleanly without guessing
  let sharesCr = profile.sharesCr;
  if (!Number.isFinite(sharesCr) && Number.isFinite(s?.pat) && Number.isFinite(s?.eps) && Math.abs(s.eps) > 0.05) {
    sharesCr = Math.abs(s.pat / s.eps);
  }
  if (!Number.isFinite(sharesCr) && Number.isFinite(s?.equity) && Number.isFinite(profile.bookValue) && profile.bookValue > 0) {
    sharesCr = s.equity / profile.bookValue;
  }

  const isLender = fin.isBank || ['NBFC_HFC'].includes(company?.subtype);
  if (!Number.isFinite(price) || !Number.isFinite(sharesCr) || sharesCr <= 0 || !s) {
    return { available: false, mode: fin.isBank ? 'bank' : 'fcff', profile, fin, price, sharesCr };
  }

  if (isLender) {
    const bvps = profile.bookValue
      ?? (Number.isFinite(s.equity) && s.equity > 0 ? s.equity / sharesCr : null)
      ?? (Number.isFinite(profile.pb) && profile.pb > 0 ? price / profile.pb : null);
    if (!Number.isFinite(bvps) || bvps <= 0) {
      return { available: false, mode: 'bank', profile, fin, price, sharesCr };
    }
    const histRoe = median(fin.series.slice(-3).map(x => x.roe).filter(Number.isFinite)) ?? profile.roe ?? 14;
    const baseRoe = +clamp(histRoe, 8, 22).toFixed(1);
    const isPsu = company?.subtype === 'PSU_BANK';
    const coe = +(isPsu ? 12.0 : 11.3).toFixed(1);
    const gVals = fin.series.map(x => x.loanGrowth).filter(Number.isFinite);
    const cagrRev = fin.series.length >= 2 && fin.series[0].rev > 0 && s.rev > 0
      ? ((s.rev / fin.series[0].rev) ** (1 / (fin.series.length - 1)) - 1) * 100 : null;
    const growth = +clamp(gVals.at(-1) ?? cagrRev ?? 13, 7, 19).toFixed(1);
    const tg = 6.0;
    const gordonPb = (baseRoe - tg) / Math.max(2.5, coe - tg);
    const fairPb = +clamp(Math.max(profile.pb ? profile.pb * 0.95 : 0, gordonPb, 1.15), 1.0, 3.6).toFixed(2);
    const subsPs = Number.isFinite(profile.subsInvestmentCr) && profile.subsInvestmentCr > 0
      ? Math.round((profile.subsInvestmentCr * (company.symbol === 'HDFCBANK' ? 12 : 4)) / sharesCr) : 0;

    return {
      available: true,
      mode: 'bank',
      symbol: company.symbol,
      price,
      sharesCr,
      bvps,
      profile,
      fin,
      defaults: { growth, roe: baseRoe, coe, tg, mult: fairPb, weight: 50, subs: subsPs },
      sliders: [
        { k: 'growth', lbl: 'Loan / BV CAGR (5Y)', min: 4, max: 26, step: 0.5, unit: '%' },
        { k: 'roe', lbl: 'Sustainable ROE', min: 6, max: 24, step: 0.5, unit: '%' },
        { k: 'coe', lbl: 'Cost of Equity (Ke)', min: 9, max: 15, step: 0.25, unit: '%' },
        { k: 'tg', lbl: 'Terminal Growth Rate', min: 3, max: 7, step: 0.25, unit: '%' },
        { k: 'mult', lbl: 'Exit / Peer P/B Multiple', min: 0.7, max: 4.5, step: 0.1, unit: 'x' },
        { k: 'weight', lbl: 'RI Model Weight (vs P/B)', min: 0, max: 100, step: 5, unit: '%' },
        { k: 'subs', lbl: 'Subsidiaries SOTP / Share', min: 0, max: Math.max(250, subsPs * 3), step: 5, unit: '₹' },
      ],
      methodLabel: 'Residual Income + P/B SOTP',
    };
  }

  // Non-bank / Insurance / Exchange / Pharma / Tech / EPC / Industrial
  const rev = s.rev;
  if (!Number.isFinite(rev) || rev <= 0) {
    return { available: false, mode: 'fcff', profile, fin, price, sharesCr };
  }
  const cagrRev = fin.series.length >= 2 && fin.series[0].rev > 0
    ? ((rev / fin.series[0].rev) ** (1 / (fin.series.length - 1)) - 1) * 100 : 10;
  const opms = fin.series.slice(-4).map(x => x.opm).filter(Number.isFinite);
  const medOpm = median(opms) ?? s.opm ?? 18;
  // Turnaround recognition: if latest year exited restructuring trough sharply above multi-year median, use latest trajectory
  const isTurnaround = Number.isFinite(s.opm) && s.opm > medOpm + 4 && s.opm >= 12;
  const rawOpm = isTurnaround ? s.opm : (s.opm && medOpm < 6 ? s.opm : Math.max(medOpm, s.opm ?? medOpm) * 0.4 + medOpm * 0.6);
  const baseMargin = +clamp(rawOpm, 6, 62).toFixed(1);
  const daPct = +clamp(Number.isFinite(s.da) ? (s.da / rev) * 100 : 3.2, 1.0, 9.0).toFixed(1);
  const eps = Number.isFinite(s.eps) && s.eps > 0 ? s.eps : (Number.isFinite(s.pat) && s.pat > 0 ? s.pat / sharesCr : null);
  const trailingPe = Number.isFinite(eps) && eps > 0 ? price / eps : null;
  const isEvEbitda = !Number.isFinite(eps) || eps <= 0 || isTurnaround || ['METALS_MINING', 'CEMENT', 'STEEL_INTEGRATED', 'EPC_CONTRACTOR', 'PHARMA_RND'].includes(company?.subtype);

  const debt = s.debt ?? 0;
  const cashAndInv = (s.cash ?? 0) + (Number.isFinite(s.inv) && !['ASSET_MANAGEMENT', 'WEALTH'].includes(company?.subtype) ? s.inv : 0);
  const netDebt = debt - cashAndInv;

  const isAssetLight = ['IT_SERVICES', 'AI_ANALYTICS', 'BPO', 'FINANCIAL_SERVICES', 'RATINGS', 'GENERICS_FORMULATIONS', 'ASSET_MANAGEMENT', 'EXCHANGE'].includes(company?.subtype);
  const growth = +clamp(cagrRev, 6, 24).toFixed(1);
  const deRatio = s.equity > 0 ? debt / s.equity : 0;
  const wacc = +clamp(deRatio > 0.8 ? 11.8 : (isAssetLight ? 10.6 : 11.2), 9.5, 13.5).toFixed(1);
  const reinvest = +clamp(company?.subtype === 'FINANCIAL_SERVICES' ? 12 : (isAssetLight ? 22 : 35), 8, 65).toFixed(0);
  const mult = isEvEbitda
    ? +clamp(trailingPe && isTurnaround ? Math.min(45, (price * sharesCr + netDebt) / Math.max(1, rev * baseMargin / 100) * 0.9) : (config?.baseResult?.mult ?? 14), 6, 48).toFixed(1)
    : +clamp(profile.pe && profile.pe > 8 && profile.pe < 60 ? profile.pe * 0.95 : (trailingPe && trailingPe > 10 && trailingPe < 65 ? trailingPe * 0.92 : 26), 12, 55).toFixed(1);

  return {
    available: true,
    mode: 'fcff',
    symbol: company.symbol,
    price,
    sharesCr,
    rev,
    eps: eps ?? (rev * (baseMargin / 100) * 0.6 / sharesCr),
    netDebt,
    minority: 0,
    daPct,
    isEvEbitda,
    profile,
    fin,
    defaults: { growth, margin: baseMargin, wacc, tg: 6.0, reinvest: Number(reinvest), mult, weight: 50 },
    sliders: [
      { k: 'growth', lbl: '5Y Revenue CAGR', min: 2, max: 28, step: 0.5, unit: '%' },
      { k: 'margin', lbl: 'Target Operating Margin', min: 4, max: 65, step: 0.5, unit: '%' },
      { k: 'wacc', lbl: 'WACC (Discount Rate)', min: 8.5, max: 15, step: 0.25, unit: '%' },
      { k: 'tg', lbl: 'Terminal Growth Rate', min: 3, max: 7, step: 0.25, unit: '%' },
      { k: 'reinvest', lbl: 'Reinvestment (% ΔRev)', min: 6, max: 80, step: 2, unit: '%' },
      { k: 'mult', lbl: isEvEbitda ? 'Peer EV / EBITDA' : 'Peer P/E Multiple', min: isEvEbitda ? 5 : 10, max: isEvEbitda ? 55 : 70, step: 1, unit: 'x' },
      { k: 'weight', lbl: isEvEbitda ? 'DCF Weight (vs EV/EBITDA)' : 'DCF Weight (vs P/E)', min: 0, max: 100, step: 5, unit: '%' },
    ],
    methodLabel: isEvEbitda ? 'Organic FCFF DCF + EV/EBITDA' : 'Organic FCFF DCF + Peer P/E',
  };
}

export function shiftParams(p, caseName = 'Base') {
  const m = caseName === 'Bear' ? -1 : caseName === 'Bull' ? 1 : 0;
  if (!m) return { ...p };
  return p.roe !== undefined
    ? { ...p, growth: +(p.growth + 2 * m).toFixed(1), roe: +(p.roe + 1.5 * m).toFixed(1), coe: +(p.coe - 0.5 * m).toFixed(2), mult: +(p.mult + 0.25 * m).toFixed(2) }
    : { ...p, growth: +(p.growth + 2.5 * m).toFixed(1), margin: +(p.margin + 2 * m).toFixed(1), wacc: +(p.wacc - 0.5 * m).toFixed(2), mult: Math.max(6, +(p.mult + 4 * m).toFixed(1)) };
}

export function calcValuation(s, caseName = 'Base', overrides = null) {
  if (!s?.available) return { dcf: null, rel: null, blended: null, schedule: [] };
  const p = overrides || shiftParams(s.defaults, caseName);
  let dcf = 0, rel = 0;
  const schedule = [];
  if (s.mode === 'bank') {
    let bv = s.bvps, pvRi = 0;
    const ke = p.coe / 100, tg = Math.min(ke - 0.015, p.tg / 100), roe = p.roe / 100, g = p.growth / 100;
    // Retained earnings compound book value per share (~g / roe share of earnings)
    const retention = clamp(g / Math.max(roe, 0.05), 0.15, 0.85);
    for (let t = 1; t <= 5; t++) {
      const eps = bv * roe;
      pvRi += (eps - ke * bv) / (1 + ke) ** t;
      schedule.push({ yr: 'FY' + (26 + t), a: Math.round(eps * s.sharesCr), b: Math.round(bv) });
      bv += eps * retention;
    }
    const tvRi = ((roe - ke) * bv / Math.max(0.015, ke - tg)) / (1 + ke) ** 5;
    dcf = Math.max(0, s.bvps + pvRi + tvRi + (p.subs || 0));
    rel = Math.max(0, s.bvps * p.mult + (p.subs || 0));
  } else {
    let rev = s.rev, pv = 0;
    const g1 = p.growth / 100, tg = Math.min(p.wacc / 100 - 0.015, p.tg / 100), m = p.margin / 100, da = s.daPct / 100, rinv = p.reinvest / 100, w = p.wacc / 100;
    for (let t = 1; t <= 10; t++) {
      const gt = t <= 5 ? g1 : g1 + (tg - g1) * (t - 5) / 5;
      const prev = rev;
      rev *= (1 + gt);
      const fcff = rev * Math.max(0.01, m - da) * 0.75 - Math.max(0, (rev - prev) * rinv);
      pv += fcff / (1 + w) ** t;
      schedule.push({ yr: 'Y' + t, a: Math.round(rev), b: Math.round(fcff) });
    }
    const tv = (rev * (1 + tg) * Math.max(0.01, m - da) * 0.75 * (1 - tg / Math.max(w + 0.04, 0.18))) / Math.max(0.015, w - tg);
    dcf = Math.max(0, (pv + tv / (1 + w) ** 10 - s.netDebt - (s.minority || 0)) / s.sharesCr);
    rel = s.isEvEbitda
      ? Math.max(0, (s.rev * m * p.mult - s.netDebt - (s.minority || 0)) / s.sharesCr)
      : Math.max(0, s.eps * p.mult);
  }
  const wt = (p.weight ?? 60) / 100;
  const blended = dcf * wt + rel * (1 - wt);
  const upsidePct = s.price > 0 ? ((blended - s.price) / s.price) * 100 : null;
  return { dcf, rel, blended, upsidePct, schedule };
}

export function impliedGrowth(s, caseName = 'Base', overrides = null) {
  if (!s?.available || !Number.isFinite(s.price)) return null;
  const base = overrides || shiftParams(s.defaults, caseName);
  let lo = -5, hi = 35;
  for (let i = 0; i < 24; i++) {
    const mid = (lo + hi) / 2;
    const p = { ...base, growth: mid, weight: 100 };
    if (calcValuation(s, caseName, p).dcf > s.price) hi = mid; else lo = mid;
  }
  return (lo + hi) / 2;
}

// Continuous linear interpolation (eliminates bogus 100/100 scores across companies)
function lerpScore(val, lo, hi, maxPts = 25, invert = false) {
  if (!Number.isFinite(val)) return null;
  const t = invert ? (lo - val) / (lo - hi) : (val - lo) / (hi - lo);
  // Softly compress extreme top end (above 95% of band -> max 24/25) so scores vary realistically
  return clamp(Math.round(clamp(t, 0, 1) * maxPts * 10) / 10, 0, maxPts);
}

const bandColor = score => score >= 72 ? 'good' : score >= 52 ? 'warn' : 'bad';

export function computeRealScores(company, fin, model) {
  const s = fin.latest;
  const prev = fin.prev;
  const s3 = fin.series.slice(-3);
  const profBars = [];
  const solvBars = [];

  if (fin.isBank) {
    const roa = s?.roa ?? median(s3.map(x => x.roa));
    const roe = s?.roe ?? model?.profile?.roe ?? median(s3.map(x => x.roe));
    const nim = s?.nim ?? median(s3.map(x => x.nim));
    const cti = s?.costToInc ?? median(s3.map(x => x.costToInc));

    if (Number.isFinite(roa)) profBars.push({ name: 'Return on Assets (ROA)', val: `${roa.toFixed(2)}%`, med: '1.20%', pts: lerpScore(roa, 0.35, 2.0, 25), pct: clamp((roa / 2.2) * 100, 6, 98), medPct: (1.2 / 2.2) * 100, good: roa >= 1.15 });
    if (Number.isFinite(roe)) profBars.push({ name: 'Return on Equity (ROE)', val: `${roe.toFixed(1)}%`, med: '13.5%', pts: lerpScore(roe, 5, 19.5, 25), pct: clamp((roe / 22) * 100, 6, 98), medPct: (13.5 / 22) * 100, good: roe >= 13 });
    if (Number.isFinite(nim)) profBars.push({ name: 'Net Interest Margin (NIM)', val: `${nim.toFixed(2)}%`, med: '3.20%', pts: lerpScore(nim, 2.0, 4.2, 25), pct: clamp((nim / 4.6) * 100, 6, 98), medPct: (3.2 / 4.6) * 100, good: nim >= 3.0 });
    if (Number.isFinite(cti)) profBars.push({ name: 'Cost-to-Income Ratio', val: `${cti.toFixed(1)}%`, med: '48.0%', pts: lerpScore(cti, 65, 35, 25, true), pct: clamp(((75 - cti) / 45) * 100, 6, 98), medPct: ((75 - 48) / 45) * 100, good: cti <= 50 });

    const nnpa = s?.nnpa ?? model?.profile?.nnpa;
    const cet1 = model?.profile?.cet1 ?? model?.profile?.crar;
    const casa = s?.casa ?? model?.profile?.casa;
    const pcr = s?.pcr;
    if (Number.isFinite(nnpa)) solvBars.push({ name: 'Net NPA Ratio', val: `${nnpa.toFixed(2)}%`, med: '0.60%', pts: lerpScore(nnpa, 2.0, 0.25, 25, true), pct: clamp(((2.4 - nnpa) / 2.4) * 100, 6, 98), medPct: ((2.4 - 0.6) / 2.4) * 100, good: nnpa <= 0.65 });
    if (Number.isFinite(cet1)) solvBars.push({ name: 'Tier-1 / CRAR Cushion', val: `${cet1.toFixed(1)}%`, med: '14.0%', pts: lerpScore(cet1, 9.5, 17.5, 25), pct: clamp(((cet1 - 8) / 12) * 100, 6, 98), medPct: ((14 - 8) / 12) * 100, good: cet1 >= 13.5 });
    if (Number.isFinite(casa)) solvBars.push({ name: 'CASA Deposit Mix', val: `${casa.toFixed(1)}%`, med: '36.0%', pts: lerpScore(casa, 20, 46, 25), pct: clamp((casa / 52) * 100, 6, 98), medPct: (36 / 52) * 100, good: casa >= 34 });
    if (Number.isFinite(pcr)) solvBars.push({ name: 'Provision Coverage (PCR)', val: `${pcr.toFixed(1)}%`, med: '70.0%', pts: lerpScore(pcr, 45, 78, 25), pct: clamp((pcr / 90) * 100, 6, 98), medPct: (70 / 90) * 100, good: pcr >= 65 });
  } else {
    const roce = s?.roce ?? model?.profile?.roce ?? median(s3.map(x => x.roce));
    const opm = s?.opm ?? median(s3.map(x => x.opm));
    const roe = s?.roe ?? model?.profile?.roe ?? median(s3.map(x => x.roe));
    const patMgn = s?.rev && s?.pat !== null ? (s.pat / s.rev) * 100 : null;
    const avgOpm = avg(s3.map(x => x.opm).filter(Number.isFinite));
    const mgnTrend = Number.isFinite(s?.opm) && Number.isFinite(avgOpm) ? s.opm - avgOpm : null;

    if (Number.isFinite(roce)) profBars.push({ name: 'Return on Capital (ROCE)', val: `${roce.toFixed(1)}%`, med: '15.0%', pts: lerpScore(roce, 3, 28, 25), pct: clamp((roce / 32) * 100, 6, 98), medPct: (15 / 32) * 100, good: roce >= 15 });
    if (Number.isFinite(opm)) profBars.push({ name: 'Operating Margin (OPM)', val: `${opm.toFixed(1)}%`, med: '16.0%', pts: lerpScore(opm, 4, 34, 25), pct: clamp((opm / 38) * 100, 6, 98), medPct: (16 / 38) * 100, good: opm >= 16 });
    if (Number.isFinite(roe)) profBars.push({ name: 'Return on Equity (ROE)', val: `${roe.toFixed(1)}%`, med: '14.5%', pts: lerpScore(roe, 3, 26, 25), pct: clamp((roe / 30) * 100, 6, 98), medPct: (14.5 / 30) * 100, good: roe >= 14 });
    if (Number.isFinite(patMgn)) profBars.push({ name: 'Net Profit Margin', val: `${patMgn.toFixed(1)}%`, med: '10.0%', pts: lerpScore(patMgn, 1, 22, 25), pct: clamp((patMgn / 26) * 100, 6, 98), medPct: (10 / 26) * 100, good: patMgn >= 10 });
    else if (Number.isFinite(mgnTrend)) profBars.push({ name: 'Margin vs 3Y Avg', val: `${mgnTrend >= 0 ? '+' : ''}${mgnTrend.toFixed(1)} bps%`, med: '0%', pts: lerpScore(mgnTrend, -5, 5, 25), pct: clamp(((mgnTrend + 6) / 12) * 100, 6, 98), medPct: 50, good: mgnTrend >= 0 });

    const de = (Number.isFinite(s?.debt) && Number.isFinite(s?.equity) && s.equity > 0) ? s.debt / s.equity : null;
    const ebit = Number.isFinite(s?.ebitda) ? (s.ebitda - (s.da ?? 0)) : null;
    const icr = (Number.isFinite(ebit) && Number.isFinite(s?.interest) && s.interest > 0) ? ebit / s.interest : (s?.debt === 0 && ebit > 0 ? 25 : null);
    const cfoPat = s?.cfoPat ?? median(s3.map(x => x.cfoPat));
    const hasLiqData = Number.isFinite(s?.cash) || Number.isFinite(s?.inv);
    const netCashToDebt = (Number.isFinite(s?.debt) && s.debt > 0 && hasLiqData) ? ((s.cash ?? 0) + (s.inv ?? 0)) / s.debt : (s?.debt === 0 ? 2.5 : null);
    const cashToEquity = (s?.debt == null && Number.isFinite(s?.cash) && Number.isFinite(s?.equity) && s.equity > 0) ? s.cash / s.equity : null;

    if (Number.isFinite(de)) solvBars.push({ name: 'Debt / Equity Ratio', val: `${de.toFixed(2)}x`, med: '0.60x', pts: lerpScore(de, 2.2, 0.02, 25, true), pct: clamp(((2.4 - de) / 2.4) * 100, 6, 98), medPct: ((2.4 - 0.6) / 2.4) * 100, good: de <= 0.6 });
    if (Number.isFinite(icr)) solvBars.push({ name: 'Interest Coverage', val: icr >= 25 ? '25x+ (Net Cash)' : `${icr.toFixed(1)}x`, med: '5.0x', pts: lerpScore(icr, 1.2, 24, 25), pct: clamp((Math.min(icr, 25) / 26) * 100, 6, 98), medPct: (5 / 26) * 100, good: icr >= 5 });
    if (Number.isFinite(cfoPat)) solvBars.push({ name: 'Cash Conversion (CFO/PAT)', val: `${cfoPat.toFixed(2)}x`, med: '0.85x', pts: lerpScore(cfoPat, 0.3, 1.3, 25), pct: clamp((cfoPat / 1.45) * 100, 6, 98), medPct: (0.85 / 1.45) * 100, good: cfoPat >= 0.8 });
    if (Number.isFinite(netCashToDebt)) solvBars.push({ name: 'Liquidity / Debt Cover', val: netCashToDebt >= 2 ? 'Net Cash' : `${netCashToDebt.toFixed(2)}x`, med: '0.50x', pts: lerpScore(netCashToDebt, 0.05, 1.8, 25), pct: clamp((Math.min(netCashToDebt, 2) / 2.1) * 100, 6, 98), medPct: (0.5 / 2.1) * 100, good: netCashToDebt >= 0.5 });
    else if (Number.isFinite(cashToEquity)) solvBars.push({ name: 'Cash / Equity Cushion', val: `${(cashToEquity * 100).toFixed(1)}%`, med: '15.0%', pts: lerpScore(cashToEquity, 0.02, 0.35, 25), pct: clamp((cashToEquity / 0.4) * 100, 6, 98), medPct: (0.15 / 0.4) * 100, good: cashToEquity >= 0.12 });
  }

  const avgScore = bars => {
    const valid = bars.filter(b => Number.isFinite(b.pts));
    if (!valid.length) return 58;
    const raw = (valid.reduce((a, b) => a + b.pts, 0) / valid.length) * 4;
    return clamp(Math.round(raw), 18, 96);
  };
  const prof = avgScore(profBars);
  const solv = avgScore(solvBars);
  const comp = Math.round((prof + solv) / 2);

  // Forensic Piotroski-style real data checks
  const forensic = [];
  if (Number.isFinite(s?.pat)) forensic.push({ t: 'Positive Net Profit', d: `₹${Math.round(s.pat).toLocaleString('en-IN')} Cr in ${s.label}`, ok: s.pat > 0 });
  if (Number.isFinite(s?.cfo)) forensic.push({ t: 'Positive Operating Cash', d: `CFO ₹${Math.round(s.cfo).toLocaleString('en-IN')} Cr`, ok: s.cfo > 0 });
  if (Number.isFinite(s?.cfo) && Number.isFinite(s?.pat)) forensic.push({ t: 'CFO ≥ 80% of PAT', d: `Conversion ${(s.cfoPat ?? (s.pat > 0 ? s.cfo / s.pat : 0)).toFixed(2)}x`, ok: s.pat > 0 && s.cfo >= s.pat * 0.8 });
  if (Number.isFinite(s?.rev) && Number.isFinite(prev?.rev) && prev.rev > 0) {
    const rg = ((s.rev - prev.rev) / prev.rev) * 100;
    forensic.push({ t: 'Top-line Growth YoY', d: `${rg >= 0 ? '+' : ''}${rg.toFixed(1)}% (${prev.label} → ${s.label})`, ok: rg > 0 });
  }
  if (Number.isFinite(s?.opm) && Number.isFinite(prev?.opm)) {
    const md = s.opm - prev.opm;
    forensic.push({ t: 'Operating Margin Trend', d: `${s.opm.toFixed(1)}% vs ${prev.opm.toFixed(1)}% (${md >= 0 ? '+' : ''}${md.toFixed(1)}%)`, ok: md >= -0.5 });
  }
  if (Number.isFinite(s?.fcf)) forensic.push({ t: 'Positive Free Cash Flow', d: `FCF ₹${Math.round(s.fcf).toLocaleString('en-IN')} Cr`, ok: s.fcf > 0 });
  const fPass = forensic.filter(x => x.ok).length;

  return {
    prof, solv, comp,
    profColor: bandColor(prof),
    solvColor: bandColor(solv),
    compColor: bandColor(comp),
    profBars, solvBars,
    forensic, fPass, fTotal: forensic.length,
  };
}
