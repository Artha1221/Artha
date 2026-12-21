"""Adapters for existing model functions; no financial formulas rewritten."""
import copy
import math
import re
import sys

from research_data import ROOT, FORWARD, REGISTRY, company, number, read, tables
from research_forward import eps_reference

from research_models.it_services import forecast_it_services
from research_models.bank_core import forecast, value, roll_forward
from research_models.bank_fields import load
from research_models.metals_value import TAX, YEARS, value as fcff
from research_models import construction_execution
from research_models import lender_equity

IT = read(ROOT/'research_models/it_services_fy26.json')
BANK = load(ROOT/'research_models/hdfc_bank.json')
OFFICIAL = read(ROOT/'research_models/hdfc_bank_official.json')
EXECUTION = read(ROOT/'data/construction_execution.json', {})
LENDERS = read(ROOT/'research_models/lender_equity_inputs.json', {})
CORPORATE_ACTIONS = read(ROOT/'data/corporate_actions.json', {})
MODEL_VERSION = 'm5.1'
FRAMING = 'Illustrative user-scenario output based on your inputs — not a price target or investment recommendation.'
FORMULAS = {
    'bank_residual_income': 'Opening book plus discounted residual income and terminal residual income per share, carried to the quote date at cost of equity.',
    'lender_equity': 'Opening book plus discounted residual income and terminal residual income per share, with loan growth limited by retained earnings.',
    'it_fcff': 'Discount after-tax EBIT less reinvestment and terminal FCFF, add net cash and convert crore to million before dividing by shares.',
    'operating_fcff': 'Discount cash-taxed EBIT less reinvestment and terminal FCFF, subtract net debt and minority interest, then divide by shares.',
    'construction_execution': 'Reference revenue × (1 + growth) × EBITDA margin × cash conversion less working capital funding, in ₹ crore. No per-share valuation.',
    'earnings_multiple': 'EPS × P/E multiple.',
    'book_multiple': 'Adjusted book value per share × P/ABV multiple.',
    'nav': '(Gross asset value − net debt − minority interest) × (1 − discount_pct / 100) / shares.',
    'rnpv': '(Sum of peak_sales_cr × cash_margin × probability / (1 + discount_rate)^year plus net cash) / shares.',
}
USER_INPUTS = {
    'nav': 'NAV requires user-supplied gross_asset_value_cr, net_debt_cr, minority_interest_cr and shares_cr. Optional discount_pct is 0–60%.',
    'rnpv': 'rNPV requires user-supplied shares_cr, net_cash_cr, discount_rate and a nonempty pipeline. Each entry needs peak_sales_cr, cash_margin, probability and year for one cash flow. Rates and margins are fractions.',
}


def model_policy(symbol):
    """Choose the sector method before looking for calibrated inputs in published text."""
    row = next((r for r in REGISTRY if r[0] == symbol), None)
    if not row:
        raise KeyError(symbol)
    sector, subtype = row[2:4]
    if subtype in ('PRIVATE_BANK', 'PSU_BANK'):
        family = 'bank_residual_income'
    elif subtype in ('NBFC_HFC', 'LIFE_INSURANCE', 'GENERAL_INSURANCE') or symbol in LENDERS:
        family = 'lender_equity'
    elif subtype in ('RESIDENTIAL_DEVELOPER', 'DIVERSIFIED_DEVELOPER', 'RETAIL_MALLS', 'REIT'):
        family = 'nav'
    elif subtype == 'PHARMA_RND':
        family = 'rnpv'
    elif symbol in EXECUTION or subtype == 'EPC_CONTRACTOR':
        family = 'construction_execution'
    elif subtype == 'IT_SERVICES' or any(i['ticker'] == symbol+'.NS' for i in IT['companies']):
        family = 'it_fcff'
    elif sector in ('Financial Services', 'Realty'):
        family = 'not_meaningful'
    else:
        family = 'operating_fcff'
    return {'sector':sector, 'subtype':subtype, 'modelFamily':family}


def validate_model_family(symbol, requested_family, *, cfg=None):
    cfg = config(symbol) if cfg is None else cfg
    family = requested_family.strip().lower().replace(' ', '_') if isinstance(requested_family, str) else ''
    allowed = [cfg['modelFamily']]
    if cfg.get('publishedSensitivity'):
        allowed.append(cfg['publishedSensitivity']['output'])
    if family not in allowed or family == 'not_meaningful':
        policy = model_policy(symbol)
        raise ValueError(f"{requested_family!r} is disallowed for {symbol} ({policy['sector']}, {policy['subtype']}). "
                         f"Sector method: {policy['modelFamily']}. " + cfg.get('reason', 'Available: '+', '.join(allowed)+'.'))
    return family


