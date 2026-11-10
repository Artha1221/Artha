"""Adapters for existing model functions; no financial formulas rewritten."""
import copy
import math
import re

from research_data import ROOT, FORWARD, company, number, read, tables
from research_forward import eps_reference

from research_models.it_services import forecast_it_services
from research_models.bank_core import forecast, value, roll_forward
from research_models.bank_fields import load
from research_models.metals_value import value as fcff
from research_models import construction_execution

IT = read(ROOT/'research_models/it_services_fy26.json')
BANK = load(ROOT/'research_models/hdfc_bank.json')
OFFICIAL = read(ROOT/'research_models/hdfc_bank_official.json')
EXECUTION = read(ROOT/'data/construction_execution.json', {})


def field(key, label, base, low, high):
    return {'key':key,'label':label,'base':round(base*100,6),'min':low,'max':high,'step':0.000001,'unit':'%'}


def config(symbol):
    c = company(symbol)
    if symbol in EXECUTION:
        return construction_execution.config(EXECUTION[symbol])
    it = next((x for x in IT['companies'] if x['ticker']==symbol+'.NS'),None)
    if it:
        a = dict(it['forecast'], discount_rate=.115, terminal_growth=.04)
        fields = [field('usd_growth','Initial USD revenue growth',a['usd_growth'],-40,50),
                  field('ebit_margin','EBIT margin',a['ebit_margin'],1,60),
                  field('inr_per_usd_change','INR / USD annual change',a['inr_per_usd_change'],-20,20),
                  field('reinvestment_per_incremental_revenue','Reinvestment / incremental revenue',a['reinvestment_per_incremental_revenue'],0,100),
                  field('discount_rate','Discount rate',a['discount_rate'],7,30),field('terminal_growth','Terminal growth',a['terminal_growth'],0,8)]
        return {'kind':'IT FCFF','exact':True,'fields':fields,'period':'FY26 audited inputs · price 26 Oct 2026','price':it['price'],'it':it}
    if symbol=='HDFCBANK':
        a = BANK['forecast']['base']; vi=BANK['valuation_inputs']
        ke=vi['risk_free_rate']+OFFICIAL['beta']['value']*vi['equity_risk_premium']
        return {'kind':'Bank residual income','exact':True,'price':OFFICIAL['price']['close'],'period':'FY26 balances · price '+OFFICIAL['price']['date'],
                'fields':[field('loan_shift','Loan growth shift · all years',0,-8,8),field('nim_shift','NIM shift · all years',0,-1,1),
                          field('credit_shift','Credit cost shift · all years',0,-.4,3),field('discount_rate','Cost of equity',ke,8,30),
                          field('terminal_growth','Terminal growth',vi['terminal_growth'],0,8),field('terminal_roe','Terminal ROE',vi['terminal_roe'],9,30)]}
    secs={s['name']:s['markdown'] for s in c['sections']}
    f,v=secs.get('Model assumptions',secs.get('Forecast','')),secs.get('Valuation','')
    if c['family']=='Banks' and 'Residual-income value' in v:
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
                'published':number(next(x for k,x in vals.items() if k.startswith('Value rolled forward'))),
                'period':'FY26 standalone balances · rounded published assumptions · price '+price_date,
                'bank':{'base':base,'start':start,'shares':shares,'price_date':price_date},
                'fields':[field('loan_shift','Loan growth shift · all years',0,-7,8),field('nim_shift','NIM shift · all years',0,-1,1),
                          field('credit_shift','Credit cost shift · all years',0,-.4,3),field('discount_rate','Cost of equity',ke,8,30),
                          field('terminal_growth','Terminal growth',tg,0,8),field('terminal_roe','Terminal ROE',rt,9,30)]}
    # Rounded public text cannot reproduce the hidden precision of the source fixture.
    patterns=[r'here ([\d.]+)%',r'last four quarters \(([\d.]+)%\)',r'average \(([\d.]+)%\)',r'sales \(([\d.]+)%\)',r'capital employed = ([\d.]+)']
    matches=[re.search(p,f) for p in patterns]
    if all(matches) and 'Value per share (base case)' in v:
        vals={r[0]:r[1] for t in tables(v) for r in t[1:] if len(r)>1}
        annual=next(s['markdown'] for s in c['sections'] if s['name']=='Annual')
        t=tables(annual)[0]; idx=t[0].index('TTM') if 'TTM' in t[0] else len(t[0])-1
        revenue=number(next(r for r in t if r[0]=='Sales')[idx])
        profile={r[0]:r[-1] for t in tables(secs['Profile and quote']) for r in t[1:] if len(r)>1}
        price=number(vals['Price']); cap=number(re.sub(r'Cr\.?','',profile['Market Cap']))
        growth,now,mid,da,stc=[float(m[1]) for m in matches]
        wacc=number(vals['Discount rate']); roic=number(next(x for k,x in vals.items() if k.startswith('Return on new capital')))
        debt=number(next(x for k,x in vals.items() if k.startswith('Net debt'))); minority=number(next(x for k,x in vals.items() if k.startswith('Minority interest')))
        price_date=re.search(r'Price is the official NSE close on ([^.]+)\.', secs['Profile and quote'])
        return {'kind':'Operating FCFF','exact':False,'price':price,'published':number(vals['Value per share (base case)']),
                'period':'TTM revenue · FY26 capital inputs · rounded published assumptions · model price '+(price_date[1] if price_date else 'date not captured'),
                'args':[revenue,now/100,mid/100,growth/100,da/100,stc,roic/100,wacc/100,debt,minority,cap/price],
                'fields':[field('growth','Initial revenue growth',growth/100,-20,40),field('margin','Normal-year EBITDA margin',mid/100,1,60),
                          field('discount_rate','Discount rate',wacc/100,8,30),field('terminal_growth','Terminal growth',.05,0,8),
                          field('roic','Return on new capital',roic/100,9,40)]}
    reference = eps_reference(symbol, FORWARD)
    if reference:
        period = list(reference['estimates'])[-1]
        book = reference['inputKey'] == 'book'
        return {'kind':'Published adjusted book × P/ABV sensitivity' if book else 'Published EPS × P/E sensitivity',
                'output':'book_multiple' if book else 'earnings_multiple', **reference,
                'basePeriod':period, 'multiple':reference['target']/reference['estimates'][period]}
    reason = 'A reliable numerical scenario needs company-specific forward drivers, capital requirements, shares and a reconciled valuation basis. The captured data do not support that calculation; no result is fabricated.'
    if not c['coverage']:
        reason = 'The complete company financial research and model inputs are not available. Any dated source estimates in Forecast or Valuation remain separate opinions; they do not establish a calibrated scenario model.'
    return {'kind':None,'reason':reason}


