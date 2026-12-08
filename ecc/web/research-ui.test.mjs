import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import test from 'node:test';

import {
  SECTOR_NUANCES, labelWithTip, infoTip, matchGlossaryKey, extractNuanceHighlights, mountInfoTips,
} from './glossary-nuances.js';
import {
  normalizeBars, extractEpsHistory, renderCandlestickCard, renderPriceEpsCard,
} from './research-charts.js';
import { subsectorDriverTitles, renderCompanyResearch, renderFinancialStatementsView, computeCompanyQuality } from './company-research.js';
import { extractStatements, buildValuationModel, calcValuation, impliedGrowth, computeAlphaSpreadMetrics } from './research-engine.js';

const WEB = path.dirname(fileURLToPath(import.meta.url));
const DATA = path.join(WEB, 'data');

test('every covered subtype across all researched companies has a Sector Nuance entry', () => {
  const registry = JSON.parse(fs.readFileSync(path.join(DATA, 'registry.json'), 'utf8'));
  const coveredSubtypes = new Set(registry.filter(([, , , , cov]) => cov).map(([, , , subtype]) => subtype));
  assert.ok(coveredSubtypes.size >= 25);
  for (const subtype of coveredSubtypes) {
    assert.ok(subsectorDriverTitles[subtype], `Missing subsectorDriverTitles entry for ${subtype}`);
    assert.ok(SECTOR_NUANCES[subtype], `Missing SECTOR_NUANCES entry for ${subtype}`);
    assert.ok(SECTOR_NUANCES[subtype].whyDifferent.length > 20);
  }
});

test('(i) tooltips appear only on non-obvious investor terms and omit obvious labels', () => {
  for (const nonObvious of ['ROCE %', 'NIM', 'GNPA %', 'WACC', 'Cost of equity', 'CFO / positive PAT', 'Margin of safety', 'Order book']) {
    assert.ok(matchGlossaryKey(nonObvious), `Expected glossary key for ${nonObvious}`);
    const html = labelWithTip(nonObvious);
    assert.match(html, /class="ar-tip-wrap"/, `Expected (i) tip for ${nonObvious}`);
    assert.match(html, /role="tooltip"/);
  }
  for (const obvious of ['Price', 'Revenue', 'Sales', 'Net profit', 'Market cap', 'Date']) {
    assert.equal(matchGlossaryKey(obvious), null, `Unexpected glossary key for obvious term ${obvious}`);
    assert.doesNotMatch(labelWithTip(obvious), /ar-tip-wrap/);
  }
  assert.equal(infoTip('unknown_key_xyz'), '');
});