def field(key, label, base, low, high):
    return {'key':key,'label':label,'base':round(base*100,6),'min':low,'max':high,'step':0.000001,'unit':'%'}


def multiple_config(reference):
    period = list(reference['estimates'])[-1]
    book = reference['inputKey'] == 'book'
    return {'kind':'Published adjusted book × P/ABV sensitivity' if book else 'Published EPS × P/E sensitivity',
            'output':'book_multiple' if book else 'earnings_multiple', **reference,
            'basePeriod':period, 'multiple':reference['target']/reference['estimates'][period],
            'baseResult':{'output':'book_multiple' if book else 'earnings_multiple', 'period':period,
                          reference['inputKey']:reference['estimates'][period],
                          'multiple':reference['target']/reference['estimates'][period], 'value':reference['target']}}


def ttm_error(sections, margin):
    quarters, annual = tables(sections.get('Quarterly','')), tables(sections.get('Annual',''))
    if not quarters or not annual or len(quarters[0][0]) < 5 or annual[0][0].count('TTM') != 1:
        return 'Four quarterly columns and an explicit TTM column are required.'
    quarters, annual = quarters[0], annual[0]
    labels = quarters[0][-4:]
    dates = [re.fullmatch(r'(Mar|Jun|Sep|Dec) (\d{4})',label) for label in labels]
    if not all(dates):
        return 'The latest four quarter labels are invalid.'
    months = [int(d[2])*12 + {'Mar':3,'Jun':6,'Sep':9,'Dec':12}[d[1]] for d in dates]
    if any(b-a != 3 for a,b in zip(months,months[1:])):
        return 'The latest four quarters are not consecutive.'
    count = re.search(r'TTM sums only (\d+) reported quarters',sections.get('Annual',''))
    if count and int(count[1]) != 4:
        return 'The saved TTM is explicitly a partial-year total.'
    ttm = {}
    for metric in ('Sales','Operating Profit'):
        qrows = [r for r in quarters[1:] if r[0] == metric]
        arows = [r for r in annual[1:] if r[0] == metric]
        index = annual[0].index('TTM')
        if len(qrows) != 1 or len(arows) != 1 or len(qrows[0]) != len(quarters[0]) or index >= len(arows[0]):
            return metric+' is missing from the quarterly or TTM table.'
        values = [number(v) for v in qrows[0][-4:]]
        for label,value in zip(labels,values):
            if value is None or not math.isfinite(value) or (metric == 'Sales' and value < 0):
                return metric+' for '+label+' is missing or invalid.'
        ttm[metric] = number(arows[0][index])
        if ttm[metric] is None or not math.isfinite(ttm[metric]) or (metric == 'Sales' and ttm[metric] <= 0):
            return 'TTM '+metric+' is missing or invalid.'
        # Four quarter cells and the TTM cell are each rounded to whole crore in this export.
        if abs(ttm[metric]-sum(values)) > 2.5:
            return 'Saved TTM '+metric+' does not reconcile to the latest four quarters.'
    implied = ttm['Operating Profit']/ttm['Sales']
    if abs(margin-implied) > .0005 + .5*(1+abs(implied))/ttm['Sales']:
        return 'The saved current margin does not reconcile to TTM operating profit and sales.'


def config(symbol):
    family = model_policy(symbol)['modelFamily']
    if family in USER_INPUTS:
        return {'kind':None, 'modelFamily':family, 'output':'not_meaningful', 'reason':USER_INPUTS[family]}
    cfg = _calibrated_config(symbol, family)
    if not cfg['kind']:
        cfg['output'] = 'not_meaningful'
    cfg['modelFamily'] = cfg['output'] if cfg.get('output') in ('earnings_multiple','book_multiple','not_meaningful') else family
    return cfg


