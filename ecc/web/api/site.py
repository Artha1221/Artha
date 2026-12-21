import json
import os
import secrets
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler
from urllib.parse import parse_qs, urlsplit

from site_pages import site_url
import alerts_engine
import api_keys
import community_screens as screens
import account_settings as settings
import site_services as accounts
from site_services import BETA_USECASES, EMAIL, FEEDBACK_TOPICS, SESSION_AGE, accounts_ready, auth_ready, contact_ready, send_mail

SESSION = '__Host-artha-session'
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
            self.send_header('Set-Cookie', f'{name}={value}; Path=/; Max-Age={age}; Secure; HttpOnly; SameSite=Strict')
        self.end_headers()
        self.wfile.write(body)

    def signed_in(self, uid, **extra):
        return self.reply(200, {'ok': True, **extra}, [(SESSION, accounts.start_session(uid, settings.device(self.headers)), SESSION_AGE)])

    def do_GET(self):
        route = urlsplit(self.path).path.rstrip('/')
        if route == '/api/site/config':
            csrf = self.cookie('__Host-artha-csrf') or secrets.token_urlsafe(32)
            user = accounts.session_user(self.cookie(SESSION))
            uinfo = {'name': user[1].get('displayName') or user[1].get('name') or user[1].get('email', '').split('@')[0],
                     'preferences': user[1].get('preferences', {}), 'hasAvatar': bool(user[1].get('hasAvatar')),
                     'colour': user[1].get('colour', 'green'), 'created': user[1].get('created'),
                     'google': user[0].startswith('g:'), 'email': user[1].get('email', ''),
                     'verified': bool(user[1].get('verified')), 'plan': api_keys.get_plan(user[0])['id']} if user else None
            return self.reply(200, {
                'csrf': csrf,
                'googleClientId': os.environ.get('GOOGLE_CLIENT_ID', '') if auth_ready() else '',
                'analyticsId': os.environ.get('GA_MEASUREMENT_ID', ''),
                'signedIn': bool(user),
                'accountsReady': accounts_ready(),
                'feedbackTopics': FEEDBACK_TOPICS,
                'emailReady': accounts.email_ready(),
                'user': uinfo,
            }, [('__Host-artha-csrf', csrf, 3600)])
        if route in ('/api/site/settings', '/api/site/avatar', '/api/site/watchlist', '/api/site/alerts',
                     '/api/site/api-keys', '/api/site/screens'):
            if not accounts_ready():
                return self.reply(503, {'error': 'Accounts are not available yet.'})
            session = accounts.session_user(self.cookie(SESSION))
            if route == '/api/site/screens':
                try:
                    query = parse_qs(urlsplit(self.path).query, keep_blank_values=True, max_num_fields=3)
                    if any(len(values) != 1 for values in query.values()) or ('version' in query and 'id' not in query):
                        raise ValueError()
                    if 'id' in query:
                        version = int(query['version'][0]) if 'version' in query else None
                        screen = screens.get_screen(session[0] if session else None, query['id'][0], version)
                        return self.reply(200, {'ok': True, 'screen': screen})
                    if not session:
                        return self.reply(401, {'error': 'Sign in to list your screens.'})
                    return self.reply(200, {'ok': True, 'screens': screens.list_screens(session[0]),
                                            'publishingEnabled': screens.community_publishing_enabled()})
                except KeyError:
                    return self.reply(404, {'error': 'Screen not found.'})
                except ValueError:
                    return self.reply(400, {'error': 'Invalid screen query.'})
                except Exception:
                    return self.reply(503, {'error': 'Screens are temporarily unavailable.'})
            if not session:
                return self.reply(401, {'error': 'Please sign in to access your account.'})
            uid, user = session
            if route == '/api/site/settings':
                return self.reply(200, settings.details(uid, user, self.cookie(SESSION)))
            if route == '/api/site/avatar':
                info = json.loads(accounts.redis(['GET', 'identity:' + uid])[0] or '{}')
                return self.reply(200, {'avatar': info.get('avatar', '')})
            if route == '/api/site/api-keys':
                return self.reply(200, key_payload(uid))
            if route == '/api/site/watchlist':
                return self.reply(200, {'ok': True, 'synced': True, 'symbols': accounts.get_watchlist(uid)})
            al = accounts.get_alerts(uid)
            return self.reply(200, {
                'ok': True,
                'emailDigest': al['emailDigest'],
                'emailReady': accounts.email_ready(),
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
            size = int(self.headers.get('Content-Length', '0'))
            if not 0 < size <= (730000 if route == 'profile' else 16000) or self.headers.get('Content-Type', '').split(';')[0] != 'application/json':
                return self.reply(400, {'error': 'Invalid request.'})
            data = json.loads(self.rfile.read(size))
            if not isinstance(data, dict):
                raise ValueError()
            if route not in ('watchlist', 'alerts', 'screens') and not all(isinstance(v, str) for v in data.values()):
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
        except Exception:
            return self.reply(503, {'error': 'Accounts are temporarily unavailable. Please try again shortly.'})

    def account(self, route, data, csrf):
        token = self.cookie(SESSION)
        email = data.get('email', '').strip().lower() if route != 'screens' else ''
        password = data.get('password', '')
        if route == 'signin':
            if not (accounts.allowed('in:ip:' + self.ip(), 30, 900) and accounts.allowed('in:' + email, 10, 900)):
                return self.reply(429, {'error': LIMITED})
            user = accounts.get_user('e:' + email) if EMAIL.fullmatch(email) else None
            if not accounts.check_password(password, (user or {}).get('password')):
                return self.reply(401, {'error': 'That email and password do not match. Try again or reset your password.'})
            uid = 'e:' + email
            factor = accounts.redis(['GET', 'mfa:' + uid])[0]
            if factor:
                if not data.get('code'):
                    return self.reply(202, {'challenge': True})
                if not settings.check_factor(uid, factor, data['code']):
                    return self.reply(401, {'error': 'Enter a fresh app code or an unused backup code.'})
            return self.signed_in(uid)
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
                sent = accounts.send_verification('e:' + email, user)
            except Exception:
                sent = False
                print('Verification email delivery failed', flush=True)
            return self.signed_in('e:' + email, verificationSent=sent)
        if route == 'login':
            return self.google(data, csrf)
        if route == 'forgot':
            if not accounts.email_ready():
                return self.reply(503, {'error': 'Password reset by email is not available yet.'})
            if not accounts.allowed('reset:ip:' + self.ip(), 10, 3600):
                return self.reply(429, {'error': LIMITED})
            # Same answer whether or not the account exists, so the form cannot be used to find members.
            if EMAIL.fullmatch(email) and accounts.allowed('reset:' + email, 3, 3600):
                uid = 'e:' + email
                user = accounts.get_user(uid)
                if user:
                    try:
                        accounts.send_link(uid, user, 'reset')
                    except Exception:
                        print('Recovery email delivery failed', flush=True)
            return self.reply(200, {'ok': True})
        if route == 'confirm':
            if not accounts.allowed('confirm:ip:' + self.ip(), 20, 900):
                return self.reply(429, {'error': LIMITED})
            uid, user = accounts.consume_link('verify', data.get('token'))
            if not user or not accounts.update_credentials(uid, user, verified=True):
                return self.reply(400, {'error': 'This link was used or expired. Request another in Security.'})
            return self.reply(200, {'ok': True})
        if route == 'reset':
            if not accounts.allowed('reset_post:ip:' + self.ip(), 15, 900):
                return self.reply(429, {'error': LIMITED})
            if not accounts.valid_password(password):
                return self.reply(400, {'error': 'Your password needs 10 to 128 characters.'})
            uid, user = accounts.consume_link('reset', data.get('token'))
            if not user or not accounts.update_credentials(uid, user, verified=True, password=accounts.hash_password(password)):
                return self.reply(400, {'error': 'This reset link has expired or was already used. Request a new one.'})
            accounts.end_sessions(uid)
            return self.reply(200, {'ok': True})
        session = accounts.session_user(token)
        if route == 'logout':
            if session:
                accounts.end_sessions(session[0]) if data.get('everywhere') else accounts.end_session(session[0], token)
            return self.reply(200, {'ok': True}, [(SESSION, '', 0)])
        if not session:
            return self.reply(401, {'error': 'Your session has ended. Please sign in again.'})
        uid, user = session
        if route == 'screens':
            if not accounts.allowed('screens:' + uid, 60, 900):
                return self.reply(429, {'error': LIMITED})
            action = data.get('action', 'save')
            sid, version = data.get('id'), data.get('version')
            try:
                if action in ('save', 'fork'):
                    # Share the account deletion lock so concurrent saves cannot overwrite history.
                    with api_keys.key_mutation(uid, token):
                        if action == 'save':
                            screen = screens.save_screen(uid, data)
                        else:
                            screen = screens.fork_screen(uid, sid, version, data.get('title'))
                    return self.reply(200, {'ok': True, 'screen': screen})
                if action == 'comment':
                    comment = screens.add_comment(uid, sid, data.get('text'), version)
                    return self.reply(200, {'ok': True, 'comment': comment})
                if action == 'report':
                    screens.report_screen(uid, sid, data.get('reason'), version)
                elif action == 'moderate':
                    screens.moderate_screen(uid, sid)
                else:
                    raise ValueError('Unknown screen action.')
                return self.reply(200, {'ok': True})
            except KeyError:
                return self.reply(404, {'error': 'Screen not found.'})
            except PermissionError as exc:
                return self.reply(403, {'error': str(exc)})
            except ValueError as exc:
                return self.reply(400, {'error': str(exc)})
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
        if route in ('profile', 'preferences'):
            if not accounts.allowed('profile:' + uid, 30, 900):
                return self.reply(429, {'error': LIMITED})
            try:
                result = settings.save_profile(uid, data, user) if route == 'profile' else settings.save_options(uid, data)
            except ValueError as exc:
                return self.reply(400, {'error': str(exc)})
            return self.reply(200, result)
        if route == 'export':
            return self.reply(200, {'name': user.get('displayName') or user.get('name'),
                                    'email': user.get('email'), 'created': user.get('created'),
                                    'preferences': user.get('preferences', {}), 'watchlist': accounts.get_watchlist(uid),
                                    'alerts': accounts.get_alerts(uid), 'plan': api_keys.get_plan(uid)['id'],
                                    **settings.details(uid, user, token)})
        if route == 'signout-others':
            accounts.end_sessions(uid, keep=token)
            return self.reply(200, {'ok': True})
        if route in ('mfa-start', 'mfa-enable', 'mfa-disable'):
            if not accounts.allowed('two:' + uid, 10, 900):
                return self.reply(429, {'error': LIMITED})
            if route != 'mfa-enable' and not accounts.check_password(password, user.get('password')):
                return self.reply(401, {'error': 'Check your current password.'})
            try:
                code = data.get('code', '')
                if route == 'mfa-start':
                    return self.reply(200, settings.begin(uid, user, token))
                if route == 'mfa-enable':
                    return self.reply(200, settings.enable(uid, token, code))
                factor = accounts.redis(['GET', 'mfa:' + uid])[0]
                if not factor or not settings.check_factor(uid, factor, code):
                    return self.reply(401, {'error': 'Use a fresh app code or an unused backup code.'})
                accounts.redis(['DEL', 'mfa:' + uid, 'enrolling:' + uid])
                accounts.end_sessions(uid, keep=token)
                return self.reply(200, {'ok': True})
            except ValueError as exc:
                return self.reply(400, {'error': str(exc)})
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
            elif action == 'remove':
                saved = accounts.set_watchlist(uid, [s for s in accounts.get_watchlist(uid) if s not in incoming])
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
                if data.get('emailDigest') and not user.get('verified'):
                    return self.reply(403, {'error': 'Verify your email first.'})
                if not isinstance(data.get('emailDigest'), bool):
                    return self.reply(400, {'error': 'Invalid email digest preference.'})
                cur = accounts.set_alerts(uid, {**cur, 'emailDigest': data['emailDigest']})
            elif action == 'send_test':
                if not accounts.email_ready():
                    return self.reply(503, {'error': 'Email delivery is not configured yet.'})
                if not user.get('verified') or not user.get('email'):
                    return self.reply(400, {'error': 'Verify your email first.'})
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
                'emailReady': accounts.email_ready(),
                'verified': bool(user.get('verified')),
                'rules': cur['rules'],
                'evaluated': alerts_engine.evaluate_alerts(cur['rules']),
            })
        if not accounts.allowed('acct:' + uid, 10, 900):
            return self.reply(429, {'error': LIMITED})
        if route == 'verify':
            if user.get('verified'):
                return self.reply(200, {'ok': True})
            if not accounts.email_ready():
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
            if not accounts.update_credentials(uid, user, password=accounts.hash_password(data['new'])):
                return self.reply(409, {'error': 'Your password changed. Sign in again.'})
            accounts.end_sessions(uid, keep=token)
            return self.reply(200, {'ok': True})
        if route == 'delete':
            if data.get('confirm', '').strip().lower() != user.get('email', '').lower():
                return self.reply(400, {'error': 'Type the email address on this account to confirm.'})
            if 'password' in user and not accounts.check_password(password, user['password']):
                return self.reply(401, {'error': 'Your password is not correct.'})
            factor = accounts.redis(['GET', 'mfa:' + uid])[0]
            if factor and not settings.check_factor(uid, factor, data.get('code', '')):
                return self.reply(401, {'error': 'Confirm deletion with a fresh app code or backup code.'})
            with api_keys.key_mutation(uid, token):
                accounts.end_sessions(uid)
                screens.erase_screens(uid)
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
            claims = id_token.verify_oauth2_token(data.get('credential', ''), Request(), os.environ['GOOGLE_CLIENT_ID'])
            if claims.get('nonce') != csrf or not claims.get('sub'):
                raise ValueError()
        except (ValueError, TypeError):
            return self.reply(401, {'error': 'Google sign-in could not be verified. Please try again.'})
        except Exception:
            return self.reply(503, {'error': 'Google verification is temporarily unavailable.'})
        uid = 'g:' + claims['sub']
        user = accounts.get_user(uid) or {'created': datetime.now(timezone.utc).date().isoformat()}
        accounts.redis(['SET', 'user:' + uid, json.dumps({**user, 'name': claims.get('name', ''), 'email': claims.get('email', ''), 'verified': claims.get('email_verified') is True})])
        return self.signed_in(uid)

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
