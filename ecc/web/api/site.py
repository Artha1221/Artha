import json
import os
import re
import secrets
import sys
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler
from urllib.parse import urlsplit

from site_pages import site_url
import alerts_engine
import api_keys
import site_services as accounts
from site_services import BETA_USECASES, EMAIL, FEEDBACK_TOPICS, SESSION_AGE, accounts_ready, auth_ready, contact_ready, send_mail

SESSION = '__Host-artha-session'
CSRF_RE = re.compile(r'[A-Za-z0-9_-]{32,128}')
LIMITED = 'Too many attempts. Please wait 15 minutes and try again.'


def key_payload(uid):
    plan = api_keys.get_plan(uid)
    return {'ok': True, 'plan': plan, 'limit': plan['api_daily_limit'],
            'exportLimit': plan['export_daily_limit'], 'maxKeys': plan['max_keys'],
            'keys': api_keys.list_keys(uid, plan=plan)}


class handler(BaseHTTPRequestHandler):
    def cookie(self, name):
        return accounts.read_cookie(self.headers.get('Cookie'), name)

    def ip(self):
        raw = self.headers.get('X-Vercel-Forwarded-For') or self.headers.get('X-Real-IP') or self.headers.get('X-Forwarded-For', '')
        return raw.split(',')[0].strip() or self.client_address[0]

    def reply(self, status, data, cookies=()):
        body = json.dumps(data).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('X-Robots-Tag', 'noindex')
        self.send_header('Content-Length', str(len(body)))
        for name, value, age in cookies:
            samesite = 'Lax' if name == SESSION else 'Strict'
            self.send_header('Set-Cookie', f'{name}={value}; Path=/; Max-Age={age}; Secure; HttpOnly; SameSite={samesite}')
        self.end_headers()
        self.wfile.write(body)

    def signed_in(self, uid):
        tok = accounts.start_session(uid, self.headers.get('User-Agent', ''), self.ip())
        return self.reply(200, {'ok': True}, [(SESSION, tok, SESSION_AGE)])

    def complete_login(self, uid):
        if accounts.get_2fa(uid)['enabled']:
            chal = secrets.token_urlsafe(32)
            accounts.redis(['SET', '2fa_chal:' + accounts.digest(chal), uid, 'EX', 300])
            return self.reply(200, {'ok': False, 'requires2fa': True, 'challenge': chal})
        return self.signed_in(uid)

    def do_GET(self):
        route = urlsplit(self.path).path.rstrip('/')
        if route == '/api/site/config':
            # Reuse a valid CSRF cookie so other open tabs do not invalidate an active sign-in nonce.
            existing = self.cookie('__Host-artha-csrf')
            csrf = existing if CSRF_RE.fullmatch(existing) else secrets.token_urlsafe(32)
            user = accounts.session_user(self.cookie(SESSION))
            uinfo = None
            if user:
                uid, u = user
                uinfo = {
                    'name': u.get('name', ''),
                    'nickname': u.get('nickname', ''),
                    'email': u.get('email', ''),
                    'avatar': u.get('avatar', '') if accounts.valid_avatar(u.get('avatar', '')) else '',
                    'verified': bool(u.get('verified')),
                    'plan': api_keys.get_plan(uid)['id'],
                    'has2fa': accounts.get_2fa(uid)['enabled'],
                    'isGoogle': uid.startswith('g:'),
                }
            return self.reply(200, {
                'csrf': csrf,
                'googleClientId': os.environ.get('GOOGLE_CLIENT_ID', '') if auth_ready() else '',
                'analyticsId': os.environ.get('GA_MEASUREMENT_ID', ''),
                'signedIn': bool(user),
                'accountsReady': accounts_ready(),
                'feedbackTopics': FEEDBACK_TOPICS,
                'emailReady': contact_ready(),
                'user': uinfo,
            }, [('__Host-artha-csrf', csrf, 3600)])
        if route in ('/api/site/watchlist', '/api/site/alerts', '/api/site/api-keys', '/api/site/account-data'):
            if not accounts_ready():
                return self.reply(503, {'error': 'Accounts are not available yet.'})
            token = self.cookie(SESSION)
            session = accounts.session_user(token)
            if not session:
                return self.reply(401, {'error': 'Please sign in to access account settings.'})
            uid, user = session
            if route == '/api/site/account-data':
                tfa = accounts.get_2fa(uid)
                usage = api_keys.usage_summary(uid)
                credits = accounts.get_credits(uid)
                wl = accounts.get_watchlist(uid)
                al = accounts.get_alerts(uid)
                return self.reply(200, {
                    'ok': True,
                    'profile': {
                        'name': user.get('name', ''),
                        'nickname': user.get('nickname', ''),
                        'email': user.get('email', ''),
                        'avatar': user.get('avatar', '') if accounts.valid_avatar(user.get('avatar', '')) else '',
                        'verified': bool(user.get('verified')),
                        'created': user.get('created', ''),
                        'isGoogle': uid.startswith('g:'),
                    },
                    'security': {
                        'has2fa': tfa['enabled'],
                        'backupCount': len(tfa['backup_hashes']),
                        'isGoogle': uid.startswith('g:'),
                    },
                    'sessions': accounts.list_sessions(uid, token),
                    'usage': usage,
                    'billing': {
                        'plan': usage['plan'],
                        'plans': list(api_keys.PLANS.values()),
                        'credits': credits,
                        'packs': list(accounts.CREDIT_PACKS),
                        'emailReady': contact_ready(),
                    },
                    'connectors': {
                        'watchlistCount': len(wl),
                        'alertCount': len(al.get('rules', [])),
                        'emailDigest': bool(al.get('emailDigest')),
                        'isGoogle': uid.startswith('g:'),
                        'mcpAccess': bool(usage['plan'].get('mcp_access')),
                        'apiEndpoint': site_url() + '/api/v1',
                    },
                })
            if route == '/api/site/api-keys':
                return self.reply(200, key_payload(uid))
            if route == '/api/site/watchlist':
                return self.reply(200, {'ok': True, 'synced': True, 'symbols': accounts.get_watchlist(uid)})
            al = accounts.get_alerts(uid)
            return self.reply(200, {
                'ok': True,
                'emailDigest': al['emailDigest'],
                'emailReady': contact_ready(),
                'verified': bool(user.get('verified')),
                'rules': al['rules'],
                'evaluated': alerts_engine.evaluate_alerts(al['rules']),
            })
        return self.reply(404, {'error': 'Not found'})

    def do_POST(self):
        if self.headers.get('Origin') != site_url():
            return self.reply(403, {'error': 'Request origin is not allowed.'})
        csrf = self.cookie('__Host-artha-csrf')
        if not csrf or not secrets.compare_digest(csrf, self.headers.get('X-CSRF-Token', '')):
            return self.reply(403, {'error': 'Please refresh this page and try again.'})
        route = urlsplit(self.path).path.rstrip('/').removeprefix('/api/site/')
        try:
            max_size = 65536 if route == 'profile' else 16000
            size = int(self.headers.get('Content-Length', '0'))
            if not 0 < size <= max_size or self.headers.get('Content-Type', '').split(';')[0] != 'application/json':
                return self.reply(400, {'error': 'Invalid request.'})
            data = json.loads(self.rfile.read(size))
            if not isinstance(data, dict):
                raise ValueError()
            if route not in ('watchlist', 'alerts') and not all(isinstance(v, str) for v in data.values()):
                raise ValueError()
        except (ValueError, UnicodeDecodeError):
            return self.reply(400, {'error': 'Invalid request.'})
        if route == 'contact':
            return self.contact(data)
        if route == 'beta':
            return self.beta_waitlist(data)
        if route == 'feedback':
            return self.feedback(data)
        if not accounts_ready():
            return self.reply(503, {'error': 'Accounts are not available yet.'})
        try:
            return self.account(route, data, csrf)
        except Exception as exc:
            print(f'[artha-auth] route={route} error={type(exc).__name__}: {exc}', file=sys.stderr)
            return self.reply(503, {'error': 'Accounts are temporarily unavailable. Please try again shortly.'})

    def account(self, route, data, csrf):
        token = self.cookie(SESSION)
        email = data.get('email', '').strip().lower()
        password = data.get('password', '')
        if route == 'signin':
            if not (accounts.allowed('in:ip:' + self.ip(), 30, 900) and accounts.allowed('in:' + email, 10, 900)):
                return self.reply(429, {'error': LIMITED})
            user = accounts.get_user('e:' + email) if EMAIL.fullmatch(email) else None
            if not accounts.check_password(password, (user or {}).get('password')):
                return self.reply(401, {'error': 'That email and password do not match. Try again or reset your password.'})
            return self.complete_login('e:' + email)
        if route == 'register':
            name = data.get('name', '').strip()
            if not (1 <= len(name) <= 100 and len(email) <= 254 and EMAIL.fullmatch(email)):
                return self.reply(400, {'error': 'Please enter your name and a valid email address.'})
            if not accounts.valid_password(password):
                return self.reply(400, {'error': 'Your password needs 10 to 128 characters.'})
            if not accounts.allowed('reg:ip:' + self.ip(), 10, 3600):
                return self.reply(429, {'error': LIMITED})
            user = {'name': name, 'email': email, 'created': datetime.now(timezone.utc).date().isoformat(), 'verified': False, 'password': accounts.hash_password(password)}
            if not accounts.redis(['SET', 'user:e:' + email, json.dumps(user), 'NX'])[0]:
                return self.reply(409, {'error': 'An account already uses this email. Sign in, or reset your password.'})
            try:
                accounts.send_verification('e:' + email, user)
            except Exception:
                pass  # the account exists either way; the account page offers to resend
            return self.signed_in('e:' + email)
        if route == 'login':
            return self.google(data, csrf)
        if route == '2fa-login':
            if not accounts.allowed('2fa:ip:' + self.ip(), 20, 900):
                return self.reply(429, {'error': LIMITED})
            chal = data.get('challenge', '')
            code = data.get('code', '')
            chal_key = '2fa_chal:' + accounts.digest(chal)
            uid = chal and accounts.redis(['GET', chal_key])[0]
            if not uid or not accounts.get_user(uid):
                return self.reply(401, {'error': 'Your sign-in challenge expired. Please sign in again.'})
            if not accounts.verify_2fa_code(uid, code):
                return self.reply(401, {'error': 'Invalid 2FA or recovery code. Please try again.'})
            accounts.redis(['DEL', chal_key])
            return self.signed_in(uid)
        if route == 'forgot':
            if not contact_ready():
                return self.reply(503, {'error': 'Password reset by email is not available yet.'})
            if not accounts.allowed('reset:ip:' + self.ip(), 10, 3600):
                return self.reply(429, {'error': LIMITED})
            # Same answer whether or not the account exists, so the form cannot be used to find members.
            if EMAIL.fullmatch(email) and accounts.allowed('reset:' + email, 3, 3600) and accounts.get_user('e:' + email):
                link = secrets.token_urlsafe(32)
                accounts.redis(['SET', 'reset:' + accounts.digest(link), 'e:' + email, 'EX', 1800])
                try:
                    send_mail(email, 'Reset your Artha password', f'Someone asked to reset the password for your Artha account.\n\nChoose a new password within 30 minutes:\n{site_url()}/account/reset?token={link}\n\nIf this was not you, ignore this email; your password has not changed.')
                except Exception:
                    return self.reply(503, {'error': 'The email could not be sent. Please try again later.'})
            return self.reply(200, {'ok': True})
        if route == 'reset':
            if not accounts.allowed('reset_post:ip:' + self.ip(), 15, 900):
                return self.reply(429, {'error': LIMITED})
            if not accounts.valid_password(password):
                return self.reply(400, {'error': 'Your password needs 10 to 128 characters.'})
            uid = accounts.redis(['GETDEL', 'reset:' + accounts.digest(data.get('token', ''))])[0]
            user = uid and accounts.get_user(uid)
            if not user:
                return self.reply(400, {'error': 'This reset link has expired or was already used. Request a new one.'})
            accounts.redis(['SET', 'user:' + uid, json.dumps({**user, 'verified': True, 'password': accounts.hash_password(password)}), 'XX'])
            accounts.end_sessions(uid)
            return self.signed_in(uid)
        session = accounts.session_user(token)
        if route == 'logout':
            if session:
                accounts.end_sessions(session[0]) if data.get('everywhere') else accounts.end_session(session[0], token)
            return self.reply(200, {'ok': True}, [(SESSION, '', 0)])
        if not session:
            return self.reply(401, {'error': 'Your session has ended. Please sign in again.'})
        uid, user = session
        if route == 'api-keys':
            if not accounts.allowed('apikey_mut:' + uid, 20, 900):
                return self.reply(429, {'error': LIMITED})
            action = data.get('action')
            result = {}
            with api_keys.key_mutation(uid, token):
                if action == 'create':
                    try:
                        result['key'], result['record'] = api_keys.create_key(uid, data.get('label', 'Default'))
                    except ValueError as exc:
                        return self.reply(400, {'error': str(exc)})
                elif action == 'revoke':
                    if not api_keys.revoke_key(uid, data.get('id', '')):
                        return self.reply(404, {'error': 'API key not found.'})
                else:
                    return self.reply(400, {'error': 'Unknown API key action.'})
            return self.reply(200, {**result, **key_payload(uid)})
        if route == 'watchlist':
            if not accounts.allowed('sync:' + uid, 60, 900):
                return self.reply(429, {'error': LIMITED})
            action = data.get('action', 'replace')
            try:
                incoming = alerts_engine.normalize_symbols(data.get('symbols', []))
            except ValueError as exc:
                return self.reply(400, {'error': str(exc)})
            if action == 'merge':
                existing = accounts.get_watchlist(uid)
                merged = alerts_engine.normalize_symbols(existing + incoming)
                saved = accounts.set_watchlist(uid, merged)
            elif action == 'replace':
                saved = accounts.set_watchlist(uid, incoming)
            else:
                return self.reply(400, {'error': 'Unknown watchlist action.'})
            return self.reply(200, {'ok': True, 'symbols': saved})
        if route == 'alerts':
            if not accounts.allowed('sync:' + uid, 60, 900):
                return self.reply(429, {'error': LIMITED})
            action = data.get('action', '')
            cur = accounts.get_alerts(uid)
            rules = list(cur['rules'])
            if action == 'add':
                try:
                    rule = alerts_engine.validate_rule(data.get('rule'))
                except ValueError as exc:
                    return self.reply(400, {'error': str(exc)})
                rules = [r for r in rules if not (r.get('symbol') == rule['symbol'] and r.get('type') == rule['type'] and r.get('threshold') == rule['threshold'])]
                rules.insert(0, rule)
                cur = accounts.set_alerts(uid, {**cur, 'rules': rules[:alerts_engine.MAX_RULES]})
            elif action == 'merge':
                raw_rules = data.get('rules') or []
                if not isinstance(raw_rules, list):
                    return self.reply(400, {'error': 'Invalid rules list.'})
                seen = {(r.get('symbol'), r.get('type'), r.get('threshold')) for r in rules}
                for item in raw_rules[:20]:
                    try:
                        rule = alerts_engine.validate_rule(item)
                    except ValueError:
                        continue
                    sig = (rule['symbol'], rule['type'], rule['threshold'])
                    if sig not in seen:
                        seen.add(sig)
                        rules.append(rule)
                cur = accounts.set_alerts(uid, {**cur, 'rules': rules[:alerts_engine.MAX_RULES]})
            elif action == 'delete':
                rid = str(data.get('id') or '')
                cur = accounts.set_alerts(uid, {**cur, 'rules': [r for r in rules if r.get('id') != rid]})
            elif action == 'prefs':
                if not isinstance(data.get('emailDigest'), bool):
                    return self.reply(400, {'error': 'Invalid email digest preference.'})
                cur = accounts.set_alerts(uid, {**cur, 'emailDigest': data['emailDigest']})
            elif action == 'send_test':
                if not contact_ready():
                    return self.reply(503, {'error': 'Email delivery is not configured yet.'})
                if not user.get('email'):
                    return self.reply(400, {'error': 'No email address is attached to this account.'})
                if not accounts.allowed('digest_test:' + uid, 3, 3600):
                    return self.reply(429, {'error': 'Too many test emails sent. Please wait an hour.'})
                ev = alerts_engine.evaluate_alerts(cur['rules'])
                triggered = [x for x in ev if x['triggered']] or ev[:5]
                if not triggered:
                    return self.reply(400, {'error': 'Add at least one alert rule before sending a preview email.'})
                subject, body = alerts_engine.format_digest_email(user.get('name', ''), triggered, site_url())
                try:
                    send_mail(user['email'], '[Preview] ' + subject, body)
                except Exception:
                    return self.reply(503, {'error': 'The email could not be sent. Please try again later.'})
                return self.reply(200, {'ok': True, 'sent': True})
            else:
                return self.reply(400, {'error': 'Unknown alert action.'})
            return self.reply(200, {
                'ok': True,
                'emailDigest': cur['emailDigest'],
                'emailReady': contact_ready(),
                'verified': bool(user.get('verified')),
                'rules': cur['rules'],
                'evaluated': alerts_engine.evaluate_alerts(cur['rules']),
            })
        if not accounts.allowed('acct:' + uid, 40, 900):
            return self.reply(429, {'error': LIMITED})
        if route == 'verify':
            if user.get('verified'):
                return self.reply(200, {'ok': True})
            if not contact_ready():
                return self.reply(503, {'error': 'Email confirmation is not available yet.'})
            if not accounts.allowed('verify:' + uid, 3, 3600):
                return self.reply(429, {'error': 'Too many emails sent. Please wait an hour and try again.'})
            try:
                accounts.send_verification(uid, user)
            except Exception:
                return self.reply(503, {'error': 'The email could not be sent. Please try again later.'})
            return self.reply(200, {'ok': True})
        if route == 'password':
            if not accounts.check_password(data.get('current', ''), user.get('password')):
                return self.reply(401, {'error': 'Your current password is not correct.'})
            if not accounts.valid_password(data.get('new')):
                return self.reply(400, {'error': 'Your new password needs 10 to 128 characters.'})
            accounts.redis(['SET', 'user:' + uid, json.dumps({**user, 'password': accounts.hash_password(data['new'])}), 'XX'])
            accounts.end_sessions(uid, keep=token)
            return self.reply(200, {'ok': True})
        if route == 'profile':
            updated = dict(user)
            if 'name' in data:
                name = data.get('name', '').strip()
                if not 1 <= len(name) <= 100:
                    return self.reply(400, {'error': 'Display name must be 1 to 100 characters.'})
                updated['name'] = name
            if 'nickname' in data:
                nick = data.get('nickname', '').strip()
                if not accounts.valid_nickname(nick):
                    return self.reply(400, {'error': 'Nickname may use up to 30 letters, numbers, dots, hyphens or underscores.'})
                updated['nickname'] = nick
            if 'avatar' in data:
                avatar = data.get('avatar', '').strip()
                if not accounts.valid_avatar(avatar):
                    return self.reply(400, {'error': 'Invalid profile image. Upload a PNG, JPG or WebP under 35 KB.'})
                updated['avatar'] = avatar
            accounts.redis(['SET', 'user:' + uid, json.dumps(updated), 'XX'])
            return self.reply(200, {'ok': True, 'profile': {
                'name': updated.get('name', ''),
                'nickname': updated.get('nickname', ''),
                'avatar': updated.get('avatar', ''),
                'email': updated.get('email', ''),
            }})
        if route == 'email':
            if uid.startswith('g:'):
                return self.reply(400, {'error': 'Google account email is managed in your Google Account.'})
            if not accounts.check_password(data.get('password', ''), user.get('password')):
                return self.reply(401, {'error': 'Your current password is not correct.'})
            try:
                _, updated = accounts.change_email(uid, data.get('email', ''))
            except ValueError as exc:
                return self.reply(400, {'error': str(exc)})
            return self.reply(200, {'ok': True, 'email': updated['email'], 'verified': False})
        if route == '2fa':
            action = data.get('action', '')
            if action == 'setup':
                secret = accounts.totp_secret()
                accounts.redis(['SET', 'tfa_pending:' + uid, secret, 'EX', 600])
                return self.reply(200, {'ok': True, 'secret': secret, 'uri': accounts.totp_uri(user.get('email', ''), secret)})
            if action == 'enable':
                secret = accounts.redis(['GET', 'tfa_pending:' + uid])[0]
                if not secret:
                    return self.reply(400, {'error': 'Setup expired. Click Set up 2FA to generate a fresh key.'})
                if not accounts.totp_verify(secret, data.get('code', '')):
                    return self.reply(400, {'error': 'That 6-digit code did not match. Check your authenticator clock and try again.'})
                codes = accounts.enable_2fa(uid, secret)
                return self.reply(200, {'ok': True, 'enabled': True, 'backupCodes': codes, 'backupCount': len(codes)})
            if action == 'disable':
                if 'password' in user and not accounts.check_password(data.get('password', ''), user['password']):
                    return self.reply(401, {'error': 'Your password is not correct.'})
                if not accounts.verify_2fa_code(uid, data.get('code', '')):
                    return self.reply(401, {'error': 'Enter a valid 6-digit authenticator or recovery code.'})
                accounts.disable_2fa(uid)
                return self.reply(200, {'ok': True, 'enabled': False})
            if action == 'regen_codes':
                tfa = accounts.get_2fa(uid)
                if not tfa['enabled']:
                    return self.reply(400, {'error': 'Enable 2FA first.'})
                if not accounts.totp_verify(tfa['secret'], data.get('code', '')):
                    return self.reply(401, {'error': 'Enter your current 6-digit authenticator code.'})
                codes, hashes = accounts.generate_backup_codes()
                accounts.redis(['SET', 'tfa:' + uid, json.dumps({**tfa, 'backup_hashes': hashes})])
                return self.reply(200, {'ok': True, 'backupCodes': codes, 'backupCount': len(codes)})
            return self.reply(400, {'error': 'Unknown 2FA action.'})
        if route == 'sessions':
            action = data.get('action', '')
            if action == 'revoke':
                if not accounts.revoke_session_by_id(uid, data.get('id', '')):
                    return self.reply(404, {'error': 'Session not found.'})
                return self.reply(200, {'ok': True, 'sessions': accounts.list_sessions(uid, token)})
            if action == 'revoke_others':
                accounts.end_sessions(uid, keep=token)
                return self.reply(200, {'ok': True, 'sessions': accounts.list_sessions(uid, token)})
            return self.reply(400, {'error': 'Unknown session action.'})
        if route == 'billing':
            action = data.get('action', '')
            if action == 'upgrade':
                plan_id = data.get('plan', '')
                if plan_id not in ('pro', 'builder'):
                    return self.reply(400, {'error': 'Choose Pro or Ultra.'})
                plan_name = api_keys.PLANS[plan_id]['name']
                accounts.record_billing_request(uid, user, 'plan_upgrade', plan_name)
                return self.reply(200, {'ok': True, 'message': f'{plan_name} upgrade request recorded. We will activate billing for {user.get("email", "your account")} shortly.'})
            if action == 'credits':
                pack_id = data.get('pack', '')
                pack = next((p for p in accounts.CREDIT_PACKS if p['id'] == pack_id), None)
                if not pack:
                    return self.reply(400, {'error': 'Choose a valid credit pack.'})
                accounts.record_billing_request(uid, user, 'credit_pack', f"{pack['label']} (INR {pack['price_inr']})")
                return self.reply(200, {
                    'ok': True,
                    'credits': accounts.get_credits(uid),
                    'message': f"Credit pack request ({pack['label']} · ₹{pack['price_inr']:,}) recorded. Payment link & activation will be sent to {user.get('email', 'your email')}.",
                })
            return self.reply(400, {'error': 'Unknown billing action.'})
        if route == 'delete':
            if data.get('confirm', '').strip().lower() != user.get('email', '').lower():
                return self.reply(400, {'error': 'Type the email address on this account to confirm.'})
            if 'password' in user and not accounts.check_password(password, user['password']):
                return self.reply(401, {'error': 'Your password is not correct.'})
            if accounts.get_2fa(uid)['enabled'] and not accounts.verify_2fa_code(uid, data.get('code', '')):
                return self.reply(401, {'error': 'Enter a valid 2FA or recovery code to confirm deletion.'})
            with api_keys.key_mutation(uid, token):
                accounts.end_sessions(uid)
                accounts.delete_user_data(uid)
            return self.reply(200, {'ok': True}, [(SESSION, '', 0)])
        return self.reply(404, {'error': 'Not found'})

    def google(self, data, csrf):
        if not auth_ready():
            return self.reply(503, {'error': 'Google sign-in is not configured yet.'})
        if not accounts.allowed('glogin:ip:' + self.ip(), 30, 900):
            return self.reply(429, {'error': LIMITED})
        from google.auth.transport.requests import Request
        from google.oauth2 import id_token
        try:
            claims = id_token.verify_oauth2_token(
                data.get('credential', ''), Request(), os.environ['GOOGLE_CLIENT_ID'], clock_skew_in_seconds=10
            )
            token_nonce = claims.get('nonce')
            if not isinstance(token_nonce, str) or not secrets.compare_digest(token_nonce, csrf) or not claims.get('sub'):
                raise ValueError('nonce_mismatch' if claims.get('sub') else 'missing_sub')
        except (ValueError, TypeError) as exc:
            print(f'[artha-auth] google verify failed: {type(exc).__name__}: {exc}', file=sys.stderr)
            return self.reply(401, {'error': 'Google sign-in could not be verified. Please try again.'})
        except Exception as exc:
            print(f'[artha-auth] google verify unavailable: {type(exc).__name__}: {exc}', file=sys.stderr)
            return self.reply(503, {'error': 'Google verification is temporarily unavailable.'})
        uid = 'g:' + claims['sub']
        user = accounts.get_user(uid) or {'created': datetime.now(timezone.utc).date().isoformat()}
        pic = claims.get('picture', '')
        avatar = user.get('avatar') if 'avatar' in user else (pic if accounts.valid_avatar(pic) else '')
        accounts.redis(['SET', 'user:' + uid, json.dumps({
            **user,
            'name': user.get('name') or claims.get('name', ''),
            'email': claims.get('email', ''),
            'avatar': avatar,
            'verified': claims.get('email_verified') is True,
        })])
        return self.complete_login(uid)

    def contact(self, data):
        if not contact_ready():
            return self.reply(503, {'error': 'Message delivery is not configured yet.'})
        fields = {k: data.get(k, '') for k in ('name', 'email', 'message', 'website')}
        if not all(isinstance(v, str) for v in fields.values()):
            return self.reply(400, {'error': 'Invalid message.'})
        if fields['website']:
            return self.reply(400, {'error': 'Invalid message.'})
        if not (1 <= len(fields['name'].strip()) <= 100 and 10 <= len(fields['message'].strip()) <= 5000
                and len(fields['email']) <= 254 and EMAIL.fullmatch(fields['email'])):
            return self.reply(400, {'error': 'Please enter a valid name, email and message (10–5000 characters).'})
        if accounts_ready():
            try:
                if not accounts.allowed('contact:ip:' + self.ip(), 5, 3600):
                    return self.reply(429, {'error': 'Too many messages sent. Please wait an hour and try again.'})
            except Exception:
                return self.reply(503, {'error': 'Service is temporarily unavailable. Please try again shortly.'})
        # shortcut: falls back to cookie cooldown only when Redis is unconfigured.
        if self.cookie('__Host-artha-contact-cooldown'):
            return self.reply(429, {'error': 'Please wait one minute before sending another message.'})
        try:
            send_mail(os.environ['CONTACT_TO'], 'Artha website contact', f"Name: {fields['name']}\nEmail: {fields['email']}\n\n{fields['message']}", fields['email'])
        except Exception:
            return self.reply(503, {'error': 'Your message was not sent. Please try again later.'})
        return self.reply(200, {'ok': True}, [('__Host-artha-contact-cooldown', '1', 60)])

    def beta_waitlist(self, data):
        if not accounts_ready():
            return self.reply(503, {'error': 'Waitlist signup is temporarily unavailable. Please try again later.'})
        if data.get('website', ''):
            return self.reply(400, {'error': 'Invalid request.'})
        name = data.get('name', '').strip()
        email = data.get('email', '').strip().lower()
        org = data.get('org', '').strip()
        usecase = data.get('usecase', '').strip()
        notes = data.get('notes', '').strip()
        if not (1 <= len(name) <= 100 and len(email) <= 254 and EMAIL.fullmatch(email)):
            return self.reply(400, {'error': 'Please enter your name and a valid email address.'})
        if len(org) > 120 or len(notes) > 1000:
            return self.reply(400, {'error': 'Organization or project notes exceed maximum length.'})
        if usecase not in BETA_USECASES:
            usecase = 'Other'
        if not accounts.allowed('beta:ip:' + self.ip(), 8, 3600):
            return self.reply(429, {'error': 'Too many beta requests. Please wait an hour and try again.'})
        lead = {
            'name': name,
            'email': email,
            'org': org,
            'usecase': usecase,
            'notes': notes,
            'created': datetime.now(timezone.utc).isoformat(timespec='seconds'),
        }
        accounts.redis(['SET', 'beta:lead:' + email, json.dumps(lead)], ['SADD', 'beta_waitlist', email])
        if contact_ready():
            try:
                send_mail(os.environ['CONTACT_TO'], f'Artha API Beta request: {name}',
                          f'Name: {name}\nEmail: {email}\nOrg: {org or "-"}\nInterest: {usecase}\n\n{notes or "-"}', email)
            except Exception:
                pass
        return self.reply(200, {'ok': True})

    def feedback(self, data):
        if not accounts_ready():
            return self.reply(503, {'error': 'Feedback is temporarily unavailable. Please email us instead.'})
        if data.get('website', ''):
            return self.reply(400, {'error': 'Invalid request.'})
        message = data.get('message', '').strip()
        name = data.get('name', '').strip()
        email = data.get('email', '').strip().lower()
        topic = data.get('topic', '').strip()
        page = data.get('page', '').strip()
        rating = data.get('rating', '').strip()
        if not 10 <= len(message) <= 3000:
            return self.reply(400, {'error': 'Please write 10 to 3000 characters of feedback.'})
        if len(name) > 100 or (email and not (len(email) <= 254 and EMAIL.fullmatch(email))):
            return self.reply(400, {'error': 'Please check your name and email address.'})
        if page and (len(page) > 200 or not page.startswith('/') or page.startswith('//')):
            return self.reply(400, {'error': 'Invalid page path.'})
        if rating not in ('', '1', '2', '3', '4', '5'):
            return self.reply(400, {'error': 'Rating must be 1 to 5.'})
        if topic not in FEEDBACK_TOPICS:
            topic = FEEDBACK_TOPICS[0]
        session = accounts.session_user(self.cookie(SESSION))
        if not accounts.allowed('feedback:ip:' + self.ip(), 6, 3600):
            return self.reply(429, {'error': 'Too much feedback sent. Please wait an hour and try again.'})
        entry = {'topic': topic, 'message': message, 'name': name, 'email': email,
                 'page': page, 'rating': rating,
                 'account': session[0] if session else '',
                 'created': datetime.now(timezone.utc).isoformat(timespec='seconds')}
        accounts.redis(['LPUSH', 'feedback', json.dumps(entry)], ['LTRIM', 'feedback', 0, 4999])
        if contact_ready():
            try:
                send_mail(os.environ['CONTACT_TO'], f'Artha feedback: {topic}',
                          f'Name: {name or "-"}\nEmail: {email or "-"}\nAccount: {entry["account"] or "guest"}\n'
                          f'Page: {page or "-"}\nRating: {rating or "-"}\n\n{message}', email or None)
            except Exception:
                pass  # feedback is already stored in Redis
        return self.reply(200, {'ok': True})
