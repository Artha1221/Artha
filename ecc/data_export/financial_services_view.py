"""Capture official financial-company statements; rebuild the research offline by default."""
import argparse
import csv
import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timezone
from pathlib import Path

import nse
from it_services_view import number, series, statement_table
from metals_view import md

ROOT = Path(__file__).resolve().parents[2]
FOLDER = ROOT / 'ecc/content/financial-services'
CHECKED = date(2026, 11, 7)
GROUPS = {
    'Housing finance': 'AADHARHFC AAVAS APTUS BAJAJHFL CANFINHOME HOMEFIRST LICHSGFIN PNBHOUSING SAMMAANCAP',
    'Gold lending': 'MANAPPURAM MUTHOOTFIN',
    'Vehicle and diversified lending': 'BAJFINANCE CGCL CHOLAFIN HDBFS IIFL LTF M&MFIN PIRAMALFIN POONAWALLA SHRIRAMFIN SUNDARMFIN TATACAP',
    'Infrastructure finance': 'HUDCO IRFC PFC RECLTD IREDA',
    'Microfinance': 'CREDITACC',
    'Secured small-business lending': 'FIVESTAR',
    'Credit cards': 'SBICARD',
    'Diversified financial businesses': 'IFCI JIOFIN JMFINANCIL',
    'Financial holdings': 'ABCAPITAL BAJAJFINSV CHOLAHLDNG MFSL AIIL BAJAJHLDNG TATAINVEST',
    'Wealth management': '360ONE ANANDRATHI NUVAMA',
    'Broking and diversified capital markets': 'ANGELONE CHOICEIN MOTILALOFS GROWW',
    'Securities and commodity exchanges': 'BSE MCX',
    'Power exchange': 'IEX',
    'Fund administration': 'CAMS KFINTECH',
    'Depository': 'CDSL',
    'Ratings and analytics': 'CRISIL',
    'Payments': 'PAYTM PINELABS',
    'Insurance distribution': 'POLICYBZR',
}


def profiles():
    names = {'ASSET_MANAGEMENT': 'Asset management', 'LIFE_INSURANCE': 'Life insurance',
             'GENERAL_INSURANCE': 'General insurance'}
    with (ROOT / 'companies/registry.csv').open(encoding='utf-8') as source:
        rows = list(csv.DictReader(source))
    result = {}
    for row in rows:
        if row['sector'] != 'Financial Services' or row['subtype'] in ('PRIVATE_BANK', 'PSU_BANK'):
            continue
        symbol = row['ticker'].removesuffix('.NS')
        family = next((k for k,v in GROUPS.items() if symbol in v.split()), names.get(row['subtype']))
        assert family, symbol
        if symbol == 'GICRE': family = 'Reinsurance'
        if symbol == 'STARHEALTH': family = 'Health insurance'
        result[symbol] = {'name': row['name'], 'family': family, 'subtype': row['subtype'],
                          'fiscal_year_end_month':12 if symbol == 'CRISIL' else 3}
    return result


def capture(symbol, profile):
    # Licensed insurers' solvency and policyholder statements belong to the standalone entity.
    consolidated = profile['subtype'] not in ('LIFE_INSURANCE', 'GENERAL_INSURANCE')
    files = nse.filings(symbol, consolidated)
    if not files:
        consolidated = not consolidated
        files = nse.filings(symbol, consolidated)
    if files and max(files) < date(2026,3,31):
        alternative = nse.filings(symbol,not consolidated)
        if alternative and max(alternative) > max(files):
            consolidated,files = not consolidated,alternative
    files = {end:url for end,url in files.items() if date(2023,1,1) <= end <= CHECKED}
    if not files:
        raise ValueError(symbol + ': no official results filings captured')
    facts, errors = {}, {}
    for end,url in files.items():
        try:
            for tag,values in nse.facts(url,end,fiscal_start_month=1 if profile['fiscal_year_end_month']==12 else 4).items():
                facts.setdefault(tag, {}).update(values)
        except (OSError, ValueError) as error:
            errors[end.isoformat()] = str(error)
    return {'symbol':symbol, 'name':profile['name'], 'basis':'Consolidated' if consolidated else 'Standalone',
            'checked':CHECKED.isoformat(), 'filings':{e.isoformat():u for e,u in files.items()}, 'capture_errors':errors,
            'series':{t:[[a.isoformat() if a else None,b.isoformat(),v] for (a,b),v in values.items()] for t,values in facts.items()}}


