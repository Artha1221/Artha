"""Build IT research statements offline; --capture refreshes the dated NSE inputs first."""
import argparse
import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT/'test'))
import capture_it_services_official as cap
import nse
from metals_view import md

FOLDER = ROOT/'ecc/content/it-services'
CHECKED = date(2026, 11, 5)
GROUPS = {
    'Engineering R&D': {'CYIENT','KPITTECH','LTTS','TATAELXSI','TATATECH'},
    'BPO and knowledge operations': {'ECLERX','FSL'},
    'Healthcare operations': {'IKS','SAGILITY'},
    'Software products': {'INTELLECT','OFSS'},
    'AI and analytics': {'FRACTAL'},
}


def profiles():
    rows=json.loads((ROOT/'ecc/web/data/registry.json').read_text(encoding='utf-8'))
    return {r[0]: {'name':r[1], 'family':next((group for group,symbols in GROUPS.items() if r[0] in symbols),'IT consulting and services')}
            for r in rows if r[3]=='IT_SERVICES'}


def capture(symbol, name):
    basis='Consolidated'
    files=nse.filings(symbol, True)
    if not files:
        basis,files='Standalone',nse.filings(symbol, False)
    files={end:url for end,url in files.items() if date(2021,1,1)<=end<=CHECKED}
    if not files:
        raise ValueError(symbol+': no official results filings')
    facts={}
    for end,url in files.items():
        for tag,values in nse.facts(url,end,fiscal_start_month=1 if symbol=='HEXT' else 4).items():
            facts.setdefault(tag,{}).update(values)
    return {'symbol':symbol,'name':name,'basis':basis,'checked':CHECKED.isoformat(),
            'fiscal_year_end_month':12 if symbol=='HEXT' else 3,
            'filings':{end.isoformat():url for end,url in files.items()},
            'series':{tag:[[a.isoformat() if a else None,b.isoformat(),v] for (a,b),v in values.items()] for tag,values in facts.items()}}


def series(data):
    return {tag:{(date.fromisoformat(a) if a else None,date.fromisoformat(b)):v for a,b,v in rows} for tag,rows in data['series'].items()}


def ratio(numerator, denominator):
    return numerator/denominator if numerator is not None and denominator is not None and denominator>0 else None


def number(value):
    return 'Not captured' if value is None else f'{value:,.2f}'


def statement_table(columns, percentage_rows=(), unit='₹ crore unless stated'):
    return md([[unit, *columns], *[
        [label,*[('Not captured' if columns[p][label] is None else f'{columns[p][label]:.1%}' if label in percentage_rows else number(columns[p][label])) for p in columns]]
        for label in next(iter(columns.values()))]]) if columns else 'No full periods were captured in the checked exchange filings.'


