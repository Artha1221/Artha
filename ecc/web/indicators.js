// Technical indicators over an array of closes. Each returns an array aligned with the input; null where undefined.

export function sma(v, n) {
  let sum = 0;
  return v.map((x, i) => {
    sum += x - (i >= n ? v[i - n] : 0);
    return i >= n - 1 ? sum / n : null;
  });
}

// Skips leading nulls so it can smooth another indicator (MACD signal line).
export function ema(v, n) {
  const k = 2 / (n + 1), start = v.findIndex((x) => x !== null), out = v.map(() => null);
  if (start < 0 || v.length - start < n) return out;
  let e = v.slice(start, start + n).reduce((a, b) => a + b) / n;
  out[start + n - 1] = e;
  for (let i = start + n; i < v.length; i++) out[i] = e = v[i] * k + e * (1 - k);
  return out;
}

export function bollinger(v, n = 20, k = 2) {
  const mid = sma(v, n);
  const sd = mid.map((m, i) => m === null ? null : Math.sqrt(v.slice(i - n + 1, i + 1).reduce((a, x) => a + (x - m) ** 2, 0) / n));
  return { mid, upper: mid.map((m, i) => m === null ? null : m + k * sd[i]), lower: mid.map((m, i) => m === null ? null : m - k * sd[i]) };
}

// Wilder's smoothing, the standard RSI definition.
export function rsi(v, n = 14) {
  const out = v.map(() => null);
  let gain = 0, loss = 0;
  for (let i = 1; i < v.length; i++) {
    const d = v[i] - v[i - 1], g = Math.max(d, 0), l = Math.max(-d, 0);
    if (i <= n) { gain += g / n; loss += l / n; } else { gain = (gain * (n - 1) + g) / n; loss = (loss * (n - 1) + l) / n; }
    if (i >= n) out[i] = loss === 0 ? (gain === 0 ? 50 : 100) : 100 - 100 / (1 + gain / loss);
  }
  return out;
}

export function macd(v, fast = 12, slow = 26, signal = 9) {
  const f = ema(v, fast), s = ema(v, slow);
  const line = v.map((_, i) => s[i] === null ? null : f[i] - s[i]);
  const sig = ema(line, signal);
  return { macd: line, signal: sig, hist: line.map((x, i) => sig[i] === null ? null : x - sig[i]) };
}
