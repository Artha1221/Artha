"""Operating and funding sensitivity; deliberately produces no equity valuation."""
import math


def config(inputs):
    revenue, ebitda, cfo = inputs['revenue'], inputs['ebitda'], inputs['cfo']
    # shortcut: group cash conversion holds FY26 structure; use project cash flows when those inputs are captured.
    return {'kind':'Construction execution and funding', 'output':'execution', 'exact':False,
            'period':'FY26 consolidated reference · five illustrative annual periods',
            'note':'Historical consolidated revenue, EBITDA and operating cash flow are reference inputs, not a normalised forecast. Growth defaults to 0%. Cash conversion holds the FY26 CFO / EBITDA ratio unless edited, including exceptional working-capital movements. The working-capital stress is a cash amount tied up in Year 1 and held thereafter, not an estimate of project collections. This group-level proxy does not separate subsidiaries or SPVs. Results exclude capex, SPV equity calls, asset sales, debt service and dividends; they are not free cash flow or a share valuation.',
            'reference':inputs,
            'fields':[
                {'key':'growth','label':'Annual revenue growth','base':0,'min':-30,'max':40,'step':.1,'unit':'%'},
                {'key':'margin','label':'EBITDA margin','base':ebitda/revenue*100,'min':-50,'max':80,'step':'any','unit':'%'},
                {'key':'conversion','label':'CFO / EBITDA conversion','base':cfo/ebitda*100,'min':-600,'max':600,'step':'any','unit':'%'},
                {'key':'funding','label':'Additional operating working capital','base':0,'min':0,'max':revenue,'step':'any','unit':'₹ crore'}]}


def calculate(cfg, changes):
    fields={f['key']:f for f in cfg['fields']}
    if not isinstance(changes,dict) or set(changes)-fields.keys():raise ValueError('Unknown assumptions.')
    a={k:f['base'] for k,f in fields.items()}
    for key,value in changes.items():
        f=fields[key]
        if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value) or not f['min']<=value<=f['max']:
            raise ValueError(f"{f['label']} must be between {f['min']} and {f['max']} {f['unit']}.")
        a[key]=value
    def run(growth,funding):
        revenue=cfg['reference']['revenue'];total=0;rows=[]
        for year in range(1,6):
            revenue*=1+growth/100
            ebitda=revenue*a['margin']/100
            cash=ebitda*a['conversion']/100-(funding if year==1 else 0)
            total+=cash
            rows.append({'year':f'Year {year}','revenue':revenue,'ebitda':ebitda,'cash':cash,'workingCapital':funding,'cumulativeCash':total})
        return rows
    rows=run(a['growth'],a['funding'])
    reference=cfg['reference']['revenue']
    funding=sorted(set([0,a['funding'],min(reference,a['funding']+reference*.05),min(reference,a['funding']+reference*.1)]))
    return {'output':'execution','rows':rows,'cumulativeCash':rows[-1]['cumulativeCash'],
            'peakFundingGap':max(0,-min(r['cumulativeCash'] for r in rows)),
            'funding':funding,'cashMatrix':[{'growth':g,'values':[run(g,f)[-1]['cumulativeCash'] for f in funding]} for g in sorted(set([max(-30,a['growth']-5),a['growth'],min(40,a['growth']+5)]))]}
