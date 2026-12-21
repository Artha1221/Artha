"""M6 replay, isolation and socket-free HTTP regressions."""
import json
import math
import os
import unittest
from unittest.mock import patch

from ecc.api.test_public_research import request
from ecc.api.test_site import FakeRedis, STORE
from api.site import handler as SiteAPI
from site_pages import site_url
import community_screens as screens
import research_data
import site_services


FLAG = 'ARTHA_COMMUNITY_SCREENS_PUBLIC'
RULE = "pe < 25 AND roe >= 15 AND (de <= 0.5 OR sector == 'Financial Services')"
SNAP = {'updatedAt': '2026-12-18', 'rows': [
    dict(symbol='D', pe=20, roe=15, de=0.5, sector='IT', coverage=True, arthaUpside=90),
    dict(symbol='C', pe=10, roe=18, de=2, sector='Financial Services', coverage=True, pb=None),
    dict(symbol='B', pe=20, roe=13, de=0, sector='IT', coverage=False, pb=2),
    dict(symbol='A', pe=15, roe=16, de=None, sector='Financial Services', coverage=True, pb=2),
    dict(symbol='E', pe=None, roe=22, de=0.1, sector='IT', coverage=False, pb=5),
]}


def symbols(result):
    return [row['symbol'] for row in result['rows']]


