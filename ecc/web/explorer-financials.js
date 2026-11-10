// Transform saved financial statements without filling missing inputs.
export const numeric = value => {
  const text = String(value ?? '').replace(/[,₹%\s*]/g, '').replace(/x$/i, '').replace(/^\((.*)\)$/, '-$1');
  return /^-?\d+(\.\d+)?$/.test(text) ? Number(text) : null;
};
export function tables(markdown = '') {
  const result = []; let rows = [];
  for (const line of [...markdown.split('\n'), '']) {
    if (line.trim().startsWith('|')) {
      const cells = line.trim().replace(/^\||\|$/g, '').split('|').map(cell => cell.trim());
      if (!cells.every(cell => /^[:\-\s]*$/.test(cell))) rows.push(cells);
    } else if (rows.length) { result.push(rows); rows = []; }
  }
  return result;
}
const months = {Jan:1, Feb:2, Mar:3, Apr:4, May:5, Jun:6, Jul:7, Aug:8, Sep:9, Oct:10, Nov:11, Dec:12};
export function fiscalMonth(company) {
  return Number(Object.keys(company.annual).sort().at(-1)?.slice(-2)) || 3;
}
export function periodEnd(label, fiscal = 3) {
  let match = label.match(/^Q([1-4])\s*FY(\d{2})$/i);
  if (match) {
    const monthIndex = 2000 * 12 + Number(match[2]) * 12 + fiscal - 1 - (4 - Number(match[1])) * 3;
    return `${Math.floor(monthIndex / 12)}-${String(monthIndex % 12 + 1).padStart(2, '0')}`;
  }
  match = label.match(/^(FY|CY)(\d{2})$/i);
  if (match) return `20${match[2]}-${String(match[1].toUpperCase() === 'CY' ? 12 : fiscal).padStart(2, '0')}`;
  match = label.match(/^(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) (20\d{2})$/);
  return match ? `${match[2]}-${String(months[match[1]]).padStart(2, '0')}` : null;
}
export function statementData(company, kind, frequency) {
  const fiscal = fiscalMonth(company);
  const source = kind === 'income' ? (frequency === 'quarterly' ? 'Quarterly' : 'Annual') : kind === 'balance' ? 'Balance sheet' : 'Cash flow';
  let sections = company.sections.filter(section => section.name === source);
  if (!sections.length && kind === 'income' && frequency === 'annual') {
    sections = company.sections.filter(section => ['Birlasoft','Zensar','eClerx'].includes(section.name));
  }
  if (!sections.length && kind === 'balance' && company.family === 'Banks') {
    sections = company.sections.filter(section => section.name === (frequency === 'quarterly' ? 'Quarterly' : 'Annual'));
  }
  const blocks = sections.flatMap(section => tables(section.markdown)).filter(t => t[0].some(h => periodEnd(h, fiscal)));
  const result = blocks.map(t => {
    const periods = t[0].map((label, i) => ({label, i, period:periodEnd(label, fiscal)})).filter(c => c.period);
    const dated = periods.map(c => Number(c.period.slice(0,4)) * 12 + Number(c.period.slice(-2)));
    const hasQuarterlyDates = dated.some((n, i) => i && n - dated[i-1] === 3);
    const selected = periods.filter(c => {
      if (kind === 'income') return true; // Annual and quarterly income statements use separate exports.
      if (frequency === 'annual') return Number(c.period.slice(-2)) === fiscal && !/^Q/i.test(c.label);
      return /^Q/i.test(c.label) || hasQuarterlyDates;
    });
    if (!selected.length) return null;
    let rows = t.slice(1);
    if (company.family === 'Banks') {
      if (kind === 'income') rows = rows.filter(r => /^(interest earned|interest expended|net interest income|other income|operating expenses|provisions|of which loan-loss|profit|tax|net profit|PAT|EPS|basic.*EPS|diluted.*EPS)/i.test(r[0]));
      if (kind === 'balance') rows = rows.filter(r => /^(total assets|assets|net advances|advances|deposits|current accounts|savings accounts|net worth|equity|capital|reserves|borrowings|investments|liabilities)/i.test(r[0]));
    }
    return rows.length ? {headers:[t[0][0], ...selected.map(c => c.label)], rows:rows.map(r => [r[0], ...selected.map(c => r[c.i] ?? 'Not captured')])} : null;
  }).filter(Boolean);
  return {blocks:result, sections};
}
export function marketSeries(company, mode, days) {
  const end = company.bars.at(-1)?.[0] || 0;
  const bars = company.bars.filter(b => !days || b[0] >= end - days * 86400);
  // Retain nonpositive and missing EPS so a newer loss cannot fall back to an older profit.
  const earnings = Object.entries(company.annual).map(([period, rows]) => ({
    period, eps:numeric(Object.entries(rows).find(([key]) => /^(EPS|Basic.*EPS|Earnings per share)/i.test(key))?.[1]),
    available:Date.UTC(Number(period.slice(0,4)), Number(period.slice(-2)) + 7, 0) / 1000,
  })).sort((a,b) => a.period.localeCompare(b.period));
  return {
    labels:bars.map(b => new Date(b[0] * 1000).toISOString().slice(0,10)),
    values:bars.map(b => {
      if (mode === 'price') return b[4];
      const latest = earnings.filter(e => e.available <= b[0]).at(-1);
      return latest?.eps > 0 ? b[4] / latest.eps : null;
    }),
  };
}
function rowValue(rows, pattern) {
  return numeric(Object.entries(rows).find(([name]) => pattern.test(name))?.[1]);
}
export function ratioSeries(company, type) {
  const combined = {};
  for (const period of [...new Set([...Object.keys(company.annual), ...Object.keys(company.ratios)])].sort()) {
    combined[period] = {...company.annual[period], ...company.ratios[period]};
  }
  const notes = {};
  if (company.family !== 'Banks' && !(company.financialMetrics || []).length) {
    for (const rows of Object.values(combined)) {
      const revenue = rowValue(rows, /^(Sales|Revenue|Revenue from operations)$/i);
      const profit = rowValue(rows, /^(Net Profit|PAT|Profit after tax)$/i);
      const operating = rowValue(rows, /^Operating Profit$/i);
      if (revenue > 0 && profit !== null) rows['Net profit margin (%)'] = (profit / revenue * 100).toFixed(2);
      if (revenue > 0 && operating !== null) rows['Operating margin proxy (%)'] = (operating / revenue * 100).toFixed(2);
      const currentDebt = rowValue(rows, /^Current borrowings$/i), longDebt = rowValue(rows, /^Non-current borrowings$/i);
      const capital = rowValue(rows, /^Equity capital$/i), reserves = rowValue(rows, /^Other equity$/i);
      if (currentDebt !== null && longDebt !== null && capital !== null && reserves !== null && capital + reserves > 0) {
        rows['Borrowings / equity (×)'] = ((currentDebt + longDebt) / (capital + reserves)).toFixed(3);
      }
      const depreciation = rowValue(rows, /^Depreciation$/i), interest = rowValue(rows, /^Interest$/i);
      if (operating !== null && depreciation !== null && interest > 0) {
        rows['Interest coverage proxy (×)'] = ((operating - depreciation) / interest).toFixed(2);
      }
    }
  }
  notes['Operating margin proxy (%)'] = 'Filed operating-profit proxy / sales × 100. In the IT exports, operating profit is an EBITDA proxy, not adjusted EBIT.';
  notes['Net profit margin (%)'] = 'Filed net profit / sales × 100, retaining the company’s accounting scope.';
  notes['Borrowings / equity (×)'] = '(Current + non-current borrowings) / (equity capital + other equity). Excludes lease liabilities. Not computed when an input is missing or equity is nonpositive.';
  notes['Interest coverage proxy (×)'] = '(Filed operating-profit proxy − depreciation) / interest expense. Statutory proxy, not issuer-adjusted EBIT. Not computed when interest is zero or an input is missing.';
  const pattern = type === 'profitability' ? /margin|\bNIM\b|\bRO[AEIC]+\b|return on|OPM/i : /debt.*equity|borrowings.*equity|current ratio|quick ratio|interest cover|capital adequacy|tier.?1|CET1|CRAR|total capital|solvency|liquidity|leverage/i;
  return [...new Set(Object.values(combined).flatMap(Object.keys))].filter(name => pattern.test(name)).map(name => ({
    name, labels:Object.keys(combined), values:Object.values(combined).map(r => numeric(r[name])), note:notes[name] || 'Saved filed ratio; definitions and reporting scope follow the original research.',
    unit: /%/.test(name) || Object.values(combined).some(r => String(r[name] ?? '').trim().endsWith('%')) || /margin|NIM|ROE|ROA|return on|capital|tier|CET1|CRAR|OPM/i.test(name) ? '%' : '×',
  }));
}
