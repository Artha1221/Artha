"""Offline batch freshness, once-only corporate-action and rollback regressions."""
import csv
import io
import json
import pathlib
import sys
import tempfile
import unittest
import zipfile
from datetime import date
from unittest.mock import patch

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import refresh_eod as refresh


def zipped(day, symbols=('A', 'B'), close=50, volume='100'):
    stream = io.StringIO()
    writer = csv.writer(stream)
    writer.writerow(['TradDt', 'TckrSymb', 'SctySrs', 'OpnPric', 'HghPric', 'LwPric', 'ClsPric', 'TtlTradgVol'])
    for symbol in symbols:
        writer.writerow([day.isoformat(), symbol, 'EQ', close, close + 1, close - 1, close, volume])
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w') as archive:
        archive.writestr('day.csv', stream.getvalue())
    return buffer.getvalue()


class FakeSource:
    def __init__(self, actions=(), missing_symbol=False):
        self.actions, self.missing_symbol = actions, missing_symbol
    def get(self, url):
        if 'corporateActions' in url:
            return json.dumps(self.actions).encode()
        if '20261107' in url:
            return None
        day = date(2026, 11, 8) if '20261108' in url else date(2026, 11, 9)
        return zipped(day, ('A',) if self.missing_symbol else ('A', 'B'))


class RefreshTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = pathlib.Path(self.temporary.name)
        self.data, self.stage = self.root / 'data', self.root / 'stage'
        (self.data / 'prices').mkdir(parents=True)
        (self.data / 'registry.json').write_text(json.dumps([
            ['A', 'A', 'Sector', 'Type', True], ['B', 'B', 'Sector', 'Type', True],
            ['UNTOUCHED', 'Other', 'Sector', 'Type', False]]), encoding='utf-8')
        self.old = [[refresh.timestamp(date(2026, 11, 6)), 100, 101, 99, 100, 100]]
        for symbol in ['A', 'B', 'UNTOUCHED']:
            (self.data / 'prices' / (symbol + '.json')).write_text(json.dumps(self.old), encoding='utf-8')
        self.expected = date(2026, 11, 9)

    def test_new_bonus_adjusted_once_and_uncovered_file_preserved(self):
        events = [{'symbol': 'A', 'subject': 'Bonus 1:1', 'exDate': '08-Nov-2026'}]
        result = refresh.prepare(self.data, self.stage, self.expected, FakeSource(events))
        self.assertEqual(result['unavailableDates'], ['2026-11-07'])
        self.assertEqual(result['newCorporateActions']['A'], [(refresh.timestamp(date(2026, 11, 8)), .5)])
        self.assertEqual(json.loads((self.data / 'prices/A.json').read_text()), self.old)
        refresh.apply(self.data, self.stage)
        updated = json.loads((self.data / 'prices/A.json').read_text())
        self.assertEqual(updated[0][1:], [50, 50.5, 49.5, 50, 200])
        self.assertEqual(updated[1][4], 50)
        self.assertEqual(json.loads((self.data / 'prices/UNTOUCHED.json').read_text()), self.old)
        refresh.prepare(self.data, self.root / 'again', self.expected, FakeSource(events))
        self.assertEqual(json.loads((self.root / 'again/prices/A.json').read_text()), updated)

    def test_missing_symbol_aborts_before_any_output(self):
        with self.assertRaisesRegex(ValueError, 'expected session'):
            refresh.prepare(self.data, self.stage, self.expected, FakeSource(missing_symbol=True))
        self.assertFalse(self.stage.exists())
        self.assertEqual(json.loads((self.data / 'prices/A.json').read_text()), self.old)

    def test_later_close_cannot_hide_missing_intermediate_session(self):
        source = FakeSource()
        get = source.get
        for missing, message in [(None, 'Missing archive'), (zipped(date(2026, 11, 8), ('A',)), 'B: missing quote')]:
            with self.subTest(message=message), patch.object(source, 'get', side_effect=lambda url: missing if '20261108' in url else get(url)):
                with self.assertRaisesRegex(ValueError, message):
                    refresh.prepare(self.data, self.stage, self.expected, source)
                self.assertFalse(self.stage.exists())
                self.assertEqual(json.loads((self.data / 'prices/B.json').read_text()), self.old)

    def test_unlisted_session_with_official_archive_requires_calendar_review(self):
        source = FakeSource()
        get = source.get
        with patch.object(source, 'get', side_effect=lambda url: zipped(date(2026, 11, 7)) if '20261107' in url else get(url)):
            with self.assertRaisesRegex(ValueError, 'calendar on 2026-11-07'):
                refresh.prepare(self.data, self.stage, self.expected, source)
        self.assertFalse(self.stage.exists())

    def test_archive_rejects_missing_fractional_and_nonfinite_quotes(self):
        for volume in ('', '1.5', '-1', 'nan'):
            with self.subTest(volume=volume), self.assertRaisesRegex(ValueError, 'volume'):
                refresh.bhav(zipped(self.expected, volume=volume), self.expected)
        for close in (float('nan'), float('inf'), -1):
            with self.subTest(close=close), self.assertRaisesRegex(ValueError, 'price row'):
                refresh.bhav(zipped(self.expected, close=close), self.expected)
        with self.assertRaisesRegex(ValueError, 'No supported equity rows'):
            refresh.bhav(zipped(self.expected, symbols=()), self.expected)

    def test_unsupported_action_aborts(self):
        events = [{'symbol': 'A', 'subject': 'Rights 1:2', 'exDate': '08-Nov-2026'}]
        with self.assertRaisesRegex(ValueError, 'Raw-history rebuild'):
            refresh.prepare(self.data, self.stage, self.expected, FakeSource(events))
        self.assertFalse(self.stage.exists())

    def test_old_action_not_reapplied_for_current_symbol(self):
        current = self.old + [[refresh.timestamp(self.expected), 50, 51, 49, 50, 100]]
        (self.data / 'prices/A.json').write_text(json.dumps(current))
        events = [{'symbol': 'A', 'subject': 'Bonus 1:1', 'exDate': '08-Nov-2026'}]
        result = refresh.prepare(self.data, self.stage, self.expected, FakeSource(events))
        self.assertEqual(result['newCorporateActions'], {})
        self.assertEqual(json.loads((self.stage / 'prices/A.json').read_text()), current)

    def test_apply_rejects_changed_baseline_and_rolls_back_failure(self):
        refresh.prepare(self.data, self.stage, self.expected, FakeSource())
        path = self.data / 'prices/A.json'
        original = path.read_bytes()
        path.write_bytes(original + b' ')
        with self.assertRaisesRegex(ValueError, 'changed'):
            refresh.apply(self.data, self.stage)
        path.write_bytes(original)
        native = refresh.atomic_bytes
        failed = False
        def fail_second(path, content):
            nonlocal failed
            if path.name == 'B.json' and not failed:
                failed = True
                raise OSError('simulated replace failure')
            native(path, content)
        with patch.object(refresh, 'atomic_bytes', side_effect=fail_second):
            with self.assertRaisesRegex(OSError, 'simulated'):
                refresh.apply(self.data, self.stage)
        self.assertEqual(path.read_bytes(), original)
        self.assertTrue((self.stage / 'previous-prices/A.json').exists())

    def test_cache_missing_is_not_assumed_holiday_and_dates_checked(self):
        cache = self.root / 'cache'
        source = refresh.Source(cache)
        with self.assertRaisesRegex(ValueError, 'not cached'):
            source.get('https://example.invalid/missing')
        self.assertIsNone(refresh.Source(cache, unavailable=['https://example.invalid/404']).get('https://example.invalid/404'))
        with self.assertRaisesRegex(ValueError, 'trade date'):
            refresh.bhav(zipped(date(2026, 11, 8)), date(2026, 11, 9))


if __name__ == '__main__':
    unittest.main()