test('Candlestick and Price vs EPS charts render cleanly across positive and negative-EPS companies without NaN', () => {
  for (const sym of ['SUNPHARMA', 'HDFCBANK', 'AFCONS', 'TCS', 'WOCKPHARMA']) {
    const prices = JSON.parse(fs.readFileSync(path.join(DATA, 'prices', `${sym}.json`), 'utf8'));
    const news = JSON.parse(fs.readFileSync(path.join(DATA, 'news', `${sym}.json`), 'utf8'));
    const regRow = JSON.parse(fs.readFileSync(path.join(DATA, 'registry.json'), 'utf8')).find(([s]) => s === sym);
    const company = {
      symbol: sym,
      name: regRow[1],
      sector: regRow[2],
      subtype: regRow[3],
      family: regRow[3].includes('BANK') ? 'Banks' : 'NonFinancial',
      coverage: true,
      basis: 'Consolidated',
      intro: 'Test company research snapshot.',
      sections: [],
      annual: {
        '2023-03': { Sales: '1000', Expenses: '800', 'Operating Profit': '200', 'OPM %': '20', 'Net Profit': sym === 'WOCKPHARMA' ? '-200' : '120', EPS: sym === 'WOCKPHARMA' ? '-12.5' : '24.5', 'ROCE %': '16', 'CFO / positive PAT': '1.05', 'Cash from Operating Activity': '126', 'Equity Capital': '100', Reserves: '700' },
        '2024-03': { Sales: '1150', Expenses: '910', 'Operating Profit': '240', 'OPM %': '21', 'Net Profit': sym === 'WOCKPHARMA' ? '-150' : '145', EPS: sym === 'WOCKPHARMA' ? '-8.2' : '29.4', 'ROCE %': '18', 'CFO / positive PAT': '1.12', 'Cash from Operating Activity': '162', 'Equity Capital': '100', Reserves: '845' },
        '2025-03': { Sales: '1300', Expenses: '1010', 'Operating Profit': '290', 'OPM %': '22.3', 'Net Profit': sym === 'WOCKPHARMA' ? '30' : '180', EPS: sym === 'WOCKPHARMA' ? '2.1' : '35.8', 'ROCE %': '21', 'CFO / positive PAT': '1.18', 'Cash from Operating Activity': '212', 'Equity Capital': '100', Reserves: '1025' },
      },
      ratios: sym === 'HDFCBANK' ? { '2025-03': { 'Net NPA': '0.38%', 'CASA ratio': '34.1%', 'Provision coverage': '67.2%' } } : {},
      strengths: [{ title: 'Core franchise', detail: 'Consistent cash conversion.' }],
      risks: [{ title: 'Valuation cycle', detail: 'Multiple expansion risk.' }],
      bars: prices.bars || prices,
      news: Array.isArray(news) ? news : (news.items || []),
      researchPapers: [
        { kind: 'Broker Research', publisher: 'ICICI Direct', title: `${sym} Q2 FY27`, date: '2026-10-30', target: Math.round((prices.bars || prices).at(-1)[4] * 1.15), stance: 'Buy', thesis: 'Strong operating momentum.' },
        { kind: 'Broker Research', publisher: 'Motilal Oswal', title: `${sym} Core Review`, date: '2026-10-28', target: Math.round((prices.bars || prices).at(-1)[4] * 1.22), stance: 'Buy', thesis: 'Margin expansion ahead.' },
        { kind: 'Broker Research', publisher: 'Nomura', title: `${sym} Note`, date: '2026-10-26', target: Math.round((prices.bars || prices).at(-1)[4] * 1.08), stance: 'Hold', thesis: 'Balanced risk reward.' },
        { kind: 'SEBI Registered Analyst', publisher: 'Sumeet Bagadia', title: `${sym} Technical Setup`, date: '2026-10-25', target: Math.round((prices.bars || prices).at(-1)[4] * 1.12), stance: 'Buy', thesis: 'Breakout above resistance.' },
        { kind: 'Broker Research', publisher: 'Kotak Securities', title: `${sym} Outlook`, date: '2026-10-22', target: Math.round((prices.bars || prices).at(-1)[4] * 0.96), stance: 'Hold', thesis: 'Await valuation comfort.' },
        { kind: 'Broker Research', publisher: 'Nuvama', title: `${sym} Update`, date: '2026-10-20', target: Math.round((prices.bars || prices).at(-1)[4] * 1.18), stance: 'Buy', thesis: 'Steady execution.' },
        { kind: 'Broker Research', publisher: 'Emkay Global', title: `${sym} Preview`, date: '2026-10-18', target: Math.round((prices.bars || prices).at(-1)[4] * 1.25), stance: 'Buy', thesis: 'Specialty tailwinds.' },
      ],
      analystConsensus: {
        analysts: 33,
        low: Math.round((prices.bars || prices).at(-1)[4] * 0.92),
        mean: Math.round((prices.bars || prices).at(-1)[4] * 1.14),
        high: Math.round((prices.bars || prices).at(-1)[4] * 1.32),
        recommendationKey: 'buy',
        ratings: { strongBuy: 10, buy: 19, hold: 1, sell: 1, strongSell: 2 },
      },
      liveFundamentals: {
        updatedAt: '2026-11-29',
        trailingEps: 45.7,
        roePct: 14.2,
        profitMarginPct: 18.1,
        operatingMarginPct: 24.3,
        currentRatio: 2.4,
      },
      financialMetrics: [],
    };
    const norm = normalizeBars(company.bars);
    assert.ok(norm.length > 50, `${sym} should have normalized daily bars`);
    const eps = extractEpsHistory(company);
    assert.equal(eps.length, 3);

    const model = buildValuationModel(company, null);
    assert.equal(model.available, true, `${sym} interactive valuation model should build`);
    const base = calcValuation(model, 'Base');
    assert.ok(Number.isFinite(base.blended) && base.blended > 0, `${sym} Fair Value should be finite positive`);
    const q = computeCompanyQuality(company);
    assert.ok(q.profPct < 100 && q.solvPct < 100, `${sym} continuous score should not clamp blindly to 100`);

    const candleHtml = renderCandlestickCard(company, { baseResult: { value: norm.at(-1).c * 1.1 }, currentComparisonAvailable: true });
    assert.match(candleHtml, /Daily NSE Price &amp; Technical Analysis/);
    assert.match(candleHtml, /data-ar-ind="sma20" aria-pressed="true"/);
    assert.doesNotMatch(candleHtml, /\bNaN\b/);

    const fullIndHtml = renderCandlestickCard(company, { baseResult: { value: norm.at(-1).c * 1.1 }, currentComparisonAvailable: true }, {
      tf: '6m', showFv: true, anchor: null, indicators: { sma20: true, sma50: true, ema20: true, bb: true, rsi: true, macd: true },
    });
    assert.match(fullIndHtml, /RSI \(14\)/);
    assert.match(fullIndHtml, /MACD \(12, 26, 9\)/);
    assert.doesNotMatch(fullIndHtml, /\bNaN\b/);

    const pepsHtml = renderPriceEpsCard(company);
    assert.match(pepsHtml, /Price vs\. Earnings Per Share \(EPS\)/);
    assert.doesNotMatch(pepsHtml, /\bNaN\b/);

    const pageHtml = renderCompanyResearch(company, { baseResult: { value: norm.at(-1).c * 1.1, price: norm.at(-1).c }, exact: true }, '<section class="panel"></section>');
    assert.match(pageHtml, /Executive Summary/);
    assert.match(pageHtml, /Intrinsic Valuation Model/);
    assert.match(pageHtml, /Profitability Analysis/);
    assert.match(pageHtml, /Solvency, Balance Sheet &amp; Forensic Analysis/);
    assert.match(pageHtml, /Financial Overview &amp; Capital Structure/);
    assert.doesNotMatch(pageHtml, /data-open-fin-window=|Original Source Tables/);
    assert.match(pageHtml, /id="ar-fin-window"/);
    assert.doesNotMatch(pageHtml, /data-ar-ftab/);

    const fin = extractStatements(company);
    const alpha = computeAlphaSpreadMetrics(company, fin, model);
    for (const tab of ['income', 'bs', 'cf']) {
      for (const freq of ['annual', 'quarterly', 'ttm']) {
        for (const mode of ['val', 'yoy', 'pct']) {
          const fsHtml = renderFinancialStatementsView(company, fin, alpha, { tab, freq, mode, expandedRow: 0, sankeyIdx: -1 });
          assert.match(fsHtml, /class="fs-window"/);
          assert.match(fsHtml, /data-fs-tab="income"/);
          assert.match(fsHtml, /data-fs-tab="bs"/);
          assert.match(fsHtml, /data-fs-tab="cf"/);
          assert.match(fsHtml, /data-fs-freq="annual"/);
          assert.match(fsHtml, /data-fs-freq="quarterly"/);
          assert.match(fsHtml, /data-fs-freq="ttm"/);
          assert.doesNotMatch(fsHtml, /\bNaN\b/);
        }
      }
    }
    assert.match(pageHtml, /Signal News &amp; Regulatory Filings/);
    assert.match(pageHtml, /data-ar-news-filter/);
    assert.match(pageHtml, /Business Overview &amp; Investment Thesis/);
    assert.doesNotMatch(pageHtml, /cr-price-tools|Period returns &amp; technical snapshot/);
    assert.match(pageHtml, /ar-nuance-box/);
    assert.match(pageHtml, /id="profitability-overview"/);
    assert.match(pageHtml, /id="solvency-overview"/);
    assert.match(pageHtml, /id="papers-overview"/);
    assert.match(pageHtml, /id="news-overview"/);
    assert.match(pageHtml, /id="sector-overview"/);
    assert.match(pageHtml, /data-wb-root/);
    assert.match(pageHtml, /as-comp-wrap/);
    assert.match(pageHtml, /as-spark-grid/);
    assert.match(pageHtml, /as-dd-grid/);
    assert.match(pageHtml, /as-sh-grid/);
    assert.match(pageHtml, /as-forecast-grid/);
    assert.match(pageHtml, /<h2>Target Price<\/h2>/);
    assert.match(pageHtml, /12 Month Forecast/);
    assert.match(pageHtml, /Based on 33 analysts/);
    assert.match(pageHtml, /Analyst Rating/);
    assert.doesNotMatch(pageHtml, /Prices ·|data-ar-pview|data-ar-pfresh|data-ar-pstance|data-ar-nsrc|data-ar-ncat/);
    assert.match(pageHtml, /Live TTM · 2026-11-29/);
    assert.match(pageHtml, /data-wb-histfv/);
    assert.doesNotMatch(pageHtml, /Sensitivity Matrix|data-wb-matrix|class="mat"/);
    assert.doesNotMatch(pageHtml, /Test your assumptions/i);
    assert.doesNotMatch(pageHtml, /ar-inline-scenario|Full Business Profile|Full disclosure &amp; context|Original company sources/);
    assert.match(pageHtml, /ar-tip-wrap/);
    assert.doesNotMatch(pageHtml, /\bNaN\b/);
    assert.ok(Array.isArray(extractNuanceHighlights(company)));
  }
});