def first(facts, getter, end, tags):
    return next((v for tag in tags if (v := getter(facts,tag,end)) is not None), None)


def equity(facts, end):
    result = first(facts,nse.instant,end,['Equity'])
    if result is not None: return result
    capital = first(facts,nse.instant,end,['EquityShareCapital','PaidUpEquityShareCapital','PaidUpEquityCapital'])
    reserves = first(facts,nse.instant,end,['OtherEquity','ReservesAndSurplus'])
    return capital + reserves if capital is not None and reserves is not None else None


def rows(profile):
    profit = ('Net profit', ['ProfitLossForPeriod','ProfitLossAfterTaxAndExtraordinaryItems','ProfitLossAfterTax'])
    if profile['subtype'] == 'LIFE_INSURANCE':
        return [('Gross premium income',['GrossPremiumIncome']), ('Net premium income',['NetPremiumIncome']),
                ('First-year premium',['IncomeFirstYearPremium']), ('Renewal premium',['IncomeRenewalPremium']),
                ('Single premium',['IncomeSinglePremium']), profit]
    if profile['subtype'] == 'GENERAL_INSURANCE':
        return [('Gross premiums written',['GrossPremiumsWritten']), ('Net premiums written',['NetPremiumWritten']),
                ('Net premium earned',['PremiumEarned']), ('Claims incurred',['IncurredClaims']), profit]
    result = [('Revenue from operations',['RevenueFromOperations']), ('Other income',['OtherIncome'])]
    if profile['subtype'] == 'NBFC_HFC':
        result += [('Interest earned',['InterestEarned','InterestIncome']), ('Finance costs',['FinanceCosts']),
                   ('Impairment of financial instruments',['ImpairmentOnFinancialInstruments'])]
    return result + [profit, ('Profit attributable to parent',['ProfitOrLossAttributableToOwnersOfParent']),
                     ('Basic EPS · ₹',['BasicEarningsLossPerShareFromContinuingAndDiscontinuedOperations','BasicEarningsLossPerShare'])]


def periods(facts, profile, annual=True):
    tags = rows(profile)[0][1]
    return sorted({b for tag in tags for a,b in facts.get(tag,{}) if a and
                   (360 < (b-a).days < 370 and b.month == profile['fiscal_year_end_month'] if annual else 80 < (b-a).days < 100)})


def valuation(profile):
    subtype, family = profile['subtype'],profile['family']
    if family == 'Financial holdings' or family == 'Diversified financial businesses':
        method = 'Use a sum-of-the-parts or ownership-adjusted NAV bridge. Value each operating subsidiary using its own business model and retain the stake percentage, valuation date, minority interests, parent debt, tax and holding-company costs. Listed stakes and the same consolidated earnings cannot both be added as separate assets. Any holding-company discount is an assumption, not cash that a shareholder can necessarily realize.'
    elif subtype == 'NBFC_HFC':
        method = 'Use an equity model, such as residual income or a justified price-to-book analysis, tied to sustainable ROE, cost of equity, loan losses and capital needed for growth. Reconcile opening book equity, retained earnings, distributions and new share issuance. Managed AUM is not equity value. Borrowings are an operating funding input; subtracting all lender debt from an industrial FCFF valuation would distort the business.'
    elif subtype == 'LIFE_INSURANCE':
        method = 'Read price-to-embedded-value and the value of new business alongside operating ROEV, persistency, product mix and the assumptions used to calculate future policy profits. Separate economic variances from operating value creation. Embedded value is not statutory book equity or cash available for dividends, and VNB should not be added twice to a valuation that already capitalizes future new business.'
    elif subtype == 'GENERAL_INSURANCE':
        method = 'Relate book value and normalized earnings to sustainable underwriting returns, investment income, reserve adequacy, reinsurance exposure and solvency capital. Stress adverse claims development and catastrophes before assuming a stable ROE. Premium volume is not profit, and a low price-to-book ratio does not compensate automatically for under-reserved liabilities.'
    elif subtype == 'ASSET_MANAGEMENT':
        method = 'Value normalized recurring fee earnings with explicit market levels, net flows, product mix, fee yield, distribution cost and required capital. Separate treasury gains and surplus corporate investments from operating profit; add surplus assets only once. AUM belongs to investors and is not an asset that can be added to the fund manager’s equity value.'
    elif family == 'Payments' or family == 'Insurance distribution':
        method = 'Connect transaction or distribution volume to realized take rate, contribution profit, acquisition and servicing cost, cash earnings and dilution. Separate incentives, treasury income and non-recurring gains from recurring unit economics. GMV, premium distributed and customer balances are not corporate revenue or freely available cash.'
    else:
        method = 'Value normalized recurring fee earnings and corporate cash on a consistent ownership basis. Stress client activity, fee realization, operating leverage and regulatory changes rather than capitalizing a peak-volume quarter. Keep treasury gains and investments separate from operating earnings; client assets, clearing collateral and serviced AUM are not unrestricted corporate cash.'
    return method + ' No calibrated Artha intrinsic value is published here: the company-specific research and official history supply evidence, but a complete forward model and equity bridge are unavailable. Dated publisher targets and EPS sensitivities are separate opinions and calculations.'


