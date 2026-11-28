const escapeHtml = (value) => String(value ?? '').replace(/[&<>"']/g, (ch) => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
})[ch]);

export const GLOSSARY = {
  roce: {
    title: 'ROCE · Return on Capital Employed',
    what: 'Operating profit earned for every ₹100 of long-term equity and debt invested in the business.',
    read: 'Above 15% over cycles usually signals a durable business; watch debt-fueled spikes.',
  },
  roe: {
    title: 'ROE · Return on Equity',
    what: 'Net profit generated on shareholders’ own book equity after paying interest and taxes.',
    read: 'Healthy banks typically deliver 13–17%; very high ROE with high leverage can carry extra risk.',
  },
  roa: {
    title: 'ROA · Return on Assets',
    what: 'Profit earned per ₹100 of total assets (for lenders, loans plus investments).',
    read: 'More reliable than ROE for banks/NBFCs because it strips out leverage; >1.4% is strong for Indian banks.',
  },
  nim: {
    title: 'NIM · Net Interest Margin',
    what: 'Interest earned on loans minus interest paid on deposits and borrowings, divided by assets.',
    read: 'Rising funding costs squeeze NIM quickly; compare within the same lender type (private vs PSU vs NBFC).',
  },
  gnpa: {
    title: 'GNPA · Gross Non-Performing Assets',
    what: 'Percentage of total loans overdue by 90+ days before counting provisions already set aside.',
    read: 'Lower is safer; under 2% with steady or falling trends indicates clean underwriting.',
  },
  nnpa: {
    title: 'NNPA · Net Non-Performing Assets',
    what: 'Bad loans still unprovided for after subtracting credit loss reserves from gross NPAs.',
    read: 'Under 0.5% gives banks a strong buffer before bad loans hit net worth.',
  },
  tier1: {
    title: 'Tier-1 / CRAR Capital Adequacy',
    what: 'Core equity cushion held by a lender relative to risk-weighted loans under RBI rules.',
    read: 'Well above 12–13% funds loan growth without dilutive equity raises.',
  },
  casa: {
    title: 'CASA Ratio',
    what: 'Share of low-cost current and savings account deposits inside total deposits.',
    read: 'Higher CASA (40%+) lowers a bank’s cost of funds when interest rates tighten.',
  },
  ldr: {
    title: 'Credit-Deposit Ratio (LDR / CD)',
    what: 'Loans extended as a percentage of customer deposits.',
    read: 'Between 75–88% is comfortable; above 95% means growth must slow or rely on expensive wholesale funding.',
  },
  credit_cost: {
    title: 'Credit Cost',
    what: 'Annual loan-loss provisions set aside as a percentage of average loans.',
    read: 'Lower and stable is better; sudden jumps signal stress in retail, MFI, or corporate books.',
  },
  loan_growth: {
    title: 'Loan / Advances Growth',
    what: 'Year-on-year expansion in a lender’s interest-earning loan book.',
    read: 'Sustainable only when matched by deposit growth and stable credit costs.',
  },
  cfo_pat: {
    title: 'CFO / PAT · Cash Conversion',
    what: 'Operating cash actually collected divided by accounting net profit.',
    read: 'Consistently above 0.8x (80%) confirms profits are turning into real cash, not stuck in receivables.',
  },
  ccc: {
    title: 'Cash Conversion Cycle',
    what: 'Days cash stays tied up between paying suppliers and collecting from customers.',
    read: 'Shorter or negative days free up cash; stretching cycles warn of working-capital strain.',
  },
  receivable_days: {
    title: 'Receivable Days',
    what: 'Average number of days it takes customers to pay invoices after revenue is booked.',
    read: 'Especially critical in EPC and IT services: rising days mean slower client or government collections.',
  },
  wacc: {
    title: 'WACC · Discount Rate',
    what: 'Blended minimum annual return demanded by debt and equity holders to discount future cash flows.',
    read: 'Higher WACC lowers fair value sharply; Indian equities typically sit in the 10–13% range.',
  },
  coe: {
    title: 'Cost of Equity (Ke)',
    what: 'Minimum annual return shareholders demand for holding a bank or insurer’s stock.',
    read: 'Because banks fund themselves with deposits, valuation discounts equity cash flows by Ke, not WACC.',
  },
  terminal_value: {
    title: 'Terminal Value Contribution',
    what: 'Share of fair value coming from cash flows after the explicit 5–10 year forecast window.',
    read: 'If above 75%, valuation relies heavily on long-run perpetual growth and margin assumptions.',
  },
  mos: {
    title: 'Margin of Safety',
    what: 'Discount between current share price and estimated intrinsic value to absorb forecast errors.',
    read: 'Value investors often seek 20–30%+ below fair value for cyclical or turnaround businesses.',
  },
  fcff: {
    title: 'FCFF · Free Cash Flow to Firm',
    what: 'Cash left after operating costs, taxes, and reinvestment needed to sustain growth.',
    read: 'Drives intrinsic value for non-financial businesses; excludes financing flows.',
  },
  residual_income: {
    title: 'Residual Income Model',
    what: 'Values a lender as Book Value plus the present value of returns earned above its Cost of Equity.',
    read: 'Standard approach for banks & NBFCs because deposits act as raw material rather than corporate debt.',
  },
  ebitda: {
    title: 'OPM / EBITDA Margin',
    what: 'Operating profit before depreciation, interest, and taxes as a percentage of revenue.',
    read: 'Tracks core pricing power and cost efficiency before capital-structure differences.',
  },
  debt_equity: {
    title: 'Debt / Equity & Project Debt',
    what: 'Total borrowings compared with shareholders’ equity on the balance sheet.',
    read: 'Low D/E (<0.5x) suits asset-light firms; EPC/infra firms carry project debt—check interest cover and CFO.',
  },
  order_book: {
    title: 'Order Book & Book-to-Bill',
    what: 'Signed backlog of awarded contracts yet to be billed as revenue.',
    read: '2.5–4x annual sales gives strong multi-year visibility, provided execution and collections keep pace.',
  },
  arpob: {
    title: 'ARPOB · Avg Revenue Per Occupied Bed',
    what: 'Daily revenue generated per occupied hospital bed across specialties.',
    read: 'Rising ARPOB shows higher complex-case mix (cardiac, oncology) rather than simple bed volume.',
  },
  occupancy: {
    title: 'Bed Occupancy',
    what: 'Percentage of operational hospital beds occupied by in-patients over a period.',
    read: 'Above 65% drives sharp operating leverage; near 75–80% signals need for brownfield bed additions.',
  },
  attrition: {
    title: 'IT Attrition',
    what: 'Share of technology employees leaving the firm over a trailing 12-month window.',
    read: 'Under 14% stabilizes delivery margins and lowers subcontractor replacement costs.',
  },
  tcv: {
    title: 'Deal TCV · Total Contract Value',
    what: 'Multi-year total revenue value of new client contracts signed during the period.',
    read: 'Leading indicator of IT revenue growth 2–4 quarters ahead; watch book-to-bill > 1.2x.',
  },
  embedded_value: {
    title: 'Embedded Value (EV)',
    what: 'Adjusted net worth plus present value of future profits from existing insurance policies.',
    read: 'Life insurers typically trade as a multiple of EV (P/EV) alongside VNB growth.',
  },
  vnb_margin: {
    title: 'VNB Margin · Value of New Business',
    what: 'Present-value profit margin earned on new policies sold during the year.',
    read: 'Higher protection and non-par mix pushes VNB margins above 24–28%.',
  },
  combined_ratio: {
    title: 'Combined Ratio',
    what: 'Claims plus operating expenses divided by net earned premiums for a general insurer.',
    read: 'Below 100% means underwriting itself is profitable before investment income.',
  },
  aum: {
    title: 'AUM · Assets Under Management',
    what: 'Total investor funds or loan assets managed on behalf of clients or shareholders.',
    read: 'Compare AUM mix (higher-yield equity vs liquid debt or secured vs unsecured loans).',
  },
  fee_yield: {
    title: 'Fee Yield / Spread',
    what: 'Annual net revenue earned per ₹100 of managed assets.',
    read: 'Tracks pricing power against passive ETF competition or regulatory TER cuts.',
  },
  book_value: {
    title: 'Book Value / Net Worth',
    what: 'Accounting equity attributable to shareholders (Assets minus Liabilities).',
    read: 'Anchor metric for banks, NBFCs, and asset-heavy businesses.',
  },
  rev_dcf: {
    title: 'Reverse-DCF Implied Growth',
    what: 'The annual 5-year revenue or book-value CAGR baked into today’s share price if margin and discount rate stay unchanged.',
    read: 'If implied growth sits well above realistic sector run-rates, the stock already prices in aggressive optimism.',
  },
  fscore: {
    title: 'Forensic Accounting F-Score',
    what: 'Statement-verified check of profitability, operating cash flow, margin direction, and cash conversion.',
    read: 'Highlights whether accounting earnings are backed by real operating cash generation.',
  },
  reinvest: {
    title: 'Reinvestment (% ΔRev)',
    what: 'Incremental capex and working capital needed for every ₹100 of new revenue growth.',
    read: 'Asset-light businesses (20–30%) generate higher free cash flow than capital-heavy plants (45–65%).',
  },
  pcr: {
    title: 'Provision Coverage Ratio (PCR)',
    what: 'Loan-loss reserves set aside divided by Gross Non-Performing Assets.',
    read: 'Above 70% means past bad loans are largely written down, shielding future earnings.',
  },
  cost_to_income: {
    title: 'Cost-to-Income Ratio',
    what: 'Operating expenses divided by net total income (NII plus non-interest fee income).',
    read: 'Lower is more efficient; best-in-class retail/digital banks run around 38–46%.',
  },
};