def financials(data):
    symbol=data['symbol'];facts=series(data);files=data['filings']
    year_ends=sorted({b for a,b in facts.get('RevenueFromOperations',{}) if a and 360<(b-a).days<370 and b.month==data['fiscal_year_end_month']})[-6:]
    quarter_ends=sorted({b for a,b in facts.get('RevenueFromOperations',{}) if a and 80<(b-a).days<100})[-8:]
    annual={cap.mon(end):cap.pnl(facts,nse.year,end) for end in year_ends}
    quarterly={cap.mon(end):cap.pnl(facts,nse.quarter,end) for end in quarter_ends}
    balances={}
    for end in sorted({date.fromisoformat(e) for e in files if nse.instant(facts,'Assets',date.fromisoformat(e)) is not None})[-8:]:
        balances[cap.mon(end)]={label:nse.instant(facts,tag,end) for label,tag in [
            ('Total assets','Assets'),('Equity capital','EquityShareCapital'),('Other equity','OtherEquity'),
            ('Current borrowings','BorrowingsCurrent'),('Non-current borrowings','BorrowingsNoncurrent'),
            ('Cash and cash equivalents','CashAndCashEquivalents'),('Current investments','CurrentInvestments'),
            ('Current trade receivables','TradeReceivablesCurrent'),('Current contract assets','ContractAssetsCurrent'),
            ('Current lease liabilities','LeaseLiabilitiesCurrent'),('Non-current lease liabilities','LeaseLiabilitiesNoncurrent')]}
    cash,ratios={},{}
    for end in year_ends:
        get=lambda tag:nse.year(facts,tag,end)
        revenue,pat=get('RevenueFromOperations'),get('ProfitLossForPeriod')
        cfo,ppe,intangible=get('CashFlowsFromUsedInOperatingActivities'),get('PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities'),get('PurchaseOfIntangibleAssetsClassifiedAsInvestingActivities')
        capex=ppe+intangible if ppe is not None and intangible is not None else None
        receivables=nse.instant(facts,'TradeReceivablesCurrent',end)
        cash[cap.mon(end)]={'Operating cash flow':cfo,'Investing cash flow':get('CashFlowsFromUsedInInvestingActivities'),
            'Financing cash flow':get('CashFlowsFromUsedInFinancingActivities'),'PPE purchases':ppe,'Intangible purchases':intangible,
            'FCF · CFO less PPE and intangible purchases':cfo-capex if cfo is not None and capex is not None else None}
        ratios[cap.mon(end)]={'CFO / positive PAT (x)':ratio(cfo,pat),
            'Current trade-receivable days · year-end':ratio(receivables,revenue)*365 if ratio(receivables,revenue) is not None else None}
    bars=json.loads((ROOT/'ecc/web/data/prices'/f'{symbol}.json').read_text())
    price_day=datetime.fromtimestamp(bars[-1][0],timezone.utc).date()
    last_year=year_ends[-1] if year_ends else None
    profit_tag='ProfitLossForPeriod' if data['basis']=='Standalone' else 'ProfitOrLossAttributableToOwnersOfParent'
    parent_profit=nse.year(facts,profit_tag,last_year) if last_year else None
    profile=[['Measure','Value','Basis'],['Business model',profiles()[symbol]['family'],'Operating peers differ from taxonomy labels'],
             ['NSE close',f'₹{bars[-1][4]:,.2f}',f'{price_day.isoformat()} · historical snapshot'],
             ['Latest captured results',max(files),data['basis']],
             ['Most recent complete financial year',last_year.isoformat() if last_year else 'Not captured','Calendar year for HEXT; March year-end for other companies']]
    if last_year:
        profile += [['Annual revenue',number(nse.year(facts,'RevenueFromOperations',last_year))+' crore',last_year.isoformat()],
                    ['Annual net profit' if data['basis']=='Standalone' else 'Annual profit attributable to parent',number(parent_profit)+' crore' if parent_profit is not None else 'Not captured',last_year.isoformat()]]
    source_links='\n'.join(f'- [NSE financial filing · period ended {end}]({url})' for end,url in files.items())
    out=[f'# {data["name"]}: official financial history','## Profile and quote',
         f"Research checked {data['checked']}. Statements are {data['basis'].lower()}. The quotation retains the website's own dated NSE snapshot; operating metrics have their separately labelled periods.",md(profile),
         '## Quarterly',statement_table(quarterly,('OPM %','Tax %')),
         'Operating profit above is a calculated EBITDA proxy: operating revenue minus expenses excluding finance cost and depreciation/amortisation. It is not the issuer’s adjusted EBIT or adjusted EBITDA. Net Profit includes non-controlling interests where present. EPS is as filed and is not back-adjusted for later corporate actions.',
         '## Annual',statement_table(annual,('OPM %','Tax %')),
         'Only full annual periods actually captured from exchange filings are shown. Short listing history is not filled with estimates. Hexaware uses a December financial year; the other companies use March. Historical acquisitions, disposals and restatements can change the reporting perimeter.',
         '## Balance sheet',statement_table(balances),
         'Contract assets and unbilled revenue are not interchangeable with invoiced trade receivables. A missing XBRL tag is marked Not captured, rather than zero or a claim that the company has no such asset.',
         '## Cash flow',statement_table(cash),
         'FCF is calculated only when CFO and both PPE and intangible purchases were extracted. It excludes acquisitions, debt repayments and distributions. This definition can differ from management’s adjusted free-cash-flow or cash-conversion definition; see the company-specific cash discussion.',
         '## Ratios',statement_table(ratios,unit='Ratio (x) or days'),
         'CFO / PAT uses statutory profit on the same accounting basis and is not calculated for zero or negative profit. Year-end current trade-receivable days = closing current receivables / full-year revenue × 365. This is not management DSO and excludes separately classified unbilled revenue/contract assets.',
         '## Reconciliation',
         'Financial tables are reconstructed from the linked exchange XBRL filings, without replacing missing facts with zero. Compare group statutory results with the operating deck’s business perimeter before using a segment margin or growth rate. Reported/adjusted profit, continuing/discontinued operations, CC/reported growth and organic/acquired growth must remain separate.',
         '## Sources',source_links,
         f'- [NSE bhavcopy · dated quote {price_day.isoformat()}]({nse.BHAV.format(price_day)})']
    return '\n\n'.join(out)+'\n'


