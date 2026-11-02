import { sma, ema, bollinger, rsi, macd } from "./indicators.js";
import { PriceChart } from "./chart.js";

const $ = (id) => document.getElementById(id);
const symbol = document.body.dataset.symbol || new URLSearchParams(location.search).get("s") || "";
const inr = (x, d = 2) => "₹" + x.toLocaleString("en-IN", { minimumFractionDigits: d, maximumFractionDigits: d });
const getJSON = (url) => fetch(url).then((r) => (r.ok ? r.json() : null));

const [registry, research, bars, news] = await Promise.all([getJSON("data/registry.json"),
  getJSON(`data/research/${encodeURIComponent(symbol)}.json`), getJSON(`data/prices/${encodeURIComponent(symbol)}.json`), getJSON(`data/news/${encodeURIComponent(symbol)}.json`)]);
const row = registry.find((r) => r[0] === symbol);
if (!row) {
  $("name").textContent = "Company not found";
  throw new Error(`unknown symbol ${symbol}`);
}
const [, name, sector, subtype] = row;
document.title = `${name} (${symbol}) · Artha`;
$("name").textContent = name;
$("sub").textContent = `NSE: ${symbol} · ${sector} · ${subtype.replace(/_/g, " ").toLowerCase()}`;

// ---- Price header and chart ----
if (bars?.length > 1) {
  const [last, prev] = [bars.at(-1), bars.at(-2)], chg = last[4] / prev[4] - 1;
  $("price").innerHTML = `<b>${inr(last[4])}</b> <span class="${chg >= 0 ? "up" : "down"}">${chg >= 0 ? "+" : ""}${(chg * 100).toFixed(2)}%</span>
    <div class="sub">Close on ${new Date(last[0] * 1000).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" })}</div>`;
} else {
  $("chart").innerHTML = '<div class="empty">Price chart unavailable for this company.</div>';
  $("toolbar").hidden = true;
}

const tok = (n) => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
const color = { sma1: tok("--color-cool"), sma2: tok("--color-accent"), ema: tok("--color-ink-2"), bb: tok("--color-muted"), rsi: tok("--color-cool"), macd: tok("--color-cool"), signal: tok("--color-accent") };

function draw(chart) {
  const on = (k) => document.querySelector(`[data-ind=${k}]`).checked;
  const len = (k) => Math.max(2, Math.min(200, +document.querySelector(`[data-len=${k}]`).value || 20));
  const closes = bars.map((b) => b[4]), overlays = [], panes = [];
  if (on("sma1")) overlays.push({ label: `SMA ${len("sma1")}`, color: color.sma1, values: sma(closes, len("sma1")) });
  if (on("sma2")) overlays.push({ label: `SMA ${len("sma2")}`, color: color.sma2, values: sma(closes, len("sma2")) });
  if (on("ema")) overlays.push({ label: `EMA ${len("ema")}`, color: color.ema, values: ema(closes, len("ema")) });
  if (on("bb")) {
    const b = bollinger(closes);
    overlays.push({ color: color.bb, width: 1, values: b.upper }, { label: "BB", color: color.bb, width: 1, values: b.mid },
      { color: color.bb, width: 1, values: b.lower });
  }
  if (on("rsi")) panes.push({ label: "RSI 14", lines: [{ color: color.rsi, values: rsi(closes) }], levels: [70, 30], range: [0, 100] });
  if (on("macd")) {
    const m = macd(closes);
    panes.push({ label: "MACD 12 26 9", lines: [{ color: color.macd, values: m.macd }, { color: color.signal, values: m.signal }], hist: { values: m.hist } });
  }
  $("chart").style.height = `${(innerWidth < 640 ? 360 : 440) + panes.length * 136}px`;
  chart.set({ overlays, panes });
}

if (bars?.length > 1) {
  const chart = new PriceChart($("chart"), bars);
  $("toolbar").addEventListener("click", (e) => {
    const b = e.target.closest("button[data-range]");
    if (!b) return;
    document.querySelectorAll("[data-range]").forEach((x) => x.classList.toggle("on", x === b));
    chart.range(+b.dataset.range);
  });
  $("toolbar").addEventListener("change", () => draw(chart));
  chart.range(365);
  draw(chart);
}

// ---- Research view ----
let sections = research?.sections ?? [
  { name: "Overview", markdown: `## ${name}\n\n**Full research view coming soon.** ${name} is in Artha's registry as *${sector} · ${subtype.replace(/_/g, " ").toLowerCase()}*. Its statements, sector-specific ratios, valuation and research are being added business type by business type. Live today: banks and IT services.` },
  { name: "Observations", markdown: "## Observations\n\nPlain-English observations, each with its sector context, arrive with this company's full research view." },
];
// Official NSE announcements replace the curated IT "News" sheet as the tab; the curated text follows them as context.
const curated = sections.find((s) => s.name === "News");
sections = sections.filter((s) => s !== curated);
sections.splice(sections.findIndex((s) => s.name === "Observations") + 1, 0, { name: "News", news: true });

const CELL = { PASS: "good", OK: "good", OPEN: "bad", FAIL: "bad", PARTIAL: "warn" };
const NUM = /^[₹+\-−]?\(?[\d,.]+\)?\s?(%|x|cr|bps)?$/i;
const esc = (s) => s.replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);