const LABEL_MATCHERS = [
  [/\broce\b|return on capital employed/i, 'roce'],
  [/\broe\b|return on equity/i, 'roe'],
  [/\broa\b|return on assets/i, 'roa'],
  [/\bnim\b|net interest margin/i, 'nim'],
  [/\bgnpa\b|gross npa|gross stage.?3/i, 'gnpa'],
  [/\bnnpa\b|net npa|net stage.?3/i, 'nnpa'],
  [/tier.?1|\bcrar\b|capital adequacy/i, 'tier1'],
  [/\bcasa\b/i, 'casa'],
  [/credit[- ]deposit|\bldr\b/i, 'ldr'],
  [/credit cost/i, 'credit_cost'],
  [/loan.*growth|advances growth/i, 'loan_growth'],
  [/cfo\s*\/\s*(?:positive\s*)?pat|cfo\/pat|cash conversion(?! cycle)|profit into cash|cash \/ positive/i, 'cfo_pat'],
  [/cash conversion cycle/i, 'ccc'],
  [/receivable days/i, 'receivable_days'],
  [/\bwacc\b|discount rate/i, 'wacc'],
  [/cost of equity|\bke\b/i, 'coe'],
  [/terminal/i, 'terminal_value'],
  [/margin of safety/i, 'mos'],
  [/\bfcff\b|free cash/i, 'fcff'],
  [/residual income/i, 'residual_income'],
  [/\bopm\b|ebitda|operating margin/i, 'ebitda'],
  [/debt\s*\/\s*equity|borrowings/i, 'debt_equity'],
  [/order book|backlog/i, 'order_book'],
  [/\barpob\b/i, 'arpob'],
  [/occupancy/i, 'occupancy'],
  [/attrition/i, 'attrition'],
  [/\btcv\b|deal win/i, 'tcv'],
  [/embedded value/i, 'embedded_value'],
  [/\bvnb\b/i, 'vnb_margin'],
  [/combined ratio/i, 'combined_ratio'],
  [/\baum\b|assets under management/i, 'aum'],
  [/fee yield/i, 'fee_yield'],
  [/book value/i, 'book_value'],
  [/reverse[- ]dcf/i, 'rev_dcf'],
  [/f-score|forensic/i, 'fscore'],
  [/reinvestment/i, 'reinvest'],
  [/provision coverage|\bpcr\b/i, 'pcr'],
  [/cost-to-income/i, 'cost_to_income'],
];