def financials(data, profile):
    facts = series(data)
    annual_ends, quarter_ends = periods(facts,profile), periods(facts,profile,False)[-8:]
    def statements(ends, getter):
        return {e.strftime('%b %Y'):{label:first(facts,getter,e,tags) for label,tags in rows(profile)} for e in ends}
    annual, quarterly = statements(annual_ends,nse.year), statements(quarter_ends,nse.quarter)
    balances, cash = {}, {}
    insurer = profile['subtype'] in ('LIFE_INSURANCE','GENERAL_INSURANCE')
    for end in sorted({b for a,b in facts.get('Assets',{}) if a is None})[-8:]:
        values = {'Total assets as filed': nse.instant(facts,'Assets',end)}
        if not insurer:
            values.update({'Total equity':equity(facts,end), 'Loans on balance sheet':nse.instant(facts,'Loans',end),
                           'Debt securities':nse.instant(facts,'DebtSecurities',end),
                           'Borrowings excluding debt securities':nse.instant(facts,'Borrowings',end),
                           'Cash and cash equivalents':nse.instant(facts,'CashAndCashEquivalents',end)})
        balances[end.strftime('%b %Y')] = values
    for end in annual_ends:
        cash[end.strftime('%b %Y')] = {label:nse.year(facts,tag,end) for label,tag in [
            ('Operating cash flow','CashFlowsFromUsedInOperatingActivities'),
            ('Investing cash flow','CashFlowsFromUsedInInvestingActivities'),
            ('Financing cash flow','CashFlowsFromUsedInFinancingActivities')]}
    bars_path = ROOT/'ecc/web/data/prices'/f'{data["symbol"]}.json'
    bars = json.loads(bars_path.read_text()) if bars_path.exists() else []
    quote = f'₹{bars[-1][4]:,.2f} · {datetime.fromtimestamp(bars[-1][0],timezone.utc).date().isoformat()}' if bars else 'Not captured'
    profile_rows = [['Measure','Value'], ['Business model',profile['family']], ['Statements',data['basis']],
                    ['Research checked',data['checked']], ['Latest captured filing period',max(data['filings'])],
                    ['NSE close · historical snapshot',quote]]
    links = '\n'.join(f'- [{"NSE financial filing" if "nsearchives.nseindia.com" in u else "Issuer financial source"} · period ended {e}]({u})' for e,u in data['filings'].items())
    return '\n\n'.join([f'# {data["name"]}: official statements', '## Profile and quote',
        f"Research checked {data['checked']}. Statements below are {data['basis'].lower()}; issuer operating KPIs retain their separately labelled scope and dates.", md(profile_rows),
        '## Quarterly', statement_table(quarterly),
        '## Annual', statement_table(annual),
        'Full December calendar years for CRISIL; full March financial years for the other companies. Net profit is the filing’s total profit, including non-controlling interests where present; parent profit is separate when captured. EPS is as filed and is not adjusted for later splits. Premiums, AUM, payment volume and exchange turnover are different measures and must not be treated as fee revenue.',
        '## Balance sheet', statement_table(balances),
        'Loans are accounting carrying balances, not managed AUM or disbursements. Insurance total assets follow the filed regulatory balance-sheet presentation and are not a comparable equity NAV. Missing fields mean Not captured, not zero.',
        '## Cash flow', statement_table(cash),
        'Cash flow is shown as filed. Lending growth, customer balances, policyholder investments and client collateral can dominate these flows. Industrial free-cash-flow, EBITDA and ROCE measures are not calculated for these financial businesses.',
        '## Valuation', valuation(profile),
        '## Reconciliation',
        'The linked exchange XBRL supplies the statutory history, except MCX’s separately identified issuer snapshot. Management’s AUM, adjusted profit, VNB, embedded value and underwriting measures may have a different perimeter. See the company-specific definitions before comparing. Solvency, NPA and combined ratios are taken from the issuer research rather than inferred from uncalibrated XBRL ratio fields.',
        data.get('notes',''),
        '\n'.join(f'- Filing {e}: extraction unavailable ({error}).' for e,error in data['capture_errors'].items()),
        '## Sources', links]) + '\n'


