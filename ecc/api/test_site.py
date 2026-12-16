import http.client
import json
import re
import os
import sys
import threading
import time
import unittest
import xml.etree.ElementTree as ET
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'web'))
from api.pages import handler as Pages
from api.site import handler as Services
from site_pages import SITE, load, registry, render_company, render_home, sitemap
import api_keys
import site_services


STORE = {'KV_REST_API_URL': 'https://store.test', 'KV_REST_API_TOKEN': 'test'}


def session(headers):
    cookie = headers.get('Set-Cookie', '')
    return cookie.split(';')[0] if cookie.startswith('__Host-artha-session=') else ''


class FakeRedis:
    """In-memory stand-in for the Upstash pipeline; expiry is not simulated."""
    def __init__(self):
        self.data = {}

    def __call__(self, *commands):
        return [self.run(*c) for c in commands]

    def run(self, op, key, *args):
        d = self.data
        if op == 'GET':
            return d.get(key)
        if op == 'GETDEL':
            return d.pop(key, None)
        if op == 'SET':
            if ('NX' in args and key in d) or ('XX' in args and key not in d):
                return None
            d[key] = args[0]
            return 'OK'
        if op == 'DEL':
            return sum(d.pop(k, None) is not None for k in (key, *args))
        if op == 'INCR':
            d[key] = int(d.get(key, 0)) + 1
            return d[key]
        if op == 'INCRBY':
            d[key] = int(d.get(key, 0)) + int(args[0])
            return d[key]
        if op == 'DECR':
            d[key] = int(d.get(key, 0)) - 1
            return d[key]
        if op == 'EXPIRE':
            return 1
        if op == 'SADD':
            d.setdefault(key, set()).update(args)
            return 1
        if op == 'SREM':
            d.get(key, set()).difference_update(args)
            return 1
        if op == 'SMEMBERS':
            return list(d.get(key, ()))
        if op == 'LPUSH':
            lst = d.setdefault(key, [])
            for v in args:
                lst.insert(0, v)
            return len(lst)
        if op == 'LLEN':
            return len(d.get(key, []))
        if op in ('LRANGE', 'LTRIM'):
            start, stop = int(args[0]), int(args[1])
            items = d.get(key, [])[start:None if stop == -1 else stop + 1]
            if op == 'LRANGE':
                return items
            d[key] = items
            return 'OK'
        raise AssertionError(op)


