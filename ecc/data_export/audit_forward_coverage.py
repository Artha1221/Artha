"""Compare the forward-research checklist with structured sources and working models.

Run from the repository root:
python ecc/data_export/audit_forward_coverage.py CHECKLIST.csv OUTPUT.csv
This is a coverage audit of the saved dataset, not a search for all external estimates.
"""
import argparse
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'ecc/web'))
from research_data import FORWARD, REGISTRY, company, tables
from research_scenarios import public_config


def audit(checklist):
    known = {row[0] for row in REGISTRY}
    result = []
    for row in checklist:
        symbol = row['Site ticker']
        if symbol not in known:
            raise ValueError('Checklist symbol is absent from the registry: ' + symbol)
        c = company(symbol)
        sections = {s['name']:s for s in c['sections']}
        entries = FORWARD.get('companies', {}).get(symbol, [])
        published = {p for e in entries for m in e['metrics'] for p in m['values']}
        displayed = {p for table in tables(sections['Forecast']['markdown']) for p in table[0][1:]}
        if published != displayed:
            raise ValueError('Source/display period mismatch: ' + symbol)
        cfg = public_config(symbol)
        forecast = any(e.get('metrics') for e in entries)
        target = any(e.get('valuation') for e in entries)
        model = sections['Valuation'].get('status') == 'Illustrative model'
        value = target or model
        lab = bool(cfg['kind'])
        if lab != c['scenarioAvailable']:
            raise ValueError('Scenario availability mismatch: ' + symbol)
        missing = [name for name,available in [('Forecast',forecast),('Valuation',value),('Scenario Lab',lab)] if not available]
        old_missing = row['Missing items'].split('; ')
        resolved = [name for name in old_missing if name not in missing]
        sources = [FORWARD['sources'][e['source']] for e in entries]
        result.append({'Company':row['Company'],'Site ticker':symbol,'Sector':row['Sector'],
            'Sourced forecast missing':not forecast,'Numerical valuation or model missing':not value,
            'Valuation tab missing number':not value,'Scenario Lab unavailable':not lab,
            'Missing items':'; '.join(missing),'Resolved listed items':'; '.join(resolved),
            'Status':'Resolved' if not missing else 'Partially resolved' if resolved else 'Needs verified inputs',
            'Published periods':'; '.join(sorted(published)),
            'Scenario method':cfg['kind'] or '',
            'Source dates':'; '.join(sorted({s['date'] for s in sources})),
            'Source links':'; '.join(dict.fromkeys(s['url'] for s in sources))})
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('checklist',type=Path)
    parser.add_argument('output',type=Path)
    args=parser.parse_args()
    rows=audit(list(csv.DictReader(args.checklist.open(encoding='utf-8-sig'))))
    args.output.parent.mkdir(parents=True,exist_ok=True)
    with args.output.open('w',encoding='utf-8',newline='') as output:
        writer=csv.DictWriter(output,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
    print(json.dumps({'checklistCompanies':len(rows),
        'fullyResolved':sum(r['Status']=='Resolved' for r in rows),
        'partiallyResolved':sum(r['Status']=='Partially resolved' for r in rows),
        'stillNeedsInputs':sum(r['Status']=='Needs verified inputs' for r in rows),
        'remainingForecasts':sum(r['Sourced forecast missing'] for r in rows),
        'remainingValuations':sum(r['Numerical valuation or model missing'] for r in rows),
        'remainingLabs':sum(r['Scenario Lab unavailable'] for r in rows)},indent=2),flush=True)


if __name__=='__main__':main()
