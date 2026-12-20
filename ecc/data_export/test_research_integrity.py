"""Small fixture checks for freshness gates and malformed/contradictory prices."""
import importlib.util
import json
import tempfile
import unittest
from unittest.mock import patch
from datetime import date, datetime, timezone
from pathlib import Path

spec = importlib.util.spec_from_file_location('integrity_audit', Path(__file__).with_name('audit_research_integrity.py'))
audit_module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit_module)


class ResearchIntegrityTests(unittest.TestCase):
    def test_bad_prices(self):
        self.assertFalse(audit_module.price_errors([[1, 10, 12, 9, 11, 100]]))
        for bars in ([[1, 10, 9, 8, 11, 100]], [[1, 10, 12, 9, float('nan'), 1]],
                     [[1, 10, 12, 9, 11, -1]], [[1, 10, 12, 9, 11, True]],
                     [[1, 10, 12, 9, 11, 1], [1, 10, 12, 9, 11, 1]], [[1, 2]]):
            self.assertTrue(audit_module.price_errors(bars), bars)

    def test_published_scope_and_expected_session(self):
        with tempfile.TemporaryDirectory() as temporary:
            data = Path(temporary)
            def write(name, value):
                path = data / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps(value), encoding='utf-8')
            write('registry.json', [['FULL', 'Company', 'Sector', 'Subtype', True], ['NONE', 'Uncovered', 'Sector', 'Subtype', False]])
            stamp = int(datetime(2026, 11, 16, tzinfo=timezone.utc).timestamp())
            write('prices/FULL.json', [[stamp, 10, 12, 9, 11, 100]])
            write('research/FULL.json', {'sections': [{'name': s, 'markdown': 'Sourced content'} for s in audit_module.REQUIRED]})
            write('news/FULL.json', [])
            result = audit_module.audit(data, date(2026, 11, 16))
            self.assertEqual(result['summary']['auditedCompanies'], 1)
            self.assertEqual(result['companies'][0]['priceFreshness'], 'current')
            self.assertEqual(result['companies'][0]['missingSections'], [])
            self.assertEqual(audit_module.audit(data, date(2026, 11, 17))['companies'][0]['priceFreshness'], 'stale')

    def test_price_export_keeps_weekend_special_session(self):
        spec = importlib.util.spec_from_file_location('prices_export', Path(__file__).with_name('fetch_prices.py'))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        class Monday(date):
            @classmethod
            def today(cls):
                return cls(2026, 11, 9)
        checked = []
        def bhav(day):
            checked.append(day)
            return {'TEST': (10, 12, 9, 11, 100, 10)}
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary)
            with patch.object(module, 'date', Monday), patch.object(module, 'DAYS', 1), \
                    patch.object(module, 'OUT', output), patch.object(module.nse, 'bhav_all', side_effect=bhav), \
                    patch.object(module, 'actions', return_value={}), patch('builtins.print'):
                module.main(['TEST'])
            saved = json.loads((output / 'TEST.json').read_text(encoding='utf-8'))
        self.assertEqual(checked, [date(2026, 11, 8), date(2026, 11, 9)])
        self.assertEqual(len(saved), 2)


if __name__ == '__main__':
    unittest.main()
