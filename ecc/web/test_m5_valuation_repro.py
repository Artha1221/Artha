"""M5 sector routing, reproducible scenario arithmetic and public export parity."""
import json
import math
import sys
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

from openpyxl import load_workbook

sys.path.insert(0, str(Path(__file__).resolve().parent))
import excel_export
import research_scenarios as scenarios
from ecc.api.test_public_research import request
from research_scenarios import calculate, calculate_nav, calculate_rnpv, public_config
from site_pages import SITE


NAV = dict(gross_asset_value_cr=1200, net_debt_cr=180, minority_interest_cr=20, shares_cr=10)
FLOW = dict(peak_sales_cr=400, cash_margin=.3, probability=.5, year=2)
PIPELINE = dict(shares_cr=10, net_cash_cr=25, discount_rate=.1,
                pipeline=[FLOW, dict(FLOW, probability=1, year=3)])
FRAMING = 'Illustrative user-scenario output based on your inputs — not a price target or investment recommendation.'
ADVISORY = r'(?i)\b(buy|sell|hold|price target|target price|recommend(?:ation|ed)?|strong buy|strong sell)\b'


class SectorTests(unittest.TestCase):
    def test_registry_routes_before_parsing_financial_text(self):
        for family, symbols in [
            ('bank_residual_income', ['HDFCBANK','PSB']),
            ('lender_equity', ['AAVAS','BAJFINANCE','HDFCLIFE','GODIGIT']),
            ('it_fcff', ['BSOFT']), ('construction_execution', ['LT','RITES']),
            ('operating_fcff', ['TATASTEEL','SUNPHARMA']),
            ('nav', ['DLF','GODREJPROP','PHOENIXLTD','EMBASSY']), ('rnpv', ['SPARC'])]:
            for symbol in symbols:
                with self.subTest(symbol=symbol):
                    self.assertEqual(scenarios.model_policy(symbol)['modelFamily'], family)
        with patch.object(scenarios, 'company', return_value=scenarios.company('TATASTEEL', live=False)):
            for symbol in ('PSB', 'GODIGIT', 'DLF', 'SPARC'):
                self.assertEqual(public_config(symbol)['output'], 'not_meaningful')

    def test_wrong_sector_and_unknown_overrides_fail_closed(self):
        for symbol in ('HDFCBANK','PSB','BAJFINANCE','AAVAS','GODIGIT','HDFCLIFE',
                       'BSOFT','LT','DLF','EMBASSY','SPARC','TCS'):
            for key in ('model', 'requestedModel'):
                with self.subTest(symbol=symbol, key=key), self.assertRaisesRegex(ValueError, 'disallowed.*'+symbol):
                    calculate(symbol, {key:'operating_fcff'})
        for bad in ('nav','rnpv','bank_residual_income',None,True,[], 'unknown'):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                calculate('TATASTEEL', {'model':bad})
        self.assertEqual(scenarios.validate_model_family('BSOFT','IT FCFF'), 'it_fcff')

    def test_no_invented_default_when_inputs_are_missing(self):
        for symbol in ('PSB','BAJFINANCE','GODIGIT','ENRIN','DLF','SPARC'):
            with self.subTest(symbol=symbol):
                cfg = public_config(symbol)
                self.assertEqual(cfg['output'], 'not_meaningful')
                self.assertFalse(cfg['kind'])
                self.assertNotIn('baseResult', cfg)
                with self.assertRaises(ValueError) as caught:
                    calculate(symbol, {})
                self.assertEqual(str(caught.exception), cfg['reason'])

    def test_api_dispatch_and_rejection(self):
        for symbol, body, status in [('GODIGIT', {'requestedModel':'operating_fcff'}, 400),
                                     ('DLF', dict(NAV, model='NAV'), 200),
                                     ('SPARC', dict(PIPELINE, requestedModel='rNPV'), 200)]:
            with self.subTest(symbol=symbol):
                content = json.dumps(body).encode()
                headers = {'Origin':SITE, 'Content-Type':'application/json', 'Content-Length':str(len(content))}
                code, _, raw = request('/api/research/scenario/'+symbol, 'POST', headers=headers, body=content)
                self.assertEqual(code, status)
                if code == 200:
                    self.assertEqual(json.loads(raw), calculate(symbol, body))
                else:
                    self.assertIn('disallowed', json.loads(raw)['error'])


