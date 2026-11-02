import json
import os
import re
import secrets
import smtplib
import ssl
import time
from email.message import EmailMessage
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler
from urllib.parse import urlsplit

from site_pages import SITE
from site_services import auth_ready, contact_ready, seal, unseal


class handler(BaseHTTPRequestHandler):
    def cookies(self):
        result = SimpleCookie()
        result.load(self.headers.get('Cookie', ''))
        return result

    def cookie(self, name):
        item = self.cookies().get(name)
        return item.value if item else ''

    def reply(self, status, data, cookies=()):
        body = json.dumps(data).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Robots-Tag', 'noindex')
        self.send_header('Content-Length', str(len(body)))
        for name, value, age in cookies:
            self.send_header('Set-Cookie', f'{name}={value}; Path=/; Max-Age={age}; Secure; HttpOnly; SameSite=Strict')
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if urlsplit(self.path).path.rstrip('/') != '/api/site/config':
            return self.reply(404, {'error': 'Not found'})
        csrf = secrets.token_urlsafe(32)
        user = unseal(self.cookie('__Host-artha-session'))
        self.reply(200, {'csrf': csrf, 'googleClientId': os.environ.get('GOOGLE_CLIENT_ID', '') if auth_ready() else '',
                         'analyticsId': os.environ.get('GA_MEASUREMENT_ID', ''),
                         'user': {k: user.get(k, '') for k in ('name', 'email')} if user else None},
                   [('__Host-artha-csrf', csrf, 3600)])

    def do_POST(self):
        if self.headers.get('Origin') != SITE:
            return self.reply(403, {'error': 'Request origin is not allowed.'})
        csrf = self.cookie('__Host-artha-csrf')
        if not csrf or not secrets.compare_digest(csrf, self.headers.get('X-CSRF-Token', '')):
            return self.reply(403, {'error': 'Please refresh this page and try again.'})
        try:
            size = int(self.headers.get('Content-Length', '0'))
            if not 0 < size <= 16000 or self.headers.get('Content-Type', '').split(';')[0] != 'application/json':
                return self.reply(400, {'error': 'Invalid request.'})
            data = json.loads(self.rfile.read(size))
            if not isinstance(data, dict):
                raise ValueError()
        except (ValueError, UnicodeDecodeError):
            return self.reply(400, {'error': 'Invalid request.'})
        route = urlsplit(self.path).path.rstrip('/')
        if route == '/api/site/logout':
            return self.reply(200, {'ok': True}, [('__Host-artha-session', '', 0)])
        if route == '/api/site/login':
            if not auth_ready():
                return self.reply(503, {'error': 'Sign-in is not configured yet.'})
            from google.auth.transport.requests import Request
            from google.oauth2 import id_token
            try:
                claims = id_token.verify_oauth2_token(data.get('credential', ''), Request(), os.environ['GOOGLE_CLIENT_ID'])
                if claims.get('nonce') != csrf or not claims.get('sub'):
                    raise ValueError()
            except (ValueError, TypeError):
                return self.reply(401, {'error': 'Google sign-in could not be verified. Please try again.'})
            except Exception:
                return self.reply(503, {'error': 'Google verification is temporarily unavailable.'})
            session = seal({'sub': claims['sub'], 'name': claims.get('name', ''), 'email': claims.get('email', ''), 'exp': time.time() + 604800})
            return self.reply(200, {'ok': True}, [('__Host-artha-session', session, 604800)])
        if route == '/api/site/contact':
            if not contact_ready():
                return self.reply(503, {'error': 'Message delivery is not configured yet.'})
            fields = {k: data.get(k, '') for k in ('name', 'email', 'message', 'website')}
            if not all(isinstance(v, str) for v in fields.values()):
                return self.reply(400, {'error': 'Invalid message.'})
            if fields['website']:
                return self.reply(400, {'error': 'Invalid message.'})
            if not (1 <= len(fields['name'].strip()) <= 100 and 10 <= len(fields['message'].strip()) <= 5000
                    and len(fields['email']) <= 254 and re.fullmatch(r'[^\s@\r\n]+@[^\s@\r\n]+\.[^\s@\r\n]+', fields['email'])):
                return self.reply(400, {'error': 'Please enter a valid name, email and message (10–5000 characters).'})
            # shortcut: browser cooldown is not a global rate limit; add a shared limiter before high-volume use.
            if self.cookie('__Host-artha-contact-cooldown'):
                return self.reply(429, {'error': 'Please wait one minute before sending another message.'})
            message = EmailMessage()
            message['From'] = os.environ['CONTACT_FROM']
            message['To'] = os.environ['CONTACT_TO']
            message['Reply-To'] = fields['email']
            message['Subject'] = 'Artha website contact'
            message.set_content(f"Name: {fields['name']}\nEmail: {fields['email']}\n\n{fields['message']}")
            try:
                with smtplib.SMTP_SSL(os.environ['SMTP_HOST'], int(os.environ.get('SMTP_PORT', '465')), context=ssl.create_default_context(), timeout=15) as smtp:
                    smtp.login(os.environ['SMTP_USER'], os.environ['SMTP_PASSWORD'])
                    smtp.send_message(message)
            except Exception:
                return self.reply(503, {'error': 'Your message was not sent. Please try again later.'})
            return self.reply(200, {'ok': True}, [('__Host-artha-contact-cooldown', '1', 60)])
        return self.reply(404, {'error': 'Not found'})
