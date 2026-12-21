import assert from 'node:assert/strict';
import test from 'node:test';
import {
  getLastVisitDate, markBriefingCaughtUp, renderBriefingMarkup, renderWatchlistFeed,
} from './watchlist-feed.js';

const esc = value => String(value ?? '').replace(/[&<>"']/g, c =>
  ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const item = {
  kind: 'quarter_change', date: '2025-12-17', whatChanged: 'Net interest income',
  previousValue: '100', currentValue: '105', unit: '₹ crore', basis: 'Standalone',
  significance: 'Interest earned less interest paid.',
  sourceUrl: 'https://example.org/report?a=1&b=2', companyTab: '/companies/HDFCBANK#news',
};
const group = { symbol: 'HDFCBANK', name: 'HDFC Bank Ltd.', items: [item], missingData: [] };
const sample = {
  asOf: '2025-12-18', since: '2025-12-11', status: 'changes', statusNote: '',
  counts: { changes: 1, revisions: 0, duplicatesRemoved: 0, missingSymbols: 0 }, groups: [group],
};
const quiet = { ...sample, status: 'quiet', groups: [], counts: { ...sample.counts, changes: 0 } };
const render = (data = sample) => renderBriefingMarkup(data, esc, '2025-12-21');
const withItem = overrides => ({ ...sample, groups: [{ ...group, items: [{ ...item, ...overrides }] }] });

test('changes show the exact window, company, comparison and both sources', () => {
  const html = render();
  for (const text of ['Since last visit', sample.asOf, sample.since, group.symbol, group.name,
    item.date, item.whatChanged, '100 → 105', item.unit, item.basis, item.significance,
    'href="https://example.org/report?a=1&amp;b=2"', 'rel="noopener noreferrer"',
    'href="/companies/HDFCBANK#news"', 'Mark caught up']) assert.ok(html.includes(text), text);
  assert.doesNotMatch(html, /Correction/);
});

test('revisions label corrections and preserve zero values', () => {
  const html = render(withItem({ kind: 'revision', isCorrection: true, previousValue: '0' }));
  assert.match(html, />Correction</);
  assert.match(html, /0 → 105/);
  assert.match(render(withItem({ previousValue: null })), /Current: 105/);
  assert.match(render(withItem({ currentValue: null })), /Previous: 100/);
});

test('only a fresh quiet response reports no new changes', () => {
  assert.match(render(quiet), /Feed current\. No new changes/);
  for (const data of [null, {}, { ...quiet, groups: null }, { ...sample, status: 'quiet' },
    { ...quiet, asOf: '2025-02-30' }, { ...quiet, status: 'outage', statusNote: 'No changes' }]) {
    const html = render(data);
    assert.match(html, /Outage.*unavailable/);
    assert.doesNotMatch(html, /No (new )?changes|Mark caught up/i);
  }
});

test('stale snapshots show age and keep the last known evidence', () => {
  const html = render({ ...sample, status: 'stale', statusNote: 'Delayed update' });
  assert.match(html, /Stale snapshot · 3 days old/);
  assert.match(html, /Delayed update/);
  assert.match(html, /100 → 105/);
  assert.doesNotMatch(html, /Mark caught up|No new changes/);
});

test('missing data stays with its company even without any items', () => {
  const missing = { symbol: 'TEST', name: 'Test Ltd.', items: [], missingData: ['Quarterly results'] };
  const html = render({ ...sample, groups: [group, missing] });
  assert.match(html, /HDFCBANK[\s\S]*?100 → 105[\s\S]*?TEST[\s\S]*?Missing data: Quarterly results/);
  for (const status of ['quiet', 'outage']) {
    const partial = render({ ...quiet, status, groups: [missing] });
    assert.match(partial, /Missing data: Quarterly results/);
    assert.doesNotMatch(partial, /No new changes/);
  }
});

test('untrusted text is escaped in company, status, item and missing fields', () => {
  const attack = '<img src=x onerror="alert(1)">';
  const html = render({ ...sample, statusNote: attack, groups: [{
    symbol: attack, name: attack, missingData: [attack],
    items: [{ date: attack, whatChanged: attack, currentValue: attack, significance: attack }],
  }] });
  assert.doesNotMatch(html, /<img|="alert/);
  assert.equal(html.match(/&lt;img/g).length, 8);
});

test('links accept only HTTPS filings and local company tabs', () => {
  for (const url of ['javascript:alert(1)', 'data:text/html,x', '//evil.test', 'http://evil.test',
    'https://', '/companies/../other#tab', '/companies/..#news', '/companies/TEST#x" onclick="x']) {
    assert.doesNotMatch(render(withItem({ sourceUrl: url, companyTab: url })), /href=/, url);
  }
  assert.doesNotMatch(render(withItem({ sourceUrl: '', companyTab: 'https://evil.test' })), /href=/);
});

test('briefing labels contain no advisory language', () => {
  for (const data of [sample, quiet, withItem({ isCorrection: true }), { ...sample, status: 'stale' }, null]) {
    const text = render(data).replace(/<[^>]*>/g, ' ');
    assert.doesNotMatch(text, /\b(buy|sell|hold|recommendation|target|upside|undervalued|overvalued|fair value|high quality|fortress|model value|investment merits|investment risks)\b/i);
  }
});

function storage(t, store) {
  const before = Object.getOwnPropertyDescriptor(globalThis, 'localStorage');
  Object.defineProperty(globalThis, 'localStorage', { configurable: true, value: store });
  t.after(() => before ? Object.defineProperty(globalThis, 'localStorage', before) : delete globalThis.localStorage);
}

test('invalid or blocked storage falls back to one week in market time', t => {
  t.mock.method(Date, 'now', () => Date.parse('2025-12-20T21:00:00Z'));
  storage(t, { getItem: () => '2025-02-30' });
  assert.equal(getLastVisitDate(), '2025-12-14');
  localStorage.getItem = () => { throw Error(); };
  assert.equal(getLastVisitDate(), '2025-12-14');
  assert.equal(markBriefingCaughtUp(sample.asOf), false);
});

function feed(api, symbols = ['HDFCBANK', 'TEST']) {
  const modes = ['watchlist', 'market'].map(wfMode => ({ dataset: { wfMode }, setAttribute() {} }));
  const nodes = {};
  const host = {
    isConnected: true,
    querySelector: s => nodes[s] ??= { isConnected: true, setAttribute() {}, addEventListener() {} },
    querySelectorAll: s => s === '[data-wf-mode]' ? modes : [],
  };
  const button = {};
  const panel = host.querySelector('.wf-briefing');
  panel.querySelector = () => panel.innerHTML.includes('data-wf-caught-up') ? button : null;
  const ready = renderWatchlistFeed({ host, api, watched: () => symbols, esc });
  return { ready, panel, button, modes, nodes };
}

test('network failure renders an outage independently of the signal feed', async () => {
  const { ready, panel, nodes } = feed(async path => {
    if (path.includes('/briefing?')) throw Error('private request details');
    return { items: [{ headline: 'Signal feed loaded' }] };
  });
  await ready;
  assert.match(panel.innerHTML, /Outage/);
  assert.doesNotMatch(panel.innerHTML, /No (new )?changes|private request details/i);
  assert.match(nodes['#wf-list'].innerHTML, /Signal feed loaded/);
});

test('catch-up stores only asOf and refreshes only the briefing', async t => {
  const saved = new Map();
  storage(t, { getItem: key => saved.get(key), setItem: (key, value) => saved.set(key, value) });
  const requests = [];
  const { ready, panel, button } = feed(async path => {
    requests.push(path);
    if (!path.includes('/briefing?')) return { items: [] };
    const params = new URL(path, 'https://example.org').searchParams;
    return params.get('since') === sample.asOf ? quiet : sample;
  });
  await ready;
  assert.equal(saved.size, 0);
  assert.ok(requests.includes(`/api/research/briefing?symbols=HDFCBANK%2CTEST&since=${getLastVisitDate()}`));
  await button.onclick();
  assert.deepEqual([...saved], [['artha-briefing-last-visit-v1', sample.asOf]]);
  assert.equal(requests.length, 3);
  assert.match(panel.innerHTML, /No new changes/);
});

test('empty and market views exclude the briefing, even after a late response', async () => {
  const calls = [];
  const empty = feed(async path => { calls.push(path); return {}; }, []);
  await empty.ready;
  assert.equal(empty.panel.hidden, true);
  assert.equal(calls.some(path => path.includes('/briefing?')), false);
  const pending = Promise.withResolvers();
  const { ready, modes, panel } = feed(path => path.includes('/briefing?') ? pending.promise : {});
  modes[1].onclick();
  pending.resolve(sample);
  await ready;
  assert.equal(panel.hidden, true);
  assert.equal(panel.innerHTML, '');
});
