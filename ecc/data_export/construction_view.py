"""Construction research, rebuilt offline from reviewed official filing inputs.

Run: python ecc/data_export/construction_view.py, then export_research.py.
Common statements and illustrative FCFF reuse metals_view; sector measures use
unrounded NSE facts. Missing disclosures are never replaced with zero.
"""
import json
import re
import sys
from datetime import date
from pathlib import Path

from metals_view import build, md, money
import nse
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'web'))
from research_models import construction_execution

FOLDER = Path(__file__).resolve().parents[1] / 'content/construction'
SPECIAL = {
    'RITES': 'The audited consolidated balance sheet at 31 March 2026 separates ₹2,049.19 crore of client funds (₹460.98 crore of cash equivalents and ₹1,588.21 crore of other bank balances) from ₹896.96 crore of owned balances. Client funds cannot be added to shareholder value. An FCFF value per share requires a reconciliation of available owned cash, operating cash requirements, lease obligations and the capital supporting the forecast. [Audited consolidated statement of assets and liabilities](https://nsearchives.nseindia.com/corporate/RITES_19052026140611_OutcomeSigned.pdf).',
    'LT': 'Value the EPC operations and the owned interests in listed and unlisted businesses separately, with business-specific debt and ownership. A consolidated contractor DCF would mix financial-services balance sheets with industrial cash flow.',
    'IRB': 'Use concession-by-concession equity cash flows over the remaining concession life, sponsor stakes in the InvIT platforms, distributions, parent costs and debt. Do not capitalise a perpetual toll stream or count the full platform portfolio as owned equity.',
    'NBCC': 'Separate project-management fees, EPC work and real-estate/redevelopment exposure. The gross project pipeline is not fee revenue or equity value; client project funds are not surplus cash. No numeric group value is shown without that bridge.',
    'TECHNOE': 'Separate EPC cash flows from transmission, smart-meter and data-centre investments. Project commissioning, utilisation, remaining capex and ownership are needed before combining the parts.',
    'SWSOLAR': 'Separate the recovering EPC business from recurring O&M and legacy-project obligations. Contract-asset recoverability, guarantees and a sustainable cash margin are needed before using a terminal cash-flow value.',
}
HYBRIDS = {'ASHOKA', 'DBL', 'GRINFRA', 'HGINFRA', 'KNRCON', 'PNCINFRA'}
for _symbol in HYBRIDS:
    SPECIAL[_symbol] = ('Separate the contractor from its HAM/BOT or other project investments. Value the EPC operations and each owned project interest without double-counting intercompany construction revenue, SPV debt or disposal proceeds. Remaining equity commitments and concession-level cash flows are not fully modelled here, so a numeric consolidated DCF is withheld.')


def ratio(numerator, denominator):
    return numerator / denominator if numerator is not None and denominator is not None and denominator > 0 else None


def collection_stress(revenue, days):
    if revenue is None or revenue < 0 or days < 0:
        raise ValueError('Collection stress needs nonnegative revenue and delay days.')
    return revenue * days / 365


def mark_missing_cells(text):
    return '\n'.join(re.sub(r'(?<=\|)[ \t]+(?=\|)', ' Not captured ', line) if line.startswith('|') else line
                     for line in text.splitlines()) + '\n'


def series(data):
    facts = {tag: {(date.fromisoformat(a) if a else None, date.fromisoformat(b)): v for a, b, v in values}
             for tag, values in data['series'].items()}
    for period, reviewed in data.get('reviewed_cash_flow', {}).get('periods', {}).items():
        end = date.fromisoformat(period)
        facts['CashFlowsFromUsedInOperatingActivities'][(date(end.year - 1, 4, 1), end)] = reviewed['operating_cash']
    return facts


def reviewed_cash_flow(data, text):
    reviewed = data.get('reviewed_cash_flow')
    if not reviewed:
        return text
    table = [row[:] for row in data['capture']['tables']['cash-flow'][0]]
    clients = ['Client-fund cash flow, separately reported', *['Not reviewed'] * (len(table[0]) - 1)]
    operating_profit = data['capture']['tables']['profit-loss'][0]
    for period, facts in reviewed['periods'].items():
        label = 'Mar ' + period[:4]
        column = table[0].index(label)
        ebitda_column = operating_profit[0].index(label)
        ebitda = float(next(row[ebitda_column] for row in operating_profit if row[0] == 'Operating Profit').replace(',', ''))
        for row in table[1:]:
            if row[0] == 'Cash from Operating Activity':
                row[column] = f"{facts['operating_cash']:,.2f}"
            elif row[0].startswith('Free Cash Flow'):
                row[column] = f"{facts['operating_cash'] - facts['property_capex']:,.2f}"
            elif row[0] == 'CFO / Operating Profit':
                row[column] = f"{facts['operating_cash'] / ebitda:.1%}"
        clients[column] = f"{facts['client_fund_cash']:,.2f}"
    note = reviewed['note'] + f" [Audited consolidated cash flow, PDF page {reviewed['pdf_page']}]({reviewed['source']})."
    replacement = '## Cash flow\n' + md([*table, clients], '₹ crore') + '\n\n' + note + '\n\n'
    return re.sub(r'## Cash flow\n.*?(?=## Ratios)', lambda _: replacement, text, flags=re.S)


