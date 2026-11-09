import {
  definitions, metricValue, monetaryUnit, groupedChart, forecastGroups, forecastBody, scenarioPoints,
} from './visual-research.js';

const escape = value => String(value ?? '').replace(/[&<>"']/g, char => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
})[char]);
const format = value => value.toLocaleString('en-IN', {maximumFractionDigits: 2});
const rupees = value => '₹' + format(value);
const date = timestamp => new Date(timestamp * 1000).toLocaleDateString('en-GB', {
  day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC',
});
const section = (company, name) => company.sections.find(item => item.name === name);
const button = (label, name) => `<button type="button" class="cr-link" data-open-research="${escape(name)}">${escape(label)} ↗</button>`;
const firstSentence = text => text?.match(/^.*?[.!?](?:\s|$)/)?.[0]?.trim() || text;

function heading(index, category, title, note = '') {
  return `<div class="cr-heading"><div><span class="cr-eyebrow">${index} / ${category}</span>
    <h2>${escape(title)}</h2></div>${note ? `<p>${escape(note)}</p>` : ''}</div>`;
}

function annualMetrics(company) {
  const custom = company.financialMetrics.map(([label, aliases, unit]) => ({
    label, aliases, unit, key: 'revenue',
  }));
  const measures = custom.length ? custom : definitions(company);
  const margin = {label: 'Operating margin', aliases: ['OPM %'], unit: '%', key: 'profit'};
  const periods = Object.keys(company.annual).sort().slice(-6);
  const charts = measures.filter(measure => measure.unit && periods.some(period =>
    Number.isFinite(metricValue(company, period, measure.aliases).value)));
  const latest = periods.at(-1);
  const facts = [...measures.slice(0, 2), margin, ...measures.slice(2)]
    .map(measure => ({...measure, ...metricValue(company, latest, measure.aliases)}))
    .filter(measure => measure.unit && Number.isFinite(measure.value)).slice(0, 4);
  return {periods, latest, charts, facts};
}

function operatingFlow(company, periods) {
  const aliases = [['Sales', 'Revenue', 'Revenue from operations'], ['Expenses'], ['Operating Profit']];
  const units = aliases.map(keys => monetaryUnit(company, keys));
  if (company.financialMetrics.length || company.family === 'Banks' || !units[0] ||
      !units.every(unit => unit === units[0])) return [];
  return periods.map(period => ({
    period, unit: units[0], values: aliases.map(keys => metricValue(company, period, keys).value),
  })).filter(({values: [revenue, expenses, profit]}) =>
    revenue > 0 && expenses >= 0 && profit > 0 && Number.isFinite(expenses) &&
    Math.abs(revenue - expenses - profit) <= Math.max(1, revenue * .0001));
}

function flowGraphic({period, values: [revenue, expenses, profit], unit}) {
  const expenseWidth = 94 * expenses / revenue;
  const profitWidth = 94 * profit / revenue;
  const top = 105 + expenseWidth / 2;
  const bottom = 199 - profitWidth / 2;
  const costPath = `M205 ${top} C360 ${top} 405 65 595 65`;
  const profitPath = `M205 ${bottom} C360 ${bottom} 405 215 595 215`;
  return `<svg viewBox="0 0 880 285" role="img" aria-label="${escape(`${period}: revenue ${format(revenue)}, operating expenses ${format(expenses)}, operating profit ${format(profit)}. ${unit}.`)}">
    <path class="cr-ribbon" pathLength="1" d="${costPath}" stroke="#dceefd" stroke-width="${expenseWidth}"/>
    <path class="cr-ribbon cr-ribbon--profit" pathLength="1" d="${profitPath}" stroke="#cce4db" stroke-width="${profitWidth}"/>
    <path class="cr-particle" pathLength="100" d="${costPath}" stroke="#68b8f1"/>
    <path class="cr-particle cr-ribbon--profit" pathLength="100" d="${profitPath}" stroke="#679989"/>
    <rect x="194" y="105" width="11" height="94" rx="4" fill="var(--cr-chart-label, var(--brand-link))"/>
    <rect x="595" y="${65 - expenseWidth / 2}" width="8" height="${expenseWidth}" rx="3" fill="#83c5f5"/>
    <rect x="595" y="${215 - profitWidth / 2}" width="8" height="${profitWidth}" rx="3" fill="#70a291"/>
    <g fill="var(--cr-chart-caption, #68728a)" font-size="11"><text x="14" y="138">REVENUE</text><text x="624" y="55">OPERATING EXPENSES</text><text x="624" y="204">OPERATING PROFIT</text></g>
    <g fill="#22314c" font-size="27" font-weight="500"><text x="14" y="174">${format(revenue)}</text><text x="624" y="88">${format(expenses)}</text><text x="624" y="237" fill="#397362">${format(profit)}</text></g>
    <text x="14" y="195" fill="var(--cr-chart-caption, #68728a)" font-size="11">${escape(period)} · ${escape(unit)}</text>
  </svg>`;
}