export function infoTip(key) {
  const item = GLOSSARY[key];
  if (!item) return '';
  return `<span class="ar-tip-wrap"><button type="button" class="ar-tip-btn" data-tip-btn aria-label="Explain ${escapeHtml(item.title)}" aria-expanded="false">i</button><span class="ar-tip-pop" role="tooltip"><strong>${escapeHtml(item.title)}</strong><span>${escapeHtml(item.what)}</span><em>${escapeHtml(item.read)}</em></span></span>`;
}

export function matchGlossaryKey(label) {
  const text = String(label || '');
  const found = LABEL_MATCHERS.find(([re]) => re.test(text));
  return found ? found[1] : null;
}

export function labelWithTip(label) {
  const key = matchGlossaryKey(label);
  return key ? `${escapeHtml(label)} ${infoTip(key)}` : escapeHtml(label);
}

export const SECTOR_NUANCES = {
  PRIVATE_BANK: {
    title: 'What matters for Private Banks',
    whyDifferent: 'Standard EBITDA and Debt/Equity do not apply because deposits are raw material. Track loan distribution (retail vs corporate), low-cost CASA share, NIM spreads, and Net NPA buffer.',
    watchTerms: ['nim', 'casa', 'gnpa', 'ldr'],
  },
  PSU_BANK: {
    title: 'What matters for PSU Banks',
    whyDifferent: 'Treasury gains and legacy corporate write-backs can flatter headline PAT. Check core NIM, provision coverage, Net NPA, and Tier-1 capital adequacy for growth self-sufficiency.',
    watchTerms: ['gnpa', 'nnpa', 'tier1', 'nim'],
  },
  NBFC_HFC: {
    title: 'What matters for NBFCs & Housing Finance',
    whyDifferent: 'Unlike banks, NBFCs lack customer CASA deposits and borrow wholesale—so Debt/Equity runs higher naturally. Watch AUM mix (secured housing vs unsecured), borrowing cost, and Stage-3 credit cost.',
    watchTerms: ['aum', 'nim', 'gnpa', 'credit_cost'],
  },
  LIFE_INSURANCE: {
    title: 'What matters for Life Insurers',
    whyDifferent: 'Accounting PAT lags upfront policy acquisition costs, making P/E misleading. Evaluate Annualized Premium Equivalent (APE), VNB margin, Embedded Value, and 13th-month persistency.',
    watchTerms: ['embedded_value', 'vnb_margin', 'roe'],
  },
  GENERAL_INSURANCE: {
    title: 'What matters for General Insurers',
    whyDifferent: 'Underwriting profitability hinges on Combined Ratio (claims + expenses ÷ premiums). Below 100% lets investment float compound directly to equity.',
    watchTerms: ['combined_ratio', 'roe'],
  },
  ASSET_MANAGEMENT: {
    title: 'What matters for Asset Managers',
    whyDifferent: 'Asset-light fee businesses thrive on Equity AUM share, systematic SIP inflows, and net fee yield rather than debt or capex.',
    watchTerms: ['aum', 'fee_yield', 'roe'],
  },
  FINANCIAL_SERVICES: {
    title: 'What matters for Exchanges & Fee Platforms',
    whyDifferent: 'Exchanges, wealth managers, and brokers carry minimal debt and earn fee yields or transaction float with high operating leverage during volume surges.',
    watchTerms: ['aum', 'fee_yield', 'cfo_pat'],
  },
  HOLDING_COMPANY: {
    title: 'What matters for Holding Companies',
    whyDifferent: 'Standalone earnings mostly reflect dividends from operating stakes. Compare standalone debt vs stake value and long-term holding-company discount.',
    watchTerms: ['book_value', 'debt_equity'],
  },
  CONGLOMERATE: {
    title: 'What matters for Multi-Business Groups',
    whyDifferent: 'Consolidated leverage often blends capital-heavy infra/NBFC arms with cash-generative consumer or services units—evaluate segment-level returns separately.',
    watchTerms: ['roce', 'debt_equity', 'cfo_pat'],
  },
  EPC_CONTRACTOR: {
    title: 'What matters for EPC & Construction',
    whyDifferent: 'EPC firms commonly show higher Debt/Equity and stretched receivable days while funding project working capital and retention money. Track Order Book cover, CFO/PAT, and net working-capital debt.',
    watchTerms: ['order_book', 'receivable_days', 'cfo_pat', 'debt_equity'],
  },
  ENGINEERING_SERVICES: {
    title: 'What matters for Engineering & Water EPC',
    whyDifferent: 'Municipal and industrial turnkey awards carry lumpy milestone billing. Monitor order backlog mix, receivable days, and execution conversion into operating cash.',
    watchTerms: ['order_book', 'receivable_days', 'cfo_pat'],
  },
  CONCESSION_ASSETS: {
    title: 'What matters for Toll Roads & Concessions',
    whyDifferent: 'SPV-level project debt sits high early in concession life against multi-decade toll or annuity cash flows. Track consolidated cash generation, debt service, and remaining concession tenure.',
    watchTerms: ['debt_equity', 'cfo_pat', 'ebitda'],
  },
  RENEWABLE_EQUIPMENT: {
    title: 'What matters for Renewable Equipment & EPC',
    whyDifferent: 'Working capital swells ahead of turbine, solar, or smart-meter dispatches. Check order backlog durability, component margins, and receivable collections.',
    watchTerms: ['order_book', 'receivable_days', 'roce'],
  },
  IT_SERVICES: {
    title: 'What matters for IT Services',
    whyDifferent: 'Virtually zero debt puts focus on discretionary US/EU tech demand: track deal TCV wins, attrition trends, utilization, and CFO/PAT cash conversion above 85%.',
    watchTerms: ['tcv', 'attrition', 'receivable_days', 'cfo_pat'],
  },
  INTERNET_PLATFORM: {
    title: 'What matters for Internet Platforms',
    whyDifferent: 'High ESOP costs and customer acquisition spend can mask contribution margin recovery. Compare unit economics, MTU engagement, and cash burn vs net cash.',
    watchTerms: ['ebitda', 'cfo_pat', 'roce'],
  },
  GENERICS_FORMULATIONS: {
    title: 'What matters for Formulations Pharma',
    whyDifferent: 'Margins diverge sharply between sticky India branded chronic therapies and commoditized US generics. Track US specialty/ANDA filings, India growth, and USFDA compliance.',
    watchTerms: ['ebitda', 'roce', 'cfo_pat'],
  },
  API_BULK: {
    title: 'What matters for API & Bulk Drugs',
    whyDifferent: 'Customer destocking and China raw-material swings make quarterly margins cyclical. Watch plant utilization, backward integration, and capex payback.',
    watchTerms: ['ebitda', 'roce', 'ccc'],
  },
  CDMO_CRAMS: {
    title: 'What matters for CDMO / CRAMS',
    whyDifferent: 'Commercial-molecule scale-ups carry lumpy revenue across quarters alongside heavy upfront R&D capex. Track late-phase molecule pipeline and return on gross block.',
    watchTerms: ['roce', 'ebitda', 'cfo_pat'],
  },
  HOSPITALS: {
    title: 'What matters for Hospitals',
    whyDifferent: 'Mature hospitals enjoy sharp operating leverage once bed occupancy crosses 65%, while new greenfield towers temporarily dilute margins. Watch ARPOB, occupancy, and payor mix.',
    watchTerms: ['arpob', 'occupancy', 'roce'],
  },
  DIAGNOSTICS: {
    title: 'What matters for Diagnostics',
    whyDifferent: 'Asset-light hub-and-spoke networks scale on test volume, specialized B2C wellness mix, and disciplined lab expansion.',
    watchTerms: ['roce', 'ebitda', 'cfo_pat'],
  },
  MEDICAL_DEVICES: {
    title: 'What matters for Medical Devices',
    whyDifferent: 'Regulatory approvals and distributor working capital shape cash cycles; compare domestic hospital penetration vs export realization.',
    watchTerms: ['roce', 'ccc', 'cfo_pat'],
  },
  PHARMA_RND: {
    title: 'What matters for Clinical R&D Pharma',
    whyDifferent: 'Negative historical cash flows often reflect milestone-driven Phase-III trial burn rather than mature operations. Track licensing catalysts and net debt runway.',
    watchTerms: ['debt_equity', 'ebitda', 'mos'],
  },
  STEEL_INTEGRATED: {
    title: 'What matters for Integrated Steel',
    whyDifferent: 'EBITDA/tonne tracks captive iron-ore/coal spreads more closely than top-line revenue. Check net debt/EBITDA across downcycles before valuing expansion capex.',
    watchTerms: ['ebitda', 'debt_equity', 'roce'],
  },
  ALUMINIUM: {
    title: 'What matters for Aluminium',
    whyDifferent: 'Power/coal sourcing and alumina integration dictate global cost-curve position when LME prices swing.',
    watchTerms: ['ebitda', 'roce', 'debt_equity'],
  },
  ZINC_SILVER_MINING: {
    title: 'What matters for Zinc & Silver Mining',
    whyDifferent: 'High-margin underground mining and precious-metal by-products cushion base-metal cycles; track mine life, ore grades, and dividend payouts.',
    watchTerms: ['ebitda', 'roce', 'cfo_pat'],
  },
  COPPER_MINING: {
    title: 'What matters for Copper Producers',
    whyDifferent: 'Smelter treatment charges (TC/RC) and captive mine self-sufficiency decide margin resilience.',
    watchTerms: ['ebitda', 'roce'],
  },
  COAL_ORE_MINING: {
    title: 'What matters for Coal & Ore Mining',
    whyDifferent: 'Realisations hinge on FSA vs higher-margin e-auction volumes and stripping/overburden accounting.',
    watchTerms: ['ebitda', 'cfo_pat', 'roce'],
  },
  METAL_PRODUCTS: {
    title: 'What matters for Metal Processing',
    whyDifferent: 'Value-added pipes and fittings protect EBITDA/tonne spreads better than primary commodities, though inventory swings affect working capital.',
    watchTerms: ['ebitda', 'ccc', 'roce'],
  },
  DIVERSIFIED_RESOURCES: {
    title: 'What matters for Diversified Resources',
    whyDifferent: 'Consolidated leverage and parent dividend demands matter alongside commodity-by-commodity cash generation.',
    watchTerms: ['debt_equity', 'ebitda', 'roce'],
  },
};

