"""Loss stresses cannot create unsupported tax refunds or investor capital calls."""
import importlib.util
import sys
import unittest
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'ecc/web'))
from research_models import bank_core

spec = importlib.util.spec_from_file_location('source_bank_core',ROOT/'test_bank/bank_core.py')
source = importlib.util.module_from_spec(spec)
spec.loader.exec_module(source)


class BankStressTests(unittest.TestCase):
    def test_loss_to_profit_uses_no_unmodeled_tax_asset_and_matches_direct_dividend_pv(self):
        start=dict(net_advances=1000,total_assets=1000,equity=100,tier1=.1)
        assumptions={key:[value,value] for key,value in dict(loan_growth=0,nim=0,
            other_income_to_assets=0,cost_to_income=0,credit_cost=.02,tax_rate=.25,payout=.25).items()}
        assumptions['nim']=[0,.05]
        assumptions['credit_cost']=[.02,0]
        # Independent two-period cash flows: lose20, then earn50 pre-tax/37.5 after tax.
        # No prior-loss tax credit is assumed; dividend9.375 leaves closing book108.125.
        direct=(9.375+(.15-.04)*108.125/(.12-.04))/(1.12**2)/10
        for core in (bank_core,source):
            rows=core.forecast(start,assumptions,['loss','recovery'])
            self.assertEqual(rows[0]['pat'],-20)
            self.assertEqual(rows[0]['dividends'],0)
            self.assertEqual(rows[1]['pat'],37.5)
            self.assertEqual(rows[1]['dividends'],9.375)
            self.assertEqual(rows[1]['equity'],108.125)
            values=core.value(rows,100,10,.12,.04,.15)
            self.assertAlmostEqual(values['ddm'],direct,places=11)
            self.assertAlmostEqual(values['residual_income'],direct,places=11)

    def test_exhaustion_boundary_rejects_zero_without_clamping_a_positive_remainder(self):
        for core in (bank_core,source):
            with self.assertRaisesRegex(ValueError,'exhausts book equity'):
                core.forecast(dict(net_advances=1000,total_assets=1000,equity=20,tier1=.1),
                              self.assumptions(.03),['zero'])
            row=core.forecast(dict(net_advances=1000,total_assets=1000,equity=20.01,tier1=.1),
                              self.assumptions(.03),['near zero'])[0]
            self.assertAlmostEqual(row['equity'],.01,places=12)
            self.assertEqual(row['dividends'],0)
            self.assertGreater(core.value([row],20.01,10,.12,.04,.15)['ddm'],0)

    def test_all_published_bank_case_panels_match_active_economic_calculations(self):
        from research_data import REGISTRY
        from research_scenarios import BANK,public_config,calculate
        banks=[r[0] for r in REGISTRY if r[4] and r[3] in ('PRIVATE_BANK','PSU_BANK')]
        self.assertTrue(banks)
        calibrated = 0
        for symbol in banks:
            with self.subTest(symbol=symbol):
                cfg=public_config(symbol)
                if not cfg.get('kind'):
                    self.assertEqual(cfg.get('output'), 'not_meaningful')
                    self.assertNotIn('baseResult', cfg)
                    continue
                calibrated += 1
                fields={f['key']:f['base'] for f in cfg['fields']}
                cases={case['label']:case['value'] for case in cfg['scenarioCases']}
                self.assertAlmostEqual(cases['Base'],cfg['baseResult']['value'])
                self.assertIn('analyst assumption',cfg['assumptionPolicy']['terminal_return'])
                diagnostics=cfg['baseResult']['diagnostics']
                self.assertAlmostEqual(diagnostics['terminal_roe_assumption'],fields['terminal_roe']/100)
                self.assertAlmostEqual(diagnostics['terminal_payout_assumption'],1-fields['terminal_growth']/fields['terminal_roe'])
                self.assertEqual(diagnostics['terminal_return_calibration_status'],'unverified')
                for label,actual in cases.items():
                    spec=BANK['forecast']['scenarios'].get(label,{})
                    changes={'loan_shift':spec.get('add',{}).get('loan_growth',0)*100,
                             'nim_shift':spec.get('add',{}).get('nim',0)*100,
                             'credit_shift':spec.get('add',{}).get('credit_cost',0)*100,
                             'terminal_roe':fields['terminal_roe']+spec.get('terminal_roe_add',0)*100}
                    result=calculate(symbol,{} if label=='Base' else changes)
                    self.assertTrue(math.isfinite(actual))
                    self.assertAlmostEqual(actual,result['value'])
                    self.assertAlmostEqual(result['diagnostics']['clean_surplus_difference_per_share'],0,places=8)
        self.assertGreaterEqual(calibrated, 26)

    def test_public_bank_cases_follow_active_loss_policy(self):
        from research_scenarios import public_config,calculate
        cfg=public_config('HDFCBANK')
        cases={c['label']:c['value'] for c in cfg['scenarioCases']}
        fields={f['key']:f['base'] for f in cfg['fields']}
        self.assertAlmostEqual(cases['Base'],cfg['baseResult']['value'])
        self.assertAlmostEqual(cases['Bear'],calculate('HDFCBANK',{
            'loan_shift':-4,'nim_shift':-.15,'credit_shift':.25,
            'terminal_roe':fields['terminal_roe']-1})['value'])
        stress=calculate('HDFCBANK',{'nim_shift':-1,'credit_shift':3})
        self.assertTrue(all(r['cash']<0 for r in stress['rows']))
        self.assertAlmostEqual(stress['diagnostics']['ddm_value_per_share'],stress['value'])
        self.assertIn('No immediate loss refund',cfg['note'])

    def assumptions(self, credit):
        return {k:[v] for k,v in dict(loan_growth=0,nim=.01,other_income_to_assets=0,
                    cost_to_income=0,credit_cost=credit,tax_rate=.25,payout=.25).items()}

    def test_losses_preserve_clean_surplus_without_tax_refund_or_negative_dividend(self):
        start=dict(net_advances=1000,total_assets=1000,equity=100,tier1=.1)
        for core in (bank_core,source):
            row=core.forecast(start,self.assumptions(.03),['stress'])[0]
            self.assertEqual(row['pbt'],-20)
            self.assertEqual(row['pat'],-20)
            self.assertEqual(row['dividends'],0)
            self.assertEqual(row['equity'],80)
            valued=core.value([row],100,10,.12,.04,.15)
            self.assertAlmostEqual(valued['ddm'],valued['residual_income'])

    def test_positive_profit_policy_is_unchanged(self):
        start=dict(net_advances=1000,total_assets=1000,equity=100,tier1=.1)
        for core in (bank_core,source):
            row=core.forecast(start,self.assumptions(0),['profit'])[0]
            self.assertEqual(row['pat'],7.5)
            self.assertEqual(row['dividends'],1.875)

    def test_exhausted_equity_requires_an_explicit_recapitalisation_model(self):
        for core in (bank_core,source):
            with self.assertRaisesRegex(ValueError,'exhausts book equity'):
                core.forecast(dict(net_advances=1000,total_assets=1000,equity=10,tier1=.1),
                              self.assumptions(.03),['insolvent'])


if __name__=='__main__':
    unittest.main()
