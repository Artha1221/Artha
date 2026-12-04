"""Socket-free public API and financial edge-case regression checks."""
import importlib.util
import io
import json
import os
import sys
import unittest
from email.message import Message
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'ecc/web'))
from api.research import handler
from public_snapshot import snapshot


def request(path, method='GET', handler_class=handler, headers=None, body=b''):
    obj = handler_class.__new__(handler_class)
    obj.command, obj.path, obj.request_version = method, path, 'HTTP/1.1'
    obj.requestline, obj.client_address = method + ' ' + path, ('127.0.0.1', 1)
    obj.log_message = lambda *args: None
    obj.wfile, obj.rfile, obj.headers = io.BytesIO(), io.BytesIO(body), Message()
    obj.server = SimpleNamespace(data_root=ROOT / 'ecc/web/data')
    for key, value in (headers or {}).items():
        obj.headers[key] = value
    with patch.dict(os.environ, {'ARTHA_PUBLIC_API_ENABLED': 'true'}):
        getattr(obj, 'do_' + method)()
    headers, _, body = obj.wfile.getvalue().partition(b'\r\n\r\n')
    lines = headers.decode().split('\r\n')
    return int(lines[0].split()[1]), dict(line.split(': ', 1) for line in lines[1:]), body


class PublicResearchTests(unittest.TestCase):
    def test_new_api_release_is_disabled_by_default(self):
        obj = handler.__new__(handler)
        obj.path = '/api/research/fundamentals/HDFCBANK'
        with patch.dict(os.environ, {}, clear=True), patch.object(obj, 'reply') as reply:
            obj.dispatch()
        self.assertEqual(reply.call_args.args[0], 404)

    def test_public_reads_keep_dates_scope_and_private_api_boundary(self):
        for dataset in ('fundamentals', 'analysis', 'news', 'prices'):
            with self.subTest(dataset=dataset):
                status, headers, raw = request('/api/research/' + dataset + '/hdfcbank')
                self.assertEqual(status, 200)
                self.assertEqual(headers['Access-Control-Allow-Origin'], '*')
                result = json.loads(raw)
                self.assertEqual(result['meta']['data_mode'], 'snapshot')
                from research_data import company
                latest = max(company('HDFCBANK')['bars'], key=lambda b: b[0])
                self.assertEqual(result['meta']['quote_as_of'], datetime.fromtimestamp(latest[0], timezone.utc).date().isoformat())
                self.assertEqual(result['meta']['accuracy_status'], 'not_independently_verified')
                self.assertIn('2026-03', result['meta']['financial_periods'])
        self.assertTrue(json.loads(request('/api/research/analysis/HDFCBANK')[2])['data']['intrinsic_value_available'])
        self.assertEqual(request('/api/v1/companies')[0], 404)
        self.assertEqual(request('/api/research/fundamentals/AXISCADES')[0], 404)
        self.assertEqual(request('/api/research/prices/HDFCBANK?limit=2')[0], 400)
        status, headers, body = request('/api/research/news/HDFCBANK', 'HEAD')
        self.assertEqual(status, 200)
        self.assertEqual(body, b'')
        self.assertGreater(int(headers['Content-Length']), 0)

    def test_multiple_and_execution_are_not_intrinsic_values(self):
        for symbol, interpretation in [('TCS', 'source_multiple_sensitivity'),
                                       ('LT', 'operating_cash_sensitivity'), ('360ONE', 'unavailable')]:
            with self.subTest(symbol=symbol):
                result = snapshot(symbol, 'analysis')['data']
                self.assertEqual(result['interpretation'], interpretation)
                self.assertFalse(result['intrinsic_value_available'])

    def test_route_prefixes_encoded_and_unknown_symbols(self):
        status, _, raw = request('/api/research/fundamentals/J%26KBANK')
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(raw)['data']['symbol'], 'J&KBANK')
        for path in ('fundamentals/HDFCBANK', '/fundamentals/HDFCBANK',
                     '/api/researchx/fundamentals/HDFCBANK', '/api/research/fundamentals/UNKNOWN',
                     '/api/research/fundamentals/HDFCBANK%2F..%2FSUNPHARMA'):
            with self.subTest(path=path):
                self.assertEqual(request(path)[0], 404)

    def test_cors_stays_off_existing_routes_and_private_auth_is_preserved(self):
        from api.index import handler as PrivateHandler
        self.assertNotIn('Access-Control-Allow-Origin', request('/api/research/company/HDFCBANK')[1])
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(request('/api/v1/health', handler_class=PrivateHandler)[0], 503)
        with patch.dict(os.environ, {'ARTHA_API_KEY':'unit-test-key'}, clear=True):
            self.assertEqual(request('/api/v1/health', handler_class=PrivateHandler)[0], 401)
            self.assertEqual(request('/api/v1/health', handler_class=PrivateHandler,
                                     headers={'Authorization':'Bearer wrong-key'})[0], 401)
            status, headers, raw = request('/api/v1/health', handler_class=PrivateHandler,
                                          headers={'Authorization':'Bearer unit-test-key'})
            self.assertEqual(status, 200)
            self.assertEqual(json.loads(raw)['data']['access'], 'bearer_key')
            self.assertNotIn('Access-Control-Allow-Origin', headers)

    def test_missing_quote_is_explicit(self):
        from research_data import company
        c = {**company('HDFCBANK'), 'bars': []}
        with patch('public_snapshot.company', return_value=c):
            meta = snapshot('HDFCBANK', 'fundamentals')['meta']
        self.assertIsNone(meta['quote_as_of'])
        self.assertIsNone(meta['quote_age_calendar_days'])
        self.assertEqual(meta['quote_status'], 'unavailable')

    def test_future_quote_is_invalid_instead_of_fresh(self):
        from research_data import company
        timestamp = int((datetime.now(timezone.utc) + timedelta(days=2)).replace(hour=0, minute=0, second=0, microsecond=0).timestamp())
        c = {**company('HDFCBANK'), 'bars': [[timestamp, 1, 1, 1, 1, 0]]}
        with patch('public_snapshot.company', return_value=c):
            meta = snapshot('HDFCBANK', 'fundamentals')['meta']
        self.assertLess(meta['quote_age_calendar_days'], 0)
        self.assertEqual(meta['quote_status'], 'invalid_future_quote')

    def test_corrupt_prices_fail_as_server_error_without_partial_rows(self):
        from research_data import company
        stamp = 1794787200
        original = company('HDFCBANK')
        for bars in ('not an array', [[stamp, 10]], [[stamp, 10, 11, 9, float('nan'), 1]],
                     [[stamp, 10, 9, 8, 11, 1]], [[stamp, 10, 11, 9, 10, -1]],
                     [[stamp, 10, 11, 9, 10, True]], [[stamp + 1, 10, 11, 9, 10, 1]],
                     [[stamp, 10, 11, 9, 10, 1], [stamp, 10, 11, 9, 10, 1]]):
            with self.subTest(bars=bars), patch('public_snapshot.company', return_value={**original, 'bars': bars}):
                status, _, raw = request('/api/research/prices/HDFCBANK')
                self.assertEqual(status, 500)
                self.assertEqual(json.loads(raw), {'error': 'Research is temporarily unavailable. Please try again.'})
                self.assertNotIn('dataset', raw.decode())
        with patch('public_snapshot.company', side_effect=json.JSONDecodeError('private source detail', '{', 1)):
            status, _, raw = request('/api/research/fundamentals/HDFCBANK')
            self.assertEqual(status, 500)
            self.assertNotIn(b'private source detail', raw)

    def test_registry_scope_cannot_be_overridden_by_an_orphan_export(self):
        from research_data import company
        with patch('public_snapshot.company', return_value={**company('HDFCBANK'), 'symbol': 'AXISCADES'}):
            with self.assertRaises(KeyError):
                snapshot('AXISCADES', 'fundamentals')

    def test_public_cors_flag_is_scoped_to_each_dispatch(self):
        obj = handler.__new__(handler)
        obj.path = '/api/research/prices/HDFCBANK'
        with patch.dict(os.environ, {'ARTHA_PUBLIC_API_ENABLED': 'true'}), patch.object(obj, 'reply'):
            obj.dispatch()
            self.assertTrue(obj.public_api)
            obj.path = '/api/research/company/HDFCBANK'
            obj.dispatch()
            self.assertFalse(obj.public_api)

    def test_post_origin_size_json_and_numeric_assumptions(self):
        from site_pages import SITE
        target = '/api/research/scenario/HDFCBANK'
        valid = {'Origin': SITE, 'Content-Type': 'application/json'}
        self.assertEqual(request(target, 'POST', headers={'Content-Length':'2'}, body=b'{}')[0], 403)
        for content, length in ((b'[]', 2), (b'{', 1), (b'{}', 8001),
                                (b'{"discount_rate":NaN}', 21), (b'{"discount_rate":true}', 22)):
            with self.subTest(content=content):
                status, _, raw = request(target, 'POST', headers={**valid,'Content-Length':str(length)}, body=content)
                self.assertEqual(status, 400)
                self.assertIn('error', json.loads(raw))
        self.assertEqual(request('/api/research/fundamentals/HDFCBANK', 'POST', headers={**valid,'Content-Length':'2'}, body=b'{}')[0], 405)

    def test_valuation_diagnostics_reconcile_units_and_bank_methods(self):
        from research_scenarios import public_config
        bank = public_config('HDFCBANK')['baseResult']
        self.assertAlmostEqual(bank['diagnostics']['clean_surplus_difference_per_share'], 0, places=8)
        for symbol in ('BSOFT', 'SUNPHARMA'):
            result = public_config(symbol)['baseResult']
            diagnostics = result['diagnostics']
            factor = 10 if diagnostics['shares_unit'] == 'million' else 1
            self.assertAlmostEqual(result['value'], diagnostics['equity_value_crore'] * factor / diagnostics['shares'], places=8)
            self.assertGreater(diagnostics['terminal_contribution_to_enterprise_value'], 0)
            self.assertLess(diagnostics['terminal_contribution_to_enterprise_value'], 1)

    def test_bank_pcr_zero_net_npa_and_zero_denominator(self):
        row = {'period':'FY26','deposits':100,'net_advances':80,'total_assets':120,
               'nii':5,'opex':2,'other_income':1,'provisions':1,'pat':2,'equity':20}
        for relative in ('test_bank/bank_core.py', 'ecc/web/research_models/bank_core.py'):
            spec = importlib.util.spec_from_file_location('pcr_core', ROOT / relative)
            core = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(core)
            for gross, net, expected in ((10,0,1),(10,2,.8),(0,0,None),(0,1,None),(10,None,None),(None,1,None)):
                with self.subTest(source=relative, gross=gross, net=net):
                    actual = core.ratios([{**row,'gnpa_cr':gross,'nnpa_cr':net}], None, 1)[0]['pcr']
                    self.assertEqual(actual, expected)


if __name__ == '__main__':
    unittest.main()