class ScenarioTests(unittest.TestCase):
    def test_envelopes_replay_exactly_in_public_input_units(self):
        cases = [
            ('HDFCBANK', 'bank_residual_income', {'nim_shift':.25}),
            ('SBIN', 'bank_residual_income', {'credit_shift':.1}),
            ('AAVAS', 'lender_equity', {'roe':17}),
            ('BSOFT', 'it_fcff', {'usd_growth':12.25}),
            ('HINDZINC', 'operating_fcff', {'margin':45}),
            ('LT', 'construction_execution', {'funding':100}),
            ('TCS', 'earnings_multiple', {'period':'FY27E'}),
            ('CANFINHOME', 'book_multiple', {'book':600, 'multiple':2}),
            ('DLF', 'nav', NAV), ('SPARC', 'rnpv', PIPELINE)]
        for symbol, family, changes in cases:
            with self.subTest(symbol=symbol):
                result = calculate(symbol, changes)
                saved = json.loads(json.dumps(result, allow_nan=False))['reproducibility']
                self.assertEqual((saved['modelVersion'], saved['modelFamily'], saved['symbol']), ('m5.1', family, symbol))
                expected_unit = '₹ crore' if family == 'construction_execution' else '₹/share'
                self.assertEqual((saved['currency'],saved['unit'],saved['precisionDecimals']), ('INR',expected_unit,2))
                self.assertEqual(saved['framing'], FRAMING)
                self.assertTrue(saved['formulas'])
                self.assertIsInstance(saved['baselineInputs'], dict)
                self.assertEqual({k:saved['inputs'][k] for k in changes}, changes)
                self.assertTrue({'quoteDate','financialReferenceDate','period'} <= saved['dataSnapshot'].keys())
                self.assertEqual(saved['dataSnapshot']['quoteDate'], result.get('priceDate'))
                self.assertEqual(calculate(symbol, dict(saved['inputs'], model=family)), result)
                if 'upside' in result:
                    self.assertAlmostEqual(result['modelVsPricePct'], 100*(result['value']/result['price']-1))
                    self.assertEqual(result['modelVsPricePct'], 100*result['upside'])
                else:
                    self.assertNotIn('modelVsPricePct', result)
                self.assertNotRegex(json.dumps(result, ensure_ascii=False).replace(FRAMING, ''), ADVISORY)

    def test_bank_lender_it_and_operating_validation(self):
        for symbol in ('HDFCBANK','AAVAS','BSOFT','HINDZINC'):
            for bad in ({'discount_rate':8.5,'terminal_growth':8}, {'discount_rate':8,'terminal_growth':8},
                        {'discount_rate':True}, {'discount_rate':math.nan}, {'terminal_growth':math.inf}):
                with self.subTest(symbol=symbol, bad=bad), self.assertRaises(ValueError):
                    calculate(symbol, bad)
        for symbol, bad in [('HDFCBANK', {'nim_shift':-2}), ('AAVAS', {'terminal_roe':6,'terminal_growth':6}),
                            ('BSOFT', {'ebit_margin':0}), ('TATASTEEL', {'roic':8,'terminal_growth':8}),
                            ('TATASTEEL', {'margin':1})]:
            with self.subTest(symbol=symbol, bad=bad), self.assertRaises(ValueError):
                calculate(symbol, bad)

    def test_operating_reverse_dcf_reprices_with_selected_drivers(self):
        for changes in ({}, {'margin':48,'terminal_growth':4,'discount_rate':12,'roic':22}):
            result = calculate('HINDZINC', changes)
            growth = result['diagnostics']['price_implied_growth']
            self.assertTrue(-.2 <= growth <= .4)
            replay = calculate('HINDZINC', dict(changes, growth=growth*100))
            self.assertAlmostEqual(replay['value'], result['price'], delta=.01)
        self.assertIsNone(calculate('TATASTEEL', {})['diagnostics']['price_implied_growth'])

    def test_reverse_dcf_handles_decreasing_and_ambiguous_values(self):
        cfg = scenarios.config('HINDALCO')
        for growth in (-20, 10, 40):
            price = calculate('HINDALCO', {'growth':growth})['value']
            with patch.object(scenarios, 'config', return_value=dict(cfg, price=price)):
                implied = calculate('HINDALCO', {})['diagnostics']['price_implied_growth']
                self.assertAlmostEqual(implied, growth/100)
        with patch.object(scenarios, 'fcff', side_effect=lambda *args, **kw: (args[3]**2, [])):
            self.assertIsNone(scenarios._implied_growth(cfg['args'], .05, .1, cfg['fields'][0]))

    def test_construction_reports_cash_only(self):
        result = calculate('LT', {'growth':10,'margin':20,'conversion':50,'funding':300})
        self.assertAlmostEqual(result['cumulativeCash'], scenarios.EXECUTION['LT']['revenue']*1.1*.2*.5-300)
        self.assertNotIn('value', result)
        for funding in (-1, True, math.nan):
            with self.assertRaises(ValueError):
                calculate('LT', {'funding':funding})

    def test_multiple_sensitivity_does_not_override_explicit_lender_selection(self):
        self.assertEqual(calculate('CANFINHOME', {'book':600,'multiple':2})['value'], 1200)
        self.assertEqual(calculate('TCS', {'eps':150,'multiple':12})['value'], 1800)
        for symbol, changes in [('TCS', {'period':'FY40E'}), ('TCS', {'multiple':False}),
                                ('CANFINHOME', {'model':'lender_equity','book':600}),
                                ('CANFINHOME', {'model':'lender_equity','requestedModel':'book_multiple'})]:
            with self.assertRaises(ValueError):
                calculate(symbol, changes)

    def test_nav_discounts_and_invalid_balances(self):
        self.assertEqual(calculate_nav(NAV)['value'], 100)
        for symbol in ('DLF','GODREJPROP','PHOENIXLTD','EMBASSY'):
            self.assertEqual(calculate(symbol, dict(NAV, discount_pct=60))['value'], 40)
        for key, invalid in [('shares_cr',0), ('gross_asset_value_cr',-1), ('gross_asset_value_cr',math.nan),
                             ('net_debt_cr',math.inf), ('minority_interest_cr',True), ('shares_cr',False),
                             ('discount_pct',-1), ('discount_pct',60.1), ('unknown',1)]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                calculate('DLF', {**NAV, key:invalid})

    def test_rnpv_discounts_only_supplied_flows_and_preserves_inputs(self):
        expected = (25 + 60/1.1**2 + 120/1.1**3)/10
        self.assertAlmostEqual(calculate_rnpv(PIPELINE)['value'], expected)
        inputs = json.loads(json.dumps(PIPELINE))
        result = calculate('SPARC', inputs)
        inputs['pipeline'][0]['year'] = 10
        self.assertEqual(result['reproducibility']['inputs'], PIPELINE)
        self.assertAlmostEqual(result['value'], expected)

    def test_rnpv_invalid_or_incomplete_inputs(self):
        invalid = [{'discount_rate':v} for v in (0,-.1,1,math.inf,True)]
        invalid.extend([{'shares_cr':0}, {'pipeline':[]}, {'pipeline':[{}]}, {'pipeline':None}])
        for key, bad in [('probability',0), ('probability',1.1), ('probability',math.nan), ('probability',True),
                         ('year',0), ('year',1.5), ('cash_margin',1.1), ('peak_sales_cr',-200)]:
            invalid.append({'pipeline':[{**FLOW, key:bad}]})
        for bad in invalid:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                calculate('SPARC', {**PIPELINE, **bad})