function parseFirstRows(markdown) {
  const rows = [];
  for (const line of String(markdown || '').split('\n')) {
    if (!line.trim().startsWith('|')) continue;
    const cells = line.trim().replace(/^\|/, '').replace(/\|$/, '').split('|').map((c) => c.replace(/\[([^\]]+)\]\([^)]+\)/g, '$1').replace(/[*_`]/g, '').trim());
    if (!cells.every((c) => /^[:\-\s]+$/.test(c || '-'))) rows.push(cells);
  }
  return rows;
}

export function extractNuanceHighlights(company, subsectorItems = []) {
  const cards = [];
  const seen = new Set();
  for (const item of subsectorItems) {
    const rows = parseFirstRows(item.markdown);
    if (rows.length < 2) continue;
    const head = rows[0];
    const colIdx = head.length >= 2 ? 1 : -1;
    if (colIdx < 0) continue;
    for (const row of rows.slice(1)) {
      const label = row[0];
      const rawVal = row[colIdx];
      if (!label || !rawVal || /^(?:n\/a|—|-|unavailable|not (?:disclosed|captured))$/i.test(rawVal)) continue;
      if (label.length > 48 || rawVal.length > 36 || seen.has(label.toLowerCase())) continue;
      if (!/\d/.test(rawVal)) continue;
      seen.add(label.toLowerCase());
      cards.push({
        label,
        value: rawVal,
        period: head[colIdx] || item.name,
        sourceSection: item.name,
      });
      if (cards.length >= 4) return cards;
    }
  }
  const latestR = Object.keys(company.ratios || {}).sort().at(-1);
  if (latestR) {
    for (const [k, v] of Object.entries(company.ratios[latestR] || {})) {
      if (seen.has(k.toLowerCase()) || !/\d/.test(String(v))) continue;
      seen.add(k.toLowerCase());
      cards.push({ label: k, value: String(v), period: latestR, sourceSection: 'Ratios' });
      if (cards.length >= 4) break;
    }
  }
  return cards;
}

export function mountInfoTips(root) {
  if (!root || typeof root.addEventListener !== 'function') return;
  const closeAll = (except = null) => {
    root.querySelectorAll('.ar-tip-wrap.is-open').forEach((wrap) => {
      if (wrap === except) return;
      wrap.classList.remove('is-open');
      wrap.querySelector('.ar-tip-btn')?.setAttribute('aria-expanded', 'false');
    });
  };
  const clampPop = (wrap) => {
    const pop = wrap.querySelector('.ar-tip-pop');
    if (!pop || typeof pop.getBoundingClientRect !== 'function') return;
    pop.style.left = '50%';
    pop.style.right = 'auto';
    pop.style.transform = 'translateX(-50%)';
    const r = pop.getBoundingClientRect();
    if (!r.width) return;
    const vw = globalThis.innerWidth || 1200;
    const pad = 12;
    let shift = 0;
    if (r.left < pad) shift = pad - r.left;
    else if (r.right > vw - pad) shift = (vw - pad) - r.right;
    if (shift !== 0) pop.style.transform = `translateX(calc(-50% + ${Math.round(shift)}px))`;
  };
  root.addEventListener('click', (event) => {
    const btn = event.target.closest?.('[data-tip-btn]');
    if (!btn) {
      closeAll();
      return;
    }
    event.preventDefault();
    event.stopPropagation();
    const wrap = btn.closest('.ar-tip-wrap');
    const willOpen = !wrap.classList.contains('is-open');
    closeAll(willOpen ? wrap : null);
    wrap.classList.toggle('is-open', willOpen);
    btn.setAttribute('aria-expanded', String(willOpen));
    if (willOpen) clampPop(wrap);
  });
  root.addEventListener('pointerenter', (event) => {
    const wrap = event.target.closest?.('.ar-tip-wrap');
    if (wrap) clampPop(wrap);
  }, true);
  root.addEventListener('focusin', (event) => {
    const wrap = event.target.closest?.('.ar-tip-wrap');
    if (wrap) clampPop(wrap);
  });
  globalThis.addEventListener?.('keydown', (event) => {
    if (event.key === 'Escape') closeAll();
  });
}
