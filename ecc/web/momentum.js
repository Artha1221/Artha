// Preview adaptation of ecc/web/chart.js. Keep the readout outside the plot at every width.

// Colours and the face come from the page's tokens, read when a chart is made.
const C = {};
const theme = () => {
  const css = (n) => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
  Object.assign(C, { up: css("--color-ok"), down: css("--color-bad"), upVol: css("--color-ok-soft"), downVol: css("--color-bad-soft"),
    grid: css("--chart-grid"), axis: css("--color-muted"), cross: css("--color-rule-2"), label: css("--color-ink"), labelInk: css("--color-paper"),
    sep: css("--color-rule"), font: css("--font-body") });
};
const AXIS_W = 64, TIME_H = 24, PANE_H = 130, GAP = 6;
const day = (t) => new Date(t * 1000);
const fmtDay = (t) => day(t).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });

// Round tick values ("nice numbers") so the price axis reads 640, 660, 680 rather than 643.7, 661.2…
export function niceTicks(min, max, count = 5) {
  const raw = (max - min) / count, mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).reduce((a, s) => (Math.abs(s - raw) < Math.abs(a - raw) ? s : a));
  const out = [];
  for (let v = Math.ceil(min / step) * step; v <= max + step * 1e-9; v += step) out.push(+v.toFixed(10));
  return out;
}

export class PriceChart {
  constructor(el, bars, { zoom = true } = {}) {
    theme();
    Object.assign(this, { el, bars, zoom, overlays: [], panes: [], mouse: null, from: 0, to: bars.length });
    this.canvas = Object.assign(document.createElement("canvas"), { style: "display:block;touch-action:pan-y;cursor:crosshair" });
    this.legend = document.createElement('div');
    this.legend.className = 'momentum-legend';
    el.before(this.legend);
    el.appendChild(this.canvas);
    new ResizeObserver(() => this.draw()).observe(el);
    this.listen();
  }

  // overlays: [{label, color, values}] on the price pane; panes: [{label, lines:[{color, values}], hist, levels, range}]
  set({ overlays = [], panes = [] }) {
    Object.assign(this, { overlays, panes });
    this.draw();
  }

  refreshTheme() {
    theme();
    this.draw();
  }

  range(days) {
    const end = this.bars.at(-1)[0];
    this.from = days ? Math.max(0, this.bars.findIndex((b) => b[0] >= end - days * 86400)) : 0;
    this.to = this.bars.length;
    this.draw();
  }

  listen() {
    const cv = this.canvas;
    let drag = null;
    const idx = (x) => this.from + x / this.barW;
    cv.addEventListener("pointerdown", (e) => { drag = { x: e.offsetX, from: this.from, to: this.to }; cv.setPointerCapture(e.pointerId); });
    cv.addEventListener("pointerup", () => { drag = null; });
    cv.addEventListener("pointerleave", () => { this.mouse = null; this.draw(); });
    cv.addEventListener("pointermove", (e) => {
      this.mouse = { x: e.offsetX, y: e.offsetY };
      if (drag) {
        const shift = (drag.x - e.offsetX) / this.barW, n = drag.to - drag.from;
        this.from = Math.min(Math.max(drag.from + shift, -n * 0.2), this.bars.length - 10);
        this.to = this.from + n;
      }
      this.draw();
    });
    if (this.zoom) cv.addEventListener("wheel", (e) => {
      e.preventDefault();
      const n = this.to - this.from, anchor = idx(e.offsetX), k = e.deltaY > 0 ? 1.1 : 1 / 1.1;
      const m = Math.min(Math.max(n * k, 20), this.bars.length * 1.2);
      this.from = anchor - (anchor - this.from) * (m / n);
      this.to = this.from + m;
      this.draw();
    }, { passive: false });
  }

  draw() {
    if (this.frame) return;
    this.frame = requestAnimationFrame(() => { this.frame = null; this.paint(); });
  }

