"""Clean-surplus equity scenarios funded from retained profits, not industrial debt subtraction."""
import math
from datetime import datetime, timezone

from research_models.bank_core import value


def field(key, label, base, low, high):
    # Preserve source-derived precision; a fixed decimal step makes the saved
    # ratios invalid in a native number input and silently prevents submission.
    return {'key':key, 'label':label, 'base':base*100, 'min':low, 'max':high, 'step':'any', 'unit':'%'}


def config(inputs, bars):
    if inputs['basis'] != 'Standalone':
        raise ValueError('This model requires standalone equity and earnings on one ownership basis.')
    for key in ('book_crore','loans_crore','shares_crore','paid_up_capital_crore','face_value_rupees'):
        if isinstance(inputs[key],bool) or not isinstance(inputs[key],(int,float)) or not math.isfinite(inputs[key]) or inputs[key] <= 0:
            raise ValueError('Book equity, loans, shares, paid-up capital and face value must be positive and finite.')
    if not math.isclose(inputs['shares_crore']*inputs['face_value_rupees'],inputs['paid_up_capital_crore'],rel_tol=1e-9):
        raise ValueError('Dated share count does not reconcile to paid-up capital and face value.')
    if not bars:
        raise ValueError('A dated reference quote is unavailable.')
    reference_bars = [b for b in bars if datetime.fromtimestamp(b[0],timezone.utc).date().isoformat() == inputs['reference_date']]
    if len(reference_bars) != 1:
        raise ValueError('The model requires the historical quote on the exact book/share reference date.')
    reference_quote = reference_bars[0]
    quote_time = datetime.fromtimestamp(reference_quote[0], timezone.utc)
    quote_date = quote_time.date().isoformat()
    if quote_time > datetime.now(timezone.utc) or not math.isfinite(reference_quote[4]) or reference_quote[4] <= 0:
        raise ValueError('The historical reference quote must be positive and not future-dated.')
    return {'kind':'Lender residual income', 'output':'lender_equity', 'exact':True,
            'period':inputs['reference_date']+' standalone book and shares; '+inputs.get('normalization_label','historical FY24-FY26 normalization')+'; price '+quote_date,
            'price':reference_quote[4], 'price_date':quote_date, 'reference':inputs,
            'valuationAsOf':inputs['reference_date'], 'currentComparisonAvailable':False,
            'currentComparisonBlockedReason':'Post-reference dividends, share allotments and issue proceeds are not fully reconciled to book equity. This is a historical reference-date scenario, not a current intrinsic value or current upside.',
            'note':'Historical reference-date hypothetical clean-surplus equity model, not management guidance or a current valuation. Constructed using subsequently filed statements, not a forecast or trading signal available on the historical reference date. '+inputs['normalization']+' Desired loan growth is capped by retained earnings while preserving the chosen book-equity/loan ratio. This accounting capital-density constraint is not regulatory capital, CRAR or RWA; regulatory compliance and liquidity require separate review. Lender debt is operating funding and is not deducted again. Future external equity issuance or dilution is not projected. The terminal payout is 1 minus growth/ROE. Book, shares, historical quote and model value all remain on the reference date. No carry-forward to the latest quote or current upside is supplied because post-reference dividends/allotments and issue proceeds have not been fully reconciled. Do not treat this scenario as a calibrated regulatory-capital forecast.',
            'assumptionPolicy':{'discount_rate':'12% analyst scenario assumption, not an estimated issuer cost of equity',
                                'terminal_growth':'4% analyst nominal stable-growth scenario assumption',
                                'terminal_roe':'Historical normalized opening-book ROE held constant in the base scenario; editable, not an issuer forecast',
                                'capital_ratio':'Observed standalone equity / carrying loans, not a regulatory-capital ratio'},
            'fields':[field('loan_growth','Desired loan growth (historical CAGR reference)',inputs['historical_loan_cagr'],0,50),
                      field('roe','Assumed PAT / opening equity',inputs['normalized_roe'],1,40),
                      field('capital_ratio','Book equity / loans constraint',inputs['book_crore']/inputs['loans_crore'],5,90),
                      field('discount_rate','Assumed cost of equity',.12,8,30),
                      field('terminal_growth','Assumed terminal growth',.04,0,8),
                      field('terminal_roe','Assumed terminal opening-book ROE',inputs['normalized_roe'],5,40)]}


def calculate(cfg, changes):
    fields = {f['key']:f for f in cfg['fields']}
    if not isinstance(changes, dict) or set(changes)-fields.keys():
        raise ValueError('Unknown assumptions.')
    assumptions = {k:f['base']/100 for k,f in fields.items()}
    for key, v in changes.items():
        f = fields[key]
        if isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) or not f['min'] <= v <= f['max']:
            raise ValueError(f"{f['label']} must be between {f['min']} and {f['max']} percent.")
        assumptions[key] = v/100
    if assumptions['discount_rate'] <= assumptions['terminal_growth']+.005 or assumptions['terminal_roe'] <= assumptions['terminal_growth']:
        raise ValueError('Cost of equity and terminal ROE must exceed terminal growth; discount spread must exceed 0.5 percentage points.')
    data = cfg['reference']

    def run(a):
        book, loans = data['book_crore'], data['loans_crore']
        rows = []
        for year in range(1,6):
            pat = book*a['roe']
            desired_loans = loans*(1+a['loan_growth'])
            if book+pat < loans*a['capital_ratio']:
                raise ValueError('This capital constraint needs fresh equity even without loan growth. External issuance is not modelled.')
            next_loans = min(desired_loans,(book+pat)/a['capital_ratio'])
            retained = max(0,next_loans*a['capital_ratio']-book)
            dividends = pat-retained
            next_book = book+retained
            rows.append({'year':f'Year {year} from {data["reference_date"]}', 'equity':next_book,
                         'pat':pat, 'dividends':dividends, 'loans':next_loans,
                         'unfunded_desired_loans':max(0,desired_loans-next_loans),
                         'retained_earnings':retained, 'book_equity_to_loans':next_book/next_loans})
            book, loans = next_book, next_loans
        result = value(rows,data['book_crore'],data['shares_crore'],a['discount_rate'],a['terminal_growth'],a['terminal_roe'])
        return result['residual_income'], result['ddm'], rows

    result, ddm, forecast = run(assumptions)
    growths = [max(0,assumptions['terminal_growth']+s) for s in (-.01,0,.01)]
    matrix = []
    for spread in (-.01,0,.01):
        discount = assumptions['discount_rate']+spread
        vals = [run({**assumptions,'discount_rate':discount,'terminal_growth':g})[0]
                if discount>g+.005 and assumptions['terminal_roe']>g else None for g in growths]
        matrix.append({'discount':discount,'values':vals})
    return {'value':result, 'price':cfg['price'], 'upside':result/cfg['price']-1,
            'valuationAsOf':data['reference_date'], 'priceDate':cfg['price_date'],
            'currentComparisonAvailable':False, 'comparisonBasis':'historical_reference_date',
            'rows':[{'year':r['year'],'revenue':r['loans'],'cash':r['pat']} for r in forecast],
            'capitalRows':forecast, 'growths':growths, 'matrix':matrix,
            'revenueLabel':'Funded accounting loans', 'cashLabel':'Net profit',
            'diagnostics':{'ddm_value_per_share':ddm,'residual_income_value_per_share':result,
                           'clean_surplus_difference_per_share':result-ddm,
                           'shares_unit':'crore','shares':data['shares_crore'],
                           'opening_book_crore':data['book_crore'],
                           'capital_constraint_basis':'Accounting book equity / loans, not regulatory capital or RWA'}}
