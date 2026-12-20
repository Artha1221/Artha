"""Construction report coverage, source separation and financial edge cases."""
import csv
import json
import sys
import unittest
from pathlib import Path

from construction_view import FOLDER, SPECIAL, annual_metrics, collection_stress, mark_missing_cells, ratio, series
from export_research import ROOT, views


class ConstructionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.notes = json.loads((FOLDER/'notes.json').read_text(encoding='utf-8'))
        cls.reports = views()

    def test_complete_sector_and_common_schema(self):
        with (ROOT/'companies/registry.csv').open(encoding='utf-8') as source:
            expected = {r['ticker'][:-3] for r in csv.DictReader(source) if r['sector']=='Construction'}
        self.assertEqual(len(expected),20)
        self.assertEqual(set(self.notes),expected)
        common={'Summary','Profile and quote','Observations','Order book and execution','Execution risks and commitments','Peer screen',
                'Quarterly','Annual','Balance sheet','Cash flow','Ratios','Forecast','Valuation','Scenarios','Cash conversion',
                'Debt and project funding','Reconciliation','Research','Prospects and risks','Regulation and policy','Sources'}
        for symbol in expected:
            sections=self.reports[symbol];names=[s['name'] for s in sections]
            self.assertTrue(common<=set(names),(symbol,common-set(names)))
            self.assertEqual(len(names),len(set(names)),symbol)
            self.assertEqual(names[-2:],['Regulation and policy','Sources'])
            self.assertNotIn('| OPEN |',next(s['markdown'] for s in sections if s['name']=='Reconciliation'),symbol)
            source=self.notes[symbol]['source']
            self.assertTrue(source['url'].startswith('https://'))
            self.assertTrue(source['date'].startswith('2026-'))
            self.assertTrue(all(isinstance(f[4],int) and f[4]>0 for f in self.notes[symbol]['facts']))

    def test_no_blank_inputs_are_zero_and_cash_units(self):
        self.assertIsNone(ratio(None,100))
        self.assertIsNone(ratio(20,-10))
        self.assertEqual(ratio(-20,10),-2)
        self.assertAlmostEqual(collection_stress(3650,30),300)
        with self.assertRaises(ValueError):collection_stress(-1,30)
        d=json.loads((FOLDER/'inputs/KPIL.json').read_text(encoding='utf-8'))
        metrics=annual_metrics(series(d),2026)
        self.assertAlmostEqual(metrics['cfo_pat'],metrics['cfo']/metrics['pat'])
        self.assertGreater(metrics['cfo_pat'],1)
        self.assertIn('| Not captured | 0 |',mark_missing_cells('| Metric |  | 0 |'))

    def test_later_awards_and_different_perimeters_stay_separate(self):
        knr=self.notes['KNRCON']['facts']
        self.assertIn('8,667.4',knr[0][1])
        self.assertIn('6,566.6',knr[1][1])
        self.assertIn('not yet included',knr[1][0])
        self.assertIn('standalone',self.notes['ENGINERSIN']['facts'][0][2])
        self.assertIn('gross project value',self.notes['NBCC']['facts'][0][3])
        self.assertIn('₹4,725 crore roads; ₹4,795 crore irrigation',self.notes['DBL']['facts'][2][1])

    def test_inappropriate_group_values_are_withheld(self):
        for symbol in SPECIAL:
            valuation=next(s['markdown'] for s in self.reports[symbol] if s['name']=='Valuation')
            self.assertNotIn('Value per share (base case)',valuation,symbol)
        for symbol in ('IRCON','GRINFRA','KNRCON'):
            valuation=next(s['markdown'] for s in self.reports[symbol] if s['name']=='Valuation')
            self.assertIn('operating-cash shortfall',valuation)

    def test_comparisons_use_same_business_and_annual_cash_metrics(self):
        sys.path.insert(0,str(ROOT/'ecc/web'))
        from research_data import compare
        result=compare(['KEC','KPIL'],'2026-03')
        cash=next(r for r in result['rows'] if r['label']=='CFO / positive PAT')
        self.assertTrue(all(v is not None for v in cash['values']))
        roe=next(r for r in result['rows'] if r['label']=='ROE')
        self.assertTrue(all(v is not None for v in roe['values']))
        with self.assertRaises(ValueError):compare(['LT','NCC'])
        with self.assertRaises(ValueError):compare(['NBCC','IRB'])

    def test_labs_do_not_repeat_historical_cash_as_future_forecasts(self):
        sys.path.insert(0,str(ROOT/'ecc/web'))
        from research_scenarios import public_config,calculate
        outputs=[]
        for symbol in self.notes:
            cfg=public_config(symbol)
            self.assertTrue(cfg['kind'],symbol)
            forecast=next(s['markdown'] for s in self.reports[symbol] if s['name']=='Forecast')
            self.assertNotIn('Year 5',forecast)
            if cfg.get('output')=='execution':
                outputs.append(symbol)
                self.assertEqual(len(cfg['baseResult']['rows']),1)
                self.assertNotIn('value',cfg['baseResult'])
                self.assertAlmostEqual(cfg['baseResult']['cumulativeCash'],cfg['reference']['cfo'])
                gap=cfg['reference']['revenue']*.1
                delayed=calculate(symbol,{'funding':gap})
                self.assertAlmostEqual(delayed['rows'][0]['cash'],cfg['reference']['cfo']-gap)
                self.assertEqual(len(delayed['rows']),1)
                grown=calculate(symbol,{'growth':10})
                self.assertAlmostEqual(grown['rows'][-1]['revenue'],cfg['reference']['revenue']*1.1)
                self.assertEqual(delayed['peakFundingGap'],max(0,-min(r['cumulativeCash'] for r in delayed['rows'])))
                for bad in ({'funding':-1},{'funding':cfg['reference']['revenue']+1},{'growth':float('nan')},{'margin':True},{'value':123}):
                    with self.assertRaises(ValueError):calculate(symbol,bad)
        self.assertEqual(len(outputs),14)

    def test_rites_client_funds_and_operating_cash_classification(self):
        sys.path.insert(0,str(ROOT/'ecc/web'))
        from research_scenarios import public_config,calculate
        from public_snapshot import snapshot
        raw=json.loads((FOLDER/'inputs/RITES.json').read_text(encoding='utf-8'))
        original=next(v for a,b,v in raw['series']['CashFlowsFromUsedInOperatingActivities'] if b=='2026-03-31' and a=='2025-04-01')
        self.assertEqual(original,165.97)
        self.assertEqual(annual_metrics(series(raw),2026)['cfo'],327.48)
        cfg=public_config('RITES')
        self.assertEqual(cfg['output'],'execution')
        self.assertEqual(cfg['reference']['cfo'],327.48)
        self.assertIn('0.02',cfg['note'])
        self.assertAlmostEqual(calculate('RITES',{})['cumulativeCash'],327.48)
        self.assertAlmostEqual(calculate('RITES',{'funding':100})['cumulativeCash'],227.48)
        self.assertNotIn('value',calculate('RITES',{}))
        sections={s['name']:s['markdown'] for s in self.reports['RITES']}
        self.assertIn('2,049.19',sections['Valuation'])
        self.assertNotIn('Value per share (base case)',sections['Valuation'])
        self.assertIn('327.48',sections['Cash flow'])
        self.assertIn('-161.53',sections['Cash flow'])
        self.assertIn('265.47',sections['Cash flow'])
        analysis=snapshot('RITES','analysis')['data']
        self.assertFalse(analysis['intrinsic_value_available'])
        self.assertEqual(analysis['interpretation'],'operating_cash_sensitivity')

    def test_navigation_has_only_search_directory_link(self):
        sys.path.insert(0,str(ROOT/'ecc/web'))
        import re
        from site_pages import render_home,render_company
        for html in (render_home(),render_company('NCC')):
            nav=re.search(r'<div class="links">(.*?)</div>',html,re.S)[1]
            self.assertNotIn('href="/companies"',nav)
            self.assertIn('href="/search"',nav)


if __name__=='__main__':unittest.main()