  paint() {
    const { canvas: cv, bars } = this, dpr = devicePixelRatio || 1;
    const W = this.el.clientWidth, H = this.el.clientHeight;
    if (W <= AXIS_W || !H) return;
    cv.width = W * dpr; cv.height = H * dpr; cv.style.width = W + "px"; cv.style.height = H + "px";
    const g = cv.getContext("2d");
    g.setTransform(dpr, 0, 0, dpr, 0, 0);
    g.font = `12px ${C.font}`;
    g.clearRect(0, 0, W, H);
    const plotW = W - AXIS_W, n = this.to - this.from;
    this.barW = plotW / n;
    const x = (i) => (i - this.from + 0.5) * this.barW;
    const lo = Math.max(0, Math.floor(this.from)), hi = Math.min(bars.length, Math.ceil(this.to));
    const mainH = H - TIME_H - this.panes.length * (PANE_H + GAP);
    const areas = [{ top: 0, h: mainH }, ...this.panes.map((_, k) => ({ top: mainH + GAP + 22 + k * (PANE_H + GAP), h: PANE_H - 22 }))];

    // Price pane scale covers visible candles and overlays.
    let pMin = Infinity, pMax = -Infinity, vMax = 0;
    for (let i = lo; i < hi; i++) {
      pMin = Math.min(pMin, bars[i][3]); pMax = Math.max(pMax, bars[i][2]); vMax = Math.max(vMax, bars[i][5]);
      for (const o of this.overlays) if (o.values[i] != null) { pMin = Math.min(pMin, o.values[i]); pMax = Math.max(pMax, o.values[i]); }
    }
    const pad = (pMax - pMin) * 0.08 || 1;
    const scales = [{ min: pMin - pad, max: pMax + pad }];
    for (const p of this.panes) {
      let a = Infinity, b = -Infinity;
      for (let i = lo; i < hi; i++) for (const s of [...p.lines, ...(p.hist ? [p.hist] : [])]) {
        const v = s.values[i]; if (v != null) { a = Math.min(a, v); b = Math.max(b, v); }
      }
      const r = p.range ?? (Number.isFinite(a) ? [Math.min(0, a), Math.max(0, b)] : [-1, 1]);
      const pd = (r[1] - r[0]) * 0.1 || 1;
      scales.push(p.range ? { min: r[0], max: r[1] } : { min: r[0] - pd, max: r[1] + pd });
    }
    const y = (k, v) => areas[k].top + (scales[k].max - v) / (scales[k].max - scales[k].min) * areas[k].h;

    // Grid, axis labels and pane separators.
    g.textBaseline = "middle";
    areas.forEach((a, k) => {
      for (const t of niceTicks(scales[k].min, scales[k].max, k ? 3 : 6)) {
        const yy = Math.round(y(k, t)) + 0.5;
        if (yy < a.top + 6 || yy > a.top + a.h - 6) continue;
        g.strokeStyle = C.grid; g.beginPath(); g.moveTo(0, yy); g.lineTo(plotW, yy); g.stroke();
        g.fillStyle = C.axis; g.fillText(t.toLocaleString("en-IN"), plotW + 6, yy);
      }
      if (k) { g.strokeStyle = C.sep; g.beginPath(); g.moveTo(0, a.top - 22 - GAP / 2); g.lineTo(W, a.top - 22 - GAP / 2); g.stroke(); }
    });
    g.textBaseline = "alphabetic";
    let lastLabel = -Infinity;
    for (let i = Math.max(lo, 1); i < hi; i++) {
      const a = day(bars[i - 1][0]), b = day(bars[i][0]);
      if (a.getUTCMonth() === b.getUTCMonth()) continue;
      const xx = x(i);
      if (xx - lastLabel < 48) continue;
      lastLabel = xx;
      g.strokeStyle = C.grid; g.beginPath(); g.moveTo(xx, 0); g.lineTo(xx, H - TIME_H); g.stroke();
      g.fillStyle = C.axis;
      g.fillText(b.getUTCMonth() ? b.toLocaleDateString("en-IN", { month: "short", timeZone: "UTC" }) : String(b.getUTCFullYear()), Math.max(0, xx - 10), H - 8);
    }

    // Volume (bottom fifth of the price pane), then candles.
    g.save(); g.beginPath(); g.rect(0, 0, plotW, H); g.clip();
    const bw = Math.max(1, this.barW * 0.7);
    for (let i = lo; i < hi; i++) {
      const [, o, h, l, c, v] = bars[i], xx = x(i), up = c >= o;
      const vh = vMax ? v / vMax * mainH * 0.18 : 0;
      g.fillStyle = up ? C.upVol : C.downVol; g.fillRect(xx - bw / 2, mainH - vh, bw, vh);
      g.strokeStyle = g.fillStyle = up ? C.up : C.down;
      g.beginPath(); g.moveTo(Math.round(xx) + 0.5, y(0, h)); g.lineTo(Math.round(xx) + 0.5, y(0, l)); g.stroke();
      const top = y(0, Math.max(o, c)), bot = y(0, Math.min(o, c));
      g.fillRect(xx - bw / 2, top, bw, Math.max(1, bot - top));
    }
    const line = (k, values, color, width = 1.5) => {
      g.strokeStyle = color; g.lineWidth = width; g.beginPath();
      let started = false;
      for (let i = lo; i < hi; i++) {
        if (values[i] == null) { started = false; continue; }
        started ? g.lineTo(x(i), y(k, values[i])) : g.moveTo(x(i), y(k, values[i]));
        started = true;
      }
      g.stroke(); g.lineWidth = 1;
    };
    this.overlays.forEach((o) => line(0, o.values, o.color, o.width));
    this.panes.forEach((p, j) => {
      const k = j + 1;
      for (const lv of p.levels ?? []) {
        g.setLineDash([4, 4]); g.strokeStyle = C.cross; g.beginPath(); g.moveTo(0, y(k, lv)); g.lineTo(plotW, y(k, lv)); g.stroke(); g.setLineDash([]);
      }
      if (p.hist) for (let i = lo; i < hi; i++) {
        const v = p.hist.values[i]; if (v == null) continue;
        g.fillStyle = v >= 0 ? C.upVol : C.downVol; g.fillRect(x(i) - bw / 2, Math.min(y(k, 0), y(k, v)), bw, Math.abs(y(k, v) - y(k, 0)));
      }
      p.lines.forEach((s) => line(k, s.values, s.color));
    });
    g.restore();

    // Crosshair, axis readouts and legend.
    const m = this.mouse;
    const i = m ? Math.min(hi - 1, Math.max(lo, Math.floor(this.from + m.x / this.barW))) : hi - 1;
    if (m && m.x < plotW) {
      g.strokeStyle = C.cross; g.setLineDash([3, 3]);
      g.beginPath(); g.moveTo(x(i), 0); g.lineTo(x(i), H - TIME_H); g.moveTo(0, m.y); g.lineTo(plotW, m.y); g.stroke(); g.setLineDash([]);
      const k = areas.findIndex((a) => m.y >= a.top && m.y <= a.top + a.h);
      if (k >= 0) {
        const v = scales[k].max - (m.y - areas[k].top) / areas[k].h * (scales[k].max - scales[k].min);
        g.fillStyle = C.label; g.fillRect(plotW, m.y - 9, AXIS_W, 18);
        g.fillStyle = C.labelInk; g.fillText(v.toLocaleString("en-IN", { maximumFractionDigits: 2 }), plotW + 6, m.y + 4);
      }
      const label = fmtDay(bars[i][0]), lw = g.measureText(label).width + 12;
      const left = Math.max(0, Math.min(plotW - lw, x(i) - lw / 2));
      g.fillStyle = C.label; g.fillRect(left, H - TIME_H, lw, TIME_H);
      g.fillStyle = C.labelInk; g.fillText(label, left + 6, H - 8);
    }
    const [, o, h, l, c, v] = bars[i];
    const priceInk = c >= o ? C.up : C.down;
    const parts = [[fmtDay(bars[i][0]), C.label],
      ...[o,h,l,c].map((value,k)=>['OHLC'[k]+' '+value.toLocaleString('en-IN',{maximumFractionDigits:2}),priceInk]),
      ['Vol '+v.toLocaleString('en-IN'),C.axis],
      ...this.overlays.filter(ov=>ov.label).map(ov=>[ov.label+' '+(ov.values[i]?.toFixed(2) ?? '–'),ov.color])];
    if (this.legend.childElementCount !== parts.length) {
      this.legend.replaceChildren(...parts.map(()=>document.createElement('span')));
    }
    parts.forEach(([label,color],index)=>{
      const el = this.legend.children[index];
      if (el.textContent !== label) el.textContent = label;
      el.style.color = color;
    });
    this.panes.forEach((p, j) => {
      g.fillStyle = C.axis;
      g.fillText(`${p.label}  ${p.lines.map((s) => s.values[i]?.toFixed(2) ?? "–").join("  ")}`, 8, areas[j + 1].top - 6);
    });
  }
}