def _calibrated_config(symbol, family):
    c = company(symbol, live=False)
    if family == 'lender_equity' and symbol in LENDERS:
        cfg = lender_equity.config(LENDERS[symbol],c['bars'])
        reference = eps_reference(symbol, FORWARD)
        if reference:
            cfg['publishedSensitivity'] = multiple_config(reference)
        return cfg
    if family == 'construction_execution' and symbol in EXECUTION:
        return construction_execution.config(EXECUTION[symbol])
    it = next((x for x in IT['companies'] if x['ticker']==symbol+'.NS'),None)
    if family == 'it_fcff' and it:
        a = dict(it['forecast'], discount_rate=.115, terminal_growth=.04)
        fields = [field('usd_growth','Initial USD revenue growth',a['usd_growth'],-40,50),
                  field('ebit_margin','EBIT margin',a['ebit_margin'],1,60),
                  field('inr_per_usd_change','INR / USD annual change',a['inr_per_usd_change'],-20,20),
                  field('reinvestment_per_incremental_revenue','Reinvestment / incremental revenue',a['reinvestment_per_incremental_revenue'],0,100),
                  field('discount_rate','Discount rate',a['discount_rate'],7,30),field('terminal_growth','Terminal growth',a['terminal_growth'],0,8)]
        return {'kind':'IT FCFF','exact':True,'fields':fields,'period':'FY26 audited inputs · price 26 Oct 2026',
                'price':it['price'],'priceDate':IT['price_date'],
                'financialReferenceDate':IT['fiscal_year_end'],
                'note':'Simplified full-year scenarios use FY26 cash, debt and shares. No stub-period cash-flow, distribution or dilution bridge to the later reference quote is modeled; this is not a reconciled current valuation.',
                'it':it}
    if family == 'bank_residual_income' and symbol=='HDFCBANK':
        a = BANK['forecast']['base']; vi=BANK['valuation_inputs']
        ke=vi['risk_free_rate']+OFFICIAL['beta']['value']*vi['equity_risk_premium']
        return {'kind':'Bank residual income','exact':True,'price':OFFICIAL['price']['close'],
                'priceDate':OFFICIAL['price']['date'],'financialReferenceDate':'2026-03-31',
                'period':'FY26 balances · price '+OFFICIAL['price']['date'],
                'fields':[field('loan_shift','Loan growth shift · all years',0,-8,8),field('nim_shift','NIM shift · all years',0,-1,1),
                          field('credit_shift','Credit cost shift · all years',0,-.4,3),field('discount_rate','Cost of equity',ke,8,30),
                          field('terminal_growth','Terminal growth',vi['terminal_growth'],0,8),field('terminal_roe','Terminal ROE',vi['terminal_roe'],9,30)]}
    secs={s['name']:s['markdown'] for s in c['sections']}
    f,v=secs.get('Model assumptions',secs.get('Forecast','')),secs.get('Valuation','')
    if family == 'bank_residual_income' and 'Residual-income value' in v:
        ft=tables(f)
        base={r[0].lower().replace(' ','_'):[number(x)/100 for x in r[2:5]] for r in ft[0][1:]}
        projected={r[0]:r for r in ft[1][1:]}
        vals={r[0]:r[1] for t in tables(v) for r in t[1:] if len(r)>1}
        profile={r[0]:r[1] for t in tables(secs['Profile and quote']) for r in t[1:] if len(r)>1}
        shares=number(profile['Shares outstanding'].replace('crore',''))
        bvps=number(next(x for k,x in vals.items() if k.startswith('Book value per share after')))
        balances=c['annual']['2026-03'];book=bvps*shares
        # Reconstruct the opening Tier-1 proxy from its first forecast point; not a new regulatory capital estimate.
        tier=number(projected['Tier-1 ratio (net-worth proxy)'][2])/100
        end_book=number(projected['Net worth (year end)'][2])
        start={'net_advances':number(balances['Advances (net)']),'total_assets':number(balances['Total assets']),
               'equity':book,'tier1':tier*book*(1+base['loan_growth'][0])/end_book}
        ke=number(vals['Cost of equity'])/100;rt=number(vals['Terminal ROE'])/100;tg=number(vals['Terminal growth'])/100
        refdate=re.search(r'Value rolled forward to (\d{2} \w{3} \d{4})',v)
        from datetime import datetime
        price_date=datetime.strptime(refdate[1],'%d %b %Y').date().isoformat()
        return {'kind':'Bank residual income','exact':False,'price':number(vals['Price']),
                'priceDate':price_date,'financialReferenceDate':'2026-03-31',
                'published':number(next(x for k,x in vals.items() if k.startswith('Value rolled forward'))),
                'period':'FY26 standalone balances · rounded published assumptions · price '+price_date,
                'bank':{'base':base,'start':start,'shares':shares,'price_date':price_date},
                'fields':[field('loan_shift','Loan growth shift · all years',0,-7,8),field('nim_shift','NIM shift · all years',0,-1,1),
                          field('credit_shift','Credit cost shift · all years',0,-.4,3),field('discount_rate','Cost of equity',ke,8,30),
                          field('terminal_growth','Terminal growth',tg,0,8),field('terminal_roe','Terminal ROE',rt,9,30)]}
    # Rounded public text cannot reproduce the hidden precision of the source fixture.
    patterns=[r'here ([\d.]+)%',r'last four quarters \(([\d.]+)%\)',r'average \(([\d.]+)%\)',r'sales \(([\d.]+)%\)',r'(?:capital employed|assumed sales-to-capital) = ([\d.]+)']
    matches=[re.search(p,f) for p in patterns]
    if family == 'operating_fcff' and all(matches) and 'Value per share (base case)' in v:
        error = ttm_error(secs,float(matches[1][1])/100)
        if error:
            return {'kind':None,'reason':'Operating FCFF is unavailable: '+error+
                    ' Re-export four consecutive quarters and consistent TTM revenue, operating profit and margin before calculating.'}
        vals={r[0]:r[1] for t in tables(v) for r in t[1:] if len(r)>1}
        annual=next(s['markdown'] for s in c['sections'] if s['name']=='Annual')
        t=tables(annual)[0]; idx=t[0].index('TTM')
        revenue=number(next(r for r in t if r[0]=='Sales')[idx])
        profile={r[0]:r[-1] for t in tables(secs['Profile and quote']) for r in t[1:] if len(r)>1}
        price=number(vals['Price']); cap=number(re.sub(r'Cr\.?','',profile['Market Cap']))
        growth,now,mid,da,stc=[float(m[1]) for m in matches]
        wacc=number(vals['Discount rate']); roic=number(next(x for k,x in vals.items() if k.startswith('Return on new capital')))
        debt=number(next(x for k,x in vals.items() if k.startswith('Net debt'))); minority=number(next(x for k,x in vals.items() if k.startswith('Minority interest')))
        price_date=re.search(r'Price is the official NSE close on ([^.]+)\.', secs['Profile and quote'])
        from datetime import datetime
        model_date = datetime.strptime(price_date[1], '%d %b %Y').date().isoformat() if price_date else None
        events = [e for e in CORPORATE_ACTIONS.get('events', {}).get(symbol, [])
                  if model_date and model_date < e['ex_date'] <= CORPORATE_ACTIONS['as_of']]
        factor = math.prod(e['price_factor'] for e in events)
        share_note = (' Per-share model and dated reference price adjusted for verified bonus/split events through '
                      + CORPORATE_ACTIONS['as_of'] + '; original financial statements unchanged.') if events else ''
        return {'kind':'Operating FCFF','exact':False,'price':price*factor,'published':number(vals['Value per share (base case)'])*factor,
                'priceDate':model_date,
                'shareBasisFactor':factor, 'shareBasisEvents':events,
                'note':share_note+' Cash tax is charged only on positive operating earnings. Immediate loss refunds and future loss-carryforward tax savings are not modeled. The positive-return stable terminal requires positive operating earnings; a terminal EBITDA margin at or below depreciation is unsupported.',
                'assumptionPolicy':{'terminal_return':'The editable terminal return is an assumed after-tax return on incremental capital. Its saved seed is clamped historical pre-tax accounting ROCE, which can include non-operating income; it is not a verified after-tax operating or incremental return. No automatic tax conversion is claimed.',
                                    'capital_productivity':'Reinvestment uses an assumed sales-to-capital proxy seeded from FY26 book capital, floored at 0.5 or defaulted to 2.0 when book capital is unusable. It is not a verified observed ratio or incremental investment forecast.',
                                    'equity_bridge':'Saved March capital balances, book minority interests and shares reconstructed from rounded market capitalization/reference price require further ownership, dilution and current-date reconciliation.'},
                'period':'TTM revenue · FY26 capital inputs · rounded published assumptions · model price '+(price_date[1] if price_date else 'date not captured')+share_note,
                'args':[revenue,now/100,mid/100,growth/100,da/100,stc,roic/100,wacc/100,debt,minority,cap/price/factor],
                'fields':[field('growth','Initial revenue growth',growth/100,-20,40),field('margin','Normal-year EBITDA margin',mid/100,1,60),
                          field('discount_rate','Discount rate',wacc/100,8,30),field('terminal_growth','Terminal growth',.05,0,8),
                          field('roic','Assumed after-tax return on new capital',roic/100,9,40)]}
    reference = eps_reference(symbol, FORWARD)
    if reference and family != 'bank_residual_income':
        return multiple_config(reference)
    reason = 'A reliable numerical scenario needs company-specific forward drivers, capital requirements, shares and a reconciled valuation basis. The captured data do not support that calculation; no result is fabricated.'
    if not c['coverage']:
        reason = 'The complete company financial research and model inputs are not available. Any dated source estimates in Forecast or Valuation remain separate opinions; they do not establish a calibrated scenario model.'
    return {'kind':None,'reason':reason}


