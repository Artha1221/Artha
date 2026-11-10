"""Explorer valuation integrity and source-boundary regression checks."""
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'web'))
from research_views import explorer, valuations, custom_valuation
from research_scenarios import calculate


class ExplorerTests(unittest.TestCase):
    def test_bank_ddm_and_residual_income_reconcile(self):
        methods = valuations('HDFCBANK')['methods']
        self.assertEqual([m['id'] for m in methods], ['default', 'ddm'])
        for ri, ddm in zip(methods[0]['cases'], methods[1]['cases']):
            self.assertAlmostEqual(ri['value'], ddm['value'], places=6)
        self.assertAlmostEqual(methods[0]['cases'][1]['value'], calculate('HDFCBANK', {})['value'])

    def test_bear_and_bull_are_recomputed_from_explicit_assumptions(self):
        cases = valuations('BSOFT')['methods'][0]['cases']
        self.assertLess(cases[0]['value'], cases[1]['value'])
        self.assertLess(cases[1]['value'], cases[2]['value'])
        for case in cases:
            self.assertAlmostEqual(case['value'], calculate('BSOFT', case['assumptions'])['value'])
            self.assertTrue(case['thesis'])

    def test_relative_valuation_and_missing_intrinsic_inputs_are_labelled(self):
        method = valuations('TCS')['methods'][0]
        self.assertIn('not an independent intrinsic', method['note'])
        self.assertAlmostEqual(method['cases'][1]['value'], 2050)
        self.assertEqual(valuations('LT')['methods'], [])
        self.assertIsNone(valuations('LT')['default'])

    def test_selected_method_recalculates_all_cases_and_preserves_saved_base(self):
        saved = valuations('BSOFT')['methods'][0]['cases'][1]['value']
        result = custom_valuation('BSOFT', {'method':'default', 'assumptions':{'discount_rate':13}})
        self.assertAlmostEqual(result['cases'][1]['value'], calculate('BSOFT', {'discount_rate':13})['value'])
        self.assertNotEqual(result['cases'][1]['value'], saved)
        self.assertEqual(valuations('BSOFT')['methods'][0]['cases'][1]['value'], saved)
        multiple = custom_valuation('BSOFT', {'method':'multiple','assumptions':{'per_share':25,'multiple':15}})
        self.assertEqual([c['value'] for c in multiple['cases']], [300,375,450])
        ddm = custom_valuation('HDFCBANK', {'method':'ddm','assumptions':{}})
        self.assertAlmostEqual(ddm['cases'][1]['value'], calculate('HDFCBANK', {}, 'ddm')['value'])

    def test_custom_methods_reject_unsupported_or_invalid_inputs(self):
        for payload in [
            {'method':'ddm','assumptions':{}},
            {'method':'default','assumptions':{'discount_rate':True}},
            {'method':'multiple','assumptions':{'multiple':float('nan')}},
            {'method':'multiple','assumptions':{'per_share':-1}},
            {'method':'default','assumptions':{'secret':1}},
        ]:
            with self.assertRaises(ValueError):
                custom_valuation('BSOFT', payload)

    def test_peers_and_analyst_sources_keep_their_context(self):
        data = explorer('HDFCBANK')
        self.assertTrue(data['peers'])
        for peer in data['peers']:
            self.assertNotEqual(peer['symbol'], 'HDFCBANK')
            self.assertEqual(peer['subtype'], 'PRIVATE_BANK')
            if peer['value'] is not None:
                self.assertTrue(peer['valuationPeriod'])
        for record in data['forward']:
            self.assertTrue(record['sourceInfo']['date'])
            self.assertTrue(record['sourceInfo']['url'].startswith('https://'))

if __name__ == '__main__':
    unittest.main()
