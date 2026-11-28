"""Economic regression: perpetual operating losses cannot create immediate tax refunds."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT/'ecc/web'), str(ROOT/'ecc/data_export')]
from metals_view import value as source_value
from metals_view import after_cash_tax as source_tax
from research_models.metals_value import value as runtime_value
from research_models.metals_value import after_cash_tax as runtime_tax


class CashTaxTests(unittest.TestCase):
    def test_public_cases_use_current_calculation_and_adjusted_share_basis(self):
        from research_scenarios import public_config, calculate
        cfg = public_config('CONCORDBIO')
        fields = {f['key']:f['base'] for f in cfg['fields']}
        cases = {case['label']:case['value'] for case in cfg['scenarioCases']}
        self.assertAlmostEqual(cases['Base'], cfg['baseResult']['value'])
        self.assertAlmostEqual(cases['Bear'], calculate('CONCORDBIO',
            {'margin':fields['margin']*.75,'growth':fields['growth']-4})['value'])
        self.assertEqual(cfg['shareBasisFactor'], .5)

    def test_cash_tax_does_not_manufacture_loss_refunds(self):
        for tax in (source_tax,runtime_tax):
            self.assertEqual(tax(-50),-50)
            self.assertEqual(tax(0),0)
            self.assertEqual(tax(100),75)

    def test_terminal_losses_and_zero_profit_cannot_imply_positive_return_stable_growth(self):
        for function in (source_value,runtime_value):
            for margin in (.05,.10):
                for growth in (0,.05):
                    with self.subTest(function=function.__module__,margin=margin,growth=growth),self.assertRaises(ValueError):
                        function(1000,margin,margin,growth,.10,1,.20,.10,0,0,10,terminal_g=growth)

    def test_temporary_operating_losses_with_a_profitable_terminal_are_retained(self):
        outputs=[]
        for function in (source_value,runtime_value):
            price,rows=function(1000,.05,.25,.05,.10,2,.20,.12,0,0,10,terminal_g=.05)
            self.assertLess(rows[0][3]-.10,0)
            previous=1000
            for row in rows:
                ebit=row[4]-row[1]*.10
                expected_nopat=ebit if ebit<=0 else ebit*.75
                self.assertAlmostEqual(row[5],expected_nopat-(row[1]-previous)/2)
                previous=row[1]
            self.assertGreater(rows[-1][3]-.10,0)
            outputs.append((price,rows))
        self.assertEqual(outputs[0],outputs[1])

    def test_terminal_spreads_reject_unsupported_capital_returns(self):
        for function in (source_value,runtime_value):
            for roic,wacc,growth in ((.05,.10,.05),(.20,.05,.05),(.04,.10,.05)):
                with self.subTest(function=function.__module__,roic=roic,wacc=wacc),self.assertRaises(ValueError):
                    function(1000,.20,.20,.05,.10,1,roic,wacc,0,0,10,terminal_g=growth)

    def test_high_debt_negative_equity_is_not_arbitrarily_zero_floored(self):
        for function in (source_value,runtime_value):
            price,rows=function(1000,.20,.20,0,.10,1,.20,.10,1000,0,10,terminal_g=0)
            self.assertTrue(all(abs(row[5]-75)<1e-8 for row in rows))
            self.assertAlmostEqual(price,-25)

    def test_positive_earnings_retain_existing_cash_tax(self):
        for function in (source_value, runtime_value):
            price, rows = function(1000,.20,.20,0,.10,1,.20,.10,0,0,10,terminal_g=0)
            self.assertTrue(all(abs(row[5]-75)<1e-8 for row in rows))
            self.assertAlmostEqual(price, 75)