def _user_numbers(inputs, keys, family):
    if not isinstance(inputs, dict) or inputs.keys() != keys:
        raise ValueError(USER_INPUTS[family])
    for key, value in inputs.items():
        if type(value) not in (float, int) or not abs(value) <= sys.float_info.max:
            raise ValueError(f'{key} must be a finite number.')
    if 'shares_cr' in inputs and inputs['shares_cr'] <= 0:
        raise ValueError('shares_cr must be positive.')


def calculate_nav(inputs):
    """All balances and shares are in crore. No discount is applied unless supplied."""
    if not isinstance(inputs, dict):
        raise ValueError(USER_INPUTS['nav'])
    a = {'discount_pct':0, **inputs}
    _user_numbers(a, {'gross_asset_value_cr','net_debt_cr','minority_interest_cr','shares_cr','discount_pct'}, 'nav')
    if a['gross_asset_value_cr'] <= 0 or a['minority_interest_cr'] < 0 or not 0 <= a['discount_pct'] <= 60:
        raise ValueError('NAV needs positive gross asset value, nonnegative minority interest and discount_pct between 0 and 60.')
    equity = float(a['gross_asset_value_cr']) - a['net_debt_cr'] - a['minority_interest_cr']
    result = equity * (1 - a['discount_pct']/100) / a['shares_cr']
    if not math.isfinite(result):
        raise ValueError('NAV per share must be finite.')
    return {'output':'nav', 'value':result}