class FormulaTests(unittest.TestCase):
    def run_rule(self, formula, **options):
        return screens.evaluate_screen({'formula': formula, **options}, SNAP)

    def test_exact_snapshot_independent_replay(self):
        snap = research_data._screener_snapshot()
        expected = []
        missing = 0
        for row in snap['rows']:
            if not row.get('sector') or any(row.get(k) is None or not math.isfinite(row[k])
                                            for k in ('pe', 'roe', 'de')):
                missing += 1
            elif row['pe'] < 25 and row['roe'] >= 15 and (row['de'] <= .5 or row['sector'] == 'Financial Services'):
                expected.append(row['symbol'])
        self.assertTrue(expected)
        first = screens.evaluate_screen({'formula': RULE})
        self.assertEqual(symbols(first), sorted(expected))
        self.assertEqual(first['excludedMissingCount'], missing)
        self.assertEqual(first['matchedCount'], len(expected))
        self.assertEqual(first['totalRows'], len(snap['rows']))
        self.assertEqual(first['snapshotDate'], snap['updatedAt'])
        self.assertEqual(first, screens.evaluate_screen(first, snap))
        self.assertEqual([f['key'] for f in first['fields']], ['pe', 'roe', 'de', 'sector'])
        self.assertEqual(first['fields'][1]['unit'], '%')
        self.assertIn('not investment advice', first['framing'])
        for row in first['rows']:
            self.assertFalse(set(row) - screens.FIELDS.keys() - {'symbol', 'name'})

    def test_fields_and_types(self):
        numeric = ('price marketCapCr pe fwdPe pb roe roce opm netMargin de cfoPat revGrowth patGrowth '
                   'revCagr3Y promoterPct fcfCr pctFrom52wHigh chg1d chg1y analystCount profScore solvScore').split()
        self.assertEqual(set(screens.FIELDS), {*numeric, 'sector', 'subtype'})
        row = dict.fromkeys(numeric, 1)
        row.update(symbol='X', sector='Energy', subtype='POWER')
        for key, field in screens.FIELDS.items():
            self.assertTrue(all(field[k] for k in ('label', 'unit', 'description')))
            rule = f'{key} > 0' if key in numeric else f'{key} == "{row[key]}"'
            self.assertEqual(symbols(screens.evaluate_screen({'formula': rule}, {'rows': [row]})), ['X'])

    def test_precedence_negation_and_arithmetic(self):
        rule = 'NOT (roe < 15 OR pe == 10) AND (pe + 2 * roe - 1) / 2 >= 24.5'
        self.assertEqual(symbols(self.run_rule(rule)), ['D'])
        self.assertEqual(symbols(self.run_rule('NOT pe >= 15 OR sector != "IT" AND -roe < -15')), ['A', 'C'])
        self.assertEqual(self.run_rule(RULE), self.run_rule(RULE.replace(' AND ', '  and  ')))
        self.assertEqual(self.run_rule(RULE)['excludedMissingCount'], 2)

    def test_zero_division_and_nonfinite_are_missing_even_inside_or(self):
        result = self.run_rule('roe > 0 OR pe / de > 5')
        self.assertEqual(symbols(result), ['C', 'D'])
        self.assertEqual(result['excludedMissingCount'], 3)
        self.assertEqual(self.run_rule('NOT (roe / 0 > 0)')['excludedMissingCount'], 5)
        self.assertEqual(self.run_rule('roe * 1e308 > 0')['excludedMissingCount'], 5)
        for bad in (None, math.nan, math.inf, -math.inf, '10', False):
            snap = {'rows': [dict(symbol='X', pe=bad, roe=1)]}
            result = screens.evaluate_screen({'formula': 'roe > 0 OR pe < 1'}, snap)
            self.assertEqual((result['matchedCount'], result['excludedMissingCount']), (0, 1))
            result = screens.evaluate_screen({'formula': 'roe > 0', 'sort': 'pe'}, snap)
            self.assertIsNone(result['rows'][0]['pe'])
            json.dumps(result, allow_nan=False)

    def test_neutral_order_coverage_and_nulls_last(self):
        self.assertEqual(symbols(self.run_rule('roe > 0')), list('ABCDE'))
        for direction, expected in [('desc', 'EABCD'), ('asc', 'ABECD')]:
            result = self.run_rule('roe > 0', sort='pb', dir=direction)
            self.assertEqual(symbols(result), list(expected))
            self.assertEqual(result['excludedMissingCount'], 0)
        self.assertEqual(symbols(self.run_rule('roe > 0', coverage='core')), ['B', 'E'])
        self.assertEqual(symbols(self.run_rule('roe > 0', coverage='full')), ['A', 'C', 'D'])

    def test_unsafe_unknown_and_opaque(self):
        bad = ["__import__('os')", 'eval("1")', 'pe.real > 0', 'pe[1] > 0', 'abs(pe) < 1', 'pe()', 'pe=0',
               'pe ** 2 > 0', 'pe // 2 > 0', 'pe % 2 == 0', 'pe > 0 # comment', 'pe > 1e999', 'pe > NaN',
               'pe < 2; sell', 'pe < 2 & roe > 1', 'pe < 3 OR', 'pe < 5)', '(pe < 1', 'pe >', '', None, []]
        bad += [f'{k} > 0' for k in ('arthaUpside analystUpside arthaFv analystTarget buy sell target '
                                     'recommendation signal profit pnl commission broker unknown symbol name').split()]
        for rule in bad:
            with self.subTest(rule=rule), self.assertRaises(ValueError):
                self.run_rule(rule)

    def test_bad_types_and_settings(self):
        for rule in ('pe', 'pe + 2', '1 == 1', 'NOT pe', 'pe AND roe', 'sector > "IT"', 'sector != pe',
                     'pe == "10"', 'sector + subtype == "IT"', 'pe < 2 < 3', 'roe > 1 AND "x" == "x"'):
            with self.subTest(rule=rule), self.assertRaises(ValueError):
                self.run_rule(rule)
        for options in ({'sort': 'arthaFv'}, {'sort': []}, {'dir': 'best'}, {'coverage': 'secret'},
                        {'missingPolicy': 'zero'}):
            with self.subTest(options=options), self.assertRaises(ValueError):
                self.run_rule('pe < 20', **options)

    def test_limits(self):
        group = '(pe+pe+pe+pe+pe+pe+pe+pe > 0)'
        for rule in ('pe>0' + ' ' * 497, '(' * 13 + 'pe>0' + ')' * 13, 'NOT ' * 12 + 'pe>0',
                     f'({group} OR {group}) AND ({group} OR {group})'):
            with self.subTest(rule=rule), self.assertRaises(ValueError):
                self.run_rule(rule)
        self.assertEqual(symbols(self.run_rule('pe>0' + ' ' * 496)), list('ABCD'))
        rule = 'pe>0 AND sector!="' + 'x' * 481 + '"'
        self.assertEqual(len(rule), 500)
        result = self.run_rule(rule)
        self.assertEqual(result, self.run_rule(result['formula']))

    def test_stateless_http_origin_rate_and_validation(self):
        def post(formula, origin=site_url()):
            body = json.dumps({'formula': formula}).encode()
            return request('/api/research/screen/evaluate', 'POST', headers={
                'Content-Type': 'application/json', 'Content-Length': str(len(body)), 'Origin': origin}, body=body)

        with patch.object(research_data, '_screener_snapshot', return_value=SNAP), \
                patch('api.research._allow_scenario_post', return_value=True) as allowed, \
                patch.object(site_services, 'redis', side_effect=AssertionError):
            self.assertEqual(post(RULE, 'https://other.test')[0], 403)
            allowed.assert_not_called()
            status, headers, body = post(RULE)
            self.assertEqual(status, 200)
            self.assertEqual(headers['Cache-Control'], 'no-store')
            self.assertEqual(json.loads(body), self.run_rule(RULE))
            self.assertEqual(post('arthaUpside > 0')[0], 400)
            allowed.return_value = False
            self.assertEqual(post(RULE)[0], 429)


