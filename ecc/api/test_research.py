"""Production research adapters and HTTP validation, with published data only."""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'web'))
from research_data import compare, directory, company, safe_html, period, news_items, tables
from research_scenarios import calculate, public_config
from api.research import handler
from ecc.api import test_site


class ResearchTests(unittest.TestCase):
    call = test_site.SiteTests.call

    def test_forward_sections_keep_source_years_and_coverage_honest(self):
        bank = company('HDFCBANK')
        forecast = next(s for s in bank['sections'] if s['name']=='Forecast')
        self.assertIn('FY28E',forecast['markdown'])
        self.assertNotIn('FY29',forecast['markdown'])
        assumptions = next(s for s in bank['sections'] if s['name']=='Model assumptions')
        self.assertIn('FY29',assumptions['markdown'])
        self.assertEqual(assumptions['status'],'Illustrative model')
        core = company('ENRIN')
        self.assertFalse(core['coverage'])
        self.assertFalse(core['scenarioAvailable'])
        self.assertTrue({'Forecast','Valuation','Scenarios'} <= {s['name'] for s in core['sections']})
        self.assertIn('No verified company-specific forecast',core['sections'][0]['markdown'])
        self.assertFalse(public_config('ENRIN')['kind'])
        partial = company('LGEINDIA')
        self.assertFalse(partial['coverage'])
        self.assertTrue(partial['forwardAvailable'])
        self.assertIn('FY28E',next(s['markdown'] for s in partial['sections'] if s['name']=='Forecast'))
        execution = public_config('LT')
        self.assertTrue(company('LT')['scenarioAvailable'])
        self.assertEqual(len(execution['baseResult']['rows']),1)
        self.assertIn('single-period',execution['period'])
        for symbol, periods in [('WIPRO',('Q3 FY27',)),('ONESOURCE',('FY28',))]:
            text = next(s['markdown'] for s in company(symbol)['sections'] if s['name']=='Forecast')
            self.assertEqual({tuple(t[0][1:]) for t in tables(text)}, {periods})
            self.assertFalse(public_config(symbol)['kind'])

    def test_source_eps_sensitivity_cannot_extend_the_report_horizon(self):
        cfg = public_config('TCS')
        self.assertEqual(cfg['output'],'earnings_multiple')
        self.assertEqual(set(cfg['estimates']),{'FY27E','FY28E'})
        self.assertEqual(cfg['source']['date'],'2026-10-09')
        self.assertAlmostEqual(cfg['baseResult']['value'],2050)
        result = calculate('TCS',{'period':'FY27E','eps':150,'multiple':12})
        self.assertEqual(result['value'],1800)
        self.assertNotIn('upside',result)
        self.assertNotEqual(calculate('TCS',{'period':'FY27E'})['value'],cfg['baseResult']['value'])
        for changes in ({'period':'FY29E'},{'eps':-1},{'eps':True},{'multiple':float('nan')},{'growth':10}):
            with self.assertRaises(ValueError):calculate('TCS',changes)

    def test_news_keeps_short_sourced_summaries(self):
        items = news_items([{'date':'2026-11-07','summary':'Example Ltd. reported revenue of ₹12.5 crore. Profit rose. Costs eased. More detail follows.',
                             'pdf':'https://issuer.test/result.pdf'},
                            {'text':'Unsafe link','pdf':'javascript:alert(1)'},
                            {'text':'No source link'}])
        self.assertEqual(len(items),1)
        self.assertEqual(items[0]['summary'],'Example Ltd. reported revenue of ₹12.5 crore. Profit rose. Costs eased.')
        self.assertEqual(items[0]['url'],'https://issuer.test/result.pdf')
        self.assertTrue(all(n['url'] and n['summary'] for n in company('BSE')['news']))

    def test_lender_sensitivity_keeps_book_value_separate_from_earnings(self):
        cfg = public_config('CANFINHOME')
        self.assertEqual(cfg['output'], 'lender_equity')
        self.assertIn('capitalRows', cfg['baseResult'])
        cfg = cfg['publishedSensitivity']
        self.assertEqual(cfg['output'], 'book_multiple')
        self.assertEqual(cfg['estimates'], {'FY27E':506.0,'FY28E':583.0})
        self.assertEqual(cfg['multipleLabel'], 'P/ABV')
        self.assertAlmostEqual(cfg['baseResult']['value'], 900)
        result = calculate('CANFINHOME', {'period':'FY27E','book':600,'multiple':2})
        self.assertEqual(result['value'], 1200)
        self.assertNotIn('eps', result)
        self.assertNotIn('upside', result)
        for invalid in ({'eps':10},{'book':False},{'book':float('inf')},{'period':'FY29E'}):
            with self.assertRaises(ValueError):
                calculate('CANFINHOME', invalid)

    def test_new_report_horizons_and_scope_are_retained(self):
        iks = next(s['markdown'] for s in company('IKS')['sections'] if s['name']=='Forecast')
        self.assertIn('FY29E', iks)
        self.assertNotIn('| FY30', iks)
        aster = next(s['markdown'] for s in company('ASTERDM')['sections'] if s['name']=='Forecast')
        self.assertIn('pro forma', aster)
        self.assertIn('2026-08-21', aster)
        jsw = next(s['markdown'] for s in company('JSWSTEEL')['sections'] if s['name']=='Forecast')
        self.assertIn('exclude Bhushan', jsw)
        self.assertIn('2026-05-15', jsw)
        pnc = next(s['markdown'] for s in company('PNCINFRA')['sections'] if s['name']=='Scenarios')
        self.assertIn('Reference-period operating cash', pnc)
        self.assertNotIn('chosen P/E', pnc)
        for symbol in ('CANFINHOME','EMCURE','IKS'):
            sources = next(s['markdown'] for s in company(symbol)['sections'] if s['name']=='Sources')
            self.assertIn('Forward research sources', sources)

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
        self.assertFalse(company('ENRIN')['intro'])

    def test_scenario_reference_context(self):
        cfg = public_config('TATASTEEL')
        self.assertIn('model price 30 Oct 2026', cfg['period'])
        self.assertNotIn('fixture', public_config('ENRIN')['reason'])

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
        self.assertGreaterEqual(sum(bool(c['kind']) for c in configs), 90)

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
        # An unread rejected body can reset the local HTTP connection on Windows.
        self.assertEqual(self.call(handler, 'POST', '/api/research/scenario/HDFCBANK', '', {'Origin': 'https://other.test'})[0], 403)
        headers = {'Origin': 'https://artha-ruddy.vercel.app', 'Content-Type': 'application/json'}
        for body in ('[]', '{', '{"discount_rate":8,"terminal_growth":8}'):
            self.assertEqual(self.call(handler, 'POST', '/api/research/scenario/HDFCBANK', body, headers)[0], 400)
        status, _, body = self.call(handler, 'POST', '/api/research/scenario/HDFCBANK', '{}', headers)
        self.assertEqual(status, 200)
        self.assertAlmostEqual(json.loads(body)['value'], 473.1591336, places=5)


    def test_screener_endpoint(self):
        status, _, body = self.call(handler, 'GET', '/api/research/screener')
        self.assertEqual(status, 200)
        data = json.loads(body)
        rows_dir = directory()
        expected_total = len(rows_dir)
        expected_covered = sum(1 for r in rows_dir if r['coverage'])
        self.assertGreaterEqual(expected_total, 750)
        self.assertGreaterEqual(expected_covered, 300)
        self.assertEqual(data['total'], expected_total)
        self.assertEqual(data['covered'], expected_covered)
        self.assertEqual(len(data['rows']), expected_total)

        status, _, body = self.call(handler, 'GET', '/api/research/screener?sector=Healthcare&min_roe=10&sort=arthaUpside&dir=desc')
        self.assertEqual(status, 200)
        filtered = json.loads(body)
        self.assertGreater(filtered['matched'], 5)
        for r in filtered['rows']:
            self.assertEqual(r['sector'], 'Healthcare')
            self.assertGreaterEqual(r['roe'], 10)
        upsides = [r['arthaUpside'] for r in filtered['rows'] if r['arthaUpside'] is not None]
        self.assertEqual(upsides, sorted(upsides, reverse=True))
        self.assertEqual(self.call(handler, 'GET', '/api/research/screener?min_roe=abc')[0], 400)
        pb_st, _, pb_body = self.call(handler, 'GET', '/api/research/screener?coverage=full&max_from_52w_high=-15&min_rev_cagr_3y=5')
        self.assertEqual(pb_st, 200)
        for r in json.loads(pb_body)['rows']:
            self.assertLessEqual(r['pctFrom52wHigh'], -15)
            self.assertGreaterEqual(r['revCagr3Y'], 5)


    def test_signal_news_dedupes_and_classifies_noise(self):
        raw = [
            {
                'date': '2026-12-01 09:08',
                'group': 'Press and presentations',
                'category': 'Press Release',
                'text': 'Sun Pharma has informed the Exchange regarding a press release titled "IlumyaÂ® launched in India".',
                'pdf': 'https://nsearchives.nseindia.com/corporate/SUN_1.pdf',
                'summary': '',
            },
            {
                'date': '2026-12-01 09:08',
                'group': 'Press and presentations',
                'category': 'Press Release',
                'text': 'Sun Pharma has informed the Exchange regarding a press release titled "IlumyaÂ® launched in India".',
                'pdf': 'https://nsearchives.nseindia.in/corporate/SUN_1.pdf',
            },
            {
                'date': '2026-11-28 16:00',
                'group': 'Results',
                'category': 'Outcome of Board Meeting',
                'text': 'Example Ltd has submitted to the Exchange, the financial results for the quarter ended September 30, 2026.',
                'pdf': 'https://nsearchives.nseindia.com/corporate/RES_1.pdf',
            },
            {
                'date': '2026-11-27 12:00',
                'group': 'Clarifications',
                'category': 'News Verification',
                'text': 'The Exchange has sought clarification regarding increase in volume.',
                'pdf': 'https://nsearchives.nseindia.com/corporate/NV_1.pdf',
            },
            {
                'date': '2026-11-26 10:00',
                'group': 'Corporate actions',
                'category': 'Record Date',
                'text': 'Intimation of record date for corporate action.',
                'pdf': 'https://nsearchives.nseindia.com/corporate/RD_1.pdf',
            },
        ]
        cleaned = news_items(raw, symbol='SUNPHARMA', name='Sun Pharmaceutical', sector='Healthcare')
        self.assertEqual(len(cleaned), 4)
        self.assertEqual(cleaned[0]['headline'], 'Ilumya® launched in India')
        self.assertEqual(cleaned[0]['url'], 'https://nsearchives.nseindia.com/corporate/SUN_1.pdf')
        self.assertFalse(cleaned[0]['isNoise'])
        self.assertEqual(cleaned[1]['tag'], 'Earnings')
        self.assertFalse(cleaned[1]['isNoise'])
        self.assertTrue(cleaned[2]['isNoise'])
        self.assertTrue(cleaned[3]['isNoise'])

    def test_signal_feed_endpoint(self):
        status, _, body = self.call(handler, 'GET', '/api/research/feed')
        self.assertEqual(status, 200)
        data = json.loads(body)
        self.assertEqual(data['mode'], 'market')
        self.assertGreater(data['matched'], 50)
        self.assertGreater(data['hiddenNoise'], 0)
        self.assertTrue(all(not it['isNoise'] for it in data['items']))

        status, _, body = self.call(handler, 'GET', '/api/research/feed?symbols=SUNPHARMA,HDFCBANK&include_noise=0')
        self.assertEqual(status, 200)
        wl = json.loads(body)
        self.assertEqual(wl['mode'], 'watchlist')
        self.assertTrue(all(it['symbol'] in ('SUNPHARMA', 'HDFCBANK') and not it['isNoise'] for it in wl['items']))

        status, _, body = self.call(handler, 'GET', '/api/research/feed?symbols=SUNPHARMA&include_noise=1')
        self.assertEqual(status, 200)
        wl_noise = json.loads(body)
        self.assertTrue(any(it['isNoise'] for it in wl_noise['items']))

        status, _, body = self.call(handler, 'GET', '/api/research/feed?tag=Earnings&limit=10')
        self.assertEqual(status, 200)
        earn = json.loads(body)
        self.assertTrue(all(it['tag'] == 'Earnings' for it in earn['items']))

    def test_fast_company_mode_and_cache_headers(self):
        status, headers, body = self.call(handler, 'GET', '/api/research/company/SUNPHARMA?mode=fast')
        self.assertEqual(status, 200)
        self.assertIn('s-maxage=', headers.get('Cache-Control', ''))
        self.assertEqual(headers.get('X-Robots-Tag'), 'noindex')
        data = json.loads(body)
        self.assertEqual(data['symbol'], 'SUNPHARMA')
        self.assertTrue(data['bars'])
        self.assertTrue(data['news'])

    def test_scenario_post_env_origin_and_rate_limit(self):
        import os
        from unittest.mock import patch
        import api.research as research_api

        research_api._SCENARIO_BUCKETS.clear()
        try:
            with patch.dict(os.environ, {'SITE_URL': 'https://custom.example/'}):
                self.assertEqual(self.call(handler, 'POST', '/api/research/scenario/HDFCBANK', '', {'Origin': 'https://artha-ruddy.vercel.app'})[0], 403)
                status, headers, _ = self.call(handler, 'POST', '/api/research/scenario/HDFCBANK', '{}', {'Origin': 'https://custom.example', 'Content-Type': 'application/json', 'X-Vercel-Forwarded-For': '203.0.113.55'})
                self.assertEqual(status, 200)
                self.assertEqual(headers.get('X-Robots-Tag'), 'noindex')

            hdrs = {'Origin': 'https://artha-ruddy.vercel.app', 'Content-Type': 'application/json', 'X-Vercel-Forwarded-For': '203.0.113.77'}
            with patch.object(research_api, '_SCENARIO_LIMIT', 3):
                codes = [self.call(handler, 'POST', '/api/research/scenario/HDFCBANK', '' if i == 3 else '{}', hdrs)[0] for i in range(4)]
                self.assertEqual(codes, [200, 200, 200, 429])
        finally:
            research_api._SCENARIO_BUCKETS.clear()


if __name__ == '__main__':
    unittest.main()