def annual_metrics(facts, year):
    end = date(year, 3, 31)
    sales = nse.year(facts, 'RevenueFromOperations', end)
    pat = nse.year(facts, 'ProfitLossForPeriod', end)
    cfo = nse.year(facts, 'CashFlowsFromUsedInOperatingActivities', end)
    receivables = nse.instant(facts, 'TradeReceivablesCurrent', end)
    return {'revenue': sales, 'pat': pat, 'cfo': cfo,
            'cfo_pat': ratio(cfo, pat),
            'receivable_days': None if ratio(receivables, sales) is None else receivables / sales * 365,
            'current_receivables': receivables}


def cash_sections(data, symbol):
    facts = series(data)
    years = (2024, 2025, 2026)
    metrics = [annual_metrics(facts, y) for y in years]
    fmt = lambda v: 'Not captured' if v is None else f'{v:,.1f}'
    rows = [['₹ crore unless stated', *[f'Mar {y}' for y in years]],
            ['Revenue', *[fmt(m['revenue']) for m in metrics]],
            ['Profit after tax', *[fmt(m['pat']) for m in metrics]],
            ['Operating cash flow', *[fmt(m['cfo']) for m in metrics]],
            ['CFO / positive PAT (x)', *[fmt(m['cfo_pat']) for m in metrics]],
            ['Current trade receivables', *[fmt(m['current_receivables']) for m in metrics]],
            ['Current receivable days (year-end)', *[fmt(m['receivable_days']) for m in metrics]],
            ['ROE %', 'Not captured', 'Not captured', data['capture']['headline_ratios'].get('ROE') or 'Not captured']]
    out = ['## Cash conversion', md(rows), '',
           'Consolidated full-year figures. FY26 ROE reuses the existing filing-derived headline calculation; historical ROE is not separately captured. CFO / PAT is not meaningful when PAT is zero or negative. Receivable days use year-end current trade receivables divided by annual revenue × 365; they exclude separately classified contract assets and non-current retention balances. This is not a complete cash-conversion cycle. Three annual periods avoid reading a seasonal quarter as a full year.',
           '', '## Debt and project funding',
           md([['Measure', 'Mar 2026 · consolidated (₹ crore)', 'Read it as'],
               *[[label, fmt(nse.instant(facts, tag, date(2026, 3, 31))), meaning] for tag, label, meaning in [
                   ('BorrowingsCurrent', 'Current borrowings', 'Includes group subsidiaries; not a parent-only debt number.'),
                   ('BorrowingsNoncurrent', 'Non-current borrowings', 'Project debt may be ring-fenced; do not automatically treat it as parent recourse.'),
                   ('CashAndCashEquivalents', 'Cash and cash equivalents', 'A group balance does not establish that cash is available to the parent.'),
                   ('BankBalanceOtherThanCashAndCashEquivalents', 'Other bank balances', 'May include margin money and restricted deposits; not deducted as unrestricted surplus cash.'),
               ]]]), '',
           'Guarantees, letters of credit, retention money and disputed claims need the annual-report notes. The results-XBRL schema does not separately capture all of them: amounts are not assumed to be zero or added to debt indiscriminately. A bank guarantee is contingent exposure, not automatically a drawn borrowing. See the company-specific execution disclosures and the original annual report.']
    if data.get('reviewed_cash_flow'):
        out += ['', data['reviewed_cash_flow']['note']]
    if symbol not in {'LT', 'IRB', 'NBCC'}:
        revenue = metrics[-1]['revenue']
        if revenue is not None and revenue >= 0:
            out += ['', '## Collection-delay sensitivity',
                    md([['Additional collection delay', 'Additional cash tied up (₹ crore)', 'Assumption'],
                        *[[f'{d} days', fmt(collection_stress(revenue, d)), 'FY26 consolidated revenue × delay / 365'] for d in (15, 30, 60)]]),
                    '', 'A mechanical funding sensitivity, not a forecast or a price target. It holds annual revenue, supplier terms, advances and project mix constant and assumes the extra delay applies to all revenue. Actual borrowing need depends on contract billing, retention release, customer advances, client-funded accounts and available liquidity. It does not change the FCFF model or imply a loss of revenue.']
    return '\n'.join(out) + '\n'


