import json
import os
import unittest
from datetime import datetime, timezone
from unittest.mock import patch

from ecc.api.test_public_research import request
from ecc.api.test_site import FakeRedis, STORE
from api.index import handler as PrivateAPI
from api.site import handler as SiteAPI
from site_pages import site_url
import api_keys
import site_services


class PlanTests(unittest.TestCase):
    def setUp(self):
        self.store = FakeRedis()
        self.enterContext(patch.dict(os.environ, {**STORE, 'ARTHA_API_KEY': ''}))
        self.enterContext(patch.object(site_services, 'redis', self.store))

    def test_plans_and_legacy_limits(self):
        self.assertEqual((api_keys.DAILY_API_LIMIT, api_keys.DAILY_EXPORT_LIMIT, api_keys.MAX_KEYS_PER_USER),
                         (500, 25, 3))
        self.assertEqual(set(api_keys.PLANS), {'free', 'pro', 'builder'})
        for tier, name, price, daily, exports, keys, mcp in (
            ('free', 'Free', 0, 500, 25, 3, False),
            ('pro', 'Pro', 399, 2500, 150, 5, False),
            ('builder', 'API Builder', 1999, 25000, 500, 10, True),
        ):
            self.assertEqual(api_keys.PLANS[tier], {
                'id': tier, 'name': name, 'price_inr_monthly': price, 'api_daily_limit': daily,
                'export_daily_limit': exports, 'max_keys': keys, 'mcp_access': mcp,
            })

    def test_missing_or_invalid_plan_defaults_to_free(self):
        with patch.object(site_services, 'redis') as redis:
            self.assertEqual(api_keys.get_plan(None), api_keys.PLANS['free'])
            with patch.object(site_services, 'accounts_ready', return_value=False):
                self.assertEqual(api_keys.get_plan('me'), api_keys.PLANS['free'])
            redis.assert_not_called()
            redis.side_effect = TimeoutError
            self.assertEqual(api_keys.get_plan('me'), api_keys.PLANS['free'])
        for raw in (None, '', 'invalid', '{', '[]', 'null', '{}', '{"plan":"unknown"}', '{"plan":[]}'):
            with self.subTest(raw=raw):
                self.store.data['plan:me'] = raw
                plan = api_keys.get_plan('me')
                self.assertEqual(plan, api_keys.PLANS['free'])
                self.assertIsNot(plan, api_keys.PLANS['free'])

    def test_plan_storage_and_copies(self):
        for raw in ('pro', '"pro"', '{"plan":"pro","max_keys":999}'):
            self.store.data['plan:me'] = raw
            plan = api_keys.get_plan('me')
            self.assertEqual(plan, api_keys.PLANS['pro'])
            self.assertIsNot(plan, api_keys.PLANS['pro'])
        plan = api_keys.set_plan('me', 'builder')
        self.assertEqual(plan, api_keys.PLANS['builder'])
        self.assertIsNot(plan, api_keys.PLANS['builder'])
        self.assertEqual(json.loads(self.store.data['plan:me']),
                         {'plan': 'builder', 'updated': datetime.now(timezone.utc).date().isoformat()})
        for invalid in ('unknown', 'Pro', None, []):
            with self.assertRaises(ValueError):
                api_keys.set_plan('me', invalid)
        self.assertEqual(api_keys.get_plan('me'), plan)

    def test_key_caps_and_list_limits(self):
        for tier, plan in api_keys.PLANS.items():
            with self.subTest(tier=tier):
                uid = 'g:' + tier
                api_keys.set_plan(uid, tier)
                for _ in range(plan['max_keys']):
                    api_keys.create_key(uid)
                with self.assertRaises(ValueError) as error:
                    api_keys.create_key(uid)
                self.assertEqual(str(error.exception), f"Maximum {plan['max_keys']} API keys on the {plan['name']} plan.")
                keys = api_keys.list_keys(uid)
                self.assertEqual(len(keys), plan['max_keys'])
                self.assertTrue(all(key['limit'] == plan['api_daily_limit'] for key in keys))

    def test_daily_boundaries_and_http_errors(self):
        self.enterContext(patch('api_keys._utc_day_ttl', return_value=('2026-12-14', 3600)))
        raw, record = api_keys.create_key('me')
        self.store.data['user:me'] = '{"name":"Dev"}'
        cookie = '__Host-artha-session=' + site_services.start_session('me')
        for tier, plan in api_keys.PLANS.items():
            api_keys.set_plan('me', tier)
            daily, exports = plan['api_daily_limit'], plan['export_daily_limit']
            self.store.data[f'rl:api:{site_services.digest(raw)}:2026-12-14'] = daily - 1
            self.store.data['rl:export:me:2026-12-14'] = exports - 1
            allowed, meta, api_headers = api_keys.authenticate_key(raw)
            self.assertTrue(allowed)
            self.assertEqual(meta, {'uid': 'me', **record})
            allowed, export_headers = api_keys.consume_session_export('me')
            self.assertTrue(allowed)
            for path, auth, headers, limit, message in (
                ('/api/v1/health', {'Authorization': 'Bearer ' + raw}, api_headers, daily,
                 f'Daily API quota exceeded ({daily} requests/day).'),
                ('/api/v1/companies/AAA/export.xlsx', {'Cookie': cookie}, export_headers, exports,
                 f'Daily Excel quota exceeded ({exports} exports/day).'),
            ):
                with self.subTest(tier=tier, path=path):
                    self.assertEqual(headers['X-Artha-Plan'], tier)
                    self.assertEqual(headers['X-RateLimit-Limit'], str(limit))
                    self.assertEqual(headers['X-RateLimit-Remaining'], '0')
                    status, denied, body = request(path, handler_class=PrivateAPI, headers=auth)
                    self.assertEqual(status, 429)
                    self.assertEqual(json.loads(body)['error'], {'code': 'rate_limit_exceeded', 'message': message})
                    for name, value in headers.items():
                        self.assertEqual(denied[name], value)
                        self.assertIn(name, denied['Access-Control-Expose-Headers'].split(', '))

    def test_site_plan_and_key_responses(self):
        self.store.data['user:me'] = '{"name":"Dev"}'
        cookie = '__Host-artha-session=' + site_services.start_session('me')
        headers = {'Cookie': cookie + '; __Host-artha-csrf=token', 'X-CSRF-Token': 'token',
                   'Content-Type': 'application/json', 'Origin': site_url()}
        _, _, body = request('/api/site/config', handler_class=SiteAPI, headers=headers)
        self.assertEqual(json.loads(body)['user']['plan'], 'free')
        plan = api_keys.set_plan('me', 'pro')
        _, _, body = request('/api/site/config', handler_class=SiteAPI, headers=headers)
        self.assertEqual(json.loads(body)['user']['plan'], 'pro')

        def key_request(data=None):
            body = json.dumps(data).encode() if data else b''
            status, _, raw = request('/api/site/api-keys', 'POST' if data else 'GET', SiteAPI,
                                     {**headers, 'Content-Length': str(len(body))}, body)
            self.assertEqual(status, 200)
            payload = json.loads(raw)
            self.assertTrue(payload['ok'])
            self.assertEqual(payload['plan'], plan)
            self.assertEqual((payload['limit'], payload['exportLimit'], payload['maxKeys']), (2500, 150, 5))
            return payload

        created = key_request({'action': 'create'})
        self.assertEqual(created['keys'][0]['limit'], 2500)
        self.assertEqual(key_request()['keys'], created['keys'])
        self.assertEqual(key_request({'action': 'revoke', 'id': created['record']['id']})['keys'], [])

    def test_dashboard_and_account_deletion(self):
        api_keys.set_plan('me', 'builder')
        html = site_services.dashboard('me', {})
        self.assertIn('API Builder · 25,000 req/day', html)
        self.assertIn('href="/api-docs"', html)
        self.assertIn('href="/pricing"', html)
        site_services.delete_user_data('me')
        self.assertNotIn('plan:me', self.store.data)