def peer_screen(symbol, inputs, members):
    rows=[['Company','Accounting basis','Annual period','Revenue · ₹ crore','Net profit · ₹ crore','CFO · ₹ crore','CFO / positive PAT · x']]
    for peer,meta in members.items():
        if meta['family']!=members[symbol]['family']:
            continue
        data=inputs[peer];facts=series(data)
        ends=[b for a,b in facts.get('RevenueFromOperations',{}) if a and 360<(b-a).days<370 and b.month==data['fiscal_year_end_month']]
        if not ends:
            continue
        end=max(ends);pat=nse.year(facts,'ProfitLossForPeriod',end);cfo=nse.year(facts,'CashFlowsFromUsedInOperatingActivities',end)
        rows.append([meta['name'],data['basis'],end.isoformat(),number(nse.year(facts,'RevenueFromOperations',end)),number(pat),number(cfo),number(ratio(cfo,pat))])
    return '\n\n## Peer screen\n\n'+md(rows)+'\n\nPeers share an operating model, not necessarily the same fiscal year or accounting adjustments. Dates and consolidated/standalone scope are shown per row. Do not compare Hexaware’s calendar year with a March financial year as if the periods match; the Compare tool requires common periods and the same accounting basis. Source: each peer’s linked NSE financial filings.\n'


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--capture',action='store_true')
    args=parser.parse_args()
    members=profiles();assert len(members)==24
    (FOLDER/'inputs').mkdir(parents=True,exist_ok=True)
    (FOLDER/'generated').mkdir(exist_ok=True)
    inputs={}
    for symbol,profile in members.items():
        path=FOLDER/'inputs'/f'{symbol}.json'
        if args.capture:
            path.write_text(json.dumps(capture(symbol,profile['name']),ensure_ascii=False,indent=1),encoding='utf-8')
        data=json.loads(path.read_text(encoding='utf-8'))
        assert data['symbol']==symbol and data['checked']==CHECKED.isoformat(),symbol
        inputs[symbol]=data
    for symbol,data in inputs.items():
        (FOLDER/'generated'/f'{symbol}.md').write_text(financials(data)+peer_screen(symbol,inputs,members),encoding='utf-8')
    for symbol,profile in members.items():
        profile['fiscal_year_end_month']=inputs[symbol]['fiscal_year_end_month']
    (ROOT/'ecc/web/data/it_services_profiles.json').write_text(json.dumps(members,ensure_ascii=False),encoding='utf-8')
    print(f'Built financial histories for {len(members)} IT-services companies.')


if __name__=='__main__':
    main()