class ScreenTests(unittest.TestCase):
    def setUp(self):
        self.store = FakeRedis()
        self.enterContext(patch.dict(os.environ, STORE))
        os.environ.pop(FLAG, None)
        self.enterContext(patch.object(site_services, 'redis', self.store))
        self.cookies = {}
        for uid in ('alice', 'bob', 'mod'):
            self.store.data['user:' + uid] = json.dumps({
                'name': uid, 'email': uid + '@example.test', 'role': 'moderator' if uid == 'mod' else 'user'})
            self.cookies[uid] = '__Host-artha-session=' + site_services.start_session(uid)

    def call(self, uid=None, query='', data=None, status=200, csrf='test', route='screens'):
        headers = {'Cookie': self.cookies.get(uid, '') + '; __Host-artha-csrf=test'}
        body = b''
        if data is not None:
            body = json.dumps(data).encode()
            headers.update({'Origin': site_url(), 'Content-Type': 'application/json',
                            'Content-Length': str(len(body)), 'X-CSRF-Token': csrf})
        code, response, raw = request('/api/site/' + route + query, 'POST' if body else 'GET', SiteAPI, headers, body)
        self.assertEqual(code, status, raw)
        self.assertEqual(response['Cache-Control'], 'no-store')
        return json.loads(raw)

    def save(self, **overrides):
        data = {'action': 'save', 'title': 'Balance sheet', 'formula': RULE, **overrides}
        return self.call('alice', data=data)['screen']

    def test_private_permalinks_and_owner_isolation(self):
        screen = self.save(notes='Personal notes')
        sid = screen['id']
        link = '?id=' + sid + '&version=1'
        self.assertEqual(screen['visibility'], 'private')
        self.assertEqual(self.call('alice', link)['screen'], screen)
        self.assertEqual(self.call('alice')['screens'][0]['id'], sid)
        self.assertEqual(self.call('bob', '?uid=alice')['screens'], [])
        for visitor in (None, 'bob', 'mod'):
            self.assertEqual(self.call(visitor, link, status=404), {'error': 'Screen not found.'})
        for action in ('save', 'fork', 'report', 'comment'):
            self.call('bob', data={'action': action, 'id': sid, 'text': 'Test', 'reason': 'Test'}, status=404)
        self.call(status=401)
        self.call(data={'action': 'save'}, status=401)
        self.call('alice', data={'action': 'save'}, csrf='bad', status=403)
        self.call('alice', link + '&version=2', status=400)
        self.call('alice', '?id=' + sid + '&version=0', status=404)

    def test_version_replay_and_fork(self):
        first = self.save(sort='roe', dir='desc', coverage='full')
        sid = first['id']
        second = self.save(id=sid, title='Revision', formula='pe < 15')
        self.assertEqual(second['version'], 2)
        self.assertEqual(second['versions'][0], first['versions'][0])
        old = self.call('alice', '?id=' + sid + '&version=1')['screen']
        self.assertEqual(symbols(screens.evaluate_screen(old, SNAP)), ['C', 'D'])
        self.assertEqual(symbols(screens.evaluate_screen(second, SNAP)), ['C'])
        fork = self.call('alice', data={'action': 'fork', 'id': sid, 'version': 1, 'title': 'Copy'})['screen']
        self.assertNotEqual(fork['id'], sid)
        self.assertEqual(fork['version'], 1)
        self.assertEqual(fork['forkedFrom'], {'screenId': sid, 'version': 1, 'title': first['title']})
        self.assertEqual(fork['formula'], first['formula'])
        self.assertEqual(fork['visibility'], 'private')

    def test_flag_private_history_and_revocation(self):
        for flag in (None, 'TRUE', '1'):
            if flag:
                os.environ[FLAG] = flag
            self.assertFalse(screens.community_publishing_enabled())
            with self.assertRaises(ValueError):
                screens.save_screen('alice', {'visibility': 'public', 'title': 'Test', 'formula': RULE})
            self.call('alice', data={'visibility': 'public', 'title': 'Test', 'formula': RULE}, status=400)
        private = self.save(notes='Unpublished')
        sid = private['id']
        self.call('alice', data={'action': 'comment', 'id': sid, 'text': 'Private discussion'})
        os.environ[FLAG] = 'true'
        self.save(id=sid, visibility='public', notes='Shared')
        link = '?id=' + sid
        shared = self.call(query=link + '&version=2')['screen']
        self.assertEqual(shared['notes'], 'Shared')
        self.assertEqual(shared['comments'], [])
        self.assertFalse({'owner', 'versions'} & shared.keys())
        self.call('bob', link + '&version=1', status=404)
        fork = self.call('bob', data={'action': 'fork', 'id': sid})['screen']
        self.assertEqual(fork['forkedFrom']['version'], 2)
        del os.environ[FLAG]
        self.call(query=link, status=404)
        self.call('bob', data={'action': 'fork', 'id': sid}, status=404)
        self.call('alice', link)
        os.environ[FLAG] = 'true'
        self.save(id=sid, visibility='private')
        self.call(query=link + '&version=2', status=404)

    def test_discussion_reports_and_moderation(self):
        os.environ[FLAG] = 'true'
        sid = self.save(visibility='public')['id']
        link = '?id=' + sid
        self.call('bob', data={'action': 'comment', 'id': sid, 'text': 'Why use ROE?'})
        self.call('bob', data={'action': 'report', 'id': sid, 'reason': 'Misleading claim'})
        public = self.call(query=link)['screen']
        self.assertEqual(public['comments'][0]['text'], 'Why use ROE?')
        self.assertNotIn('bob', str(public))
        self.assertNotIn('Misleading claim', str(public))
        report = json.loads(self.store.data['screen_reports'][0])
        self.assertEqual((report['screenId'], report['version'], report['reporter']), (sid, 1, 'bob'))
        action = {'action': 'moderate', 'id': sid, 'role': 'admin', 'admin': True}
        self.store.data['identity:alice'] = json.dumps({'role': 'admin'})
        self.call('alice', data=action, status=403)
        self.call('mod', data=action)
        self.assertTrue(self.call('alice', link)['screen']['hidden'])
        self.save(id=sid, visibility='public', hidden=False)
        self.call(query=link, status=404)
        self.call('bob', link, status=404)
        self.call('bob', data={'action': 'fork', 'id': sid}, status=404)
        self.call('bob', data={'action': 'comment', 'id': sid, 'text': 'Test'}, status=404)

    def test_publishing_does_not_copy_private_notes(self):
        sid = self.save(notes='Draft notes')['id']
        edit = {'id': sid, 'visibility': 'public', 'definition': {'formula': 'pe < 20', 'sort': 'pe'}}
        self.call('alice', data=edit, status=400)
        os.environ[FLAG] = 'true'
        self.call('alice', data=edit)
        shared = self.call(query='?id=' + sid)['screen']
        self.assertEqual((shared['notes'], shared['sort']), ('', 'pe'))
        self.assertEqual(screens.get_screen('alice', sid, 1)['notes'], 'Draft notes')

    def test_banned_wording_and_malformed_posts(self):
        sid = self.save()['id']
        for phrase in ('BUY/SELL recommendation', 'guaranteed returns', 'Price Target', 'broker execution link',
                       'creator commission', 'buy now', 'profit leaderboard', 'https://example.test/trade'):
            with self.subTest(phrase=phrase):
                for key in ('title', 'notes'):
                    self.call('alice', data={'id': sid, key: phrase}, status=400)
                self.call('alice', data={'action': 'comment', 'id': sid, 'text': phrase}, status=400)
        for data in ({'action': 'bad'}, {'id': sid, 'formula': 'pnl > 0'}, {'id': sid, 'visibility': []},
                     {'id': sid, 'title': {}}, {'id': sid, 'definition': []}, {'action': 'report', 'id': sid}):
            self.call('alice', data=data, status=400)
        self.assertEqual(self.call('alice', '?id=' + sid)['screen']['version'], 1)

    def test_deletion_and_private_fork_provenance(self):
        os.environ[FLAG] = 'true'
        sid = self.save(title='Private source')['id']
        fork = screens.fork_screen('alice', sid, title='Separate checklist')
        self.save(id=fork['id'], visibility='public')
        public = self.call(query='?id=' + fork['id'])['screen']
        self.assertNotIn('forkedFrom', public)
        self.assertNotIn(sid, str(public))
        self.call('alice', route='delete', data={'confirm': 'alice@example.test'})
        self.assertEqual(screens.list_screens('alice'), [])
        self.call('alice', '?id=' + sid, status=404)
        self.call(query='?id=' + fork['id'], status=404)
