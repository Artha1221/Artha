import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import {
  buildValuationModel,
  calcValuation,
  computeAlphaSpreadMetrics,
  computeRealScores,
  extractStatements,
  parseMarkdownTables,
} from './research-engine.js';

const ROOT = path.dirname(fileURLToPath(import.meta.url));
const DATA = path.join(ROOT, 'data');

const readJson = (rel, fallback = null) => {
  const p = path.join(DATA, rel);
  return fs.existsSync(p) ? JSON.parse(fs.readFileSync(p, 'utf8')) : fallback;
};

const plain = (s) => String(s || '').replace(/\[([^\]]+)\]\([^)]+\)/g, '$1').replace(/[*_`#]/g, '').trim();
const num = (s) => {
  const cleaned = String(s || '').replace(/[₹,%\s]/g, '').trim();
  if (!cleaned) return null;
  const v = Number(cleaned);
  return Number.isFinite(v) ? v : null;
};
const round = (v, d = 2) => (Number.isFinite(v) ? Number(v.toFixed(d)) : null);
const parsePeriod = (s) => {
  let m = String(s || '').match(/^FY(\d{2})$/);
  if (m) return `20${m[1]}-03`;
  m = String(s || '').match(/^(Mar|Dec) (\d{4})$/);
  return m ? `${m[2]}-${m[1] === 'Mar' ? '03' : '12'}` : null;
};

const REGISTRY = readJson('registry.json', []);
const SUBTYPES = readJson('subtypes.json', {});
const LIVE_MARKET = (readJson('live_market.json', {}) || {}).companies || {};
const FINANCIAL_PROFILES = readJson('financial_services_profiles.json', {});
const IT_PROFILES = readJson('it_services_profiles.json', {});
const CONSTRUCTION_PROFILES = readJson('construction_profiles.json', {});

const financialLabel0 = (subtype) => {
  if (subtype === 'LIFE_INSURANCE') return 'Gross premium income';
  if (subtype === 'GENERAL_INSURANCE') return 'Gross premiums written';
  if (subtype === 'NBFC_HFC') return 'Revenue from operations';
  return 'Revenue from operations';
};

const resolveFamily = (symbol, subtype) => (
  FINANCIAL_PROFILES[symbol]?.family
  || IT_PROFILES[symbol]?.family
  || CONSTRUCTION_PROFILES[symbol]
  || (subtype === 'PRIVATE_BANK' || subtype === 'PSU_BANK' ? 'Banks' : subtype)
);

function extractAnnualAndRatios(symbol, subtype, sections) {
  const fiscalEnd = (FINANCIAL_PROFILES[symbol] || IT_PROFILES[symbol] || {}).fiscal_year_end_month || 3;
  const targetSecs = new Set(['Annual', 'Ratios', 'Cash flow', 'Balance sheet', 'Birlasoft', 'Zensar', 'eClerx', 'Cash conversion']);
  let annual = {};
  const ratios = {};
  const minCols = (subtype === 'IT_SERVICES' || symbol in FINANCIAL_PROFILES) ? 1 : 2;

  for (const sec of sections) {
    if (!targetSecs.has(sec.name)) continue;
    for (const tbl of parseMarkdownTables(sec.markdown)) {
      const hdr = tbl[0] || [];
      const cols = [];
      for (let i = 0; i < hdr.length; i++) {
        const p = parsePeriod(hdr[i]);
        if (p && Number(p.slice(-2)) === fiscalEnd) cols.push([i, p]);
      }
      if (cols.length < minCols) continue;
      const dest = sec.name === 'Ratios' ? ratios : annual;
      for (const row of tbl.slice(1)) {
        const label = plain(row[0]);
        if (!label) continue;
        for (const [i, p] of cols) {
          if (i < row.length && num(row[i]) !== null) {
            dest[p] ||= {};
            if (!(label in dest[p])) dest[p][label] = row[i];
          }
        }
      }
    }
  }
  if (subtype === 'IT_SERVICES') {
    annual = Object.fromEntries(Object.entries(annual).filter(([, v]) => 'Sales' in v || 'Revenue' in v));
  }
  if (symbol in FINANCIAL_PROFILES) {
    const req = financialLabel0(subtype);
    annual = Object.fromEntries(Object.entries(annual).filter(([, v]) => req in v));
  }
  return { annual, ratios };
}

const rows = [];
const methodsSet = new Set();
const sectorsSet = new Set();
let maxPriceDate = '';

for (const [symbol, name, sector, subtype, coveredFlag] of REGISTRY) {
  sectorsSet.add(sector);
  const typeName = SUBTYPES[subtype] || subtype.replaceAll('_', ' ').toLowerCase().replace(/^\w/, (c) => c.toUpperCase());
  const family = resolveFamily(symbol, subtype);
  const coverage = Boolean(coveredFlag);
  const bars = readJson(`prices/${symbol}.json`, []) || [];
  const lastBar = bars.length ? bars.at(-1) : null;
  const prevBar = bars.length >= 2 ? bars.at(-2) : null;
  const yearBar = bars.length > 200 ? bars[Math.max(0, bars.length - 252)] : null;
  const barPrice = Number.isFinite(lastBar?.[4]) ? lastBar[4] : null;
  const priceDate = lastBar?.[0] ? new Date(lastBar[0] * 1000).toISOString().slice(0, 10) : null;
  if (priceDate && priceDate > maxPriceDate) maxPriceDate = priceDate;

  const chg1d = barPrice && prevBar?.[4] > 0 ? ((barPrice - prevBar[4]) / prevBar[4]) * 100 : null;
  const chg1y = barPrice && yearBar?.[4] > 0 ? ((barPrice - yearBar[4]) / yearBar[4]) * 100 : null;

  const lm = LIVE_MARKET[symbol] || {};
  const lf = lm.fundamentals || null;
  const cons = lm.consensus || null;

  const research = coverage ? readJson(`research/${symbol}.json`, {}) : {};
  const sections = research?.sections || [];
  const { annual, ratios } = sections.length ? extractAnnualAndRatios(symbol, subtype, sections) : { annual: {}, ratios: {} };

  const companyObj = {
    symbol, name, sector, subtype, family, coverage, sections, annual, ratios, bars,
    liveFundamentals: lf, analystConsensus: cons,
  };

  let price = barPrice;
  let marketCapCr = lf?.marketCapCr ?? null;
  let pe = lf?.trailingPe ?? null;
  let fwdPe = lf?.forwardPe ?? null;
  let pb = lf?.priceToBook ?? null;
  let roe = lf?.roePct ?? null;
  let roce = null;
  let opm = lf?.operatingMarginPct ?? null;
  let netMargin = lf?.profitMarginPct ?? null;
  let de = lf?.deRatio ?? null;
  let revGrowth = lf?.revenueGrowthPct ?? null;
  let patGrowth = lf?.earningsGrowthPct ?? null;
  let revCagr3Y = null;
  let cfoPat = null;
  let fcfCr = lf?.freeCashflowCr ?? null;
  let arthaFv = null;
  let arthaUpside = null;
  let modelMethod = null;
  let profScore = null;
  let solvScore = null;

  if (sections.length) {
    const fin = extractStatements(companyObj);
    const model = buildValuationModel(companyObj, null);
    const profile = model.profile || {};
    price = price ?? (Number.isFinite(profile.price) ? profile.price : null);

    if (!Number.isFinite(marketCapCr)) {
      marketCapCr = profile.marketCapCr ?? (price && model.sharesCr ? price * model.sharesCr : null);
    }
    pe = pe ?? profile.pe ?? null;
    pb = pb ?? profile.pb ?? null;
    const s = fin.latest;
    const prev = fin.prev;

    roe = (Number.isFinite(roe) && Math.abs(roe) < 250) ? roe : (s?.roe ?? profile.roe ?? null);
    roce = s?.roce ?? profile.roce ?? null;
    opm = (Number.isFinite(opm) && Math.abs(opm) < 200) ? opm : (s?.opm ?? null);
    netMargin = (Number.isFinite(netMargin) && Math.abs(netMargin) < 200)
      ? netMargin
      : (s?.rev > 0 && Number.isFinite(s?.pat) ? (s.pat / s.rev) * 100 : null);
    if (!Number.isFinite(de) && Number.isFinite(s?.debt) && Number.isFinite(s?.equity) && s.equity > 0) {
      de = s.debt / s.equity;
    }
    if (!Number.isFinite(revGrowth) && Number.isFinite(s?.rev) && Number.isFinite(prev?.rev) && prev.rev > 0) {
      revGrowth = ((s.rev - prev.rev) / prev.rev) * 100;
    }
    if (!Number.isFinite(patGrowth) && Number.isFinite(s?.pat) && Number.isFinite(prev?.pat) && Math.abs(prev.pat) > 0) {
      patGrowth = ((s.pat - prev.pat) / Math.abs(prev.pat)) * 100;
    }
    cfoPat = (Number.isFinite(lf?.operatingCashflowCr) && Number.isFinite(lf?.totalRevenueCr) && Number.isFinite(lf?.profitMarginPct) && lf.profitMarginPct > 0)
      ? Math.max(-5, Math.min(5, lf.operatingCashflowCr / (lf.totalRevenueCr * (lf.profitMarginPct / 100))))
      : (s?.cfoPat ?? null);
    fcfCr = fcfCr ?? s?.fcf ?? null;

    const scores = computeRealScores(companyObj, fin, model);
    const as = computeAlphaSpreadMetrics(companyObj, fin, model);
    revCagr3Y = as?.revCagr3Y ?? null;
    profScore = scores?.prof ?? null;
    solvScore = scores?.solv ?? null;

    if (model?.available) {
      const val = calcValuation(model, 'Base');
      const fv = val?.blended;
      if (Number.isFinite(fv) && fv > 0 && (!price || fv < price * 10)) {
        arthaFv = fv;
        modelMethod = model.methodLabel || null;
        if (modelMethod) methodsSet.add(modelMethod);
        if (price > 0) arthaUpside = ((fv - price) / price) * 100;
      }
    }
  }

  const analystTarget = Number.isFinite(cons?.mean) && cons.mean > 0 ? cons.mean : null;
  const analystUpside = price > 0 && analystTarget ? ((analystTarget - price) / price) * 100 : null;
  const analystCount = Number.isFinite(cons?.analysts) ? cons.analysts : null;

  rows.push({
    symbol, name, sector, subtype, typeName, family, coverage,
    price: round(price, 2),
    priceDate,
    chg1d: round(chg1d, 2),
    chg1y: round(chg1y, 1),
    marketCapCr: round(marketCapCr, 0),
    pe: round(pe, 1),
    fwdPe: round(fwdPe, 1),
    pb: round(pb, 2),
    roe: round(roe, 1),
    roce: round(roce, 1),
    opm: round(opm, 1),
    netMargin: round(netMargin, 1),
    de: round(de, 2),
    revGrowth: round(revGrowth, 1),
    patGrowth: round(patGrowth, 1),
    revCagr3Y: round(revCagr3Y, 1),
    cfoPat: round(cfoPat, 2),
    fcfCr: round(fcfCr, 0),
    arthaFv: round(arthaFv, 2),
    arthaUpside: round(arthaUpside, 1),
    modelMethod,
    analystTarget: round(analystTarget, 2),
    analystUpside: round(analystUpside, 1),
    analystCount,
    profScore: round(profScore, 0),
    solvScore: round(solvScore, 0),
  });
}

rows.sort((a, b) => Number(b.coverage) - Number(a.coverage) || (b.marketCapCr ?? -1) - (a.marketCapCr ?? -1) || a.name.localeCompare(b.name));

const payload = {
  updatedAt: maxPriceDate || new Date().toISOString().slice(0, 10),
  total: rows.length,
  covered: rows.filter((r) => r.coverage).length,
  sectors: [...sectorsSet].sort(),
  methods: [...methodsSet].sort(),
  rows,
};

const outPath = path.join(DATA, 'screener.json');
fs.writeFileSync(outPath, JSON.stringify(payload), 'utf8');

const withFv = rows.filter((r) => r.arthaFv !== null).length;
const withProf = rows.filter((r) => r.profScore !== null).length;
const withCons = rows.filter((r) => r.analystTarget !== null).length;
const sizeKb = (fs.statSync(outPath).size / 1024).toFixed(1);
console.log(`Generated screener.json (${sizeKb} KB): total=${payload.total}, covered=${payload.covered}, arthaFv=${withFv}, profScore=${withProf}, analystTarget=${withCons}, updatedAt=${payload.updatedAt}`);
for (const sym of ['HDFCBANK', 'SUNPHARMA', 'TCS', 'BSE', 'WOCKPHARMA']) {
  const r = rows.find((x) => x.symbol === sym);
  console.log(sym, JSON.stringify({ price: r?.price, mcap: r?.marketCapCr, pe: r?.pe, roe: r?.roe, arthaFv: r?.arthaFv, upside: r?.arthaUpside, analyst: r?.analystTarget, prof: r?.profScore, solv: r?.solvScore, method: r?.modelMethod }));
}