def calculate_rnpv(inputs):
    """Each entry is one explicitly dated cash flow. No sales ramp or repeat years are inferred."""
    if not isinstance(inputs, dict) or not isinstance(inputs.get('pipeline'), list) or not inputs['pipeline']:
        raise ValueError(USER_INPUTS['rnpv'])
    a = inputs.copy()
    pipeline = a.pop('pipeline')
    _user_numbers(a, {'shares_cr','net_cash_cr','discount_rate'}, 'rnpv')
    rate = a['discount_rate']
    if not 0 < rate < 1:
        raise ValueError('discount_rate must be a fraction strictly between 0 and 1.')
    equity = a['net_cash_cr']
    for item in pipeline:
        _user_numbers(item, {'peak_sales_cr','cash_margin','probability','year'}, 'rnpv')
        if not 0 < item['probability'] <= 1:
            raise ValueError('Pipeline probability must be in (0, 1].')
        if item['peak_sales_cr'] <= 0 or not 0 <= item['cash_margin'] <= 1 or type(item['year']) is not int or item['year'] <= 0:
            raise ValueError('Supply positive peak sales, cash_margin between 0 and 1 and a positive integer year.')
        cash = float(item['peak_sales_cr']) * item['cash_margin'] * item['probability']
        equity += cash * (1 + rate)**-item['year']
    result = equity / a['shares_cr']
    if not math.isfinite(result):
        raise ValueError('rNPV per share must be finite.')
    return {'output':'rnpv', 'value':result}


def calculate(symbol, changes):
    if not isinstance(changes, dict):
        raise ValueError('Expected scenario assumptions.')
    cfg = config(symbol)
    return _scenario(symbol, cfg, changes)


