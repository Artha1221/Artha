"""Source horizons, estimate vintages and honest gaps in the forward research views."""
import json
import math
import re
import unittest
from datetime import date
from urllib.parse import urlsplit

from export_research import HERE
from research_forward import sections


LIBRARY = json.loads((HERE.parent/'content/forward_research.json').read_text(encoding='utf-8'))


class ForwardTests(unittest.TestCase):
    def test_every_forward_number_has_a_dated_source_and_explicit_period(self):
        checked = date.fromisoformat(LIBRARY['checked'])
        for source in LIBRARY['sources'].values():
            self.assertLessEqual(date.fromisoformat(source['date']), checked)
            self.assertEqual(urlsplit(source['url']).scheme, 'https')
            self.assertTrue(source['publisher'] and source['title'])
        for symbol, entries in LIBRARY['companies'].items():
            for entry in entries:
                self.assertIn(entry['source'], LIBRARY['sources'])
                self.assertTrue(entry['basis'])
                if entry.get('valuation'):
                    self.assertTrue(math.isfinite(entry['valuation']['target']) and entry['valuation']['target'] > 0)
                for metric in entry['metrics']:
                    self.assertTrue(metric['unit'] and metric['values'], symbol)
                    for period, value in metric['values'].items():
                        self.assertRegex(period, r'^(?:Q[1-4] )?(FY|CY)\d{2}E?$')
                        self.assertTrue(str(value).strip(), symbol)
        tcs = LIBRARY['companies']['TCS'][0]
        eps = next(m for m in tcs['metrics'] if m['name']=='Adjusted EPS')
        self.assertEqual(eps['values'], {'FY27E':'153.6','FY28E':'155.8'})

    def test_forecast_stops_at_source_horizon_and_keeps_models_separate(self):
        library = {'sources':{'report':{'publisher':'Issuer','date':'2026-10-23','title':'FY27 outlook','url':'https://issuer.test/report'}},
                   'companies':{'HDFCBANK':[{'source':'report','kind':'Management guidance','basis':'Consolidated',
                       'metrics':[{'name':'Growth','unit':'%','values':{'FY27':'1–2'}}]}]}}
        original = [{'name':'Forecast','title':'Old model','markdown':'| Period | Model profit |\n|---|---|\n| FY28 | 100 |\n| FY29 | 100 |'}]
        result = {s['name']:s for s in sections('HDFCBANK', original, library)}
        self.assertIn('FY27', result['Forecast']['markdown'])
        self.assertNotIn('FY28', result['Forecast']['markdown'])
        self.assertNotIn('FY29', result['Forecast']['markdown'])
        self.assertIn('FY29', result['Model assumptions']['markdown'])
        self.assertEqual(result['Model assumptions']['status'], 'Illustrative model')

    def test_unavailable_forecasts_do_not_invent_years_or_zero_values(self):
        result = {s['name']:s for s in sections('UNKNOWN', [], LIBRARY)}
        self.assertEqual(set(result), {'Forecast','Valuation','Scenarios'})
        self.assertIn('No verified company-specific forecast', result['Forecast']['markdown'])
        self.assertNotIn('|', result['Forecast']['markdown'])
        self.assertNotRegex(result['Forecast']['markdown'], r'\| FY\d\d')
        self.assertIn('not a zero value', result['Valuation']['markdown'])


if __name__=='__main__':
    unittest.main()
