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
import { subsectorDriverTitles, renderCompanyResearch, computeCompanyQuality } from './company-research.js';
import { extractStatements, buildValuationModel, calcValuation, impliedGrowth } from './research-engine.js';

const WEB = path.dirname(fileURLToPath(import.meta.url));
const DATA = path.join(WEB, 'data');

test('every covered subtype across all 207 researched companies has a Sector Nuance entry', () => {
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
      strengths: [{ title: 'Core franchise', detail: 'Consistent cash conversion.' }],
      risks: [{ title: 'Valuation cycle', detail: 'Multiple expansion risk.' }],
      bars: prices.bars || prices,
      news: Array.isArray(news) ? news : (news.items || []),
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
    assert.match(candleHtml, /Daily NSE candlesticks/);
    assert.doesNotMatch(candleHtml, /\bNaN\b/);

    const pepsHtml = renderPriceEpsCard(company);
    assert.match(pepsHtml, /Price vs\. EPS/);
    assert.doesNotMatch(pepsHtml, /\bNaN\b/);

    const pageHtml = renderCompanyResearch(company, { baseResult: { value: norm.at(-1).c * 1.1, price: norm.at(-1).c }, exact: true }, '');
    assert.match(pageHtml, /ar-nuance-box/);
    assert.match(pageHtml, /id="profitability-overview"/);
    assert.match(pageHtml, /id="solvency-overview"/);
    assert.match(pageHtml, /id="news-overview"/);
    assert.match(pageHtml, /id="sector-overview"/);
    assert.match(pageHtml, /data-wb-root/);
    assert.doesNotMatch(pageHtml, /Test your assumptions/i);
    assert.doesNotMatch(pageHtml, /ar-inline-scenario/);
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

test('Homepage and Workspace omit Compare tab, include 2-theme toggle and Quick Compare dock', () => {
  const workspaceHtml = fs.readFileSync(path.join(WEB, 'workspace.html'), 'utf8');
  const homeHtml = fs.readFileSync(path.join(WEB, 'index.html'), 'utf8');
  assert.doesNotMatch(workspaceHtml, /href="\/compare"/);
  assert.match(workspaceHtml, /id="quick-compare-dock"/);
  assert.match(workspaceHtml, /research-theme-bar/);
  assert.doesNotMatch(homeHtml, /href="\/compare"/);
  assert.match(homeHtml, /research-theme-bar/);
  assert.match(homeHtml, /src="\/research-theme\.js"/);
});