def calculate(symbol, changes, method=None):
    cfg=config(symbol)
    if cfg.get('output')=='execution':
        return construction_execution.calculate(cfg,changes)
    if cfg.get('output') in ('earnings_multiple','book_multiple'):
        key = cfg['inputKey']
        if not isinstance(changes,dict) or set(changes)-{'period',key,'multiple'}:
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
    if not isinstance(changes,dict) or set(changes)-fields.keys():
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

    def run(x):
        if cfg['kind']=='IT FCFF':
            it=cfg['it']; net=it['cash_and_current_investments_fy26_cr']-it['borrowing_fy26_cr']-it['lease_fy26_cr']-it.get('minority_interest_fy26_cr',0)
            r=forecast_it_services(revenue_cr=it['revenue_fy26_cr'],shares_m=it['shares_fy26_m'],price=it['price'],net_cash_cr=net,**x)
            return r['price'],[{'year':f"FY{27+i}",'revenue':r['revenue_cr'],'cash':r['fcff_cr']} for i,r in enumerate(r['forecast'])]
        if cfg['kind']=='Bank residual income':
            if 'bank' in cfg:
                b=cfg['bank'];shares=b['shares'];start=b['start'];book=start['equity'];ba=copy.deepcopy(b['base'])
                end,price_date='2026-03-31',b['price_date']
            else:
                fy=BANK['annual'][-1]; shares=OFFICIAL['shares_crore'];book=fy['equity']-fy['final_dividend_per_share']*shares
                start={'net_advances':fy['net_advances'],'total_assets':fy['total_assets'],'equity':book,'tier1':fy['tier1']/100}
                ba=copy.deepcopy(BANK['forecast']['base']);end,price_date=fy['end'],OFFICIAL['price']['date']
            for key,shift in [('loan_growth','loan_shift'),('nim','nim_shift'),('credit_cost','credit_shift')]:ba[key]=[v+x[shift] for v in ba[key]]
            rows=forecast(start,ba,BANK['forecast']['years'])
            val=value(rows,book,shares,x['discount_rate'],x['terminal_growth'],x['terminal_roe'])
            result=roll_forward(val['ddm' if method == 'ddm' else 'residual_income'],x['discount_rate'],end,price_date)
            return result,[{'year':r['year'],'revenue':r['nii'],'cash':r['pat']} for r in rows]
        args=list(cfg['args']); args[2]=x['margin'];args[3]=x['growth'];args[6]=x['roic'];args[7]=x['discount_rate']
        val,rows=fcff(*args,terminal_g=x['terminal_growth'])
        return val,[{'year':f'Year {r[0]}','revenue':r[1],'cash':r[5]} for r in rows]
    val,rows=run(a)
    matrix=[]
    # Keep every sensitivity point inside the same validated economic domain.
    discounts=[a['discount_rate']+d for d in [-.01,0,.01]]
    growths=[max(0,a['terminal_growth']+d) for d in [-.01,0,.01]]
    for d in discounts:
        cells=[]
        for g in growths:
            cells.append(run({**a,'discount_rate':d,'terminal_growth':g})[0] if d>g+.005 and a.get('terminal_roe',a.get('roic',.2))>g else None)
        matrix.append({'discount':d,'values':cells})
    return {'value':val,'rows':rows,'price':cfg['price'],'upside':val/cfg['price']-1,'growths':growths,'matrix':matrix,
            'cashLabel':'Net profit' if cfg['kind']=='Bank residual income' else 'FCFF', 'revenueLabel':'Net interest income' if cfg['kind']=='Bank residual income' else 'Revenue'}


def public_config(symbol):
    cfg=config(symbol)
    result={k:v for k,v in cfg.items() if k not in ('it','args','bank')}
    if cfg['kind']:
        result['baseResult']=calculate(symbol,{})
    return result