class ExportTests(unittest.TestCase):
    def test_independent_operating_pv_and_excel_scenario_parity(self):
        for symbol in ('HINDZINC','HDFCBANK','AAVAS','BSOFT','TCS'):
            with self.subTest(symbol=symbol):
                cfg = public_config(symbol)
                base = cfg['baseResult']
                saved = base['reproducibility']
                replay = calculate(symbol, saved['inputs'])
                self.assertAlmostEqual(base['value'], replay['value'], delta=.01)
                if symbol == 'HINDZINC':
                    a = {k:v/100 for k,v in saved['inputs'].items()}
                    ref = saved['dataSnapshot']['referenceInputs']
                    rows = replay['rows']
                    g, rate = a['terminal_growth'], a['discount_rate']
                    cash_pv = sum(row['cash']/(1+rate)**year for year,row in enumerate(rows,1))
                    nopat = rows[-1]['revenue']*(1+g)*(a['margin']-ref['da_ratio'])*(1-ref['tax_rate'])
                    terminal = nopat*(1-g/a['roic'])/(rate-g)
                    equity = cash_pv + terminal/(1+rate)**len(rows) - ref['net_debt_cr'] - ref['minority_interest_cr']
                    self.assertAlmostEqual(equity/ref['shares_cr'], base['value'], delta=.01)
                wb = load_workbook(BytesIO(excel_export.build_workbook_bytes(symbol)), data_only=True)
                summary = {row[0]:row[1] for row in wb.active.values}
                self.assertAlmostEqual(summary['Base'], replay['value'], delta=.01)
                for case in cfg.get('scenarioCases', []):
                    self.assertAlmostEqual(summary[case['label']], case['value'], delta=.01)
                # The separately attributed analyst consensus is outside the scenario section.
                labels = list(summary)
                section = labels[labels.index('Public model scenarios'):labels.index('Model guardrails')]
                self.assertNotRegex(str([(key,summary[key]) for key in section]), ADVISORY)
                wb.close()


if __name__ == '__main__':
    unittest.main()
