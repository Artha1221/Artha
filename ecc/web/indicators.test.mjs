// Run: node --test ecc/web/
import { test } from "node:test";
import assert from "node:assert/strict";
import { sma, ema, bollinger, rsi, macd } from "./indicators.js";
import { niceTicks } from "./chart.js";

const near = (a, b) => assert.ok(Math.abs(a - b) < 1e-9, `${a} != ${b}`);

test("sma averages the last n values", () => {
  assert.deepEqual(sma([1, 2, 3, 4, 5], 3), [null, null, 2, 3, 4]);
});

test("ema seeds with the sma, then smooths with 2/(n+1)", () => {
  const e = ema([1, 2, 3, 4, 5], 3); // seed 2, k = 0.5
  assert.deepEqual(e.slice(0, 2), [null, null]);
  near(e[2], 2); near(e[3], 3); near(e[4], 4);
});

test("bollinger bands sit k population std-devs around the sma", () => {
  const b = bollinger([2, 4, 4, 4, 5, 5, 7, 9], 8, 2); // mean 5, std 2
  near(b.mid[7], 5); near(b.upper[7], 9); near(b.lower[7], 1);
});

test("rsi is 100 with only gains and 0 with only losses", () => {
  near(rsi([1, 2, 3, 4, 5, 6], 3)[5], 100);
  near(rsi([6, 5, 4, 3, 2, 1], 3)[5], 0);
  assert.equal(rsi([1, 2, 3], 3)[2], null);
});

test("macd of a flat series is zero, and histogram = macd - signal", () => {
  const flat = macd(Array(60).fill(10));
  near(flat.macd[59], 0); near(flat.signal[59], 0);
  const m = macd(Array.from({ length: 60 }, (_, i) => i * i));
  near(m.hist[59], m.macd[59] - m.signal[59]);
  assert.equal(m.signal[32], null); // signal needs 9 macd values; macd starts at index 25
  assert.notEqual(m.signal[33], null);
});

test("price-axis ticks land on round numbers inside the range", () => {
  assert.deepEqual(niceTicks(643.7, 701.2, 5), [650, 660, 670, 680, 690, 700]);
  assert.deepEqual(niceTicks(0, 100, 4), [0, 25, 50, 75, 100]);
});

test("hero chart points span the plot and invert price to y", async () => {
  const { points } = await import("./hero.js");
  const p = points([10, 20, 15], 10, 20, 100, 50);
  assert.deepEqual(p.map((x) => x[0]), [0, 50, 100]);
  assert.equal(p[0][1] - p[1][1], 50); // the high sits 50 units above the low
});
