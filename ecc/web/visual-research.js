/* Graphical summaries of the saved research. Original definitions remain in each source. */
const esc = value => String(value ?? '').replace(/[&<>"']/g, char => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[char]));
const fmt = value => Number(value).toLocaleString('en-IN', {maximumFractionDigits:2});
const money = value => `₹${fmt(value)}`;
const plain = value => String(value ?? '').replace(/\[([^\]]+)\]\([^)]+\)/g, '$1').replace(/[*_`]/g, '').trim();
const finite = value => typeof value === 'number' && Number.isFinite(value);
function numeric(value) {
  if (typeof value === 'number') return Number.isFinite(value) ? value : null;
  const text = String(value ?? '').trim().replace(/,/g, '').replace(/−/g, '-');
  return /^[+-]?(?:\d+(?:\.\d*)?|\.\d+)%?$/.test(text) ? Number(text.replace(/%$/, '')) : null;
}
function periodLabel(period) {
  if (!/^\d{4}-\d{2}$/.test(period)) return period;
  return `${period.endsWith('-12') ? 'CY' : 'FY'}${period.slice(2, 4)}`;
}
function periodDate(period) {
  if (!/^\d{4}-\d{2}$/.test(period)) return period;
  const [year, month] = period.split('-');
  return `${new Date(Date.UTC(Number(year), Number(month) - 1)).toLocaleDateString('en-GB', {month:'short', year:'numeric', timeZone:'UTC'})}`;
}
function section(c, name) { return (c.sections || []).find(item => item.name === name); }
function parseTables(markdown) {
  const result = []; let rows = [];
  for (const line of (String(markdown || '') + '\n').split('\n')) {
    if (line.trim().startsWith('|')) {
      const cells = line.trim().replace(/^\|/, '').replace(/\|$/, '').split('|').map(cell => cell.trim());
      if (!cells.every(cell => /^[:\-\s]+$/.test(cell || '-'))) rows.push(cells);
    } else if (rows.length) { result.push(rows); rows = []; }
  }
  return result;
}
export function metricValue(c, period, aliases) {
  const values = {...(c.annual?.[period] || {}), ...(c.ratios?.[period] || {})};
  for (const alias of aliases) {
    const key = Object.keys(values).find(key => key === alias || key.startsWith(`${alias} (`));
    if (key !== undefined) return {raw:String(values[key]), value:numeric(values[key]), key};
  }
  return {raw:'—', value:null, key:null};
}
export function monetaryUnit(c, aliases) {
  const statements = (c.sections || []).filter(item => ['Annual', 'Cash flow'].includes(item.name));
  for (const item of statements) for (const table of parseTables(item.markdown)) {
    if (!table.some(row => aliases.includes(plain(row[0])))) continue;
    const unit = table[0]?.[0]?.match(/(?:₹|INR|Rs\.?)\s*(?:crore|million|billion|lakh|cr\.?)/i);
    if (unit) return unit[0];
  }
  return null;
}
export function definitions(c) {
  const primary = c.financialMetrics?.[0];
  const revenue = primary ? {key:'revenue', label:primary[0], aliases:primary[1]} : c.family === 'Banks' ?
    {key:'revenue', label:'Net interest income', aliases:['Net interest income']} : {key:'revenue', label:'Revenue', aliases:['Sales','Revenue','Revenue from operations']};
  return [revenue, {key:'profit', label:'Net profit', aliases:['Net Profit','Net profit','Profit after tax','PAT']},
    {key:'cash', label:'Operating cash flow', aliases:['Cash from Operating Activity','Cash from operations','Operating cash flow']}]
    .map(metric => ({...metric, unit:monetaryUnit(c, metric.aliases)}));
}
function tableHTML(headers, rows, caption) {
  return `<div class="vr-table-wrap" tabindex="0" role="region" aria-label="${esc(caption)}"><table><caption>${esc(caption)}</caption><thead><tr>${headers.map(header => `<th scope="col">${esc(header)}</th>`).join('')}</tr></thead><tbody>${rows.map(row => `<tr>${row.map((cell, i) => `<${i ? 'td' : 'th scope="row"'}>${esc(cell)}</${i ? 'td' : 'th'}>`).join('')}</tr>`).join('')}</tbody></table></div>`;
}
const colors = {revenue:'var(--vr-revenue,#4d69e8)', profit:'var(--vr-profit,#27a99b)', cash:'var(--vr-cash,#be8e4e)'};
function legend(metrics) { return `<div class="vr-legend">${metrics.map(metric => `<span><i class="vr-swatch" style="background:${colors[metric.key] || colors.revenue}" aria-hidden="true"></i>${esc(metric.label)}</span>`).join('')}</div>`; }
export function groupedChart(periods, series, label, unit, compact = false) {
  const width = compact ? 360 : 660, height = compact ? 250 : 256, left = compact ? 62 : 61, right = 15, top = 24, bottom = 47;
  const axisFont = compact ? 14 : 11;
  const points = series.flatMap(item => item.values).filter(value => finite(value));
  if (!points.length) return '<div class="vr-empty">No comparable numerical series is captured.</div>';
  const min = Math.min(0, ...points), max = Math.max(0, ...points);
  const rawStep=(max-min)/4||1, magnitude=10**Math.floor(Math.log10(rawStep));
  const step=[1,2,2.5,5,10].map(n=>n*magnitude).find(n=>n>=rawStep)||10*magnitude;
  const low=min<0?Math.floor(min/step)*step:0, high=max>0?Math.ceil(max/step)*step:(min<0?0:step);
  const y = value => top + (high - value) / (high - low) * (height - top - bottom);
  const baseline = y(0), slot = (width - left - right) / Math.max(periods.length, 1);
  const barWidth = Math.min(36, slot * .68 / series.length);
  let shapes = '';
  for (let i = 0; i <= Math.round((high-low)/step); i++) {
    const value = low + step * i, position = y(value);
    const tick = Math.abs(value) >= 1000 ? `${Number((value / 1000).toFixed(1))}k` : Number(value.toFixed(1)).toLocaleString('en-IN');
    shapes += `<line class="vr-gridline" x1="${left}" y1="${position}" x2="${width-right}" y2="${position}" stroke="currentColor" opacity=".1"/><text class="vr-axis" x="${left-9}" y="${position+4}" text-anchor="end" fill="currentColor" font-size="${axisFont}">${esc(tick)}</text>`;
  }
  shapes += `<line class="vr-axis" x1="${left}" y1="${baseline}" x2="${width-right}" y2="${baseline}" stroke="currentColor" opacity=".4"/>`;
  periods.forEach((period, i) => {
    const centre = left + slot * (i + .5);
    series.forEach((item, j) => {
      const value = item.values[i], x = centre - series.length * barWidth / 2 + j * barWidth;
      if (finite(value)) {
        const position = y(value), h = Math.abs(position-baseline);
        shapes += `<rect class="vr-bar vr-series-${item.key}" x="${x+1}" y="${Math.min(position,baseline)}" width="${Math.max(2,barWidth-3)}" height="${Math.max(.8,h)}" rx="3" fill="${colors[item.key] || colors.revenue}"><title>${esc(`${period}: ${item.label} ${item.raw?.[i] ?? fmt(value)} ${unit}`)}</title></rect>`;
      } else shapes += `<text x="${x+barWidth/2}" y="${baseline-8}" text-anchor="middle" fill="currentColor" font-size="11">—<title>${esc(`${period}: ${item.label} not captured`)}</title></text>`;
    });
    shapes += `<text class="vr-axis" x="${centre}" y="${height-22}" text-anchor="middle" fill="currentColor" font-size="${axisFont}">${esc(periodLabel(period))}</text>`;
  });
  const description = series.map(item => `${item.label}: ${periods.map((period, i) => `${periodLabel(period)} ${item.raw?.[i] ?? (finite(item.values[i]) ? fmt(item.values[i]) : 'not captured')}`).join(', ')}`).join('; ');
  const svg = `<svg class="vr-chart ${compact?'vr-chart--compact':'vr-chart--desktop'}" viewBox="0 0 ${width} ${height}" role="img" aria-label="${esc(`${label}. ${unit}. ${description}`)}" preserveAspectRatio="xMidYMid meet">${shapes}</svg>`;
  return svg + (compact ? '' : groupedChart(periods, series, label, unit, true));
}
function annualContent(c, selected = 'both') {
  const all = definitions(c), chosen = selected === 'both' ? all.slice(0, 2) : all.filter(item => item.key === selected);
  const periods = Object.keys(c.annual || {}).sort().slice(-6);
  if (!periods.length) return '<div class="vr-empty">Complete annual financials are not captured.</div>';
  const present = chosen.filter(metric => periods.some(period => finite(metricValue(c, period, metric.aliases).value)));
  const units = [...new Set(present.map(metric => metric.unit).filter(Boolean))];
  if (!present.length) return '<div class="vr-empty">This annual measure is not captured.</div>';
  // A shared axis is valid only when all measures have an explicit, identical unit.
  const sameUnit = units.length === 1 && present.every(metric => metric.unit === units[0]);
  const series = present.map(metric => ({...metric, values:periods.map(period => metricValue(c, period, metric.aliases).value), raw:periods.map(period => metricValue(c, period, metric.aliases).raw)}));
  const rows = periods.map(period => [periodDate(period), ...present.map(metric => metricValue(c, period, metric.aliases).raw)]);
  return `${legend(present)}${sameUnit ? groupedChart(periods, series, 'Complete annual results', units[0]) : '<p class="vr-empty">Read the original units in the data table.</p>'}<p class="vr-note">${esc(sameUnit ? units[0] : 'Units follow each source')} · ${esc(c.basis || 'See filing')} · complete annual periods</p><details class="vr-details"><summary>Exact annual values & dates</summary>${tableHTML(['Year ended', ...present.map(metric => `${metric.label}${metric.unit ? ` (${metric.unit})` : ''}`)], rows, 'Saved annual financial results')}<p class="vr-note">A dash marks an uncaptured value. Original accounting definitions and notes remain in Financial statements.</p></details>`;
}
function annualCard(c) {
  const defs = definitions(c);
  return `<article class="vr-card vr-card--wide" data-vr-annual><header class="vr-card-head"><div><span class="vr-eyebrow">Historical financials</span><h3 class="vr-title">The earnings picture</h3></div><a class="vr-source" href="#Annual">Statements ↗</a></header><div class="vr-controls vr-tabs" role="group" aria-label="Annual financial measure"><button type="button" class="vr-pill" data-vr-measure="both" aria-pressed="true">${esc(defs[0].label)} & profit</button>${defs.map(metric => `<button type="button" class="vr-pill" data-vr-measure="${metric.key}" aria-pressed="false">${esc(metric.label)}</button>`).join('')}</div><div data-vr-annual-content>${annualContent(c)}</div></article>`;
}
function cashCard(c) {
  const defs = definitions(c), profit = defs[1], cash = defs[2];
  const periods = Object.keys(c.annual || {}).sort().filter(period => finite(metricValue(c,period,profit.aliases).value) && finite(metricValue(c,period,cash.aliases).value));
  const latest = periods.at(-1), period = periods.filter(period => metricValue(c,period,profit.aliases).value > 0).at(-1) || latest;
  const head = '<header class="vr-card-head"><div><span class="vr-eyebrow">Cash generation</span><h3 class="vr-title">Profit into cash</h3></div><a class="vr-source" href="#Cash%20flow">Cash flow ↗</a></header>';
  if (!period) return `<article class="vr-card">${head}<div class="vr-empty">A matching annual profit and operating cash flow pair is not captured.</div></article>`;
  const pv = metricValue(c,period,profit.aliases), cv = metricValue(c,period,cash.aliases);
  const sameUnit = profit.unit && profit.unit === cash.unit;
  const ratio = pv.value > 0 && sameUnit ? cv.value / pv.value : null;
  const earlier = period !== latest ? `<p class="vr-note">Latest matching ${esc(periodLabel(latest))} profit: ${esc(metricValue(c,latest,profit.aliases).raw)} ${esc(profit.unit || '')}. Ratio shown for the latest positive-profit year.</p>` : '';
  return `<article class="vr-card">${head}<div class="vr-stat"><span class="vr-value ${ratio !== null && ratio < 0 ? 'vr-negative' : ''}">${ratio === null ? '—' : `${fmt(ratio)}×`}</span><span class="vr-label">Operating cash / positive net profit · ${esc(periodLabel(period))}</span></div>${sameUnit ? groupedChart([period], [{...profit, values:[pv.value],raw:[pv.raw]}, {...cash,values:[cv.value],raw:[cv.raw]}], 'Profit and operating cash flow', profit.unit) : ''}${legend([profit,cash])}<div class="vr-cash-values"><span>Net profit <b>${esc(pv.raw)}</b></span><span>Operating cash <b class="${cv.value<0?'vr-negative':''}">${esc(cv.raw)}</b></span></div><p class="vr-note">${esc(profit.unit || 'Source units')} · year ended ${esc(periodDate(period))} · ${esc(c.basis || 'See filing')}</p>${pv.value <= 0 ? '<p class="vr-note">Cash conversion ratio is unavailable when net profit is not positive.</p>' : ''}${earlier}<details class="vr-details"><summary>Definitions & exact values</summary>${tableHTML(['Year ended',`Net profit (${profit.unit || 'source units'})`,`Operating cash flow (${cash.unit || 'source units'})`], [[periodDate(period),pv.raw,cv.raw]], 'Cash conversion inputs')}<p class="vr-note">Operating cash flow is before investing and financing flows. It is not free cash flow.</p></details></article>`;
}
export function forecastGroups(c) {
  const forecast = section(c, 'Forecast');
  if (!forecast) return [];
  const blocks = forecast.markdown.split(/(?=^### )/m), groups = [];
  for (const block of blocks) {
    const heading = block.match(/^###\s+(.+)$/m)?.[1];
    const table = parseTables(block).find(table => /^Metric$/i.test(plain(table[0]?.[0])) && table[0].length > 1);
    if (!table || !heading) continue;
    const parts = plain(heading).split(' · '), link = block.match(/\[Open original source\]\((https?:\/\/[^)]+)\)/);
    groups.push({heading:plain(heading), kind:parts[0],publisher:parts.slice(1,-1).join(' · '),date:parts.at(-1),url:link?.[1],table,block});
  }
  return groups;
}
function forecastMetric(group, metricIndex) {
  const row = group.table[metricIndex+1];
  if (!row) return '<p class="vr-empty">No source metric is captured.</p>';
  const metric = plain(row[0]), match = metric.match(/^(.*?)\s*\(([^()]*)\)\s*$/), unit = match?.[2] || '', label = match?.[1] || metric;
  const periods = group.table[0].slice(1), raw = periods.map((_,i) => plain(row[i+1] || '—')), values = raw.map(numeric);
  const chart = values.some(finite) && values.every(finite) && unit ? groupedChart(periods, [{key:'revenue',label,values,raw}], `${group.kind}: ${label}`, unit) : '';
  return `<div class="vr-forecast-metric"><span class="vr-label">${esc(metric)}</span><div class="vr-forecast-values">${periods.map((period,i) => `<div><span class="vr-value">${esc(raw[i])}</span><span class="vr-label">${esc(period)}</span></div>`).join('')}</div>${chart}</div>`;
}
export function forecastBody(c, groupIndex = 0, metricIndex = 0) {
  const groups = forecastGroups(c), group = groups[groupIndex];
  if (!group) return '<div class="vr-empty"><strong>Forecast unavailable</strong><p>No verified company-specific future figures are captured.</p></div><a class="vr-source" href="#Forecast">Review forecast coverage ↗</a>';
  const notes = group.block.split('\n').filter(line => line.trim() && !line.trim().startsWith('|') && !line.startsWith('###') && !/^Only the periods|^The separately labelled/.test(line)).map(plain);
  const caution = notes.filter(note => /Organon|acquisition|pro forma|merger|not.*organic|organic.growth|standalone.*history|different.*scope|not.*blend/i.test(note));
  return `<p class="vr-source-note"><span class="vr-badge">${esc(group.kind)}</span> ${esc(group.publisher)} · ${esc(group.date)}</p>${groups.length>1 ? `<label class="vr-select-label">Published source<select data-vr-forecast-source>${groups.map((item,i)=>`<option value="${i}" ${i===groupIndex?'selected':''}>${esc(item.heading)}</option>`).join('')}</select></label>`:''}<div class="vr-controls vr-tabs" role="group" aria-label="Published forecast metric">${group.table.slice(1).map((row,i)=>`<button type="button" class="vr-pill" data-vr-forecast-metric="${i}" aria-pressed="${i===metricIndex}">${esc(plain(row[0]).replace(/\s*\([^)]*\)\s*$/, ''))}</button>`).join('')}</div>${forecastMetric(group,metricIndex)}${caution.length?`<p class="vr-note vr-warning">${caution.map(esc).join(' ')}</p>`:''}<p class="vr-note">${/guidance/i.test(group.kind) ? 'Issuer guidance · disclosed scope and period' : 'E = publisher estimate · dated source basis'}</p>${group.url?`<a class="vr-source" href="${esc(group.url)}" target="_blank" rel="noopener noreferrer">Original source ↗</a>`:''}<details class="vr-details"><summary>All source values, basis & notes</summary>${tableHTML(group.table[0].map(plain),group.table.slice(1).map(row=>row.map(plain)),group.heading)}${notes.map(note=>`<p class="vr-note">${esc(note)}</p>`).join('')}</details>`;
}
function forecastCard(c) { return `<article class="vr-card vr-forecast" data-vr-forecast><header class="vr-card-head"><div><span class="vr-eyebrow">Published forward view</span><h3 class="vr-title">What the source expects</h3></div><a class="vr-source" href="#Forecast">Forecast ↗</a></header><div data-vr-forecast-content>${forecastBody(c)}</div></article>`; }
export function scenarioPoints(c) {
  const table = parseTables(section(c,'Scenarios')?.markdown).find(table => table[0].some(cell=>/Value per share/i.test(plain(cell))));
  if (!table) return [];
  const index = table[0].findIndex(cell=>/Value per share/i.test(plain(cell)));
  return table.slice(1).map(row => ({label:plain(row[0]), raw:plain(row[index]), value:numeric(plain(row[index]).replace(/^₹\s*/,''))})).filter(item=>finite(item.value));
}
function valuationAxis(value, price, scenarios) {
  const width = 360, start = 24, end = 336, vals = [0,value,price,...scenarios.map(item=>item.value)], min=Math.min(...vals),max=Math.max(...vals),span=Math.max(max-min,1),low=min-span*.1,high=max+span*.1;
  const x = n => start+(n-low)/(high-low)*(end-start), zero=x(0);
  return `<svg class="vr-chart vr-valuation" viewBox="0 0 ${width} 138" role="img" aria-label="${esc(`Illustrative model value ${money(value)} and dated model reference price ${money(price)}. ${scenarios.map(item=>`${item.label} ${item.raw}`).join('; ')}`)}"><line x1="${start}" y1="66" x2="${end}" y2="66" stroke="currentColor" opacity=".14" stroke-width="12" stroke-linecap="round"/><line x1="${zero}" y1="46" x2="${zero}" y2="88" stroke="currentColor" opacity=".35"/><text x="${zero}" y="107" text-anchor="middle" fill="currentColor" font-size="10">0</text><line x1="${x(value)}" y1="66" x2="${x(price)}" y2="66" stroke="var(--vr-revenue,#4d69e8)" opacity=".28" stroke-width="12" stroke-linecap="round"/>${scenarios.map(item=>`<circle cx="${x(item.value)}" cy="66" r="3.5" fill="var(--vr-profit,#27a99b)"><title>${esc(`${item.label}: ${item.raw}`)}</title></circle>`).join('')}<circle cx="${x(value)}" cy="66" r="8" fill="var(--vr-revenue,#4d69e8)" stroke="var(--vr-surface,#fff)" stroke-width="3"/><text x="${x(value)}" y="27" text-anchor="middle" fill="currentColor" font-size="12">${esc(money(value))}</text><text x="${x(value)}" y="43" text-anchor="middle" fill="currentColor" font-size="10">Model</text><path d="M ${x(price)} 53 l 8 13 -8 13 -8 -13 Z" fill="var(--vr-cash,#be8e4e)"/><text x="${x(price)}" y="107" text-anchor="middle" fill="currentColor" font-size="12">${esc(money(price))}</text><text x="${x(price)}" y="123" text-anchor="middle" fill="currentColor" font-size="10">Reference price</text></svg>`;
}
function valuationContent(c, cfg, selected = null) {
  const scenarios=scenarioPoints(c), choice=scenarios.find(item=>item.label===selected);
  const value=choice?.value ?? cfg.baseResult?.value, price=cfg.baseResult?.price ?? cfg.price;
  if (!cfg.kind || !finite(value) || !finite(price)) return `<div class="vr-empty">A comparable per-share model and dated price pair is not captured.</div><a class="vr-source" href="#Valuation">Review valuation evidence ↗</a>`;
  const fields=cfg.fields || [];
  return `<div class="vr-stat"><span class="vr-value ${value<0?'vr-negative':''}">${esc(money(value))}</span><span class="vr-label">${choice?esc(choice.label)+' · saved illustrative scenario':'Illustrative value per share'+(cfg.exact===false?' · rounded input reconstruction':'')}</span></div>${valuationAxis(value,price,scenarios)}${scenarios.length?`<div class="vr-scenarios" role="group" aria-label="Saved illustrative scenario">${scenarios.map(item=>`<button type="button" class="vr-chip" data-vr-scenario="${esc(item.label)}" aria-pressed="${choice?item.label===choice.label:item.label==='Base'}"><span>${esc(item.label)}</span><b>${esc(item.raw)}</b></button>`).join('')}</div>`:''}<p class="vr-note">${esc(cfg.period || 'Dates follow the saved model inputs')}</p>${value<0?'<p class="vr-note vr-warning">Negative equity value under these assumptions.</p>':''}<details class="vr-details"><summary>Model inputs & limitations</summary><p class="vr-note">${esc(cfg.kind)}. Hypothetical model sensitivities; no assigned probabilities.</p>${cfg.exact===false?`<p class="vr-note">Rounded source inputs are reconstructed. Saved published model value: ${esc(money(cfg.published))}; the calculation can differ slightly.</p>`:''}${tableHTML(['Assumption','Saved input'],fields.map(field=>[field.label,`${field.base}${field.unit || ''}`]),'Illustrative model assumptions')}<p class="vr-note">Reference price: ${esc(money(price))}. Its date follows the model inputs above.</p>${scenarios.length?tableHTML(['Published scenario','Value per share'],scenarios.map(item=>[item.label,item.raw]),'Saved illustrative scenario values'):''}</details><a class="vr-source" href="#Scenario%20lab">Explore assumptions ↗</a>`;
}
function valuationCard() { return '<article class="vr-card" data-vr-valuation><header class="vr-card-head"><div><span class="vr-eyebrow">Illustrative Artha model</span><h3 class="vr-title">Value & reference price</h3></div><span class="vr-badge">Model sensitivity</span></header><div data-vr-valuation-content><div class="vr-empty" role="status">Loading saved model inputs…</div></div></article>'; }
function signalsCard(c) {
  if (!(c.strengths || []).length && !(c.risks || []).length) return '';
  return `<article class="vr-card vr-card--wide vr-signals"><header class="vr-card-head"><div><span class="vr-eyebrow">Research signals</span><h3 class="vr-title">The case at a glance</h3></div><a class="vr-source" href="#Observations">Read the evidence ↗</a></header><div class="vr-signal-columns">${[['Strengths',c.strengths,'vr-positive'],['Risks',c.risks,'vr-negative']].map(([label,items,kind])=>`<div><span class="vr-label">${label}</span><div class="vr-chips">${(items || []).map(item=>`<span class="vr-chip ${kind}" title="${esc(item.detail)}">${esc(item.title)}</span>`).join('') || '<span class="vr-muted">Not captured</span>'}</div></div>`).join('')}</div></article>`;
}

export function renderVisualResearch(c) {
  return `<section class="vr-shell vr-overview" data-vr-shell aria-label="Visual research summary"><div class="vr-grid">${valuationCard()}${forecastCard(c)}${annualCard(c)}${cashCard(c)}${signalsCard(c)}</div></section>`;
}

export async function mountVisualResearch(c, host, api) {
  const root = host.matches?.('[data-vr-shell]') ? host : host.querySelector('[data-vr-shell]');
  if (!root || root.dataset.vrMounted) return;
  root.dataset.vrMounted='true';
  root.querySelectorAll('[data-vr-measure]').forEach(button => button.addEventListener('click', () => {
    root.querySelectorAll('[data-vr-measure]').forEach(item=>item.setAttribute('aria-pressed',String(item===button)));
    root.querySelector('[data-vr-annual-content]').innerHTML=annualContent(c,button.dataset.vrMeasure);
  }));
  const forecast=root.querySelector('[data-vr-forecast-content]'); let sourceIndex=0;
  forecast?.addEventListener('click', event=> {
    const button=event.target.closest('[data-vr-forecast-metric]');
    if (button) forecast.innerHTML=forecastBody(c,sourceIndex,Number(button.dataset.vrForecastMetric));
  });
  forecast?.addEventListener('change', event=> {
    if (event.target.matches('[data-vr-forecast-source]')) { sourceIndex=Number(event.target.value); forecast.innerHTML=forecastBody(c,sourceIndex,0); }
  });
  const content=root.querySelector('[data-vr-valuation-content]');
  try {
    const cfg=await api(`/api/research/scenario/${encodeURIComponent(c.symbol)}`);
    if (root.isConnected) {
      content.innerHTML=valuationContent(c,cfg);
      content.addEventListener('click',event=>{
        const button=event.target.closest('[data-vr-scenario]');
        if(button){const label=button.dataset.vrScenario;content.innerHTML=valuationContent(c,cfg,label);content.querySelector(`[data-vr-scenario="${CSS.escape(label)}"]`)?.focus({preventScroll:true});}
      });
    }
  } catch {
    if (root.isConnected) content.innerHTML='<div class="vr-empty">Saved model inputs could not be loaded.</div><a class="vr-source" href="#Valuation">Review valuation evidence ↗</a>';
  }
}