function sparkline(bars, name) {
  if (bars.length < 2) return '';
  const closes = bars.map(bar => bar[4]);
  if (!closes.every(Number.isFinite)) return '';
  const low = Math.min(...closes), spread = Math.max(...closes) - low || 1;
  const points = closes.map((close, index) => [
    8 + index * 484 / (closes.length - 1), 118 - (close - low) / spread * 96,
  ]);
  const line = points.map(([x, y], index) => `${index ? 'L' : 'M'}${x.toFixed(2)} ${y.toFixed(2)}`).join(' ');
  const [x, y] = points.at(-1);
  return `<svg viewBox="0 0 500 135" role="img" aria-label="${escape(`${name} saved closing prices from ${date(bars[0][0])} to ${date(bars.at(-1)[0])}, ending at ${rupees(closes.at(-1))}`)}">
    <path d="${line} L492 135 H8 Z" fill="var(--cr-chart-area, #e7f3fe)"/>
    <path class="cr-draw" pathLength="1" d="${line}" fill="none" stroke="var(--cr-chart-line, var(--brand-blue))" stroke-width="1.8"/>
    <circle class="cr-price-pulse" cx="${x}" cy="${y}" r="5" fill="var(--cr-chart-line, var(--brand-blue))"/><circle cx="${x}" cy="${y}" r="2.5" fill="var(--cr-chart-label, var(--brand-link))"/>
  </svg><div class="cr-date-range"><span>${date(bars[0][0])}</span><span>${date(bars.at(-1)[0])}</span></div>`;
}