class SiteTests(unittest.TestCase):
    def test_search_starts_in_current_workspace(self):
        for path in ('/search?q=HDFC', '/search/?q=HDFC', '/companies?q=HDFC', '/companies/?q=HDFC'):
            with self.subTest(path=path):
                status,_,body = self.call(Pages,'GET',path)
                html = body.decode('utf-8')
                visible = re.sub(r'<noscript>.*?</noscript>', '', html, flags=re.S)
                self.assertEqual(status,200)
                self.assertIn('/workspace.js',html)
                self.assertIn('<div class="loading" role="status">',visible)
                self.assertNotIn('Indian companies by sector',visible)
                self.assertNotIn('class="company-directory"',visible)
                self.assertNotIn('<h1>Research workspace</h1>',visible)
                if path.startswith('/search'):
                    self.assertIn('Search companies | Artha',html)
                else:
                    self.assertIn('<noscript>',html)
                    self.assertIn('HDFC Bank',html)

    def test_recovery_availability_and_privacy_navigation(self):
        with patch('site_services.accounts_ready', return_value=True), patch('site_services.contact_ready', return_value=False):
            html = site_services.account_page('reset')
            self.assertNotIn('Request a recovery link', html)
            self.assertNotIn('href="/account/reset"', html)
            self.assertIn('Browse company research', html)
            self.assertIn('href="mailto:cloveapi12@gmail.com"', html)
            self.assertIn('href="mailto:cloveapi12@gmail.com"', site_services.contact_page())
        with patch('site_services.accounts_ready', return_value=True), patch('site_services.contact_ready', return_value=True):
            html = site_services.account_page('reset')
            self.assertIn('data-route="forgot"', html)
            self.assertIn('Request a recovery link', html)
        html = site_services.privacy_page()
        self.assertIn('aria-label="Privacy policy sections"', html)
        for anchor in re.findall(r'href="/privacy#([^"]+)"', html):
            self.assertIn(f'id="{anchor}"', html)

    def test_html_is_useful_without_javascript(self):
        html = render_company('HDFCBANK')
        self.assertIn('Deposits', html)
        self.assertNotIn('| Headline', re.sub(r'<script type="application/json".*?</script>', '', html, flags=re.S))  # the summary table follows its note line directly
        for page in (html, render_home()):  # each page carries its own data; nothing points at the raw files
            data = json.loads(re.search(r'<script type="application/json" id="page-data">(.*?)</script>', page).group(1))
            self.assertTrue(data['registry'])
            self.assertIsNone(re.search(r"[\"'`(]/?data/",re.sub(r'<script type="application/json".*?</script>', '', page, flags=re.S)))
        self.assertTrue(json.loads(re.search(r'id="page-data">(.*?)</script>', html).group(1))['bars'])
        self.assertIn('HDFC Bank', html)
        self.assertEqual(html.count('<h1 '), 1)
        self.assertIn('rel="canonical" href="' + SITE + '/companies/HDFCBANK"', html)
        self.assertIn('BreadcrumbList', html)
        self.assertIn('Organization', render_home())
        self.assertIsNone(render_company('../registry'))
        self.assertNotIn('\u00e2\u20ac', html + render_home())  # UTF-8 read as cp1252 shows up as â€

    def test_sitemap_matches_registry(self):
        tree = ET.fromstring(sitemap())
        reg = registry()
        sectors = {r[2] for r in reg}
        ipos = (load('ipos.json', {}) or {}).get('ipos', [])
        self.assertEqual(len(tree), len(reg) + 10 + len(sectors) + len(ipos))
        urls = [node[0].text for node in tree]
        self.assertIn(SITE + '/screener', urls)
        self.assertIn(SITE + '/ipos', urls)
        self.assertIn(SITE + '/api-docs', urls)
        self.assertIn(SITE + '/pricing', urls)
        self.assertNotIn(SITE + '/api-beta', urls)
        self.assertIn(SITE + '/feedback', urls)
        self.assertIn(SITE + '/sectors', urls)
        self.assertIn(SITE + '/sectors/healthcare', urls)
        self.assertIn(SITE + '/companies/J%26KBANK', urls)
        self.assertNotIn(SITE + '/account', urls)

    def test_screener_route_renders(self):
        for path in ('/screener', '/screener/'):
            with self.subTest(path=path):
                status, headers, body = self.call(Pages, 'GET', path)
                html = body.decode('utf-8')
                self.assertEqual(status, 200)
                self.assertNotIn('X-Robots-Tag', headers)
                self.assertIn('/workspace.js', html)
                self.assertIn('/screener.css', html)
                self.assertIn('Stock Screener', html)

    def test_company_page_uses_skeleton_and_cache_control(self):
        status, headers, body = self.call(Pages, 'GET', '/companies/SUNPHARMA')
        html = body.decode('utf-8')
        self.assertEqual(status, 200)
        self.assertIn('s-maxage=', headers.get('Cache-Control', ''))
        self.assertIn('ar-skel-shell', html)
        self.assertIn('<noscript>', html)
        _, acc_headers, _ = self.call(Pages, 'GET', '/account')
        self.assertEqual(acc_headers.get('Cache-Control'), 'no-store')

    def call(self, handler, method, path, body=None, headers=None):
        server = ThreadingHTTPServer(('127.0.0.1', 0), handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            conn = http.client.HTTPConnection(*server.server_address, timeout=10)
            conn.request(method, path, body, headers or {})
            response = conn.getresponse()
            result = response.status, dict(response.getheaders()), response.read()
            conn.close()
            return result
        finally:
            server.shutdown(); server.server_close(); thread.join()

    def test_redirect_and_real_404(self):
        status, headers, _ = self.call(Pages, 'GET', '/company.html?s=J%26KBANK')
        self.assertEqual(status, 301)
        self.assertEqual(headers['Location'], '/companies/J%26KBANK')
        status, headers, body = self.call(Pages, 'GET', '/companies/UNKNOWN')
        self.assertEqual(status, 404)
        self.assertEqual(headers['X-Robots-Tag'], 'noindex')
        self.assertIn(b'Page not found', body)

    def test_auth_and_contact_fail_closed(self):
        headers = {'Origin': SITE, 'Content-Type': 'application/json', 'Cookie': '__Host-artha-csrf=token', 'X-CSRF-Token': 'token'}
        self.assertEqual(self.call(Services, 'POST', '/api/site/login', '')[0], 403)
        with patch.dict(os.environ, {'KV_REST_API_URL': '', 'GOOGLE_CLIENT_ID': '', 'SMTP_HOST': ''}):
            self.assertEqual(self.call(Services, 'POST', '/api/site/login', '{}', headers)[0], 503)
            self.assertEqual(self.call(Services, 'POST', '/api/site/signin', '{}', headers)[0], 503)
            self.assertEqual(self.call(Services, 'POST', '/api/site/contact', '{}', headers)[0], 503)
            self.assertIn('Account sign-in is temporarily unavailable', self.call(Pages, 'GET', '/account')[2].decode())
        with patch.dict(os.environ, {**STORE, 'GOOGLE_CLIENT_ID': 'test'}), patch('site_services.redis', FakeRedis()):
            with patch('google.oauth2.id_token.verify_oauth2_token', return_value={'sub': '123', 'nonce': 'wrong'}):
                self.assertEqual(self.call(Services, 'POST', '/api/site/login', '{"credential":"bad"}', headers)[0], 401)
            with patch('google.oauth2.id_token.verify_oauth2_token', return_value={'sub': '123', 'nonce': 'token', 'name': 'Example', 'email': 'g@example.com'}) as verify_mock:
                status, response_headers, _ = self.call(Services, 'POST', '/api/site/login', '{"credential":"verified"}', headers)
                self.assertEqual(status, 200)
                self.assertEqual(verify_mock.call_args.kwargs.get('clock_skew_in_seconds'), 10)
                self.assertIn('Secure; HttpOnly; SameSite=Lax', response_headers['Set-Cookie'])
                signed_html = self.page('/account', session(response_headers))
                self.assertIn('Sign-in method</dt><dd>Google', signed_html)
                self.assertIn('class="workspace-account"', signed_html)
                # Google's script sets g_state, a JSON cookie that made SimpleCookie drop the session after it
                browser = '__Host-artha-csrf=token; g_state={"i_l":0,"i_ll":1793615028}; ' + session(response_headers)
                self.assertIn('Sign-in method</dt><dd>Google', self.page('/account', browser))
            # /api/site/config reuses a valid CSRF cookie across tabs so active Google nonces stay valid
            status, cfg_headers, cfg_body = self.call(Services, 'GET', '/api/site/config')
            self.assertEqual(status, 200)
            self.assertIn('Secure; HttpOnly; SameSite=Strict', cfg_headers['Set-Cookie'])
            first_csrf = json.loads(cfg_body)['csrf']
            _, _, cfg_body2 = self.call(Services, 'GET', '/api/site/config', headers={'Cookie': f'__Host-artha-csrf={first_csrf}'})
            self.assertEqual(json.loads(cfg_body2)['csrf'], first_csrf)
            _, _, cfg_body3 = self.call(Services, 'GET', '/api/site/config', headers={'Cookie': '__Host-artha-csrf=bad'})
            self.assertNotEqual(json.loads(cfg_body3)['csrf'], 'bad')

    def post(self, route, data, cookie=''):
        headers = {'Origin': SITE, 'Content-Type': 'application/json', 'Cookie': '__Host-artha-csrf=token; ' + cookie, 'X-CSRF-Token': 'token', 'X-Real-IP': '203.0.113.9'}
        status, headers, body = self.call(Services, 'POST', '/api/site/' + route, json.dumps(data), headers)
        return status, session(headers), json.loads(body)

    def page(self, path, cookie=''):
        return self.call(Pages, 'GET', path, None, {'Cookie': cookie})[2].decode()

    def test_password_accounts_are_private_and_revocable(self):
        store = FakeRedis()
        with patch.dict(os.environ, STORE), patch('site_services.redis', store):
            account = {'name': 'Asha <b>', 'email': 'Asha@Example.com', 'password': 'correct horse battery'}
            status, me, _ = self.post('register', account)
            self.assertEqual(status, 200)
            self.assertEqual(self.post('register', account)[0], 409)
            self.assertEqual(self.post('register', {**account, 'email': 'b@example.com', 'password': 'short'})[0], 400)
            saved = json.loads(store.data['user:e:asha@example.com'])
            self.assertNotIn('correct horse', json.dumps(saved))
            self.assertTrue(saved['password'].startswith('scrypt$'))
            self.assertNotIn('asha', me.lower())  # the cookie is a random key, not account data

            mine, anonymous = self.page('/account', me), self.page('/account')
            self.assertIn('asha@example.com', mine)
            self.assertIn('Asha &lt;b&gt;', mine)
            self.assertNotIn('asha@example.com', anonymous)
            self.assertIn('Sign in', anonymous)

            wrong = self.post('signin', {'email': 'asha@example.com', 'password': 'wrong password!'})
            self.assertEqual(wrong[0], 401)
            self.assertEqual(wrong[2]['error'], self.post('signin', {'email': 'nobody@example.com', 'password': 'wrong password!'})[2]['error'])
            status, laptop, _ = self.post('signin', {'email': ' ASHA@example.com', 'password': 'correct horse battery'})
            self.assertEqual(status, 200)

            self.assertEqual(self.post('password', {'current': 'nope', 'new': 'another long phrase'}, me)[0], 401)
            self.assertEqual(self.post('password', {'current': 'correct horse battery', 'new': 'another long phrase'}, me)[0], 200)
            self.assertIn('asha@example.com', self.page('/account', me))
            self.assertNotIn('asha@example.com', self.page('/account', laptop))

            self.assertEqual(self.post('logout', {}, me)[0], 200)
            self.assertNotIn('asha@example.com', self.page('/account', me))

            _, me, _ = self.post('signin', {'email': 'asha@example.com', 'password': 'another long phrase'})
            self.assertEqual(self.post('delete', {'confirm': 'other@example.com', 'password': 'another long phrase'}, me)[0], 400)
            self.assertEqual(self.post('delete', {'confirm': 'asha@example.com', 'password': 'wrong'}, me)[0], 401)
            self.assertEqual(self.post('delete', {'confirm': 'ASHA@example.com', 'password': 'another long phrase'}, me)[0], 200)
            self.assertNotIn('user:e:asha@example.com', store.data)
            self.assertFalse(any(k.startswith('sess:') for k in store.data))
            self.assertEqual(self.post('password', {'current': 'x', 'new': 'y' * 12}, me)[0], 401)

    def test_account_hub_profile_2fa_devices_email_and_credits(self):
        store = FakeRedis()
        with patch.dict(os.environ, STORE), patch('site_services.redis', store):
            account = {'name': 'Yogesh', 'email': 'yogesh@example.com', 'password': 'long secure passphrase'}
            status, s1, _ = self.post('register', account)
            self.assertEqual(status, 200)
            _, s2, _ = self.post('signin', {'email': account['email'], 'password': account['password']})
            tiny_jpg = 'data:image/jpeg;base64,' + 'A' * 32
            st, _, prof = self.post('profile', {'name': 'Yogesh R', 'nickname': 'yogesh_r', 'avatar': tiny_jpg}, s1)
            self.assertEqual(st, 200)
            self.assertEqual(prof['profile']['nickname'], 'yogesh_r')
            self.assertEqual(self.post('profile', {'avatar': 'javascript:alert(1)'}, s1)[0], 400)
            html = self.page('/account', s1)
            self.assertIn('id="account-hub"', html)
            self.assertNotIn('Your account', html)
            hdr = {'Cookie': '__Host-artha-csrf=token; ' + s1}
            st, _, raw = self.call(Services, 'GET', '/api/site/account-data', None, hdr)
            self.assertEqual(st, 200)
            acct_data = json.loads(raw)
            self.assertEqual(len(acct_data['sessions']), 2)
            other = next(s for s in acct_data['sessions'] if not s['current'])
            st, _, rev = self.post('sessions', {'action': 'revoke', 'id': other['id']}, s1)
            self.assertEqual(st, 200)
            self.assertEqual(len(rev['sessions']), 1)
            st, _, setup = self.post('2fa', {'action': 'setup'}, s1)
            self.assertEqual(st, 200)
            code = site_services.totp_code(setup['secret'])
            st, _, enabled = self.post('2fa', {'action': 'enable', 'code': code}, s1)
            self.assertEqual(st, 200)
            self.assertEqual(len(enabled['backupCodes']), 8)
            st, sess_chal, login_res = self.post('signin', {'email': account['email'], 'password': account['password']})
            self.assertEqual(st, 200)
            self.assertEqual(sess_chal, '')
            self.assertTrue(login_res['requires2fa'])
            st, s3, _ = self.post('2fa-login', {'challenge': login_res['challenge'], 'code': enabled['backupCodes'][0]})
            self.assertEqual(st, 200)
            self.assertTrue(s3.startswith('__Host-artha-session='))
            self.assertEqual(self.post('2fa', {'action': 'disable', 'password': account['password'], 'code': code}, s1)[0], 200)
            site_services.add_credits('e:yogesh@example.com', 2, 'Bonus')
            st, _, em = self.post('email', {'email': 'new@example.com', 'password': account['password']}, s1)
            self.assertEqual(st, 200)
            self.assertEqual(em['email'], 'new@example.com')
            self.assertEqual(site_services.get_credit_balance('e:new@example.com'), 2)
            raw_key, _ = api_keys.create_key('e:new@example.com', 'Script')
            day, _ = api_keys._utc_day_ttl()
            store.data[f'rl:api:{site_services.digest(raw_key)}:{day}'] = api_keys.DAILY_API_LIMIT
            allowed, _, h_over = api_keys.authenticate_key(raw_key)
            self.assertTrue(allowed)
            self.assertEqual(h_over.get('X-Artha-Credit-Used'), '1')
            self.assertEqual(site_services.get_credit_balance('e:new@example.com'), 1)
            self.assertEqual(self.post('billing', {'action': 'upgrade', 'plan': 'pro'}, s1)[0], 200)
            self.assertEqual(self.post('billing', {'action': 'credits', 'pack': '5k'}, s1)[0], 200)

    def test_email_verification_link_is_single_use(self):
        store = FakeRedis()
        env = {**STORE, **{k: 'configured' for k in ('SMTP_HOST', 'SMTP_USER', 'SMTP_PASSWORD', 'CONTACT_TO', 'CONTACT_FROM')}}
        with patch.dict(os.environ, env), patch('site_services.redis', store), patch('smtplib.SMTP_SSL') as smtp:
            _, me, _ = self.post('register', {'name': 'Meera', 'email': 'meera@example.com', 'password': 'a long password here'})
            self.assertIn('Not confirmed', self.page('/account', me))
            mail = smtp.return_value.__enter__.return_value.send_message.call_args[0][0]
            self.assertEqual(mail['To'], 'meera@example.com')
            link = mail.get_content().split('token=')[1].split()[0]
            self.assertIn('Email confirmed', self.page('/account/verify?token=' + link))
            self.assertIn('Link expired', self.page('/account/verify?token=' + link))
            self.assertIn('>Confirmed<', self.page('/account', me))
            self.assertEqual(self.post('verify', {}, me)[0], 200)
        with patch.dict(os.environ, {**STORE, 'SMTP_HOST': ''}), patch('site_services.redis', store):
            status, other, _ = self.post('register', {'name': 'Dev', 'email': 'dev@example.com', 'password': 'a long password here'})
            self.assertEqual(status, 200)
            self.assertIn('Email confirmation is being set up', self.page('/account', other))
            self.assertEqual(self.post('verify', {}, other)[0], 503)

    def test_sign_in_is_rate_limited(self):
        with patch.dict(os.environ, STORE), patch('site_services.redis', FakeRedis()):
            codes = [self.post('signin', {'email': 'target@example.com', 'password': 'guess number one'})[0] for _ in range(11)]
            self.assertEqual(codes[:10], [401] * 10)
            self.assertEqual(codes[10], 429)

    def test_password_reset_link_is_single_use(self):
        store = FakeRedis()
        env = {**STORE, **{k: 'configured' for k in ('SMTP_HOST', 'SMTP_USER', 'SMTP_PASSWORD', 'CONTACT_TO', 'CONTACT_FROM')}}
        with patch.dict(os.environ, env), patch('site_services.redis', store), patch('smtplib.SMTP_SSL') as smtp:
            self.post('register', {'name': 'Ravi', 'email': 'ravi@example.com', 'password': 'first long password'})
            smtp.reset_mock()  # registration's confirmation email
            self.assertEqual(self.post('forgot', {'email': 'nobody@example.com'})[0], 200)
            smtp.return_value.__enter__.return_value.send_message.assert_not_called()
            self.assertEqual(self.post('forgot', {'email': 'ravi@example.com'})[0], 200)
            mail = smtp.return_value.__enter__.return_value.send_message.call_args[0][0]
            link = mail.get_content().split('token=')[1].split()[0]
            self.assertIn('name="token" value="' + link, self.page('/account/reset?token=' + link))
            self.assertEqual(self.post('reset', {'token': link, 'password': 'second long password'})[0], 200)
            self.assertEqual(self.post('reset', {'token': link, 'password': 'third long password'})[0], 400)
            self.assertEqual(self.post('signin', {'email': 'ravi@example.com', 'password': 'second long password'})[0], 200)

    def test_contact_delivery_only_reports_success_after_send(self):
        env = {k: 'configured' for k in ('SMTP_HOST', 'SMTP_USER', 'SMTP_PASSWORD', 'CONTACT_TO', 'CONTACT_FROM')}
        headers = {'Origin': SITE, 'Content-Type': 'application/json', 'Cookie': '__Host-artha-csrf=token', 'X-CSRF-Token': 'token'}
        body = json.dumps({'name': 'Visitor', 'email': 'visitor@example.com', 'message': 'Please review this company.'})
        with patch.dict(os.environ, env), patch('smtplib.SMTP_SSL') as smtp:
            self.assertEqual(self.call(Services, 'POST', '/api/site/contact', body, headers)[0], 200)
            smtp.return_value.__enter__.return_value.send_message.assert_called_once()
            smtp.side_effect = OSError('offline')
            self.assertEqual(self.call(Services, 'POST', '/api/site/contact', body, headers)[0], 503)

    def test_api_key_lifecycle(self):
        store = FakeRedis()
        route = '/api/site/api-keys'
        create = {'action': 'create'}
        uid = 'e:keys@example.com'
        with patch.dict(os.environ, {'KV_REST_API_URL': ''}):
            self.assertEqual(self.call(Services, 'GET', route)[0], 503)
        with patch.dict(os.environ, STORE), patch('site_services.redis', store):
            self.assertEqual(self.call(Services, 'GET', route)[0], 401)
            self.assertEqual(self.post('api-keys', create)[0], 401)
            account = {'name': 'Dev', 'email': uid[2:], 'password': 'long valid password'}
            _, me, _ = self.post('register', account)
            self.assertEqual(self.call(Services, 'POST', route, '{}', {'Cookie': me, 'Origin': SITE})[0], 403)
            with api_keys.key_mutation(uid, me.split('=', 1)[1]):
                self.assertEqual(self.post('api-keys', create, me)[0], 503)
                self.assertEqual(api_keys.list_keys(uid), [])
            self.assertEqual(self.post('api-keys', {'action': 'other'}, me)[0], 400)
            for label in ('  ', 'x' * 41, 'two\nlines'):
                self.assertEqual(self.post('api-keys', {**create, 'label': label}, me)[0], 400)
            status, _, body = self.post('api-keys', {**create, 'label': '  Script  '}, me)
            self.assertEqual(status, 200)
            raw, record = body['key'], body['record']
            self.assertTrue(raw.startswith('artha_'))
            self.assertEqual(record['label'], 'Script')
            self.assertEqual(record['prefix'], raw[:12] + '...')
            digest = site_services.digest(raw)
            self.assertNotIn(raw, repr(store.data))
            self.assertNotIn(digest, json.dumps(body))
            self.assertEqual(json.loads(store.data['apikey:' + digest]), {'uid': uid, **record})
            self.assertEqual(json.loads(store.data['user_apikeys:' + uid]), [{**record, 'hash': digest}])
            self.assertTrue(api_keys.authenticate_key(raw)[0])
            status, _, listing = self.call(Services, 'GET', route, headers={'Cookie': me})
            self.assertEqual(status, 200)
            self.assertEqual(json.loads(listing), {'ok': True, 'limit': 500, 'plan': api_keys.PLANS['free'],
                             'exportLimit': 25, 'maxKeys': 3,
                             'keys': [{**record, 'usedToday': 1, 'limit': 500}]})
            for _ in range(2):
                self.assertEqual(self.post('api-keys', create, me)[2]['record']['label'], 'Default')
            self.assertEqual(self.post('api-keys', create, me)[0], 400)
            revoke = {'action': 'revoke', 'id': record['id']}
            self.assertFalse(api_keys.revoke_key('g:other', record['id']))
            status, _, body = self.post('api-keys', revoke, me)
            self.assertEqual(status, 200)
            self.assertEqual(len(body['keys']), 2)
            self.assertEqual(api_keys.authenticate_key(raw)[:2], (False, 'unauthorized'))
            self.assertEqual(self.post('api-keys', revoke, me)[0], 404)
            store.data['rl:apikey_mut:' + uid] = 20
            self.assertEqual(self.post('api-keys', create, me)[0], 429)
            self.assertEqual(self.post('delete', {'confirm': account['email'], 'password': account['password']}, me)[0], 200)
            self.assertNotIn('user_apikeys:' + uid, store.data)
            self.assertFalse(any(k.startswith('apikey:') for k in store.data))

    def test_session_export_quota_resets_at_utc_midnight(self):
        from datetime import datetime, timezone
        store = FakeRedis()
        with patch('site_services.redis', wraps=store) as redis, patch('api_keys.datetime', wraps=datetime) as clock:
            clock.now.return_value = datetime(2026, 12, 31, 23, 59, 59, tzinfo=timezone.utc)
            store.data['rl:export:me:2026-12-31'] = 24
            allowed, headers = api_keys.consume_session_export('me')
            redis.assert_called_with(['INCR', 'rl:export:me:2026-12-31'], ['EXPIRE', 'rl:export:me:2026-12-31', 3601, 'NX'])
            self.assertTrue(allowed)
            midnight = datetime(2027, 1, 1, tzinfo=timezone.utc)
            self.assertEqual(headers, {'X-Artha-Plan': 'free', 'X-RateLimit-Limit': '25', 'X-RateLimit-Remaining': '0',
                                       'X-RateLimit-Reset': str(int(midnight.timestamp()))})
            self.assertFalse(api_keys.consume_session_export('me')[0])
            clock.now.return_value = midnight
            self.assertEqual(api_keys.consume_session_export('me')[1]['X-RateLimit-Remaining'], '24')

    def test_watchlist_sync_merge_and_delete_cleanup(self):
        store = FakeRedis()
        with patch.dict(os.environ, STORE), patch('site_services.redis', store):
            self.assertEqual(self.call(Services, 'GET', '/api/site/watchlist')[0], 401)
            self.assertEqual(self.post('watchlist', {'action': 'replace', 'symbols': ['SUNPHARMA']})[0], 401)

            status, me, _ = self.post('register', {'name': 'Kiran', 'email': 'kiran@example.com', 'password': 'long valid password'})
            self.assertEqual(status, 200)
            st, _, data = self.post('watchlist', {'action': 'replace', 'symbols': ['HDFCBANK', 'INVALIDTICKER', 'sunpharma']}, me)
            self.assertEqual(st, 200)
            self.assertEqual(data['symbols'], ['HDFCBANK', 'SUNPHARMA'])

            st, _, merged = self.post('watchlist', {'action': 'merge', 'symbols': ['SUNPHARMA', 'TCS']}, me)
            self.assertEqual(st, 200)
            self.assertEqual(merged['symbols'], ['HDFCBANK', 'SUNPHARMA', 'TCS'])

            st, _, raw = self.call(Services, 'GET', '/api/site/watchlist', None, {'Cookie': me})
            self.assertEqual(st, 200)
            self.assertEqual(json.loads(raw)['symbols'], ['HDFCBANK', 'SUNPHARMA', 'TCS'])

            self.assertEqual(self.post('alerts', {'action': 'prefs', 'emailDigest': True}, me)[0], 200)
            self.assertIn('e:kiran@example.com', store.data.get('alert_subscribers', set()))

            self.assertEqual(self.post('delete', {'confirm': 'kiran@example.com', 'password': 'long valid password'}, me)[0], 200)
            self.assertNotIn('watchlist:e:kiran@example.com', store.data)
            self.assertNotIn('alerts:e:kiran@example.com', store.data)
            self.assertNotIn('e:kiran@example.com', store.data.get('alert_subscribers', set()))

    def test_alerts_crud_evaluation_and_test_digest(self):
        store = FakeRedis()
        env = {**STORE, **{k: 'configured' for k in ('SMTP_HOST', 'SMTP_USER', 'SMTP_PASSWORD', 'CONTACT_TO', 'CONTACT_FROM')}}
        with patch.dict(os.environ, env), patch('site_services.redis', store), patch('smtplib.SMTP_SSL') as smtp:
            _, me, _ = self.post('register', {'name': 'Neha', 'email': 'neha@example.com', 'password': 'another valid phrase'})
            smtp.reset_mock()

            self.assertEqual(self.post('alerts', {'action': 'add', 'rule': {'symbol': 'BADSYM', 'type': 'price_below', 'threshold': 100}}, me)[0], 400)
            self.assertEqual(self.post('alerts', {'action': 'add', 'rule': {'symbol': 'SUNPHARMA', 'type': 'unknown', 'threshold': 100}}, me)[0], 400)
            self.assertEqual(self.post('alerts', {'action': 'add', 'rule': {'symbol': 'SUNPHARMA', 'type': 'price_below', 'threshold': -5}}, me)[0], 400)

            st, _, d1 = self.post('alerts', {'action': 'add', 'rule': {'symbol': 'SUNPHARMA', 'type': 'price_below', 'threshold': 9999}}, me)
            self.assertEqual(st, 200)
            self.assertTrue(d1['evaluated'][0]['triggered'])
            rid = d1['rules'][0]['id']

            st, _, d2 = self.post('alerts', {'action': 'add', 'rule': {'symbol': 'PFC', 'type': 'fair_value_upside', 'threshold': 10}}, me)
            self.assertEqual(st, 200)
            self.assertEqual(len(d2['rules']), 2)

            st, _, d3 = self.post('alerts', {'action': 'prefs', 'emailDigest': True}, me)
            self.assertEqual(st, 200)
            self.assertTrue(d3['emailDigest'])

            st, _, raw = self.call(Services, 'GET', '/api/site/alerts', None, {'Cookie': me})
            self.assertEqual(st, 200)
            fetched = json.loads(raw)
            self.assertEqual(len(fetched['evaluated']), 2)
            self.assertTrue(any(x['symbol'] == 'SUNPHARMA' and x['triggered'] for x in fetched['evaluated']))

            st, _, sent = self.post('alerts', {'action': 'send_test'}, me)
            self.assertEqual(st, 200)
            self.assertTrue(sent['sent'])
            smtp.return_value.__enter__.return_value.send_message.assert_called_once()
            mail = smtp.return_value.__enter__.return_value.send_message.call_args[0][0]
            self.assertEqual(mail['To'], 'neha@example.com')
            self.assertIn('SUNPHARMA', mail.get_content())

            st, _, d4 = self.post('alerts', {'action': 'delete', 'id': rid}, me)
            self.assertEqual(st, 200)
            self.assertEqual(len(d4['rules']), 1)

    def test_site_url_env_robots_and_security_controls(self):
        with patch.dict(os.environ, {'SITE_URL': 'https://artha.test/'}):
            html = render_company('HDFCBANK')
            self.assertIn('rel="canonical" href="https://artha.test/companies/HDFCBANK"', html)
            self.assertIn('https://artha.test/companies/HDFCBANK', sitemap())
            status, headers, body = self.call(Pages, 'GET', '/robots.txt')
            self.assertEqual(status, 200)
            self.assertEqual(headers.get('Content-Type'), 'text/plain; charset=utf-8')
            self.assertIn(b'Sitemap: https://artha.test/sitemap.xml', body)
            self.assertEqual(self.call(Services, 'POST', '/api/site/signin', '', {'Origin': SITE})[0], 403)

        fake_req = Services.__new__(Services)
        fake_req.client_address = ('127.0.0.1', 1)
        fake_req.headers = {'X-Vercel-Forwarded-For': '198.51.100.2, 10.0.0.1', 'X-Real-IP': '1.2.3.4', 'X-Forwarded-For': '5.6.7.8'}
        self.assertEqual(fake_req.ip(), '198.51.100.2')

        store = FakeRedis()
        env = {**STORE, 'GOOGLE_CLIENT_ID': 'test', **{k: 'configured' for k in ('SMTP_HOST', 'SMTP_USER', 'SMTP_PASSWORD', 'CONTACT_TO', 'CONTACT_FROM')}}
        hdrs = {'Origin': SITE, 'Content-Type': 'application/json', 'Cookie': '__Host-artha-csrf=token', 'X-CSRF-Token': 'token', 'X-Vercel-Forwarded-For': '198.51.100.9'}
        with patch.dict(os.environ, env), patch('site_services.redis', store), patch('smtplib.SMTP_SSL'):
            msg = json.dumps({'name': 'Asha', 'email': 'asha@example.com', 'message': 'Checking rate limit coverage.'})
            self.assertEqual([self.call(Services, 'POST', '/api/site/contact', msg, hdrs)[0] for _ in range(6)][5], 429)
            with patch('google.oauth2.id_token.verify_oauth2_token', return_value={'sub': '1', 'nonce': 'wrong'}):
                codes = [self.call(Services, 'POST', '/api/site/login', '{"credential":"x"}', hdrs)[0] for _ in range(31)]
                self.assertEqual(codes[30], 429)
            reset_codes = [self.call(Services, 'POST', '/api/site/reset', '{"token":"bad","password":"valid long password"}', hdrs)[0] for _ in range(16)]
            self.assertEqual(reset_codes[15], 429)

        cfg = json.loads((Path(__file__).resolve().parents[1] / 'web/vercel.json').read_text(encoding='utf-8'))
        csp = cfg['routes'][0]['headers'].get('Content-Security-Policy', '')
        self.assertIn("frame-ancestors 'none'", csp)
        self.assertIn("object-src 'none'", csp)

    def test_technical_seo_metadata_and_structured_data(self):
        home = render_home()
        self.assertIn('Indian Stock Research Engine &amp; NSE Stock Screener', home)
        self.assertIn('SearchAction', home)
        self.assertIn('name="twitter:title"', home)
        self.assertIn('name="twitter:description"', home)

        co = render_company('HDFCBANK')
        self.assertIn('"@type": "Corporation"', co)
        self.assertIn('NSE:HDFCBANK', co)

        _, sc_hdrs, sc_body = self.call(Pages, 'GET', '/screener')
        sc_html = sc_body.decode('utf-8')
        self.assertNotIn('X-Robots-Tag', sc_hdrs)
        self.assertIn('"@type": "WebApplication"', sc_html)
        self.assertIn('<noscript>', sc_html)

        search_html = self.call(Pages, 'GET', '/search')[2].decode('utf-8')
        self.assertIn('<meta name="robots" content="noindex,follow">', search_html)
        self.assertTrue(ET.fromstring(sitemap())[0].find('{http://www.sitemaps.org/schemas/sitemap/0.9}lastmod').text)

        st_idx, _, idx_body = self.call(Pages, 'GET', '/sectors')
        self.assertEqual(st_idx, 200)
        self.assertIn('CollectionPage', idx_body.decode('utf-8'))
        st_sec, _, sec_body = self.call(Pages, 'GET', '/sectors/healthcare')
        self.assertEqual(st_sec, 200)
        self.assertIn('/screener?sector=Healthcare', sec_body.decode('utf-8'))
        self.assertEqual(self.call(Pages, 'GET', '/sectors/not-a-sector')[0], 404)

    def test_api_docs_and_dashboard_link(self):
        for path in ('/api-docs', '/api-beta'):
            with self.subTest(path=path):
                status, _, body = self.call(Pages, 'GET', path)
                self.assertEqual(status, 200)
                html = body.decode('utf-8')
                self.assertIn(f'rel="canonical" href="{SITE}/api-docs"', html)
                self.assertIn('id="api-key-manager"', html)
                self.assertIn('data-open-feedback data-topic="API / Developer Docs">Send API feedback', html)
                self.assertIn('href="/feedback?topic=API+%2F+Developer+Docs"', html)
                self.assertIn('Authorization: Bearer artha_...', html)
                self.assertIn('GET /api/v1/screener', html)
                for dataset in ('fundamentals', 'shareholding', 'reports', 'valuation', 'prices', 'news', 'research', 'export.xlsx'):
                    self.assertIn('GET /api/v1/companies/{symbol}/' + dataset, html)
        html = site_services.account_page('', ('e:dev@example.com', {'email': 'dev@example.com'}))
        self.assertIn('href="/api-docs"', html.split('<main', 1)[1].split('</main>', 1)[0])

    def test_api_beta_page_and_waitlist_submission(self):
        with patch.dict(os.environ, {'KV_REST_API_URL': '', 'KV_REST_API_TOKEN': ''}):
            st_off, _, body_off = self.call(Pages, 'GET', '/api-beta')
            self.assertEqual(st_off, 200)
            self.assertIn('Artha API &amp; MCP (Beta)', body_off.decode('utf-8'))
            self.assertEqual(self.post('beta', {'name': 'Yogesh', 'email': 'y@example.com'})[0], 503)

        store = FakeRedis()
        with patch.dict(os.environ, STORE), patch('site_services.redis', store):
            st_on, _, body_on = self.call(Pages, 'GET', '/api-beta')
            self.assertEqual(st_on, 200)
            self.assertIn('data-route="beta"', body_on.decode('utf-8'))
            self.assertEqual(self.post('beta', {'name': 'Bot', 'email': 'b@example.com', 'website': 'spam'})[0], 400)
            self.assertEqual(self.post('beta', {'name': 'Investor', 'email': 'not-an-email'})[0], 400)
            ok, _, res = self.post('beta', {'name': 'Rohan', 'email': 'Rohan@Fund.in', 'org': 'Alpha Capital', 'usecase': 'Excel / Spreadsheet Add-in', 'notes': 'Interested in API'})
            self.assertEqual(ok, 200)
            self.assertTrue(res['ok'])
            saved = json.loads(store.data['beta:lead:rohan@fund.in'])
            self.assertEqual(saved['usecase'], 'Excel / Spreadsheet Add-in')
            self.assertIn('rohan@fund.in', store.data['beta_waitlist'])
            self.assertEqual([self.post('beta', {'name': 'R', 'email': f'r{i}@example.com'})[0] for i in range(8)][7], 429)

    def test_feedback_page_open_to_guests_and_stored(self):
        store = FakeRedis()
        with patch.dict(os.environ, STORE), patch('site_services.redis', store):
            st, _, body = self.call(Pages, 'GET', '/feedback')
            self.assertEqual(st, 200)
            html = body.decode('utf-8')
            self.assertIn('data-route="feedback"', html)
            self.assertIn('name="rating"', html)
            self.assertIn('id="feedback-page"', html)
            self.assertNotIn('noindex', html)
            topics = ['Website UX / Bug', 'API / Developer Docs', 'Excel Export',
                      'Company Data Issue', 'Feature Request', 'Investor / Mentor Note']
            self.assertEqual(json.loads(self.call(Services, 'GET', '/api/site/config')[2])['feedbackTopics'], topics)
            for topic in topics:
                self.assertIn(f'<option value="{topic}">{topic}</option>', html)
            self.assertEqual(self.post('feedback', {'message': 'short'})[0], 400)
            self.assertEqual(self.post('feedback', {'message': 'Great research engine!', 'website': 'spam'})[0], 400)
            self.assertEqual(self.post('feedback', {'message': 'Great research engine!', 'email': 'bad'})[0], 400)
            ok, _, res = self.post('feedback', {'message': 'Centum report was missing', 'topic': 'Company Data Issue'})
            self.assertEqual(ok, 200)
            self.assertTrue(res['ok'])
            saved = json.loads(store.data['feedback'][0])
            self.assertEqual((saved['topic'], saved['account'], saved['email']), ('Company Data Issue', '', ''))
            self.assertEqual((saved['page'], saved['rating']), ('', ''))
            self.assertIn('/feedback', self.call(Pages, 'GET', '/sitemap.xml')[2].decode('utf-8'))

    def test_feedback_context_and_notification(self):
        store = FakeRedis()
        data = {'topic': 'API / Developer Docs', 'message': 'The curl example helped.'}
        env = {**STORE, **{k: 'configured' for k in ('SMTP_HOST', 'SMTP_USER', 'SMTP_PASSWORD', 'CONTACT_TO', 'CONTACT_FROM')}}
        with patch.dict(os.environ, env), patch('site_services.redis', store), patch('api.site.send_mail') as mail:
            for page in ('https://evil.test', '//evil.test', 'javascript:alert(1)', '/' + 'x' * 200):
                with self.subTest(page=page):
                    self.assertEqual(self.post('feedback', {**data, 'page': page}), (400, '', {'error': 'Invalid page path.'}))
            self.assertEqual(self.post('feedback', {**data, 'rating': '9'}), (400, '', {'error': 'Rating must be 1 to 5.'}))
            self.assertEqual(self.post('feedback', {**data, 'rating': ''})[0], 200)
            self.assertEqual(self.post('feedback', {**data, 'page': ' /api-docs ', 'rating': ' 5 '})[0], 200)
            newest, previous = store.run('LRANGE', 'feedback', 0, -1)
            saved = json.loads(newest)
            self.assertTrue(saved['created'])
            for key, value in {**data, 'page': '/api-docs', 'rating': '5'}.items():
                self.assertEqual(saved[key], value)
            self.assertEqual(json.loads(previous)['rating'], '')
            self.assertIn('Page: /api-docs\nRating: 5\n', mail.call_args.args[2])
            store.data['rl:feedback:ip:203.0.113.9'] = 6
            self.assertEqual(self.post('feedback', data)[0], 429)

    def test_ipos_and_company_subview_routes(self):
        st_idx, _, body_idx = self.call(Pages, 'GET', '/ipos')
        self.assertEqual(st_idx, 200)
        idx_html = body_idx.decode('utf-8')
        self.assertIn('class="artha-chrome ipos-page"', idx_html)
        slug = load('ipos.json', {})['ipos'][0]['slug']
        st_det, _, body_det = self.call(Pages, 'GET', f'/ipos/{slug}')
        self.assertEqual(st_det, 200)
        self.assertIn('What the company builds &amp; sells', body_det.decode('utf-8'))
        self.assertEqual(self.call(Pages, 'GET', '/ipos/does-not-exist')[0], 404)

        for subview, marker in (('news', 'Signal News'), ('business', 'Business Overview')):
            st_sub, _, body_sub = self.call(Pages, 'GET', f'/companies/HDFCBANK/{subview}')
            self.assertEqual(st_sub, 200)
            sub_html = body_sub.decode('utf-8')
            self.assertIn(f'data-initial-subview="{subview}"', sub_html)
            self.assertIn(marker, sub_html)
        st_redir, hdr_redir, _ = self.call(Pages, 'GET', '/companies/hdfcbank/news')
        self.assertEqual(st_redir, 301)
        self.assertEqual(hdr_redir.get('Location'), '/companies/HDFCBANK/news')
        self.assertEqual(self.call(Pages, 'GET', '/companies/HDFCBANK/invalid')[0], 404)
        co_data = json.loads(re.search(r'<script type="application/json" id="page-data">(.*?)</script>', render_company('HDFCBANK')).group(1))
        self.assertTrue(co_data.get('registryPartial'))
        self.assertLessEqual(len(co_data['registry']), 9)

    def test_pricing_route_renders_plans_and_live_coverage(self):
        status, _, body = self.call(Pages, 'GET', '/pricing')
        self.assertEqual(status, 200)
        html = body.decode('utf-8')
        self.assertIn(f'rel="canonical" href="{SITE}/pricing"', html)
        self.assertEqual(site_services.api_docs_page().count('id="beta-waitlist"'), 1)
        main = html.split('<main', 1)[1].split('</main>', 1)[0]
        for expected in ('Free', 'Pro', 'Ultra', 'Request Ultra access', '₹0', '₹399', '₹1,999',
                         'pr-check', '/account/new', '/api-docs#beta-waitlist'):
            self.assertIn(expected, main)
        for removed in ('pr-matrix', 'Plan comparison', 'API Builder', 'pr-stats', 'NSE stocks', 'Full research', 'IPOs'):
            self.assertNotIn(removed, main)
        self.assertIn(SITE + '/pricing', sitemap())
        home_html = render_home()
        self.assertNotIn('id="coverage"', home_html)
        self.assertNotIn('href="#coverage"', home_html)
        for path in ('/', '/companies/HDFCBANK'):
            status, _, body = self.call(Pages, 'GET', path)
            self.assertEqual(status, 200)
            header = body.split(b'<header', 1)[1].split(b'</header>', 1)[0]
            self.assertIn(b'href="/pricing"', header, path)
