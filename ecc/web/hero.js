// The home page's live chart: one company's official NSE closes, drawn as a single series, switchable and hoverable.
import { niceTicks } from "./chart.js";

const FEATURED = [["HDFCBANK", "HDFC Bank"], ["TATASTEEL", "Tata Steel"], ["HINDZINC", "Hindustan Zinc"], ["BSOFT", "Birlasoft"], ["NMDC", "NMDC"]];
const W = 600, H = 240, RIGHT = 52, TOP = 14, BOTTOM = 18;
const inr = (x) => "₹" + x.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const day = (t) => new Date(t * 1000).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });
function svgEl(tag, attrs) {
  const el = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v);
  return el;
}

const motion = () => !matchMedia("(prefers-reduced-motion: reduce)").matches;

// Count a number up to its value (about 0.8 s); jumps straight there when motion is reduced.
export function countTo(el, value, fmt, ms = 800) {
  if (!motion() || !ms) { el.textContent = fmt(value); el.dataset.v = value; return; }
  const from = Number(el.dataset.v ?? 0), start = performance.now();
  el.dataset.v = value;
  const step = (now) => {
    const k = Math.min((now - start) / ms, 1), e = 1 - (1 - k) ** 3;
    el.textContent = fmt(from + (value - from) * e);
    if (k < 1) requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}

// Map closes to SVG points inside the plot area; exported for the tests.
export function points(values, lo, hi, width = W - RIGHT, height = H - TOP - BOTTOM) {
  const span = hi - lo || 1;
  return values.map((v, i) => [values.length > 1 ? (i / (values.length - 1)) * width : 0, TOP + (hi - v) / span * height]);
}

export function liveChart(root) {
  const sw = root.querySelector("#live-switch"), box = root.querySelector("#live-chart");
  const cache = {};
  let current = 0, timer = null, paused = !motion(), hovered = false;
  sw.innerHTML = FEATURED.map(([s, label], i) => `<button type="button" data-s="${s}" aria-pressed="${i === 0}">${label}</button>`).join("") +
    `<button type="button" class="play" aria-pressed="${paused}">${paused ? "Play" : "Pause"}</button>`;
  const play = sw.querySelector(".play");
  // Autoplay: move to the next company every --cycle seconds unless paused or hovered.
  const schedule = () => { clearTimeout(timer); if (!paused && !hovered) timer = setTimeout(() => select((current + 1) % FEATURED.length), 6000); };
  const select = (i) => {
    current = i;
    sw.querySelectorAll("button[data-s]").forEach((x, j) => x.setAttribute("aria-pressed", String(j === i)));
    show(...FEATURED[i]);
    schedule();
  };
  sw.addEventListener("click", (e) => {
    const b = e.target.closest("button[data-s]");
    if (b) select(FEATURED.findIndex(([s]) => s === b.dataset.s));
  });
  play.addEventListener("click", () => {
    paused = !paused;
    play.textContent = paused ? "Play" : "Pause";
    play.setAttribute("aria-pressed", String(paused));
    sw.classList.toggle("paused", paused);
    schedule();
  });
  sw.classList.toggle("paused", paused);
  root.addEventListener("pointerenter", () => { hovered = true; sw.classList.add("paused"); clearTimeout(timer); });
  root.addEventListener("pointerleave", () => { hovered = false; sw.classList.toggle("paused", paused); schedule(); });

  async function show(symbol, label) {
    const bars = cache[symbol] ??= await fetch(`data/prices/${symbol}.json`).then((r) => r.json());
    const closes = bars.map((b) => b[4]), max = Math.max(...closes), min = Math.min(...closes);
    const pad = (max - min) * 0.08, lo = min - pad, hi = max + pad;
    const pts = points(closes, lo, hi);
    const line = pts.map(([x, y], i) => `${i ? "L" : "M"}${x.toFixed(1)},${y.toFixed(1)}`).join("");
    const svg = svgEl("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": `${label} closing price, ${day(bars[0][0])} to ${day(bars.at(-1)[0])}` });
    for (const t of niceTicks(lo, hi, 4)) {
      const y = TOP + (hi - t) / (hi - lo) * (H - TOP - BOTTOM);
      svg.append(svgEl("line", { class: "grid", x1: 0, x2: W - RIGHT, y1: y, y2: y }));
      const tx = svgEl("text", { x: W - RIGHT + 6, y: y + 4 });
      tx.textContent = t.toLocaleString("en-IN");
      svg.append(tx);
    }
    svg.append(svgEl("path", { class: "area", d: `${line}L${W - RIGHT},${H - BOTTOM}L0,${H - BOTTOM}Z` }));
    svg.append(svgEl("path", { class: "series", d: line, pathLength: 1 }));
    for (const [v, above] of [[max, true], [min, false]]) {  // label the two turning points
      const [x, y] = pts[closes.indexOf(v)];
      const tx = svgEl("text", { class: "turn", x: Math.min(Math.max(x, 36), W - RIGHT - 36), y: above ? y - 7 : y + 15, "text-anchor": "middle" });
      tx.textContent = inr(v);
      svg.append(tx);
    }
    const cross = svgEl("line", { class: "cross", y1: TOP, y2: H - BOTTOM, x1: 0, x2: 0 });
    const dot = svgEl("circle", { class: "dot", r: 4, cx: 0, cy: 0 });
    svg.append(cross, dot);
    box.replaceChildren(svg);
    if (motion()) svg.classList.add("draw");

    const name = root.querySelector("#live-name");
    name.textContent = label;
    name.href = `/companies/${encodeURIComponent(symbol)}`;
    const last = bars.at(-1), year = bars.filter((b) => b[0] >= last[0] - 365 * 86400), chg = last[4] / year[0][4] - 1;
    const readout = (i) => {
      countTo(root.querySelector("#live-close"), bars[i][4], inr, i === bars.length - 1 ? 800 : 0);
      root.querySelector("#live-readout").innerHTML = `<span>Close, ${day(bars[i][0])}<b>${inr(bars[i][4])}</b></span>` +
        `<span>1 year<b class="${chg >= 0 ? "up" : "down"}">${chg >= 0 ? "+" : ""}${(chg * 100).toFixed(1)}%</b></span>` +
        `<span>52-week range<b>${inr(Math.min(...year.map((b) => b[3])))} – ${inr(Math.max(...year.map((b) => b[2])))}</b></span>`;
    };
    readout(bars.length - 1);
    svg.addEventListener("pointermove", (e) => {
      const r = svg.getBoundingClientRect(), x = (e.clientX - r.left) / r.width * W;
      const i = Math.round(Math.min(Math.max(x / (W - RIGHT), 0), 1) * (bars.length - 1));
      cross.setAttribute("x1", pts[i][0]); cross.setAttribute("x2", pts[i][0]);
      dot.setAttribute("cx", pts[i][0]); dot.setAttribute("cy", pts[i][1]);
      box.classList.add("hover");
      readout(i);
    });
    svg.addEventListener("pointerleave", () => { box.classList.remove("hover"); readout(bars.length - 1); });
  }
  select(0);
}
