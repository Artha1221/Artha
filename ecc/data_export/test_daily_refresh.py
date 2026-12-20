import json
import sys
import unittest
import tempfile
import io
import re
from unittest.mock import patch
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parent))
from daily_refresh import CALENDAR, expected_session, merge_ledger, ledger_for_batch, apply_with_ledger, DailySource, verify_current_quotes
import daily_refresh
from refresh_eod import timestamp
from datetime import date


class DailyRefreshTests(unittest.TestCase):
    def test_download_bypasses_cached_response_and_prior_404_evidence(self):
        url = 'https://www.nseindia.com/api/corporates-corporateActions?index=equities&from_date=17-11-2026&to_date=17-11-2026'
        with tempfile.TemporaryDirectory() as folder:
            cache=Path(folder); path=cache/re.sub(r'[^\w.-]','_',url.split('//',1)[1])[:180]
            path.write_bytes(b'old invalid cached bytes')
            source=DailySource(cache,True,unavailable=[url])
            with patch('urllib.request.urlopen',return_value=io.BytesIO(b'[]')) as get:
                self.assertEqual(source.get(url),b'[]')
                self.assertEqual(source.get(url),b'[]')
            self.assertEqual(get.call_count,1)
            self.assertEqual(path.read_bytes(),b'[]')
            self.assertEqual(source.observed[0]['status'],200)
            self.assertIn('observedAt',source.observed[0])

    def test_malformed_fresh_action_response_retains_prior_cache(self):
        url='https://www.nseindia.com/api/corporates-corporateActions?index=equities'
        with tempfile.TemporaryDirectory() as folder:
            cache=Path(folder); path=cache/re.sub(r'[^\w.-]','_',url.split('//',1)[1])[:180]
            path.write_bytes(b'[]')
            with patch('urllib.request.urlopen',return_value=io.BytesIO(b'{"broken":"response"}')):
                with self.assertRaises(ValueError):DailySource(cache,True).get(url)
            self.assertEqual(path.read_bytes(),b'[]')

    def test_current_session_archive_revision_is_not_silently_fresh(self):
        with tempfile.TemporaryDirectory() as folder:
            data=Path(folder);(data/'prices').mkdir()
            (data/'registry.json').write_text(json.dumps([['TEST','T','S','T',True]]))
            original=json.dumps([[timestamp(date(2026,11,17)),10,11,9,10,100]])
            path=data/'prices/TEST.json';path.write_text(original)
            with patch('daily_refresh.eod.bhav',return_value={'TEST':[10,11,9,10.01,100]}):
                with self.assertRaisesRegex(ValueError,'revised current-session'):
                    verify_current_quotes(data,date(2026,11,17),b'new archive')
            self.assertEqual(path.read_text(),original)

    def test_post_apply_validation_failure_restores_prices_and_ledger(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);data=root/'data';stage=root/'stage'
            (data/'prices').mkdir(parents=True);(stage/'previous-prices').mkdir(parents=True)
            (data/'prices/TEST.json').write_bytes(b'old prices');(data/'corporate_actions.json').write_bytes(b'old ledger')
            (stage/'manifest.json').write_text(json.dumps({'symbols':['TEST']}))
            def apply(*args):
                (stage/'previous-prices/TEST.json').write_bytes(b'old prices')
                (data/'prices/TEST.json').write_bytes(b'new prices')
            with patch('daily_refresh.verify_checkout'),patch('daily_refresh.eod.apply',side_effect=apply):
                with self.assertRaisesRegex(ValueError,'bad post-check'):
                    apply_with_ledger(data,stage,{'events':{}},lambda:(_ for _ in ()).throw(ValueError('bad post-check')))
            self.assertEqual((data/'prices/TEST.json').read_bytes(),b'old prices')
            self.assertEqual((data/'corporate_actions.json').read_bytes(),b'old ledger')

    def test_ledger_write_failure_restores_price_and_retains_old_basis(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder); data=root/'data'; stage=root/'stage'
            (data/'prices').mkdir(parents=True); (stage/'previous-prices').mkdir(parents=True)
            (data/'prices/TEST.json').write_bytes(b'old prices')
            (data/'corporate_actions.json').write_bytes(b'old ledger')
            (stage/'manifest.json').write_text(json.dumps({'symbols':['TEST']}))
            def apply(*args):
                (stage/'previous-prices/TEST.json').write_bytes(b'old prices')
                (data/'prices/TEST.json').write_bytes(b'new prices')
            atomic = daily_refresh.eod.atomic_bytes
            failed = []
            def write(path, content):
                if path.name == 'corporate_actions.json' and not failed:
                    failed.append(True); raise OSError('Simulated ledger write failure')
                return atomic(path,content)
            with patch('daily_refresh.verify_checkout'), patch('daily_refresh.eod.apply',side_effect=apply), patch('daily_refresh.eod.atomic_bytes',side_effect=write):
                with self.assertRaises(OSError):apply_with_ledger(data,stage,{'events':{}})
            self.assertEqual((data/'prices/TEST.json').read_bytes(),b'old prices')
            self.assertEqual((data/'corporate_actions.json').read_bytes(),b'old ledger')

    def test_ledger_gap_is_checked_even_after_prices_are_already_current(self):
        class Source:
            def get(self,url):
                self.url = url
                return json.dumps([{'symbol':'TEST','exDate':'17-Nov-2026','subject':'Bonus 1:1'}]).encode()
        source = Source()
        result = ledger_for_batch({'as_of':'2026-11-16','events':{}},
            {'expectedSession':'2026-11-17','symbols':['TEST'],'sources':[], 'newCorporateActions':{}},source)
        self.assertEqual(result['events']['TEST'][0]['price_factor'],.5)
        self.assertIn('from_date=17-11-2026',source.url)

    def test_india_cutoff_holidays_and_special_weekend(self):
        calendar = json.loads(CALENDAR.read_text())
        cases = [('2026-11-17T09:30:00+00:00','2026-11-16'),
                 ('2026-11-17T13:00:00+00:00','2026-11-17'),
                 ('2026-11-10T13:00:00+00:00','2026-11-09'),
                 ('2026-11-08T13:00:00+00:00','2026-11-08')]
        calendar['reviewed_on']='2026-11-01'
        for clock, expected in cases:
            self.assertEqual(expected_session(datetime.fromisoformat(clock),calendar).isoformat(), expected)
        with self.assertRaises(ValueError):
            expected_session(datetime(2027,1,4,tzinfo=timezone.utc),calendar)
        with self.assertRaises(ValueError):
            expected_session(datetime(2026,12,20,tzinfo=timezone.utc),calendar)
        for invalid in ('2026-11-10', ['20261110'], ['2027-01-01']):
            with self.subTest(holidays=invalid),self.assertRaises(ValueError):
                expected_session(datetime(2026,11,17,tzinfo=timezone.utc),{**calendar,'holidays':invalid})

    def test_action_ledger_is_idempotent_and_conflicts_fail(self):
        manifest = {'expectedSession':'2026-11-17', 'sources':[{'url':'https://www.nseindia.com/api/corporates-corporateActions?index=equities'}],
                    'newCorporateActions':{'TEST':[(timestamp(date(2026,11,17)),.5)]}}
        first = merge_ledger({'events':{}},manifest)
        self.assertEqual(merge_ledger(first,manifest),first)
        self.assertEqual(len(first['events']['TEST']),1)
        first['events']['TEST'][0]['price_factor']=.25
        with self.assertRaises(ValueError):merge_ledger(first,manifest)