function valuation(company, config) {
  const initial = config?.baseResult?.value;
  const price = config?.baseResult?.price ?? config?.price;
  if (!Number.isFinite(initial)) {
    const message = config?.output === 'execution'
      ? 'Explore the operating cash and funding sensitivities in the scenario lab.'
      : 'A saved per-share model is unavailable for this company.';
    return `<div class="cr-panel cr-empty">${message} ${button('Open valuation research', config?.output === 'execution' ? 'Scenario lab' : 'Valuation')}</div>`;
  }
  const cases = scenarioPoints(company).filter(item => ['Bear', 'Base', 'Bull'].includes(item.label));
  const comparable = Number.isFinite(price);
  const figures = [0, initial, ...cases.map(item => item.value)];
  if (comparable) figures.push(price);
  const low = Math.min(...figures), high = Math.max(...figures);
  const position = value => 32 + (value - low) / (high - low || 1) * 376;
  const map = comparable ? `<svg viewBox="0 0 440 146" role="img" data-cr-axis aria-label="${escape(`Model value ${rupees(initial)}. Dated model reference price ${rupees(price)}.`)}">
    <line x1="32" y1="75" x2="408" y2="75" stroke="var(--cr-chart-track, #ddecfa)" stroke-width="16" stroke-linecap="round"/>
    <line x1="${position(0)}" y1="88" x2="${position(0)}" y2="98" stroke="#728ea9"/>
    <text x="${position(0)}" y="114" text-anchor="middle" fill="var(--cr-chart-caption, #68728a)" font-size="10">₹0</text>
    <g class="cr-marker" data-cr-marker style="transform:translateX(${position(initial)}px)"><line y1="51" y2="75" stroke="var(--cr-chart-line, var(--brand-blue))"/><circle cy="75" r="8" fill="var(--cr-chart-line, var(--brand-blue))" stroke="white" stroke-width="3"/>
      <text y="34" text-anchor="middle" fill="var(--cr-chart-label, var(--brand-link))" font-size="17" data-cr-map-value>${rupees(initial)}</text></g>
    <g transform="translate(${position(price)} 75)"><path d="M0 -8 L7 0 L0 8 L-7 0 Z" fill="var(--cr-chart-reference, var(--brand-navy))"/>
      <text y="48" text-anchor="middle" fill="var(--cr-chart-reference, var(--brand-navy))" font-size="16">${rupees(price)}</text></g>
  </svg><div class="cr-legend"><span>● Model value</span><span>◆ Model reference price</span></div>`
    : '<p>The model inputs do not include a dated reference price.</p>';
  return `<div class="cr-value-board"><div class="cr-value-copy"><span class="cr-eyebrow">ILLUSTRATIVE ARTHA MODEL</span>
    <strong class="cr-model-number" data-cr-model aria-live="polite">${rupees(initial)}</strong>
    <span data-cr-model-label>Per share${config.exact === false ? ' · rounded input reconstruction' : ''}</span>
    ${cases.length ? `<div class="cr-cases" role="group" aria-label="Saved valuation scenario">${cases.map(item =>
      `<button type="button" data-cr-case="${escape(item.label)}" data-value="${item.value}" data-position="${position(item.value)}" aria-pressed="${item.label === 'Base'}">${escape(item.label)}</button>`).join('')}</div>` : ''}
    ${button('Explore model assumptions', 'Scenario lab')}</div>
    <div class="cr-value-visual"><span class="cr-eyebrow">MODEL VALUE · INR PER SHARE</span>
      ${map}<p>${escape(config.period || config.kind)}${Number.isFinite(config.published) ? ` · Saved base ${rupees(config.published)}` : ''}</p>
      <p>Hypothetical sensitivities. No probabilities assigned.</p>
      ${button('Valuation research', 'Valuation')}</div></div>`;
}

