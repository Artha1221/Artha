"""Production research adapters and HTTP validation, with published data only."""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'web'))
from research_data import compare, directory, company, safe_html, period, news_items
from research_scenarios import calculate, public_config
from api.research import handler
from ecc.api import test_site


class ResearchTests(unittest.TestCase):
    call = test_site.SiteTests.call

    def test_news_keeps_short_sourced_summaries(self):
        items = news_items([{'date':'2026-11-07','summary':'Example Ltd. reported revenue of ₹12.5 crore. Profit rose. Costs eased. More detail follows.',
                             'pdf':'https://issuer.test/result.pdf'},
                            {'text':'Unsafe link','pdf':'javascript:alert(1)'},
                            {'text':'No source link'}])
        self.assertEqual(len(items),1)
        self.assertEqual(items[0]['summary'],'Example Ltd. reported revenue of ₹12.5 crore. Profit rose. Costs eased.')
        self.assertEqual(items[0]['url'],'https://issuer.test/result.pdf')
        self.assertTrue(all(n['url'] and n['summary'] for n in company('BSE')['news']))

    def test_research_tables_and_sanitization(self):
        rendered = safe_html('Deck figures\n| Period | Amount |\n| --- | --- |\n| FY26 | 12 |\n<script>alert(1)</script>\n[Bad](javascript:alert(1))')
        self.assertIn('<table>', rendered)
        self.assertIn('<td>12</td>', rendered)
        self.assertNotIn('<script', rendered)
        self.assertNotIn('href="javascript:', rendered)
        quarterly = next(s for s in company('HDFCBANK')['sections'] if s['name'] == 'Quarterly')
        self.assertIn('<table>', quarterly['html'])
        self.assertNotIn('| Q3FY25 |', quarterly['html'])

    def test_overview_reuses_business_context(self):
        self.assertIn('ERP', company('BSOFT')['intro'])
        self.assertIn('funding costs', company('HDFCBANK')['intro'])
        self.assertIn('profit per tonne', company('TATASTEEL')['intro'])
        self.assertFalse(company('RELIANCE')['intro'])

    def test_scenario_reference_context(self):
        cfg = public_config('TATASTEEL')
        self.assertIn('model price 30 Oct 2026', cfg['period'])
        self.assertNotIn('fixture', public_config('RELIANCE')['reason'])

    def test_it_peer_groups_and_reporting_calendars(self):
        self.assertEqual(period('Dec 2025'),'2025-12')
        self.assertIn('2025-12',company('HEXT')['annual'])
        self.assertEqual(company('FRACTAL')['annual']['2026-03']['Sales'],'3,299.70')
        self.assertEqual(company('TATAELXSI')['basis'],'Standalone')
        peer = compare(['TCS','INFY'])
        self.assertEqual(peer['family'],'IT consulting and services')
        self.assertTrue(all(v is not None for v in next(r['values'] for r in peer['rows'] if r['label']=='CFO / positive PAT')))
        with self.assertRaises(ValueError):
            compare(['INFY','OFSS'])
        with self.assertRaises(ValueError):
            compare(['TCS','FSL'])
        with self.assertRaisesRegex(ValueError,'No common complete annual period'):
            compare(['TCS','HEXT'])

    def test_models_and_validation(self):
        self.assertAlmostEqual(calculate('HDFCBANK', {})['value'], 473.1591336, places=5)
        self.assertAlmostEqual(calculate('BSOFT', {})['value'], 360.0379737, places=5)
        self.assertNotEqual(calculate('HDFCBANK', {'nim_shift': .25})['value'], calculate('HDFCBANK', {})['value'])
        for body in ({'discount_rate': 8, 'terminal_growth': 8}, {'nim_shift': float('nan')}, {'unknown': 1}):
            with self.assertRaises(ValueError):
                calculate('HDFCBANK', body)
        configs = [public_config(row['symbol']) for row in directory() if row['coverage'] and row['sector']!='Construction']
        self.assertEqual(sum(bool(c['kind']) for c in configs), 81)

    def test_financial_company_scope_and_business_metrics(self):
        self.assertIn('Credit overlay',[r['title'] for r in company('BAJFINANCE')['risks']])
        life = company('HDFCLIFE')
        self.assertEqual(life['family'],'Life insurance')
        self.assertEqual(life['basis'],'Standalone')
        self.assertEqual(life['annual']['2026-03']['Gross premium income'],'79,387.07')
        self.assertNotIn('Operating margin',[r[0] for r in life['financialMetrics']])
        insurers = compare(['HDFCLIFE','ICICILIFE'])
        self.assertEqual(insurers['period'],'2026-03')
        self.assertEqual(insurers['rows'][0]['label'],'Gross premium income')
        self.assertTrue(all(v is not None for v in insurers['rows'][0]['values']))
        funds = compare(['HDFCAMC','NAM-INDIA'])
        self.assertEqual(funds['family'],'Asset management')
        self.assertNotIn('ROCE',[r['label'] for r in funds['rows']])
        self.assertIn('2025-12',company('CRISIL')['annual'])
        self.assertNotIn('2025-03',company('CRISIL')['annual'])
        self.assertIn('2026-03',company('PINELABS')['annual'])
        with self.assertRaises(ValueError):
            compare(['HDFCLIFE','ICICIGI'])
        with self.assertRaises(ValueError):
            compare(['BAJFINANCE','PFC'])

    def test_comparable_periods(self):
        result = compare(['HDFCBANK', 'ICICIBANK'])
        self.assertIn(result['period'], result['periods'])
        with self.assertRaises(ValueError):
            compare(['HDFCBANK', 'TATASTEEL'])

    def test_construction_execution_http(self):
        headers = {'Origin': 'https://artha-ruddy.vercel.app', 'Content-Type': 'application/json'}
        status, _, body = self.call(handler, 'POST', '/api/research/scenario/IRCON', '{"funding":100}', headers)
        self.assertEqual(status, 200)
        result=json.loads(body)
        self.assertEqual(result['output'], 'execution')
        self.assertNotIn('value', result)
        self.assertLess(result['cumulativeCash'], 0)
        self.assertEqual(self.call(handler, 'POST', '/api/research/scenario/IRCON', '{"funding":-1}', headers)[0], 400)

    def test_http_boundary(self):
        self.assertEqual(self.call(handler, 'GET', '/api/research/directory')[0], 200)
        self.assertEqual(self.call(handler, 'POST', '/api/research/scenario/HDFCBANK', '{}', {'Origin': 'https://other.test'})[0], 403)
        headers = {'Origin': 'https://artha-ruddy.vercel.app', 'Content-Type': 'application/json'}
        for body in ('[]', '{', '{"discount_rate":8,"terminal_growth":8}'):
            self.assertEqual(self.call(handler, 'POST', '/api/research/scenario/HDFCBANK', body, headers)[0], 400)
        status, _, body = self.call(handler, 'POST', '/api/research/scenario/HDFCBANK', '{}', headers)
        self.assertEqual(status, 200)
        self.assertAlmostEqual(json.loads(body)['value'], 473.1591336, places=5)


if __name__ == '__main__':
    unittest.main()
