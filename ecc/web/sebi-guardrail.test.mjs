import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { renderPricesSection } from './company-research.js';
import { renderPortfolioXRay } from './portfolio-xray.js';
import { renderCandlestickCard } from './research-charts.js';
import { renderAlertsPanel } from './alerts-panel.js';
import { addAlertRule, deleteAlertRule, loadAlerts, localAlertRules } from './user-sync.js';

const audited = [
  'company-research.js', 'screener.js', 'share-card.js', 'portfolio-xray.js',
  'research-charts.js', 'alerts-panel.js', 'user-sync.js',
];
const banned = [
  /(?:pin\s+)?buy\s+alert|buy\s+target|in\s+buy\s+zone|price\s+target/i,
  /undervalued|overvalued|fair\s+value|artha\s+(?:fv|upside)|analyst\s+high[- ]upside/i,
  /key\s+investment\s+(?:merits|risks)|high\s+quality|fortress|model\s+value/i,
];

for (const file of audited) {
  test(file + ' contains no platform advisory labels', () => {
    const source = readFileSync(new URL(file, import.meta.url), 'utf8');
    for (const pattern of banned) assert.equal(source.match(pattern)?.[0], undefined, file);
  });
}

test('only a published recommendation can set a rating, regardless of the price gap', () => {
  const render = (mean, recommendationKey) => renderPricesSection({
    symbol: 'TEST', name: 'Test', analystConsensus: { mean, recommendationKey },
  }, { price: 100 }, 150);
  for (const mean of [150, 110, 100, 80]) {
    const html = render(mean);
    assert.match(html, /No consensus rating/);
    assert.doesNotMatch(html, /\b(?:Strong Buy|Buy|Hold|Sell)\b/i);
  }
  assert.match(render(80, 'strong_buy'), />Strong Buy</);
  assert.match(render(80, 'underperform'), />Underperform</);
  assert.match(render(150, 'sell'), />Sell</);
});

test('scenario reference uses neutral colors and hides with its toggle', () => {
  const bars = Array.from({ length: 30 }, (_, i) => [1700000000 + i * 86400, 90, 125, 85, 90 + i, 100]);
  const chart = (showFv) => renderCandlestickCard({ bars }, { baseResult: { value: 100 } }, { tf: '6m', showFv });
  const html = chart(true);
  assert.match(html, /Scenario Reference/);
  assert.match(html, /regime-seg" style="background:var\(--ar-accent\)/);
  assert.match(html, /regime-seg" style="background:var\(--ar-muted\)/);
  assert.doesNotMatch(chart(false), /regime-bar/);
});

function mockGlobal(t, name, value) {
  const before = Object.getOwnPropertyDescriptor(globalThis, name);
  Object.defineProperty(globalThis, name, { configurable: true, value });
  t.after(() => before ? Object.defineProperty(globalThis, name, before) : delete globalThis[name]);
}

test('portfolio weights use holdings and exclude missing ratios per metric', async (t) => {
  mockGlobal(t, 'localStorage', { getItem: () => JSON.stringify({ A: { qty: 3 }, B: { qty: 1 } }) });
  const rows = [{ symbol: 'A', price: 10, pe: 20, roe: 12 }, { symbol: 'B', price: 10, pe: 40, roe: null }];
  const host = { querySelectorAll: () => [] };
  await renderPortfolioXRay({ host, watched: () => ['A', 'B'], cachedApi: async () => ({ rows }), esc: String });
  assert.match(host.innerHTML, /Weighted P\/E<\/span><strong>25\.0x/);
  assert.match(host.innerHTML, /Weighted ROE<\/span><strong>12\.0%/);
});

test('legacy rules stay readable and deletable without triggering or being offered for creation', async (t) => {
  const old = { id: 'local', symbol: 'TEST', type: 'fair_value_upside', threshold: 10 };
  let saved = JSON.stringify([old]);
  mockGlobal(t, 'localStorage', { getItem: () => saved, setItem: (_, value) => { saved = value; } });
  mockGlobal(t, 'window', { __arthaConfigPromise: { signedIn: false } });
  const opts = { registry: [{ symbol: 'TEST' }], api: async () => ({ rows: [{ symbol: 'TEST', price: 100, arthaUpside: 50 }] }) };
  const host = { querySelector: () => ({ addEventListener() {} }), querySelectorAll: () => [] };
  await renderAlertsPanel({ ...opts, host, watched: () => [], esc: String });
  assert.match(host.innerHTML, /Legacy model-threshold alert \(retired\)/);
  assert.match(host.innerHTML, /data-al-del="local"/);
  assert.doesNotMatch(host.innerHTML, /Triggered|option value="fair_value_upside"/);
  await assert.rejects(addAlertRule(old, opts), /valid alert condition/);
  for (const type of ['price_below', 'price_above', 'material_filing']) {
    const result = await addAlertRule({ symbol: 'TEST', type, threshold: 100 }, opts);
    assert.equal(result.evaluated[0].triggered, type !== 'material_filing');
  }
  await deleteAlertRule(old.id, opts);
  assert.deepEqual(localAlertRules().map(r => r.type), ['material_filing', 'price_above', 'price_below']);
});

test('sign-in keeps local retired rules off the server and ignores stale server triggers', async (t) => {
  const rule = { id: 'remote', symbol: 'TEST', type: 'fair_value_upside', threshold: 10 };
  const price = { id: 'price', symbol: 'TEST', type: 'price_below', threshold: 100 };
  let saved = JSON.stringify([{ ...rule, id: 'local' }]);
  mockGlobal(t, 'localStorage', { getItem: () => saved, setItem: (_, value) => { saved = value; } });
  mockGlobal(t, 'window', { __arthaConfigPromise: { signedIn: true } });
  const posts = [];
  mockGlobal(t, 'fetch', async (_, options) => {
    if (options) posts.push(JSON.parse(options.body));
    return { ok: true, json: async () => options ? { rules: [] } : {
      rules: [rule, price], evaluated: [
        { ...price, triggered: true, summary: 'Price target reached' },
        { ...rule, triggered: true, summary: 'Artha Fair Value upside' },
      ],
    } };
  });
  const { evaluated } = await loadAlerts({});
  assert.equal(evaluated.length, 3);
  assert.equal(evaluated[0].summary, 'Price threshold reached');
  assert.equal(evaluated[0].triggered, true);
  for (const row of evaluated.slice(1)) {
    assert.equal(row.triggered, false);
    assert.equal(row.summary, 'Legacy model-threshold alert (retired)');
  }
  assert.equal((await deleteAlertRule('local', {})).evaluated.length, 2);
  assert.equal((await deleteAlertRule('remote', {})).evaluated.length, 0);
  assert.deepEqual(posts, [{ action: 'delete', id: 'remote' }]);
});