test('Candlestick and Price vs EPS handle missing bars safely without throwing', () => {
  const empty = { symbol: 'EMPTY', name: 'Empty Ltd', subtype: 'IT_SERVICES', annual: {}, bars: [], sections: [] };
  assert.match(renderCandlestickCard(empty, null), /unavailable in this snapshot/);
  assert.equal(renderPriceEpsCard(empty), '');
  assert.doesNotThrow(() => mountInfoTips(null));
});

test('Homepage and Workspace remove All research and Search buttons/tabs cleanly', () => {
  const workspaceHtml = fs.readFileSync(path.join(WEB, 'workspace.html'), 'utf8');
  const workspaceJs = fs.readFileSync(path.join(WEB, 'workspace.js'), 'utf8');
  const homeHtml = fs.readFileSync(path.join(WEB, 'index.html'), 'utf8');
  assert.doesNotMatch(workspaceHtml, /href="\/compare"/);
  assert.match(workspaceHtml, /id="global-nav-search"/);
  assert.match(workspaceHtml, /id="quick-compare-dock"/);
  assert.match(workspaceHtml, /research-theme-bar/);
  assert.doesNotMatch(workspaceJs, /All research/);
  assert.doesNotMatch(workspaceJs, /href="\/search"/);
  assert.match(workspaceJs, /data-fin-trigger/);
  assert.match(workspaceJs, /data-fin-action="overview"/);
  assert.match(workspaceJs, /data-fin-action="statements"/);
  assert.match(workspaceJs, /data-prices-trigger/);
  assert.match(workspaceJs, /data-prices-action="targets"/);
  assert.match(workspaceJs, /data-prices-action="reports"/);
  assert.doesNotMatch(workspaceJs, /ar-snap-details|Snapshot Metadata/);
  assert.doesNotMatch(homeHtml, /href="\/compare"/);
  assert.doesNotMatch(homeHtml, /href="\/search"/);
  assert.doesNotMatch(homeHtml, /Open Research/);
  assert.doesNotMatch(homeHtml, /id="hero-search"/);
  assert.match(homeHtml, /id="global-nav-search"/);
  assert.match(homeHtml, /research-theme-bar/);
  assert.match(homeHtml, /src="\/research-theme\.js"/);
});
