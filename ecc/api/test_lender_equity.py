"""Source/share bridge and funded-growth checks for standalone lender equity models."""
import json
import copy
import statistics
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'ecc/web'))
from research_data import company
from research_scenarios import LENDERS, calculate, public_config


class LenderEquityTests(unittest.TestCase):
    def test_precise_saved_ratios_allow_native_form_submission(self):
        for symbol in LENDERS:
            cfg = public_config(symbol)
            self.assertTrue(all(f['step']=='any' for f in cfg['fields']))
            submitted = {f['key']:f['base'] for f in cfg['fields']}
            self.assertAlmostEqual(calculate(symbol,submitted)['value'],cfg['baseResult']['value'])

    def test_api_keeps_historical_scenarios_separate_from_current_intrinsic_values(self):
        from public_snapshot import snapshot
        analysis = snapshot('AAVAS','analysis')['data']
        self.assertEqual(analysis['interpretation'],'historical_equity_scenario')
        self.assertFalse(analysis['intrinsic_value_available'])
        self.assertTrue(analysis['historical_equity_value_available'])
        self.assertFalse(analysis['current_comparison_available'])
        self.assertEqual(analysis['valuation_as_of'],'2026-09-30')

    def test_book_loans_and_normalization_reconcile_to_dated_raw_facts(self):
        for symbol, inputs in LENDERS.items():
            with self.subTest(symbol=symbol):
                raw=json.loads((ROOT/inputs['source']['raw_input']).read_text(encoding='utf-8'))
                def fact(tag,start,end):
                    return next(v for a,b,v in raw['series'][tag] if a==start and b==end)
                self.assertEqual(inputs['book_crore'],fact('Equity',None,inputs['reference_date']))
                self.assertEqual(inputs['loans_crore'],fact('Loans',None,inputs['reference_date']))
                roes=[]
                for row in inputs['history']:
                    year=int(row['period'][:4])
                    start=row.get('period_start',f'{year-1}-04-01')
                    opening=row.get('opening_book_date',f'{year-1}-03-31')
                    profit=fact('ProfitLossForPeriod',start,row['period'])
                    book=fact('Equity',None,opening)
                    self.assertEqual(row['profit_crore'],profit)
                    self.assertEqual(row['opening_book_crore'],book)
                    roes.append(profit*row.get('annualization_factor',1)/book)
                self.assertAlmostEqual(inputs['normalized_roe'],statistics.median(roes))
                if len(inputs['history'])<3:
                    cfg=public_config(symbol)
                    self.assertIn('Single',cfg['period'])
                    self.assertIn('One observed',cfg['note'])
                if symbol=='HDBFS':
                    self.assertIn('annualization is not a full-year reported result',public_config(symbol)['note'])

    def test_unusable_ownership_shares_and_quote_inputs_fail_explicitly(self):
        from research_models import lender_equity
        good=LENDERS['AAVAS'];bars=company('AAVAS')['bars']
        for key, value in (('basis','Consolidated'),('book_crore',0),('book_crore',True),('shares_crore',float('nan')),
                           ('shares_crore',1),('face_value_rupees',-10)):
            with self.subTest(key=key,value=value):
                bad=copy.deepcopy(good);bad[key]=value
                with self.assertRaises(ValueError):lender_equity.config(bad,bars)
        for invalid_bars in ([],[[4102444800,1,1,1,1,1]],[[1,1,1,1,1,1]],[[bars[-1][0],1,1,1,0,1]]):
            with self.subTest(bars=invalid_bars):
                with self.assertRaises(ValueError):lender_equity.config(good,invalid_bars)

    def test_bonus_changes_share_basis_without_changing_total_equity(self):
        from unittest.mock import patch
        from research_scenarios import config
        adjusted = public_config('CONCORDBIO')
        with patch('research_scenarios.CORPORATE_ACTIONS', {}):
            original = public_config('CONCORDBIO')
            original_shares = config('CONCORDBIO')['args'][10]
        self.assertEqual(adjusted['shareBasisFactor'], .5)
        self.assertAlmostEqual(adjusted['baseResult']['value'], original['baseResult']['value']*.5)
        self.assertAlmostEqual(adjusted['baseResult']['price'], original['baseResult']['price']*.5)
        self.assertAlmostEqual(adjusted['baseResult']['diagnostics']['equity_value_crore'],
                               original['baseResult']['diagnostics']['equity_value_crore'])
        self.assertAlmostEqual(adjusted['baseResult']['diagnostics']['shares'], original_shares*2)

    def test_fixture_shares_reconcile_to_dated_paidup_capital_not_pat_eps(self):
        for symbol, inputs in LENDERS.items():
            with self.subTest(symbol=symbol):
                raw = json.loads((ROOT/inputs['source']['raw_input']).read_text(encoding='utf-8'))
                date = inputs['reference_date']
                capital = next(v for a,b,v in raw['series']['EquityShareCapital'] if a is None and b==date)
                face = next(v for a,b,v in raw['series']['FaceValueOfEquityShareCapital'] if a=='2026-04-01' and b==date)
                self.assertEqual(raw['basis'],'Standalone')
                self.assertAlmostEqual(inputs['shares_crore']*face,capital)
                self.assertEqual(inputs['source']['url'],raw['filings'][date])
                self.assertTrue(company(symbol)['scenarioAvailable'])

    def test_clean_surplus_and_loan_growth_do_not_create_unfunded_equity(self):
        for symbol in LENDERS:
            with self.subTest(symbol=symbol):
                cfg=public_config(symbol); result=cfg['baseResult']
                self.assertEqual(cfg['kind'],'Lender residual income')
                self.assertEqual(cfg['price_date'],LENDERS[symbol]['reference_date'])
                self.assertFalse(cfg['currentComparisonAvailable'])
                self.assertFalse(result['currentComparisonAvailable'])
                self.assertEqual(result['valuationAsOf'],result['priceDate'])
                self.assertEqual(result['comparisonBasis'],'historical_reference_date')
                self.assertAlmostEqual(result['diagnostics']['clean_surplus_difference_per_share'],0,places=8)
                book=LENDERS[symbol]['book_crore']
                ratio=next(f['base']/100 for f in cfg['fields'] if f['key']=='capital_ratio')
                for row in result['capitalRows']:
                    self.assertAlmostEqual(row['equity'],book+row['pat']-row['dividends'])
                    self.assertGreaterEqual(row['dividends'],-1e-8)
                    self.assertGreaterEqual(row['book_equity_to_loans']+1e-10,ratio)
                    book=row['equity']
                stressed=calculate(symbol,{'loan_growth':50,'roe':5})
                self.assertGreater(stressed['capitalRows'][0]['unfunded_desired_loans'],0)
                self.assertAlmostEqual(stressed['capitalRows'][0]['dividends'],0,places=8)

    def test_economic_and_input_boundaries(self):
        for changes in ({'roe':True},{'roe':float('nan')},{'loan_growth':-5},{'discount_rate':8,'terminal_growth':8},
                        {'terminal_roe':5,'terminal_growth':6},{'capital_ratio':90},{'missing':1}):
            with self.subTest(changes=changes):
                with self.assertRaises(ValueError):calculate('AAVAS',changes)
        self.assertGreater(calculate('AAVAS',{'roe':20})['value'],calculate('AAVAS',{'roe':10})['value'])

    def test_latest_quotes_cannot_roll_reference_value_past_known_corporate_events(self):
        from research_models import lender_equity
        from datetime import datetime, timezone
        inputs=LENDERS['HDBFS']
        reference_time=int(datetime(2026,9,30,tzinfo=timezone.utc).timestamp())
        historical=[[reference_time,500,500,500,500,100]]
        future=historical+[[int(datetime(2026,11,16,tzinfo=timezone.utc).timestamp()),800,800,800,800,100]]
        at_reference=lender_equity.config(inputs,historical)
        latest_present=lender_equity.config(inputs,future)
        first=lender_equity.calculate(at_reference,{})
        second=lender_equity.calculate(latest_present,{})
        self.assertEqual(first['value'],second['value'])
        self.assertEqual(second['price'],500)
        self.assertFalse(second['currentComparisonAvailable'])
        self.assertIn('not fully reconciled',latest_present['currentComparisonBlockedReason'])


if __name__=='__main__':
    unittest.main()
