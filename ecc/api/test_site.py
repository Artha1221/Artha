import http.client
import json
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
from site_pages import SITE, registry, render_company, render_home, sitemap
from site_services import seal, unseal


class SiteTests(unittest.TestCase):
    def test_html_is_useful_without_javascript(self):
        html = render_company('HDFCBANK')
        self.assertIn('Deposits', html)
        self.assertIn('HDFC Bank', html)
        self.assertEqual(html.count('<h1 '), 1)
        self.assertIn('rel="canonical" href="' + SITE + '/companies/HDFCBANK"', html)
        self.assertIn('BreadcrumbList', html)
        self.assertIn('Organization', render_home())
        self.assertIsNone(render_company('../registry'))

    def test_sitemap_matches_registry(self):
        tree = ET.fromstring(sitemap())
        self.assertEqual(len(tree), len(registry()) + 4)
        urls = [node[0].text for node in tree]
        self.assertIn(SITE + '/companies/J%26KBANK', urls)
        self.assertNotIn(SITE + '/account', urls)

    def test_signed_session_expiry_and_tampering(self):
        with patch.dict(os.environ, {'SESSION_SECRET': 's' * 32}):
            token = seal({'sub': 'google-subject', 'exp': time.time() + 60})
            self.assertEqual(unseal(token)['sub'], 'google-subject')
            self.assertIsNone(unseal(token + 'x'))
            self.assertIsNone(unseal(seal({'exp': 0})))
            self.assertIsNone(unseal('invalid'))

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
        self.assertEqual(self.call(Services, 'POST', '/api/site/login', '{}')[0], 403)
        with patch.dict(os.environ, {'GOOGLE_CLIENT_ID': '', 'SMTP_HOST': ''}):
            self.assertEqual(self.call(Services, 'POST', '/api/site/login', '{}', headers)[0], 503)
            self.assertEqual(self.call(Services, 'POST', '/api/site/contact', '{}', headers)[0], 503)
        with patch.dict(os.environ, {'GOOGLE_CLIENT_ID': 'test', 'SESSION_SECRET': 's' * 32}):
            with patch('google.oauth2.id_token.verify_oauth2_token', return_value={'sub': '123', 'nonce': 'wrong'}):
                self.assertEqual(self.call(Services, 'POST', '/api/site/login', '{"credential":"bad"}', headers)[0], 401)
            with patch('google.oauth2.id_token.verify_oauth2_token', return_value={'sub': '123', 'nonce': 'token', 'name': 'Example'}):
                status, response_headers, _ = self.call(Services, 'POST', '/api/site/login', '{"credential":"verified"}', headers)
                self.assertEqual(status, 200)
                self.assertIn('Secure; HttpOnly; SameSite=Strict', response_headers['Set-Cookie'])

    def test_contact_delivery_only_reports_success_after_send(self):
        env = {k: 'configured' for k in ('SMTP_HOST', 'SMTP_USER', 'SMTP_PASSWORD', 'CONTACT_TO', 'CONTACT_FROM')}
        headers = {'Origin': SITE, 'Content-Type': 'application/json', 'Cookie': '__Host-artha-csrf=token', 'X-CSRF-Token': 'token'}
        body = json.dumps({'name': 'Visitor', 'email': 'visitor@example.com', 'message': 'Please review this company.'})
        with patch.dict(os.environ, env), patch('smtplib.SMTP_SSL') as smtp:
            self.assertEqual(self.call(Services, 'POST', '/api/site/contact', body, headers)[0], 200)
            smtp.return_value.__enter__.return_value.send_message.assert_called_once()
            smtp.side_effect = OSError('offline')
            self.assertEqual(self.call(Services, 'POST', '/api/site/contact', body, headers)[0], 503)
