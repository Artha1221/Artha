"""Replay M3 against isolated snapshots and the real research HTTP handler."""
import json
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ecc.api.test_public_research import request
from watchlist_briefing import briefing

TODAY = date(2026, 10, 17)
FILING = dict(date='2026-10-16 17:30', category='Dividend', headline='Interim dividend',
              text='The board declared an interim dividend.', pdf='https://nsearchives.nseindia.in/div.pdf')
RESULT = dict(date='2026-10-17', category='Financial Results', group='Results',
              text='Financial results for the quarter ended September 30, 2026.',
              url='https://example.org/results.pdf')
TABLE = """| ₹ crore | Mar 2026 | Jun 2026 | Sep 2026 |
|---|---|---|---|
| Sales | 980 | 1,100 | 1,200 |
| Net Profit | 80 | 90 | 90 |
| OPM % | 10% | 11% | 12% |
| EPS | 2 | 3 | 4 |"""


class BriefingReplay(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.feed = self.root / 'signal_feed.json'
        (self.root / 'news').mkdir()
        (self.root / 'research').mkdir()
        self.news = self.root / 'news/HDFCBANK.json'
        self.research = self.root / 'research/HDFCBANK.json'
        self.write(self.feed, dict(updatedAt=TODAY.isoformat(), items=[]))
        self.write(self.news, [])
        self.quarters()

    def write(self, path, value):
        path.write_text(json.dumps(value), encoding='utf-8')

    def quarters(self, table=TABLE, basis='Standalone'):
        self.write(self.research, dict(symbol='HDFCBANK', sections=[
            dict(name='Profile and quote', markdown=f'Figures are {basis}.'),
            dict(name='Quarterly', title='Quarterly', markdown=table)]))

    def replay(self, since=None, symbols=('HDFCBANK',), today=TODAY, **kwargs):
        return briefing(symbols, since, data_root=self.root, today=today, **kwargs)

    def test_original_link_tab_and_stable_id(self):
        self.write(self.news, [FILING])
        result = self.replay()
        self.assertEqual((result['asOf'], result['since'], result['status']),
                         ('2026-10-17', '2026-10-10', 'changes'))
        self.assertEqual(result['counts'], dict(changes=1, revisions=0, duplicatesRemoved=0, missingSymbols=0))
        item, = result['groups'][0]['items']
        self.assertEqual(item['sourceUrl'], 'https://nsearchives.nseindia.com/div.pdf')
        self.assertEqual(item['companyTab'], '/companies/HDFCBANK#filings-overview')
        self.assertEqual((item['kind'], item['date'], item['basis']), ('filing', '2026-10-16', 'See filing'))
        self.assertEqual(item['whatChanged'], FILING['text'])
        self.assertFalse(item['isCorrection'])
        self.assertIsNone(item['previousValue'])
        self.assertIsNone(item['currentValue'])
        self.assertEqual(self.replay('2026-10-01')['groups'][0]['items'][0]['id'], item['id'])

    def test_feed_and_news_deduplicate_by_url_and_normalized_day_headline(self):
        self.write(self.news, [FILING, dict(FILING, date='2026-10-16 19:00',
                                          headline='INTERIM   Dividend!', pdf='https://example.org/other')])
        mirror = dict(FILING, symbol='HDFCBANK', headline='Dividend notice',
                      url='https://nsearchives.nseindia.com/div.pdf#page=2')
        self.write(self.feed, dict(updatedAt=str(TODAY), items=[mirror, dict(mirror, symbol='TCS')]))
        result = self.replay()
        self.assertEqual(result['counts']['duplicatesRemoved'], 2)
        self.assertEqual(result['counts']['changes'], 1)

    def test_corrections_survive_cleaning_and_are_counted_once(self):
        for word in ('Revised', 'CORRIGENDUM', 'Rectification', 'Restated', 'Clarification'):
            with self.subTest(word=word):
                correction = dict(FILING, headline=word + ' dividend', pdf='https://example.org/update')
                self.write(self.news, [FILING, correction, correction])
                result = self.replay()
                self.assertEqual(result['counts']['revisions'], 1)
                self.assertEqual(result['counts']['changes'], 2)
                revision, = [i for i in result['groups'][0]['items'] if i['isCorrection']]
                self.assertEqual(revision['kind'], 'revision')
                self.assertEqual(revision['sourceUrl'], correction['pdf'])

    def test_correction_supersedes_same_url_without_reclassifying_rating_changes(self):
        rating = dict(FILING, category='Credit Rating- Revision', headline='Credit Rating- Revision',
                      text='Credit rating changed.', pdf='https://example.org/rating')
        self.write(self.news, [FILING, dict(FILING, headline='Revised dividend'), rating])
        result = self.replay()
        self.assertEqual(result['counts']['duplicatesRemoved'], 1)
        self.assertEqual([item['kind'] for item in result['groups'][0]['items']], ['revision', 'filing'])

    def test_quiet_excludes_visit_day_future_and_noise(self):
        self.write(self.news, [FILING, dict(RESULT, date='2026-10-18'),
                              dict(RESULT, isNoise=True)])
        result = self.replay('2026-10-16', today=TODAY + timedelta(days=7))
        self.assertEqual(result['status'], 'quiet')
        self.assertEqual(result['groups'][0]['items'], [])
        self.assertIn('No material changes', result['statusNote'])

    def test_stale_keeps_last_known_changes_and_uses_ist(self):
        self.write(self.feed, dict(updatedAt='2026-10-16T19:00:00Z', items=[dict(FILING, symbol='HDFCBANK')]))
        for days, limit in [(8, 7), (3, 2)]:
            result = self.replay(today=TODAY + timedelta(days=days), stale_days=limit)
            self.assertEqual(result['status'], 'stale')
            self.assertIn('2026-10-17', result['statusNote'])
            self.assertEqual(result['counts']['changes'], 1)

    def test_missing_unreadable_and_malformed_feed_never_quiet(self):
        self.feed.unlink()
        self.assertEqual(self.replay()['status'], 'outage')
        for payload in ('{', 'null', '{}', '{"updatedAt":"bad","items":[]}',
                        '{"updatedAt":"2026-10-17","items":{}}', '{"updatedAt":"2026-10-17","items":[{}]}'):
            with self.subTest(payload=payload):
                self.feed.write_text(payload, encoding='utf-8')
                self.assertEqual(self.replay()['status'], 'outage')

    def test_unknown_and_missing_companies_remain_visible(self):
        self.write(self.news, [FILING])
        result = self.replay(symbols=['UNKNOWN', 'TCS', 'HDFCBANK', 'TCS'])
        self.assertEqual(result['symbols'], ['UNKNOWN', 'TCS', 'HDFCBANK'])
        self.assertEqual(result['counts']['missingSymbols'], 2)
        self.assertEqual([g['symbol'] for g in result['groups']], result['symbols'])
        unknown, absent, present = result['groups']
        self.assertIn('UNKNOWN', unknown['missingData'][0])
        self.assertTrue(absent['missingData'])
        self.assertEqual(len(present['items']), 1)
        self.news.write_text('{', encoding='utf-8')
        self.assertEqual(self.replay()['status'], 'outage')

    def test_unreadable_research_and_unusable_source_preserve_valid_filings(self):
        self.research.write_text('{', encoding='utf-8')
        self.write(self.news, [RESULT, dict(FILING, pdf='javascript:void(0)')])
        group, = self.replay()['groups']
        item, = group['items']
        self.assertEqual(item['sourceUrl'], RESULT['url'])
        self.assertIn('research', ' '.join(group['missingData']))
        self.assertIn('source', ' '.join(group['missingData']))

    def test_results_use_publication_date_matching_basis_and_units(self):
        self.write(self.news, [RESULT])
        for table in (TABLE, TABLE.replace('Jun 2026', 'Q1 FY27').replace('Sep 2026', 'Q2FY27')):
            self.quarters(table)
            result = self.replay('2026-10-16')
            filing, sales, margin = result['groups'][0]['items']
            self.assertEqual((sales['kind'], sales['date'], sales['basis']),
                             ('quarter_change', RESULT['date'], 'Standalone'))
            self.assertEqual((sales['previousValue'], sales['currentValue'], sales['unit']), ('1,100', '1,200', '₹ crore'))
            self.assertEqual((margin['previousValue'], margin['currentValue'], margin['unit']), ('11', '12', '%'))
            self.assertEqual(sales['sourceUrl'], RESULT['url'])
            self.assertEqual(sales['companyTab'], '/companies/HDFCBANK#financial-overview')
            self.assertEqual(len({i['id'] for i in (filing, sales, margin)}), 3)
            self.assertEqual(self.replay('2026-10-17')['status'], 'quiet')

    def test_bank_metrics_with_shared_first_word_have_distinct_ids(self):
        self.quarters(TABLE.replace('Sales', 'Net interest income').replace('90 | 90', '90 | 95'))
        self.write(self.news, [RESULT])
        items = self.replay()['groups'][0]['items']
        self.assertEqual([i['headline'] for i in items[1:3]], ['Net interest income', 'Net Profit'])
        self.assertNotEqual(items[1]['id'], items[2]['id'])

    def test_mixed_basis_or_quarter_preserves_filing_only(self):
        for table, text, reason in [
            (TABLE, 'Consolidated ' + RESULT['text'], 'basis'),
            (TABLE.replace('Jun 2026', 'Jun 2026 (Consolidated)'), RESULT['text'], 'basis'),
            (TABLE.replace('Jun 2026', 'Mar 2026'), RESULT['text'], 'quarter'),
            (TABLE, RESULT['text'].replace('September', 'June'), 'quarter'),
            (TABLE, 'Revised ' + RESULT['text'], 'verification'),
        ]:
            with self.subTest(table=table, text=text):
                self.quarters(table)
                self.write(self.news, [dict(RESULT, text=text)])
                group = self.replay()['groups'][0]
                item, = group['items']
                self.assertIsNone(item['currentValue'])
                self.assertIn(reason, ' '.join(group['missingData']).lower())

    def test_event_uses_notice_date(self):
        self.write(self.news, [dict(FILING, category='Board Meeting Intimation',
                                    headline='Board meeting scheduled', text='Meeting scheduled on 20 October.')])
        item, = self.replay()['groups'][0]['items']
        self.assertEqual((item['kind'], item['date']), ('event', '2026-10-16'))

    def test_http_route_no_store_and_validation(self):
        path = '/api/research/briefing'
        self.write(self.news, [FILING])
        with patch('api.research.DATA', self.root):
            status, headers, body = request(path + '?symbols=HDFCBANK,J%26KBANK&since=2026-10-11')
            self.assertEqual(status, 200)
            self.assertEqual(headers['Cache-Control'], 'no-store')
            result = json.loads(body)
            self.assertEqual(result['symbols'], ['HDFCBANK', 'J&KBANK'])
            self.assertEqual(result['since'], '2026-10-11')
            self.assertEqual(result['counts']['changes'], 1)
            for query in ('', '?symbols=', '?symbols=tcs', '?symbols=TCS,', '?symbols=..%2FTCS',
                          '?symbols=TCS&symbols=ITC', '?symbols=' + ','.join(['TCS'] * 41),
                          '?symbols=TCS&since=', '?symbols=TCS&since=20261017', '?symbols=TCS&since=2026-02-29'):
                with self.subTest(query=query):
                    status, headers, _ = request(path + query)
                    self.assertEqual(status, 400)
                    self.assertEqual(headers['Cache-Control'], 'no-store')