def _scenario(symbol, cfg, changes):
    changes = changes.copy()
    requests = {validate_model_family(symbol, changes.pop(k), cfg=cfg)
                for k in ('model','requestedModel') if k in changes}
    if len(requests) > 1:
        raise ValueError('Conflicting model and requestedModel.')
    family = cfg['modelFamily']
    reference = cfg.get('publishedSensitivity')
    if reference and (reference['output'] in requests or
                      (not requests and changes and changes.keys() <= {'period', reference['inputKey'], 'multiple'})):
        cfg, family = reference, reference['output']

    dates = _reference_dates(cfg)
    snapshot = {'quoteDate':dates['quote'], 'financialReferenceDate':dates['financial_statement'],
                'period':cfg.get('period')}
    if 'price' in cfg:
        snapshot['quotePrice'] = cfg['price']
    baseline = {f['key']:f['base'] for f in cfg.get('fields', [])}
    if family == 'nav':
        result = calculate_nav(changes)
        baseline = {'discount_pct':0}
    elif family == 'rnpv':
        result = calculate_rnpv(changes)
    else:
        result = _calculate(cfg, changes, snapshot)
        if family in ('earnings_multiple','book_multiple'):
            snapshot.update(period=result['period'], sourceDate=cfg['source']['date'])
            key = cfg['inputKey']
            baseline = {k:cfg['baseResult'][k] for k in ('period',key,'multiple')}
            changes = {k:result[k] for k in baseline}

    if 'upside' in result:
        result['modelVsPricePct'] = 100 * result['upside']
    result['reproducibility'] = {
        'modelVersion':MODEL_VERSION, 'modelFamily':family, 'symbol':symbol,
        'currency':'INR', 'unit':'₹ crore' if family == 'construction_execution' else '₹/share', 'precisionDecimals':2,
        'inputs':copy.deepcopy({**baseline, **changes}), 'baselineInputs':baseline,
        'formulas':FORMULAS[family], 'framing':FRAMING, 'dataSnapshot':snapshot}
    return result


def _implied_growth(args, terminal_growth, price, field):
    low, high = field['min']/100, field['max']/100

    def at(growth):
        return fcff(*args[:3], growth, *args[4:], terminal_g=terminal_growth)[0]

    left, right = at(low), at(high)
    if left == right or not min(left, right) <= price <= max(left, right):
        return None
    # Reinvestment can make additional growth destroy value. Reject reversals.
    increasing = right > left
    previous = left
    for i in range(1, 17):
        current = at(low + (high-low)*i/16)
        if (current > previous) != increasing or current == previous:
            return None
        previous = current
    for _ in range(60):
        mid = (low + high)/2
        value = at(mid)
        if not min(left, right) <= value <= max(left, right):
            return None
        if math.isclose(value, price, rel_tol=0, abs_tol=1e-8):
            return mid
        if (value < price) == increasing:
            low, left = mid, value
        else:
            high, right = mid, value
    return None


