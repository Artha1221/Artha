"""Production research adapters and HTTP validation, with published data only."""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'web'))
from research_data import compare, directory
from research_scenarios import calculate, public_config
from api.research import handler
from ecc.api import test_site


class ResearchTests(unittest.TestCase):
    call = test_site.SiteTests.call

    def test_models_and_validation(self):
        self.assertAlmostEqual(calculate('HDFCBANK', {})['value'], 473.1591336, places=5)
        self.assertAlmostEqual(calculate('BSOFT', {})['value'], 360.0379737, places=5)
        self.assertNotEqual(calculate('HDFCBANK', {'nim_shift': .25})['value'], calculate('HDFCBANK', {})['value'])
        for body in ({'discount_rate': 8, 'terminal_growth': 8}, {'nim_shift': float('nan')}, {'unknown': 1}):
            with self.assertRaises(ValueError):
                calculate('HDFCBANK', body)
        configs = [public_config(row['symbol']) for row in directory() if row['coverage'] and row['sector']!='Construction']
        self.assertEqual(sum(bool(c['kind']) for c in configs), 81)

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