def written_report(symbol, notes, data):
    c = data['capture']; metrics = annual_metrics(series(data), 2026)
    source = notes['source']
    out = [f"# {data['registry']['name']}: research", '## Summary', notes['intro'], '',
           f"Business model: **{notes['model']}**. Financials are consolidated unless a source row explicitly says standalone. Research checked {data['captured']}; operating disclosures keep their own as-of dates.", '',
           md([['Headline', 'Value', 'Read it as'],
               ['FY26 revenue', f"₹{money(metrics['revenue'])} crore", 'Revenue from operations; not total income.'],
               ['FY26 PAT', f"₹{money(metrics['pat'])} crore", 'Includes the filed group scope and exceptional effects.'],
               ['FY26 operating cash flow', f"₹{money(metrics['cfo'])} crore", 'Cash after the working-capital movement; compare with profit.'],
               [notes['facts'][0][0], notes['facts'][0][1], notes['facts'][0][3]]]), '',
           '## Observations',
           md([['Point', 'Pro / Con', 'The number', 'What it means (plain English)', 'Sector context'],
               *[[title, kind, evidence, meaning, context] for title, kind, evidence, meaning, context in notes['observations']]]), '',
           '## Order book and execution',
           md([['Disclosure', 'Reported value', 'Period / scope', 'Why it matters', 'PDF page'], *notes['facts']]), '',
           f"Source: [{source['title']}]({source['url']}), published {source['date']}. Page references count PDF pages, including any exchange cover letter. Awarded backlog, L1 positions and later wins remain separate; no completion date is inferred from order-book size.", '',
           '## Execution risks and commitments',
           md([['Exposure', 'What to check', 'Why it matters'], *notes['execution']]), '',
           '## Prospects and risks', '### Prospects', *['- '+x for x in notes['prospects']],
           '### Risks', *['- '+x for x in notes['risks']], '', '## Sources',
           f"- [{source['title']} · filed {source['date']}]({source['url']})",
           *[f"- [{x['label']}]({x['url']})" for x in c['documents'] if x['label']=='Annual Report 2026'],
           f"- [Official NSE close · {c['valuation_close']['date']}]({c['valuation_close']['url']})",
           *[f"- [NSE results · {period}]({url})" for period,url in c['quarter_sources'].items() if period in ('Mar 2024','Mar 2025','Mar 2026','Jun 2026','Sep 2026')]]
    if data.get('reviewed_cash_flow'):
        out += [f"- [Audited consolidated cash-flow classification, PDF page {data['reviewed_cash_flow']['pdf_page']}]({data['reviewed_cash_flow']['source']})"]
    return '\n'.join(out) + '\n'


