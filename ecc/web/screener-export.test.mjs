import assert from 'node:assert/strict';
import test from 'node:test';

import { SCREENER_CSV_COLS, buildScreenerCsv, csvCell } from './screener.js';

test('CSV includes the header and escapes commas, quotes and embedded newlines', () => {
  assert.equal(buildScreenerCsv([]), SCREENER_CSV_COLS.join(','));
  const rows = [
    { symbol: 'ABC', name: 'ABC, Ltd', sector: 'Oil "A"' },
    { symbol: 'XYZ', name: 'Two\nLines', sector: 'Banks' },
  ];
  assert.equal(buildScreenerCsv(rows, ['symbol', 'name', 'sector']),
    'symbol,name,sector\r\nABC,"ABC, Ltd","Oil ""A"""\r\nXYZ,"Two\nLines",Banks');
});

test('missing and non-finite values produce empty cells', () => {
  for (const value of [null, undefined, NaN, Infinity, -Infinity]) assert.equal(csvCell(value), '');
  assert.equal(csvCell(0), '0');
});

test('negative numbers stay numeric while signed strings are protected', () => {
  assert.equal(buildScreenerCsv([{ arthaUpside: -15.4 }], ['arthaUpside']), 'arthaUpside\r\n-15.4');
  assert.equal(csvCell('-15.4'), "'-15.4");
});

test('formula-like strings get an apostrophe before CSV quoting', () => {
  for (const value of ['=CMD(...)', '+1+1', '-2+3', '@SUM(A1)', '\tfoo']) {
    assert.equal(csvCell(value), "'" + value);
  }
  assert.equal(csvCell('\rbar'), `"'\rbar"`);
});