export function renderCompanyResearch(company, config, priceTools) {
  const {periods, latest, charts, facts} = annualMetrics(company);
  const flows = operatingFlow(company, periods).slice(-3).reverse();
  const forecasts = forecastGroups(company);
  const market = sparkline(company.bars, company.name);
  const intro = firstSentence(company.intro);
  const businessSection = ['Summary', 'Observations', 'Profile and quote'].find(name => section(company, name));
  const specialtyShare = company.symbol === 'SUNPHARMA' &&
    company.intro?.match(/this business made up (\d+(?:\.\d+)?)% of sales in (FY\d+)/i);
  return `<div class="cr-content">
    <section id="valuation-overview" class="cr-section cr-reveal">
      ${heading('01', 'VALUATION', Number.isFinite(config?.baseResult?.value) ? 'Intrinsic value' : 'Valuation research', 'Saved model values and the assumptions behind them.')}
      ${valuation(company, config)}
    </section>
    ${facts.length ? `<section class="cr-facts cr-reveal" aria-label="Latest complete annual figures">${facts.map(fact => {
      const value = fact.raw.endsWith(fact.unit) ? fact.raw : `${fact.raw} ${fact.unit}`;
      return `<div><span>${escape(fact.label)}</span><strong>${escape(value)}</strong><small>${escape(latest)} · ${escape(company.basis)}</small></div>`;
    }).join('')}</section>` : ''}
    <section id="market-overview" class="cr-market cr-reveal">
      <div><span class="cr-eyebrow">THE MARKET IN CONTEXT</span><h2>Price history</h2>
        <p>${escape(intro || 'Company filings and available research are in the research library.')}</p>
        ${businessSection ? button('Read company context', businessSection) : ''}</div>
      <div>${market || '<p>Price history is unavailable in this snapshot.</p>'}</div>
      ${company.bars.length > 1 ? `<details class="cr-price-tools"><summary>Explore price &amp; momentum</summary>${priceTools}</details>` : ''}
    </section>
    <section id="financial-overview" class="cr-section cr-reveal">
      ${heading('02', 'FINANCIAL PERFORMANCE', flows.length ? 'From sales to operating profit' : 'The financial trajectory', company.basis)}
      ${flows.length ? `<div class="cr-panel"><div class="cr-panel-head"><h3>Where the revenue goes</h3>
        <label>Year ended <select data-cr-flow-year>${flows.map(flow => `<option value="${escape(flow.period)}">${escape(flow.period)}</option>`).join('')}</select></label></div>
        <div class="cr-flow" data-cr-flow tabindex="0" role="region" aria-label="Operating flow chart">${flowGraphic(flows[0])}</div>
        <p class="cr-note">Operating results before interest, tax and depreciation. Filed values may contain rounding differences.</p></div>` : ''}
      <div class="cr-panel cr-financial"><div class="cr-panel-head"><h3>Complete annual periods</h3>
        <div class="cr-tabs" role="group" aria-label="Annual measure">${charts.map((measure, index) =>
          `<button type="button" data-cr-metric="${index}" aria-pressed="${index === 0}">${escape(measure.label)}</button>`).join('')}</div></div>
        <div class="vr-overview" data-cr-history>${charts.length ? '' : '<p>Comparable annual figures are unavailable.</p>'}</div>
        ${section(company, 'Annual') ? button('Full annual statements', 'Annual') : ''}</div>
    </section>
    <section id="forward-overview" class="cr-section cr-reveal">
      ${heading('03', 'FORWARD VIEW', 'What the sources expect', 'Published estimates and company guidance retain their original scope.')}
      <div class="cr-panel cr-forecast vr-overview" data-cr-forecast>${forecastBody(company)}</div>
    </section>
    <section id="business-overview" class="cr-section cr-reveal">
      ${heading('04', 'THE BUSINESS', 'Understand the business')}
      <div class="cr-panel cr-business">
        ${specialtyShare ? `<div class="cr-donut" role="img" aria-label="Innovative medicines: ${specialtyShare[1]}% of ${specialtyShare[2]} sales">
          <svg viewBox="0 0 160 160" aria-hidden="true"><circle cx="80" cy="80" r="65"/><circle class="cr-ring" cx="80" cy="80" r="65" pathLength="100" stroke-dasharray="${specialtyShare[1]} 100"/></svg><strong>${specialtyShare[1]}%</strong></div>` : ''}
        <div><span class="cr-eyebrow">${escape(specialtyShare ? 'INNOVATIVE MEDICINES' : company.sector)}</span>
          <h3>${escape(specialtyShare ? `Share of ${specialtyShare[2]} sales` : company.name)}</h3>
          <p>${escape(specialtyShare ? 'Sun Pharma’s innovative medicines business includes skin, eye and skin-cancer care.' : intro || 'See the company profile for the available listing and source details.')}</p>
          ${businessSection ? button('Full business research', businessSection) : ''}</div>
      </div>
      ${company.strengths.length || company.risks.length ? `<div class="cr-thesis">${[['What supports the case', company.strengths], ['What needs watching', company.risks]].map(([label, items]) =>
        `<div><h3>${label}</h3>${items.length ? items.map(item => `<div class="cr-signal"><strong>${escape(item.title)}</strong><p>${escape(firstSentence(item.detail))}</p></div>`).join('') : '<p>No structured signals are available.</p>'}</div>`).join('')}</div>` : ''}
      <div class="cr-end"><h2>Go deeper into the evidence</h2>${button('Open the research library', businessSection || 'News')}</div>
    </section>
  </div>`;
}