const search = $("company-q"), results = $("company-results");
const closeSearch = () => { results.replaceChildren(); search.setAttribute("aria-expanded", "false"); };
search.addEventListener("input", () => {
  const q = search.value.trim().toLowerCase();
  const hits = q ? registry.filter((r) => [r[0], r[1], r[2], r[3].replace(/_/g, " ")].some((x) => x.toLowerCase().includes(q)))
    .sort((a, b) => b[4] - a[4] || a[1].localeCompare(b[1])).slice(0, 8) : [];
  results.innerHTML = hits.map(([s, name, sector]) => `<li><a href="/companies/${encodeURIComponent(s)}"><b>${esc(name)}</b><span class="meta">${esc(s)} · ${esc(sector)}</span></a></li>`).join("");
  search.setAttribute("aria-expanded", String(hits.length > 0));
});
search.addEventListener("keydown", (e) => {
  if (e.key === "Escape") closeSearch();
  if (e.key === "ArrowDown") { e.preventDefault(); results.querySelector("a")?.focus(); }
  if (e.key === "Enter" && results.querySelector("a")) results.querySelector("a").click();
});
results.addEventListener("keydown", (e) => { if (e.key === "Escape") { closeSearch(); search.focus(); } });
document.addEventListener("pointerdown", (e) => { if (!e.target.closest(".search--nav")) closeSearch(); });

function decorate(el) {
  el.querySelectorAll("h1").forEach(h => { const heading = document.createElement("h2"); heading.innerHTML = h.innerHTML; h.replaceWith(heading); });
  el.querySelectorAll("img").forEach(img => { img.loading = "lazy"; img.decoding = "async"; if (!img.hasAttribute("alt")) img.alt = ""; });
  el.querySelectorAll("table").forEach((t) => {
    const wrap = document.createElement("div");
    wrap.className = "table-wrap";
    t.replaceWith(wrap); wrap.appendChild(t);
    // Right-align a whole column, header included, when most of its cells are numbers.
    const body = [...(t.tBodies[0]?.rows ?? [])];
    for (let c = 1; c < t.rows[0].cells.length; c++) {
      const cells = body.map((r) => r.cells[c]).filter(Boolean);
      const vals = cells.map((td) => td.textContent.trim()).filter((v) => v && v !== "n/a");
      if (vals.length && vals.filter((v) => NUM.test(v)).length >= vals.length * 0.6)
        [t.rows[0].cells[c], ...cells].forEach((x) => x.classList.add("num"));
    }
  });
  el.querySelectorAll("td").forEach((td) => {
    const t = td.textContent.trim();
    const cls = CELL[t] || (/^Pro\b/.test(t) ? "good" : /^Con\b/.test(t) ? "bad" : "");
    if (cls) td.classList.add(cls);
  });
  el.querySelectorAll("a[href^=http]").forEach((a) => { a.target = "_blank"; a.rel = "noopener"; });
}

function panel(name) {
  const host = $("section");
  for (const child of host.children) child.hidden = true;
  let target = [...host.children].find(child => child.dataset.researchName === name);
  if (!target) { target = document.createElement("section"); target.dataset.researchName = name; host.appendChild(target); }
  target.hidden = false;
  return target;
}
function showNews(filter = "All") {
  const target = panel("News");
  const list = news ?? [], groups = ["All", ...new Set(list.map((n) => n.group))];
  const shown = list.filter((n) => filter === "All" || n.group === filter);
  const day = (d) => new Date(d.replace(" ", "T")).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });
  target.innerHTML = `<h2>News</h2>
    <p class="sub">Official announcements ${esc(name)} filed with NSE in the last 12 months. Routine filings such as ESOP allotments, lost share certificates and newspaper copies are left out.${list.some((n) => n.summary) ? " Each summary is written automatically from the filing itself; the link opens the original on NSE." : ""}</p>
    <div class="chips">${groups.map((g) => `<button data-g="${g}" class="${g === filter ? "on" : ""}">${g}</button>`).join("")}</div>
    ${shown.length ? `<ul class="news">${shown.map((n) => `<li>
      <div class="news-meta">${day(n.date)} · ${esc(n.category)}</div>
      <p>${esc(n.summary || n.text)}${/^https:\/\/nsearchives\.nseindia\.com\//.test(n.pdf) ? ` — <a href="${esc(n.pdf)}" target="_blank" rel="noopener">Read on NSE</a>` : ""}</p>
    </li>`).join("")}</ul>` : '<p class="empty">No material announcements in the last 12 months.</p>'}
    ${curated ? `<h2 class="later">Context and analysis</h2>${marked.parse(curated.markdown)}` : ""}`;
  target.querySelectorAll(".chips button").forEach((b) => b.addEventListener("click", () => showNews(b.dataset.g)));
  decorate(target);
}

function show(i) {
  document.querySelectorAll(".tabs button").forEach((b, j) => b.classList.toggle("on", i === j));
  const s = sections[i];
  if (s.news) return showNews();
  const target = panel(s.name);
  if (!target.dataset.serverRendered) target.innerHTML = marked.parse(s.title && !s.markdown.startsWith("#") ? `## ${s.title}\n\n${s.markdown}` : s.markdown);
  if (!target.dataset.decorated) { decorate(target); target.dataset.decorated = "true"; }
}

$("tabs").innerHTML = sections.map((s) => `<button>${s.name}</button>`).join("");
$("tabs").querySelectorAll("button").forEach((b, i) => b.addEventListener("click", () => show(i)));
show(0);