def peer_screen(symbol, inputs, members):
    profile = members[symbol]
    columns = [['Company','Statements','Annual period',rows(profile)[0][0]+' · ₹ crore','Net profit · ₹ crore']]
    for peer,meta in members.items():
        if meta['family'] != profile['family']: continue
        facts = series(inputs[peer]); ends = periods(facts,meta)
        if not ends: continue
        end = ends[-1]
        columns.append([meta['name'],inputs[peer]['basis'],end.isoformat(),number(first(facts,nse.year,end,rows(meta)[0][1])),
                        number(first(facts,nse.year,end,dict(rows(meta))['Net profit']))])
    return '\n\n## Peer screen\n\n' + md(columns) + '\n\nSource: each peer’s linked exchange filings. Annual periods and accounting scope are shown per row. Business mix, managed assets and client funds are not made comparable by a shared taxonomy; consult the unique KPI sections.\n'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--capture',action='store_true')
    parser.add_argument('symbols',nargs='*')
    args = parser.parse_args()
    members = profiles()
    (FOLDER/'inputs').mkdir(parents=True,exist_ok=True)
    (FOLDER/'generated').mkdir(exist_ok=True)
    if args.capture:
        # shortcut: MCX has no usable NSE XBRL in this capture; refresh its issuer input manually until that feed is available.
        requested = args.symbols or list(members)
        if 'MCX' in requested:
            assert (FOLDER/'inputs/MCX.json').exists(), 'MCX needs a verified issuer input; the NSE feed returned no usable XBRL.'
            requested = [s for s in requested if s != 'MCX']
            print('MCX: retained the separately verified issuer snapshot.',flush=True)
        def save(symbol):
            data = capture(symbol,members[symbol])
            (FOLDER/'inputs'/f'{symbol}.json').write_text(json.dumps(data,ensure_ascii=False,indent=1),encoding='utf-8')
            return f'{symbol}: {len(data["filings"])} filings; {len(data["capture_errors"])} extraction gaps'
        with ThreadPoolExecutor(max_workers=4) as pool:
            jobs = {pool.submit(save,s):s for s in requested}
            for job in as_completed(jobs):
                print(job.result(),flush=True)
        return
    inputs = {s:json.loads((FOLDER/'inputs'/f'{s}.json').read_text(encoding='utf-8')) for s in members}
    for symbol,data in inputs.items():
        assert data['symbol'] == symbol and data['checked'] == CHECKED.isoformat(),symbol
        (FOLDER/'generated'/f'{symbol}.md').write_text(financials(data,members[symbol])+peer_screen(symbol,inputs,members),encoding='utf-8')
    (ROOT/'ecc/web/data/financial_services_profiles.json').write_text(json.dumps(members,ensure_ascii=False),encoding='utf-8')
    print(f'Built {len(members)} Financial Services histories.')


if __name__ == '__main__':
    main()