def _calculate(cfg, changes, snapshot):
    if cfg.get('output')=='execution':
        snapshot['referenceInputs'] = {k:cfg['reference'][k] for k in ('revenue','ebitda','cfo')}
        return construction_execution.calculate(cfg,changes)
    if cfg.get('output')=='lender_equity':
        snapshot['referenceInputs'] = {k:cfg['reference'][k] for k in ('book_crore','loans_crore','shares_crore')}
        return lender_equity.calculate(cfg,changes)
    if cfg.get('output') in ('earnings_multiple','book_multiple'):
        key = cfg['inputKey']
        if set(changes)-{'period',key,'multiple'}:
            raise ValueError('Unknown assumptions.')
        period = changes.get('period',cfg['basePeriod'])
        if not isinstance(period,str) or period not in cfg['estimates']:
            raise ValueError('Choose a period explicitly published by this source.')
        per_share, multiple = changes.get(key,cfg['estimates'][period]), changes.get('multiple',cfg['multiple'])
        for name, v, limit in [(cfg['epsLabel'],per_share,100000),(cfg['multipleLabel']+' multiple',multiple,1000)]:
            if isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) or not 0<v<=limit:
                raise ValueError(f'{name} must be positive and no greater than {limit}.')
        return {'output':cfg['output'],'period':period,key:per_share,'multiple':multiple,'value':per_share*multiple}
    if not cfg['kind']:
        raise ValueError(cfg['reason'])
    fields={f['key']:f for f in cfg['fields']}
    if set(changes)-fields.keys():
        raise ValueError('Unknown assumptions.')
    a={k:f['base']/100 for k,f in fields.items()}
    for k,v in changes.items():
        f=fields[k]
        if isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) or not f['min']<=v<=f['max']:
            raise ValueError(f"{f['label']} must be between {f['min']} and {f['max']} percent.")
        a[k]=v/100
    if a['discount_rate']<=a['terminal_growth']+.005:
        raise ValueError('Discount rate must exceed terminal growth by more than 0.5 percentage points.')
    if a.get('terminal_roe',a.get('roic',.2))<=a['terminal_growth']:
        raise ValueError('Terminal return on capital must exceed terminal growth.')

    def run(x, *, primary=False):
        if cfg['kind']=='IT FCFF':
            it=cfg['it']; net=it['cash_and_current_investments_fy26_cr']-it['borrowing_fy26_cr']-it['lease_fy26_cr']-it.get('minority_interest_fy26_cr',0)
            inputs = dict(revenue_cr=it['revenue_fy26_cr'],shares_m=it['shares_fy26_m'],price=it['price'],net_cash_cr=net)
            if primary:
                snapshot['referenceInputs'] = inputs
            r=forecast_it_services(**inputs,**x)
            return r['price'],[{'year':f"FY{27+i}",'revenue':r['revenue_cr'],'cash':r['fcff_cr']} for i,r in enumerate(r['forecast'])], {
                'terminal_contribution_to_enterprise_value':r['terminal_value_share'],
                'price_implied_usd_growth':r['price_implied_usd_growth'],
                'enterprise_value_crore':r['enterprise_value_cr'], 'equity_value_crore':r['equity_value_cr'],
                'shares_unit':'million', 'shares':it['shares_fy26_m']}
        if cfg['kind']=='Bank residual income':
            if 'bank' in cfg:
                b=cfg['bank'];shares=b['shares'];start=b['start'];book=start['equity'];ba=copy.deepcopy(b['base'])
                end,price_date='2026-03-31',b['price_date']
            else:
                fy=BANK['annual'][-1]; shares=OFFICIAL['shares_crore'];book=fy['equity']-fy['final_dividend_per_share']*shares
                start={'net_advances':fy['net_advances'],'total_assets':fy['total_assets'],'equity':book,'tier1':fy['tier1']/100}
                ba=copy.deepcopy(BANK['forecast']['base']);end,price_date=fy['end'],OFFICIAL['price']['date']
            if primary:
                snapshot['referenceInputs'] = {'start':dict(start), 'shares_cr':shares, 'baseRates':copy.deepcopy(ba)}
            for key,shift in [('loan_growth','loan_shift'),('nim','nim_shift'),('credit_cost','credit_shift')]:ba[key]=[v+x[shift] for v in ba[key]]
            rows=forecast(start,ba,BANK['forecast']['years'])
            val=value(rows,book,shares,x['discount_rate'],x['terminal_growth'],x['terminal_roe'])
            result=roll_forward(val['residual_income'],x['discount_rate'],end,price_date)
            ddm=roll_forward(val['ddm'],x['discount_rate'],end,price_date)
            return result,[{'year':r['year'],'revenue':r['nii'],'cash':r['pat']} for r in rows], {
                'ddm_value_per_share':ddm, 'residual_income_value_per_share':result,
                'clean_surplus_difference_per_share':result-ddm,
                'terminal_contribution_to_dividend_value':val['pv_terminal_ddm']/val['ddm'] if val['ddm'] else None,
                'terminal_roe_assumption':x['terminal_roe'],
                'terminal_payout_assumption':1-x['terminal_growth']/x['terminal_roe'],
                'terminal_return_calibration_status':'unverified',
                'minimum_accounting_capital_proxy':min(r['tier1'] for r in rows),
                'capital_feasibility_status':'unverified',
                'shares_unit':'crore', 'shares':shares}
        args=list(cfg['args']); args[2]=x['margin'];args[3]=x['growth'];args[6]=x['roic'];args[7]=x['discount_rate']
        val,rows=fcff(*args,terminal_g=x['terminal_growth'])
        implied = None
        if primary:
            snapshot['referenceInputs'] = dict(revenue_cr=args[0], margin_now=args[1], da_ratio=args[4],
                                               sales_to_capital=args[5], net_debt_cr=args[8], minority_interest_cr=args[9],
                                               shares_cr=args[10], tax_rate=TAX, years=YEARS)
            implied = _implied_growth(args, x['terminal_growth'], cfg['price'], fields['growth'])
        enterprise=val*args[10]+args[8]+args[9]
        explicit=sum(r[5]/(1+x['discount_rate'])**r[0] for r in rows)
        return val,[{'year':f'Year {r[0]}','revenue':r[1],'cash':r[5]} for r in rows], {
            'price_implied_growth':implied,
            'enterprise_value_crore':enterprise, 'equity_value_crore':val*args[10],
            'terminal_contribution_to_enterprise_value':(enterprise-explicit)/enterprise if enterprise else None,
            'shares_unit':'crore', 'shares':args[10]}
    val,rows,diagnostics=run(a, primary=True)
    matrix=[]
    # Keep every sensitivity point inside the same validated economic domain.
    discounts=[a['discount_rate']+d for d in [-.01,0,.01]]
    growths=[max(0,a['terminal_growth']+d) for d in [-.01,0,.01]]
    for d in discounts:
        cells=[]
        for g in growths:
            cells.append(run({**a,'discount_rate':d,'terminal_growth':g})[0] if d>g+.005 and a.get('terminal_roe',a.get('roic',.2))>g else None)
        matrix.append({'discount':d,'values':cells})
    return {'value':val,'rows':rows,'price':cfg['price'],'priceDate':cfg.get('priceDate'),
            'upside':val/cfg['price']-1,'growths':growths,'matrix':matrix,'diagnostics':diagnostics,
            'cashLabel':'Net profit' if cfg['kind']=='Bank residual income' else 'FCFF', 'revenueLabel':'Net interest income' if cfg['kind']=='Bank residual income' else 'Revenue'}