def main():
    notes = json.loads((FOLDER / 'notes.json').read_text(encoding='utf-8'))
    inputs = {p.stem: json.loads(p.read_text(encoding='utf-8')) for p in (FOLDER / 'inputs').glob('*.json')}
    assert set(inputs) == set(notes) and len(notes) == 20
    peers = {s: {'capture':d['capture'], 'series':series(d), 'registry':d['registry']} for s,d in inputs.items()}
    cfg = {'out': FOLDER/'generated', 'normal':'normal-year', 'standalone':set(), 'no_model':set(SPECIAL),
           'custom': {s:['## Forecast',reason,'## Valuation',reason,'## Scenarios',
                         'Execution improves when awards become executable work and cash collections fund new commitments. The downside is delayed certification, cost overruns, trapped cash or project-equity calls. No numeric share-price scenarios are shown without the business-specific valuation inputs.'] for s,reason in SPECIAL.items()},
           'figures':{}, 'explained':{},
           'ratio_note':'For contractors, a historical margin alone does not establish contract recoverability or the cash needed to finish a project.',
           'ev_note':'; this is a group accounting multiple, not a concession NAV',
           'upside_reason':'better execution, sustained margins and cash collection, or value in project interests not separately priced here',
           'scenario_note':'These are margin/growth sensitivities of the shared FCFF framework. They do not simulate appointed dates, project claims or individual concession cash flows.'}
    cfg['out'].mkdir(exist_ok=True)
    for symbol, data in inputs.items():
        cash = [annual_metrics(peers[symbol]['series'], y)['cfo'] for y in (2024,2025,2026)]
        if all(x is not None and x < 0 for x in cash):
            cfg['no_model'].add(symbol)
            perimeter = SPECIAL.get(symbol, '')
            cfg['custom'][symbol]=['## Forecast',('Operating cash flow was negative in all three captured annual periods. A stable cash-generating base is not established. '+perimeter).rstrip(),
                                  '## Valuation',('No numeric DCF is shown until the operating-cash shortfall and contract recoverability are reconciled. '+perimeter).rstrip(),
                                  '## Scenarios','Recovery requires cash collection and profitable execution; revenue growth alone is insufficient.']
    texts = {s: reviewed_cash_flow(d, build(s,d['registry']['name'],notes[s]['model'],date.fromisoformat(d['capture']['valuation_close']['date']),peers,cfg))
             for s,d in inputs.items()}
    execution_inputs = {}
    for symbol,data in inputs.items():
        if 'Value per share (base case)' in texts[symbol]:continue
        metrics=annual_metrics(peers[symbol]['series'],2026)
        table=data['capture']['tables']['profit-loss'][0];column=table[0].index('Mar 2026')
        ebitda=float(next(r[column] for r in table if r[0]=='Operating Profit').replace(',',''))
        assert metrics['revenue'] is not None and metrics['cfo'] is not None and ebitda>0,symbol
        reference={'revenue':metrics['revenue'],'ebitda':ebitda,'cfo':metrics['cfo'],'period':'2026-03-31','basis':'Consolidated',
                   'source':data['capture']['quarter_sources']['Mar 2026']}
        if data.get('reviewed_cash_flow'):
            reference.update(source=data['reviewed_cash_flow']['source'], sourceNote=data['reviewed_cash_flow']['note'])
        execution_inputs[symbol]=reference
        config=construction_execution.config(reference)
        projection=md([['Historical period','Revenue (₹ crore)','EBITDA (₹ crore)','Operating cash (₹ crore)'],
                       ['FY26',money(reference['revenue']),money(ebitda),money(reference['cfo'])]])
        forecast='## Forecast\nNo company forward forecast is inferred from this historical reference. The figures below are FY26 actual inputs, not estimates for later years.\n\n'+projection+'\n\n'+config['note']+'\n\n'
        scenario_rows=[]
        fields={f['key']:f['base'] for f in config['fields']}
        for label,g,m,c,f in [('Slower growth + funding stress',-5,-2,-20,reference['revenue']*.1),('Historical reference',0,0,0,0),('Higher growth + operating shifts',5,2,20,0)]:
            changes={'growth':g,'margin':max(-50,min(80,fields['margin']+m)),'conversion':max(-600,min(600,fields['conversion']+c)),'funding':f}
            result=construction_execution.calculate(config,changes)
            scenario_rows.append([label,f'{g}%',f"{changes['margin']:.2f}%",f"{changes['conversion']:.2f}%",money(f),money(result['cumulativeCash'])])
        scenarios='## Scenarios\n'+md([['Case','Revenue change vs reference','EBITDA margin','CFO / EBITDA','Extra working capital (₹ crore)','Reference-period operating cash (₹ crore)'],*scenario_rows])+'\n\nSingle-period hypothetical sensitivities, not future-year forecasts, probabilities or management targets. The slower-execution case ties up cash equal to 10% of reference revenue without estimating collection days. No additional years are inferred. Edit these assumptions in Scenario lab.\n\n'
        texts[symbol]=re.sub(r'## Forecast\n.*?(?=## Valuation)',lambda _:forecast,texts[symbol],flags=re.S)
        texts[symbol]=re.sub(r'## Scenarios\n.*?(?=## Reconciliation)',lambda _:scenarios,texts[symbol],flags=re.S)
    (FOLDER/'execution_inputs.json').write_text(json.dumps(execution_inputs,ensure_ascii=False,indent=2),encoding='utf-8')
    for symbol, data in inputs.items():
        group = notes[symbol]['model']
        screen = md([['Company', 'Price (₹)', 'Market cap (₹ crore)', 'P/E', 'EV / EBITDA', 'TTM margin', 'Normal margin', 'ROCE', 'ROE', 'Net debt / EBITDA', 'FY26 sales growth'],
                     *[peers[s]['screen'] for s in inputs if notes[s]['model']==group]])
        (FOLDER/f'{symbol}.md').write_text(written_report(symbol,notes[symbol],data),encoding='utf-8')
        text = texts[symbol]+'\n'+cash_sections(data,symbol)+'\n## Peer screen\n'+group+'; financial multiples only, not a ranking of contract quality. Different business models are separated.\n\n'+screen+'\n'
        text = text.replace('## Quarterly', 'Statement cells marked “Not captured” mean the field was not extracted from the results filing, not that it was zero. Market capitalisation and per-share ratios use the filing-derived share base and the dated NSE close. Company operating disclosures can have an earlier as-of date than the financial results.\n\n## Quarterly',1)
        (cfg['out']/f'{symbol}.md').write_text(mark_missing_cells(text),encoding='utf-8')
        print('Wrote',symbol,flush=True)


if __name__=='__main__':
    main()