export function mountCompanyResearch(root, company, config) {
  const {periods, charts} = annualMetrics(company);
  const flows = operatingFlow(company, periods);
  const history = root.querySelector('[data-cr-history]');
  function showMetric(index) {
    const measure = charts[index];
    const values = periods.map(period => metricValue(company, period, measure.aliases).value);
    const latest = values.at(-1);
    history.innerHTML = `<div class="cr-reading"><strong>${latest === null ? 'Unavailable' : format(latest)}</strong>
      <span>${escape(measure.unit)} · ${escape(periods.at(-1))}</span></div>
      ${groupedChart(periods, [{...measure, values}], measure.label, measure.unit)}
      <p class="cr-note">Gaps mark unavailable values. Trailing periods are excluded.</p>`;
  }
  if (charts.length) showMetric(0);
  const flowSelect = root.querySelector('[data-cr-flow-year]');
  if (flowSelect) flowSelect.onchange = () => {
    root.querySelector('[data-cr-flow]').innerHTML = flowGraphic(flows.find(flow => flow.period === flowSelect.value));
  };
  const axis = root.querySelector('[data-cr-axis]');
  const marker = root.querySelector('[data-cr-marker]');
  const model = root.querySelector('[data-cr-model]');
  const cases = [...root.querySelectorAll('[data-cr-case]')];
  const price = config?.baseResult?.price ?? config?.price;
  const forecast = root.querySelector('[data-cr-forecast]');
  let source = 0;
  forecast.onchange = event => {
    if (event.target.matches('[data-vr-forecast-source]')) {
      source = Number(event.target.value);
      forecast.innerHTML = forecastBody(company, source);
      forecast.querySelector('[data-vr-forecast-source]')?.focus();
    }
  };
  root.addEventListener('click', event => {
    const scenario = event.target.closest('[data-cr-case]');
    if (scenario) {
      const value = Number(scenario.dataset.value);
      cases.forEach(item => item.setAttribute('aria-pressed', String(item === scenario)));
      model.textContent = rupees(value);
      root.querySelector('[data-cr-model-label]').textContent = `${scenario.dataset.crCase} · saved illustrative scenario`;
      if (marker) {
        marker.style.transform = `translateX(${scenario.dataset.position}px)`;
        marker.querySelector('[data-cr-map-value]').textContent = rupees(value);
        axis.setAttribute('aria-label', `${scenario.dataset.crCase} model value ${rupees(value)}. Dated model reference price ${rupees(price)}.`);
      }
    }
    const metric = event.target.closest('[data-cr-metric]');
    if (metric) {
      root.querySelectorAll('[data-cr-metric]').forEach(item => item.setAttribute('aria-pressed', String(item === metric)));
      showMetric(Number(metric.dataset.crMetric));
    }
    const estimate = event.target.closest('[data-vr-forecast-metric]');
    if (estimate) {
      forecast.innerHTML = forecastBody(company, source, Number(estimate.dataset.vrForecastMetric));
      forecast.querySelector('[aria-pressed="true"]')?.focus({preventScroll: true});
    }
  });
  const sections = [...root.querySelectorAll('.cr-reveal')];
  const observer = new IntersectionObserver(entries => {
    entries.forEach(entry => {
      if (!entry.isIntersecting) return;
      entry.target.classList.add('cr-seen');
      observer.unobserve(entry.target);
    });
  });
  function replay() {
    sections.forEach(item => item.classList.remove('cr-seen'));
    void root.offsetWidth;
    sections.forEach(item => observer.observe(item));
  }
  replay();
  root.querySelector('[data-cr-replay]').onclick = replay;
  const pause = root.querySelector('[data-cr-pause]');
  pause.onclick = () => {
    const paused = root.classList.toggle('cr-paused');
    pause.textContent = paused ? 'Resume motion' : 'Pause motion';
    pause.setAttribute('aria-pressed', String(paused));
  };
}