def _reference_dates(cfg):
    ref = cfg.get('reference', {})
    return {
        'quote':cfg.get('priceDate',cfg.get('price_date')),
        'financial_statement':cfg.get('financialReferenceDate',ref.get('reference_date',ref.get('period'))),
        'valuation':cfg.get('valuationAsOf'),
        'policy':'Reference dates are separate; a recent stored quote does not roll forward model inputs. Null dates are not independently established.'}


def public_config(symbol):
    cfg=config(symbol)
    result={k:v for k,v in cfg.items() if k not in ('it','args','bank')}
    result['referenceDates'] = _reference_dates(cfg)
    if cfg['kind']:
        result['baseResult']=_scenario(symbol,cfg,{})
    if cfg['kind'] == 'Bank residual income':
        result['note'] = ('Scenario tax is charged only on positive pre-tax profit. No immediate loss refund, '
                          'deferred-tax asset or future loss relief is modeled. Dividends stop during losses; '
                          'no capital call is inferred. Scenarios exhausting book equity are unavailable '
                          'without a separately supported recapitalisation or resolution model. '
                          'Growth is not constrained by regulatory capital or funding. Projected book/RWA '
                          'ratios are accounting proxies, not reported regulatory capital ratios.')
        result['assumptionPolicy'] = {
            'terminal_return':'The terminal ROE is an analyst assumption. The default for banks other than HDFC Bank is the FY24–FY26 accounting ROE average clamped to 10–16%; HDFC Bank uses its saved analyst input. Neither default establishes sustainable forward returns. Recovery after forecast losses is assumed when a positive terminal ROE is selected.',
            'terminal_payout':'Terminal payout equals 1 minus terminal growth divided by terminal ROE. It follows the model clean-surplus identity; regulatory capital, funding and distributable-reserve feasibility remain unverified.'}
        fields = {f['key']:f['base'] for f in cfg['fields']}
        cases = []
        for label in ('Bear','Base','Bull'):
            spec = BANK['forecast']['scenarios'].get(label,{})
            moves = {'loan_shift':spec.get('add',{}).get('loan_growth',0)*100,
                     'nim_shift':spec.get('add',{}).get('nim',0)*100,
                     'credit_shift':spec.get('add',{}).get('credit_cost',0)*100,
                     'terminal_roe':fields['terminal_roe']+spec.get('terminal_roe_add',0)*100}
            try:
                output = result['baseResult'] if label=='Base' else _scenario(symbol,cfg,moves)
                cases.append({'label':label,'value':output['value']})
            except ValueError:
                continue
        result['scenarioCases'] = cases
    if cfg['kind'] == 'Operating FCFF':
        reviewed = company(symbol, live=False).get('reviewedSourceFacts') or {}
        if reviewed.get('model_consequence'):
            result['assumptionPolicy'] = {**result['assumptionPolicy'],
                                          'reviewed_equity_bridge':reviewed['model_consequence']}
        # Recalculate saved scenario moves under the current cash-tax and share-basis policies.
        fields = {f['key']:f for f in cfg['fields']}
        cases, unavailable = [], []
        for label, margin_factor, growth_shift in [('Bear',.75,-4),('Base',1,0),('Bull',1.25,4)]:
            changes = {'margin':fields['margin']['base']*margin_factor,
                       'growth':fields['growth']['base']+growth_shift}
            try:
                output = result['baseResult'] if label == 'Base' else _scenario(symbol,cfg,changes)
                cases.append({'label':label, 'value':output['value']})
            except ValueError as error:
                unavailable.append({'label':label,'reason':str(error)})
        result['scenarioCases'] = cases
        result['scenarioCaseErrors'] = unavailable
    return result
