import unittest
import sys
import io
import json
import tempfile
from contextlib import redirect_stdout
from unittest.mock import patch
from datetime import datetime
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from .refresh_news import merge, main


class NewsMergeTests(unittest.TestCase):
    def test_malformed_nullable_fields_and_unexpected_error_are_reported(self):
        for payload in ([{'symbol':'AAA','an_dt':'16-Nov-2026 10:00:00','desc':'Financial Results','attchmntText':None,'attchmntFile':'a.pdf'}],):
            with self.assertRaises(ValueError):merge([],payload,'AAA',datetime(2025,11,17))
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);data=root/'data';cache=root/'cache';cache.mkdir();(data/'news').mkdir(parents=True)
            (data/'registry.json').write_text(json.dumps([['AAA','A','S','T',True],['BBB','B','S','T',True]]))
            for symbol in ('AAA','BBB'):(data/'news'/(symbol+'.json')).write_text('[]')
            report=root/'report.json'
            args=['refresh_news.py','--download','--apply','--data',str(data),'--cache',str(cache),'--report',str(report)]
            with patch.object(sys,'argv',args),patch('urllib.request.urlopen',side_effect=RuntimeError('unexpected transport error')),redirect_stdout(io.StringIO()):
                self.assertTrue(main())
            saved=json.loads(report.read_text());self.assertEqual(saved['companies'],2);self.assertEqual(saved['failed'],2)
            self.assertEqual((data/'news/AAA.json').read_text(),'[]');self.assertEqual((data/'news/BBB.json').read_text(),'[]')

    def test_unsorted_duplicate_pdf_keeps_latest_announcement_text(self):
        raw=[{'symbol':'AAA','an_dt':'15-Nov-2026 10:00:00','desc':'Financial Results','attchmntText':'Old text','attchmntFile':'a.pdf'},
             {'symbol':'AAA','an_dt':'16-Nov-2026 10:00:00','desc':'Financial Results','attchmntText':'New text','attchmntFile':'a.pdf'}]
        result,count=merge([],raw,'AAA',datetime(2025,11,17))
        self.assertEqual(result[0]['text'],'New text');self.assertEqual(result[0]['date'],'2026-11-16 10:00')

    def test_atomic_news_write_failure_retains_original_without_fixed_temp(self):
        import re
        import refresh_eod
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);data=root/'data';cache=root/'cache';cache.mkdir();(data/'news').mkdir(parents=True)
            (data/'registry.json').write_text(json.dumps([['AAA','A','S','T',True]]))
            target=data/'news/AAA.json';target.write_bytes(b'[]')
            url='https://www.nseindia.com/api/corporate-announcements?index=equities&symbol=AAA'
            raw=[{'symbol':'AAA','an_dt':datetime.now().strftime('%d-%b-%Y %H:%M:%S'),'desc':'Financial Results','attchmntText':'New text','attchmntFile':'a.pdf'}]
            (cache/re.sub(r'[^\w.-]','_',url.split('//',1)[1])[:180]).write_text(json.dumps(raw))
            report=root/'report.json';args=['refresh_news.py','--apply','--data',str(data),'--cache',str(cache),'--report',str(report)]
            native=refresh_eod.atomic_bytes
            def writer(path,content):
                if path==target:raise OSError('simulated news write failure')
                return native(path,content)
            with patch.object(sys,'argv',args),patch(__package__+'.refresh_news.atomic_bytes',side_effect=writer),redirect_stdout(io.StringIO()):
                self.assertTrue(main())
            self.assertEqual(target.read_bytes(),b'[]');self.assertFalse(target.with_suffix('.refresh.tmp').exists())
            self.assertEqual(json.loads(report.read_text())['failed'],1)

    def test_failed_live_feed_preserves_saved_news_and_cache(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder); data=root/'data'; cache=root/'cache'; cache.mkdir()
            (data/'news').mkdir(parents=True)
            (data/'registry.json').write_text(json.dumps([['AAA','A','S','T',True]]))
            news=data/'news/AAA.json'; news.write_text('[]')
            report=root/'report.json'
            args=['refresh_news.py','--download','--apply','--data',str(data),'--cache',str(cache),'--report',str(report)]
            with patch.object(sys,'argv',args), patch('urllib.request.urlopen',return_value=io.BytesIO(b'[]')), redirect_stdout(io.StringIO()):
                self.assertTrue(main())
            self.assertEqual(news.read_text(),'[]')
            self.assertEqual(list(cache.iterdir()),[])
            self.assertEqual(json.loads(report.read_text())['failed'],1)

    def test_expired_network_deadline_prevents_requests_and_retains_news(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);data=root/'data';(data/'news').mkdir(parents=True)
            (data/'registry.json').write_text(json.dumps([['AAA','A','S','T',True]]))
            target=data/'news/AAA.json';target.write_bytes(b'[]');report=root/'report.json'
            args=['refresh_news.py','--download','--apply','--max-seconds','1','--data',str(data),'--report',str(report)]
            with patch.object(sys,'argv',args),patch(__package__+'.refresh_news.time.monotonic',side_effect=[0,2]), \
                    patch('urllib.request.urlopen') as get,redirect_stdout(io.StringIO()):
                self.assertTrue(main())
            get.assert_not_called();self.assertEqual(target.read_bytes(),b'[]')
            self.assertIn('deadline',json.loads(report.read_text())['results'][0]['reason'])

    def test_preserves_verified_summary_and_prior_history(self):
        raw = [{'symbol':'AAA','an_dt':'16-Nov-2026 10:00:00','desc':'Financial Results',
                'attchmntText':'Actual filing text','attchmntFile':'https://issuer/a.pdf'}]
        saved = [{'date':'2026-11-16 10:00','text':'Actual filing text','pdf':'https://issuer/a.pdf',
                  'summary':'Existing sourced summary'},
                 {'date':'2024-01-01 10:00','text':'Historical','pdf':'https://issuer/old.pdf'}]
        result, count = merge(saved, raw, 'AAA', datetime(2025, 11, 17))
        self.assertEqual(count, 1)
        self.assertEqual(result[0]['summary'], 'Existing sourced summary')
        self.assertEqual(len(result), 2)
        raw[0]['attchmntText'] = 'Amended filing text'
        self.assertNotIn('summary', merge(saved, raw, 'AAA', datetime(2025,11,17))[0][0])

    def test_wrong_symbol_empty_or_invalid_feed_is_rejected(self):
        for raw in ([], {}, [{'symbol':'OTHER'}]):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                merge([], raw, 'AAA', datetime(2025,11,17))
