"""Accounts, sessions and contact delivery.

Accounts live in Upstash Redis (KV_REST_API_URL / KV_REST_API_TOKEN):
  user:<uid>        JSON {name, email, created, verified, password?}  uid is e:<email> or g:<google sub>
  plan:<uid>        JSON {plan, updated} or a plan id, defaults to free
  sess:<sha256>     uid, expires with the session; the cookie holds the token, never account data
  sessions:<uid>    set of that user's session hashes, so sign-out-everywhere and deletion revoke them
  reset:<sha256>    uid, a single-use password reset link for 30 minutes
  verify:<sha256>   uid, a single-use email confirmation link for 24 hours
  rl:<key>          attempt counters for rate limits
"""
import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import smtplib
import ssl
import struct
import time
from datetime import datetime, timezone
from email.message import EmailMessage
from html import escape
from urllib.parse import quote
from urllib.request import Request, urlopen

from site_pages import simple, site_url
import alerts_engine

SESSION_AGE = 604800
SUPPORT_EMAIL = 'cloveapi12@gmail.com'
EMAIL = re.compile(r'[^\s@\r\n]+@[^\s@\r\n]+\.[^\s@\r\n]+')
NICKNAME_RE = re.compile(r'^[A-Za-z0-9_.-]{0,30}$')
AVATAR_DATA_RE = re.compile(r'^data:image/(jpeg|png|webp);base64,[A-Za-z0-9+/=]{16,48000}$')
AVATAR_URL_RE = re.compile(r'^https://[A-Za-z0-9.-]+\.googleusercontent\.com/\S{1,500}$')
CREDIT_PACKS = (
    {'id': '5k', 'credits': 5000, 'price_inr': 199, 'label': '5,000 credits'},
    {'id': '25k', 'credits': 25000, 'price_inr': 799, 'label': '25,000 credits'},
    {'id': '100k', 'credits': 100000, 'price_inr': 2499, 'label': '100,000 credits'},
)
BETA_USECASES = (
    'AI Agent / MCP Integration',
    'Excel / Spreadsheet Add-in',
    'Public Research REST API',
    'Investor / Mentor Feedback',
    'Other',
)
FEEDBACK_TOPICS = (
    'Website UX / Bug', 'API / Developer Docs', 'Excel Export',
    'Company Data Issue', 'Feature Request', 'Investor / Mentor Note',
)


def redis(*commands):
    """Run Redis commands in one Upstash pipeline and return each result."""
    request = Request(os.environ['KV_REST_API_URL'].rstrip('/') + '/pipeline', json.dumps(commands).encode(),
                      {'Authorization': 'Bearer ' + os.environ['KV_REST_API_TOKEN'], 'Content-Type': 'application/json'})
    with urlopen(request, timeout=5) as response:
        results = json.loads(response.read())
    for item in results:
        if 'error' in item:
            raise RuntimeError(item['error'])
    return [item['result'] for item in results]


def accounts_ready():
    return bool(os.environ.get('KV_REST_API_URL') and os.environ.get('KV_REST_API_TOKEN'))


def auth_ready():
    return accounts_ready() and bool(os.environ.get('GOOGLE_CLIENT_ID'))


def contact_ready():
    return all(os.environ.get(k) for k in ('SMTP_HOST', 'SMTP_USER', 'SMTP_PASSWORD', 'CONTACT_TO', 'CONTACT_FROM'))


def send_mail(to, subject, text, reply_to=None):
    message = EmailMessage()
    message['From'] = os.environ['CONTACT_FROM']
    message['To'] = to
    if reply_to:
        message['Reply-To'] = reply_to
    message['Subject'] = subject
    message.set_content(text)
    with smtplib.SMTP_SSL(os.environ['SMTP_HOST'], int(os.environ.get('SMTP_PORT', '465')), context=ssl.create_default_context(), timeout=15) as smtp:
        smtp.login(os.environ['SMTP_USER'], os.environ['SMTP_PASSWORD'])
        smtp.send_message(message)


def hash_password(password, salt=None):
    salt = salt or secrets.token_bytes(16)
    return 'scrypt$' + salt.hex() + '$' + hashlib.scrypt(password.encode(), salt=salt, n=2 ** 14, r=8, p=1).hex()


def check_password(password, stored):
    try:
        _, salt, _ = stored.split('$')
        return hmac.compare_digest(hash_password(password, bytes.fromhex(salt)), stored)
    except (AttributeError, ValueError):
        hash_password(password)  # same cost when there is no account, so timing does not reveal which emails exist
        return False


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def allowed(key, limit, window):
    count, _ = redis(['INCR', 'rl:' + key], ['EXPIRE', 'rl:' + key, window, 'NX'])
    return count <= limit


def read_cookie(header, name):
    # Not SimpleCookie: it stops at the first value it cannot parse (Google's g_state cookie is JSON) and drops the rest.
    for part in (header or '').split(';'):
        key, _, value = part.strip().partition('=')
        if key == name:
            return value
    return ''


def get_user(uid):
    raw = redis(['GET', 'user:' + uid])[0]
    return json.loads(raw) if raw else None


def parse_device(ua=''):
    s = str(ua or '')
    if not s:
        return 'Unknown browser'
    browser = (
        'Edge' if 'Edg/' in s else
        'Opera' if ('OPR/' in s or 'Opera' in s) else
        'Chrome' if ('Chrome/' in s and 'Chromium' not in s) else
        'Firefox' if 'Firefox/' in s else
        'Safari' if ('Safari/' in s and 'Chrome/' not in s) else
        'Browser'
    )
    os_name = (
        'iPhone' if 'iPhone' in s else
        'iPad' if 'iPad' in s else
        'Android' if 'Android' in s else
        'Windows' if 'Windows' in s else
        'macOS' if 'Mac OS X' in s else
        'Linux' if 'Linux' in s else
        'Web'
    )
    return f'{browser} · {os_name}'


def start_session(uid, ua='', ip=''):
    token = secrets.token_urlsafe(32)
    h = digest(token)
    meta = {
        'id': h[:16],
        'device': parse_device(ua),
        'ip': str(ip or '')[:64],
        'created': datetime.now(timezone.utc).isoformat(timespec='seconds'),
    }
    redis(['SET', 'sess:' + h, uid, 'EX', SESSION_AGE],
          ['SET', 'sessmeta:' + h, json.dumps(meta), 'EX', SESSION_AGE],
          ['SADD', 'sessions:' + uid, h],
          ['EXPIRE', 'sessions:' + uid, SESSION_AGE])
    return token


def session_user(token):
    """(uid, user) for a live session token, else None; fails closed if the store is unreachable."""
    if not token or not accounts_ready():
        return None
    try:
        uid = redis(['GET', 'sess:' + digest(token)])[0]
        user = uid and get_user(uid)
        return (uid, user) if user else None
    except Exception:
        return None


def end_session(uid, token):
    h = digest(token)
    redis(['DEL', 'sess:' + h, 'sessmeta:' + h], ['SREM', 'sessions:' + uid, h])


def end_sessions(uid, keep=''):
    keep_h = keep and digest(keep)
    hashes = [h for h in (redis(['SMEMBERS', 'sessions:' + uid])[0] or []) if h != keep_h]
    if hashes:
        keys = [k for h in hashes for k in ('sess:' + h, 'sessmeta:' + h)]
        redis(['DEL', *keys], ['SREM', 'sessions:' + uid, *hashes])


def list_sessions(uid, current_token=''):
    hashes = list(redis(['SMEMBERS', 'sessions:' + uid])[0] or [])
    if not hashes:
        return []
    cur_h = digest(current_token) if current_token else ''
    cmds = [c for h in hashes for c in (['GET', 'sess:' + h], ['GET', 'sessmeta:' + h])]
    res = redis(*cmds)
    active, stale = [], []
    for i, h in enumerate(hashes):
        owner, raw_meta = res[2 * i], res[2 * i + 1]
        if owner != uid:
            stale.append(h)
            continue
        meta = {}
        if raw_meta:
            try:
                meta = json.loads(raw_meta)
            except ValueError:
                meta = {}
        active.append({
            'id': meta.get('id') or h[:16],
            'device': meta.get('device') or 'Web session',
            'ip': meta.get('ip') or '',
            'created': meta.get('created') or '',
            'current': h == cur_h,
        })
    if stale:
        redis(['SREM', 'sessions:' + uid, *stale])
    active.sort(key=lambda s: (not s['current'], s['created']), reverse=False)
    return active


def revoke_session_by_id(uid, sess_id):
    if not isinstance(sess_id, str) or len(sess_id) < 8:
        return False
    hashes = list(redis(['SMEMBERS', 'sessions:' + uid])[0] or [])
    for h in hashes:
        if h.startswith(sess_id):
            redis(['DEL', 'sess:' + h, 'sessmeta:' + h], ['SREM', 'sessions:' + uid, h])
            return True
    return False


# --- Two-Factor Authentication (RFC 6238 TOTP) ---

def totp_secret():
    return base64.b32encode(secrets.token_bytes(20)).decode('ascii').rstrip('=')


def totp_code(secret, counter=None):
    pad = '=' * ((8 - len(secret) % 8) % 8)
    key = base64.b32decode(secret.upper() + pad, casefold=True)
    step = int(time.time() // 30) if counter is None else int(counter)
    msg = struct.pack('>Q', step)
    mac = hmac.new(key, msg, hashlib.sha1).digest()
    offset = mac[-1] & 0x0F
    num = (struct.unpack('>I', mac[offset:offset + 4])[0] & 0x7FFFFFFF) % 1000000
    return f'{num:06d}'


def totp_verify(secret, code, window=1):
    clean = re.sub(r'[\s-]+', '', str(code or ''))
    if not clean.isdigit() or len(clean) != 6:
        return False
    now_step = int(time.time() // 30)
    return any(hmac.compare_digest(totp_code(secret, now_step + d), clean) for d in range(-window, window + 1))


def totp_uri(email, secret):
    label = quote(f'Artha:{email or "account"}', safe=':@')
    return f'otpauth://totp/{label}?secret={secret}&issuer=Artha&digits=6&period=30'


def get_2fa(uid):
    raw = redis(['GET', 'tfa:' + uid])[0]
    if not raw:
        return {'enabled': False, 'secret': '', 'backup_hashes': []}
    try:
        d = json.loads(raw)
        return {'enabled': bool(d.get('enabled')), 'secret': str(d.get('secret') or ''),
                'backup_hashes': list(d.get('backup_hashes') or [])}
    except ValueError:
        return {'enabled': False, 'secret': '', 'backup_hashes': []}


def generate_backup_codes(count=8):
    codes = [f'{secrets.token_hex(2).upper()}-{secrets.token_hex(2).upper()}' for _ in range(count)]
    hashes = [digest(c.replace('-', '').upper()) for c in codes]
    return codes, hashes


def enable_2fa(uid, secret):
    codes, hashes = generate_backup_codes()
    redis(['SET', 'tfa:' + uid, json.dumps({'enabled': True, 'secret': secret, 'backup_hashes': hashes})],
          ['DEL', 'tfa_pending:' + uid])
    return codes


def disable_2fa(uid):
    redis(['DEL', 'tfa:' + uid, 'tfa_pending:' + uid])


def verify_2fa_code(uid, code):
    tfa = get_2fa(uid)
    if not tfa['enabled'] or not tfa['secret']:
        return True
    if totp_verify(tfa['secret'], code):
        return True
    norm = re.sub(r'[\s-]+', '', str(code or '')).upper()
    if len(norm) == 8:
        h = digest(norm)
        if h in tfa['backup_hashes']:
            remaining = [x for x in tfa['backup_hashes'] if x != h]
            redis(['SET', 'tfa:' + uid, json.dumps({**tfa, 'backup_hashes': remaining})])
            return True
    return False


# --- Credits wallet & billing ---

def get_credit_balance(uid):
    if not uid or not accounts_ready():
        return 0
    try:
        raw = redis(['GET', 'credits:' + uid])[0]
        return max(0, int(raw or 0))
    except Exception:
        return 0


def get_credits(uid):
    bal_raw, log_raw = redis(['GET', 'credits:' + uid], ['GET', 'credits_log:' + uid])
    try:
        history = json.loads(log_raw) if log_raw else []
    except ValueError:
        history = []
    return {'balance': max(0, int(bal_raw or 0)), 'history': history[:25]}


def add_credits(uid, amount, reason='Top-up'):
    amt = int(amount)
    if amt <= 0:
        raise ValueError('Credit amount must be positive.')
    new_bal, log_raw = redis(['INCRBY', 'credits:' + uid, amt], ['GET', 'credits_log:' + uid])
    history = json.loads(log_raw) if log_raw else []
    history.insert(0, {'delta': amt, 'reason': reason, 'balance': int(new_bal),
                       'date': datetime.now(timezone.utc).isoformat(timespec='seconds')})
    redis(['SET', 'credits_log:' + uid, json.dumps(history[:25])])
    return int(new_bal)


def consume_credit(uid):
    """Atomically spend 1 API overage credit when balance > 0."""
    if not uid or not accounts_ready():
        return False
    try:
        raw = redis(['GET', 'credits:' + uid])[0]
        if int(raw or 0) <= 0:
            return False
        rem = int(redis(['DECR', 'credits:' + uid])[0])
        if rem < 0:
            redis(['INCR', 'credits:' + uid])
            return False
        return True
    except Exception:
        return False


def record_billing_request(uid, user, kind, detail):
    entry = {
        'uid': uid,
        'email': user.get('email', ''),
        'name': user.get('name', ''),
        'kind': kind,
        'detail': detail,
        'created': datetime.now(timezone.utc).isoformat(timespec='seconds'),
    }
    redis(['LPUSH', 'billing_requests', json.dumps(entry)], ['LTRIM', 'billing_requests', 0, 999])
    if contact_ready():
        try:
            send_mail(os.environ['CONTACT_TO'], f'Artha billing request: {kind} ({detail})',
                      f"Account: {uid}\nName: {entry['name']}\nEmail: {entry['email']}\nRequest: {kind} — {detail}",
                      entry['email'] or None)
        except Exception:
            pass
    return entry


# --- Profile & email updates ---

def valid_nickname(value):
    return isinstance(value, str) and bool(NICKNAME_RE.fullmatch(value.strip()))


def valid_avatar(value):
    if value == '':
        return True
    if not isinstance(value, str):
        return False
    return bool(AVATAR_DATA_RE.fullmatch(value) or AVATAR_URL_RE.fullmatch(value))


def change_email(old_uid, new_email):
    """Move an email/password account (e:<old>) to e:<new> across all Redis keys."""
    if not old_uid.startswith('e:'):
        raise ValueError('Google account email is managed by Google.')
    new_email = new_email.strip().lower()
    if len(new_email) > 254 or not EMAIL.fullmatch(new_email):
        raise ValueError('Enter a valid email address.')
    new_uid = 'e:' + new_email
    if new_uid == old_uid:
        raise ValueError('That is already your current email address.')
    user = get_user(old_uid)
    if not user:
        raise ValueError('Account not found.')
    updated = {**user, 'email': new_email, 'verified': False}
    if not redis(['SET', 'user:' + new_uid, json.dumps(updated), 'NX'])[0]:
        raise ValueError('An account already uses that email address.')

    sessions_h = list(redis(['SMEMBERS', 'sessions:' + old_uid])[0] or [])
    watch, al, plan, tfa, cred, clog, keys_raw = redis(
        ['GET', 'watchlist:' + old_uid], ['GET', 'alerts:' + old_uid], ['GET', 'plan:' + old_uid],
        ['GET', 'tfa:' + old_uid], ['GET', 'credits:' + old_uid], ['GET', 'credits_log:' + old_uid],
        ['GET', 'user_apikeys:' + old_uid],
    )
    cmds = []
    if watch is not None:
        cmds.append(['SET', 'watchlist:' + new_uid, watch])
    if al is not None:
        cmds.append(['SET', 'alerts:' + new_uid, al])
        try:
            if json.loads(al).get('emailDigest'):
                cmds.extend([['SADD', 'alert_subscribers', new_uid], ['SREM', 'alert_subscribers', old_uid]])
        except ValueError:
            pass
    if plan is not None:
        cmds.append(['SET', 'plan:' + new_uid, plan])
    if tfa is not None:
        cmds.append(['SET', 'tfa:' + new_uid, tfa])
    if cred is not None:
        cmds.append(['SET', 'credits:' + new_uid, cred])
    if clog is not None:
        cmds.append(['SET', 'credits_log:' + new_uid, clog])
    if keys_raw is not None:
        cmds.append(['SET', 'user_apikeys:' + new_uid, keys_raw])
        for rec in json.loads(keys_raw):
            meta_raw = redis(['GET', 'apikey:' + rec['hash']])[0]
            if meta_raw:
                meta = json.loads(meta_raw)
                meta['uid'] = new_uid
                cmds.append(['SET', 'apikey:' + rec['hash'], json.dumps(meta)])
    for h in sessions_h:
        if redis(['GET', 'sess:' + h])[0] == old_uid:
            cmds.extend([['SET', 'sess:' + h, new_uid, 'EX', SESSION_AGE],
                         ['SADD', 'sessions:' + new_uid, h]])
    if sessions_h:
        cmds.append(['EXPIRE', 'sessions:' + new_uid, SESSION_AGE])
    cmds.append(['DEL', 'user:' + old_uid, 'sessions:' + old_uid, 'watchlist:' + old_uid, 'alerts:' + old_uid,
                 'plan:' + old_uid, 'tfa:' + old_uid, 'tfa_pending:' + old_uid, 'credits:' + old_uid,
                 'credits_log:' + old_uid, 'user_apikeys:' + old_uid])
    redis(*cmds)
    try:
        send_verification(new_uid, updated)
    except Exception:
        pass
    return new_uid, updated


def get_watchlist(uid):
    raw = redis(['GET', 'watchlist:' + uid])[0]
    if not raw:
        return []
    try:
        return alerts_engine.normalize_symbols(json.loads(raw))
    except Exception:
        return []


def set_watchlist(uid, symbols):
    clean = alerts_engine.normalize_symbols(symbols)
    redis(['SET', 'watchlist:' + uid, json.dumps(clean)])
    return clean


def get_alerts(uid):
    raw = redis(['GET', 'alerts:' + uid])[0]
    if not raw:
        return {'emailDigest': False, 'rules': [], 'lastSentDate': ''}
    try:
        data = json.loads(raw)
        return {
            'emailDigest': bool(data.get('emailDigest')),
            'rules': list(data.get('rules') or [])[:alerts_engine.MAX_RULES],
            'lastSentDate': str(data.get('lastSentDate') or ''),
        }
    except Exception:
        return {'emailDigest': False, 'rules': [], 'lastSentDate': ''}


def set_alerts(uid, data):
    payload = {
        'emailDigest': bool(data.get('emailDigest')),
        'rules': list(data.get('rules') or [])[:alerts_engine.MAX_RULES],
        'lastSentDate': str(data.get('lastSentDate') or ''),
    }
    cmds = [['SET', 'alerts:' + uid, json.dumps(payload)]]
    cmds.append(['SADD' if payload['emailDigest'] else 'SREM', 'alert_subscribers', uid])
    redis(*cmds)
    return payload


def delete_user_data(uid):
    import api_keys
    api_keys.revoke_all_keys(uid)
    hashes = list(redis(['SMEMBERS', 'sessions:' + uid])[0] or [])
    sess_keys = [k for h in hashes for k in ('sess:' + h, 'sessmeta:' + h)]
    redis(['DEL', 'user:' + uid, 'sessions:' + uid, 'watchlist:' + uid, 'alerts:' + uid, 'plan:' + uid,
           'tfa:' + uid, 'tfa_pending:' + uid, 'credits:' + uid, 'credits_log:' + uid, *sess_keys],
          ['SREM', 'alert_subscribers', uid])


def send_verification(uid, user):
    """Email a 24-hour confirmation link; returns False while email delivery is not configured."""
    if not contact_ready():
        return False
    link = secrets.token_urlsafe(32)
    redis(['SET', 'verify:' + digest(link), uid, 'EX', 86400])
    send_mail(user['email'], 'Confirm your Artha email', f"Welcome to Artha, {user.get('name') or 'there'}.\n\nConfirm this is your email address within 24 hours:\n{site_url()}/account/verify?token={link}\n\nIf you did not create an Artha account, ignore this email.")
    return True


def verify_email(token):
    uid = token and redis(['GETDEL', 'verify:' + digest(token)])[0]
    user = uid and get_user(uid)
    if not user:
        return False
    redis(['SET', 'user:' + uid, json.dumps({**user, 'verified': True}), 'XX'])
    return True


def valid_password(password):
    return isinstance(password, str) and 10 <= len(password) <= 128


def field(id, label, type='text', autocomplete='', extra='', aside=''):
    reveal = f'<button type="button" class="field__reveal" data-reveal-password aria-controls="{id}" aria-pressed="false">Show</button>' if type == 'password' else ''
    return f'''<div class="field"><div class="field__label"><label for="{id}">{label}</label>{aside}</div><div class="field__control"><input id="{id}" name="{id.split('-')[-1]}" type="{type}" autocomplete="{autocomplete}" required aria-describedby="{id}-help" {extra}>{reveal}</div><p class="field__help" id="{id}-help"></p></div>'''


PASSWORD_RULE = 'minlength="10" maxlength="128"'


def auth_shell(title, lede, body, switch):
    recovery = (
        '<p class="auth-aside__meta">Lost access? <a href="/account/reset">Request a recovery link</a> to reset your password.</p>'
        if accounts_ready() and contact_ready()
        else '<p class="auth-aside__meta">Email recovery is currently offline. All published research remains open without sign-in. <a href="/companies">Browse company research</a>.</p>'
    )
    return f'''<div class="account-workspace"><section class="auth__panel" aria-labelledby="auth-title"><h1 id="auth-title">{title}</h1><p class="auth__lede">{lede}</p><noscript><p class="auth__notice">JavaScript is required to authenticate your session.</p></noscript><p class="form-status" id="account-status" role="status" aria-live="polite"></p>{body}<p class="auth__switch">{switch}</p></section>
<aside class="auth-aside" aria-label="Artha account overview"><div class="auth-brand"><span class="brand-pip" aria-hidden="true"></span><span>Artha</span><span class="auth-brand__tag">Research Workspace</span></div><h2 class="auth-aside__headline">Primary-filing Indian equity research, synchronized across your desk.</h2><ul class="auth-features"><li><strong>Cross-device Watchlist Sync</strong><span>Keep tracked NSE companies synchronized across desktop and mobile sessions.</span></li><li><strong>Price &amp; Fair-Value Buy Zone Alerts</strong><span>Monitor custom price triggers and Artha Fair Value upside thresholds automatically.</span></li><li><strong>Post-Close 3:45 PM IST Filing Digests</strong><span>Receive concise end-of-day summaries of corporate filings and exchange updates.</span></li></ul><div class="auth-aside__foot">{recovery}<p class="auth-aside__meta">Support: <a href="mailto:{SUPPORT_EMAIL}">{SUPPORT_EMAIL}</a></p><p class="auth__legal">Credentials use salted scrypt hashing and HTTP-only session cookies. No public profiles. <a href="/privacy">Privacy policy</a>.</p></div></aside></div>'''


def unavailable():
    return '<p class="auth__notice">Account sign-in is temporarily unavailable while authentication services are configured. All published company research remains open to read without an account.</p>'


def google_block():
    return '<div id="google-signin" class="auth__google"></div><p class="auth__or"><span>or continue with email</span></p>' if auth_ready() else ''


def signin_form():
    if not accounts_ready():
        return unavailable()
    forgot = '<a href="/account/reset">Forgot password?</a>' if contact_ready() else ''
    return google_block() + '<form method="post" class="auth__form" data-route="signin" novalidate>' + field('signin-email', 'Email address', 'email', 'email', 'maxlength="254" autofocus') + field(
        'signin-password', 'Password', 'password', 'current-password', 'maxlength="128"', forgot) + '<button class="btn btn--primary btn--block" type="submit">Sign in</button></form>'


def register_form():
    if not accounts_ready():
        return unavailable()
    return google_block() + '<form method="post" class="auth__form" data-route="register" novalidate>' + field('register-name', 'Full name', 'text', 'name', 'maxlength="100" autofocus') + field(
        'register-email', 'Email address', 'email', 'email', 'maxlength="254"') + field('register-password', 'Password', 'password', 'new-password', PASSWORD_RULE) + '<p class="field__note">Minimum 10 characters. A passphrase is recommended.</p><button class="btn btn--primary btn--block" type="submit">Create account</button></form>'


def dashboard(uid, user, active_token=''):
    import api_keys
    plan = api_keys.get_plan(uid)
    name = escape(user.get('name') or 'Not given')
    nickname = escape(user.get('nickname') or '')
    email = escape(user.get('email', ''))
    avatar = user.get('avatar') or ''
    google, verified = uid.startswith('g:'), user.get('verified', False)
    created = escape(user.get('created', ''))
    initials = escape(''.join(p[0].upper() for p in (user.get('name') or email or 'A').split()[:2]) or 'A')
    avatar_html = (f'<img src="{escape(avatar, quote=True)}" alt="" class="ah-avatar__img">'
                   if valid_avatar(avatar) and avatar else f'<span class="ah-avatar__init">{initials}</span>')

    def ico(d):
        return f'<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="{d}"/></svg>'

    confirm_email = '' if verified else (
        '<form method="post" class="account__confirm" data-route="verify" data-done="Confirmation email sent. Check your inbox." novalidate><p>Confirm your email so you can always recover this account.</p><button class="btn" type="submit">Send confirmation email</button><p class="form-status" role="status" aria-live="polite"></p></form>'
        if contact_ready() else '<p class="account__confirm">Email confirmation is being set up. We will ask you to confirm once it is ready.</p>')

    email_change = '' if google else f'''<div class="ah-divider"></div>
<h3 class="ah-subhead">Change email address</h3>
<form method="post" class="auth__form ah-form" id="ah-email-form" novalidate>
{field('email-new', 'New email address', 'email', 'email', 'maxlength="254"')}
{field('email-password', 'Current password', 'password', 'current-password', 'maxlength="128"')}
<button class="btn" type="submit">Update email</button>
<p class="form-status" role="status" aria-live="polite"></p></form>'''

    password_block = (
        '<p class="ah-note">Signed in with Google. Password login is managed in your Google Account.</p>'
        if google else
        f'''<form method="post" class="auth__form ah-form" data-route="password" data-done="Password changed. Other devices are signed out." novalidate>
{field('password-current', 'Current password', 'password', 'current-password', 'maxlength="128"')}
{field('password-new', 'New password', 'password', 'new-password', PASSWORD_RULE)}
<button class="btn" type="submit">Change password</button>
<p class="form-status" role="status" aria-live="polite"></p></form>'''
    )
    confirm_del = '' if google else field('delete-password', 'Password', 'password', 'current-password', 'maxlength="128"')
    nav_items = (
        ('profile', 'Profile', 'M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2M12 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8z'),
        ('security', 'Security & 2FA', 'M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z'),
        ('devices', 'Devices', 'M4 5h16a1 1 0 0 1 1 1v10a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1zM8 21h8M12 17v4'),
        ('api-keys', 'API Keys', 'M21 2l-2 2m-7.61 7.61a5.5 5.5 0 1 1-7.778 7.778 5.5 5.5 0 0 1 7.777-7.777zm0 0L15.5 7.5m0 0l3 3L22 7l-3-3m-3.5 3.5L19 4'),
        ('usage', 'Usage', 'M18 20V10M12 20V4M6 20v-6'),
        ('billing', 'Billing & Credits', 'M2 7h20v11a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V7zm0 4h20M6 15h4'),
        ('connectors', 'Connectors', 'M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71'),
        ('danger', 'Delete Account', 'M3 6h18M8 6V4h8v2m-9 0v14a2 2 0 0 0 2 2h6a2 2 0 0 0 2-2V6'),
    )
    nav_html = ''.join(
        f'<button type="button" class="ah-nav__item{" ah-nav__item--danger" if k == "danger" else ""}" data-ah-tab="{k}" aria-selected="{"true" if k == "profile" else "false"}">{ico(d)}<span>{label}</span></button>'
        for k, label, d in nav_items
    )
    handle_line = f'@{nickname} · ' if nickname else ''
    return f'''<div class="account-hub" id="account-hub" data-google="{int(google)}">
<aside class="ah-sidebar" aria-label="Account navigation">
  <div class="ah-user">
    <div class="ah-avatar" id="ah-sidebar-avatar">{avatar_html}</div>
    <div class="ah-user__meta">
      <strong id="ah-sidebar-name">{name}</strong>
      <span id="ah-sidebar-sub">{handle_line}{email}</span>
    </div>
  </div>
  <nav class="ah-nav" role="tablist" aria-orientation="vertical">{nav_html}</nav>
  <button id="logout" class="btn ah-signout" type="button">Sign out</button>
</aside>

<div class="ah-stage">
  <section class="ah-pane" data-ah-pane="profile" aria-labelledby="ah-t-profile">
    <div class="ah-pane__head"><h1 id="ah-t-profile">Profile</h1></div>
    <div class="ah-card">
      <div class="ah-photo-row">
        <div class="ah-avatar ah-avatar--lg" id="ah-photo-preview">{avatar_html}</div>
        <div class="ah-photo-actions">
          <label class="btn" for="ah-avatar-input">Upload photo</label>
          <input id="ah-avatar-input" type="file" accept="image/png,image/jpeg,image/webp" hidden>
          <button type="button" class="btn" id="ah-avatar-remove">Remove</button>
          <span class="ah-hint">PNG, JPG or WebP · 128×128</span>
        </div>
      </div>
      <form method="post" class="auth__form ah-form" id="ah-profile-form" novalidate>
        {field('profile-name', 'Display name', 'text', 'name', f'maxlength="100" value="{name}"')}
        <div class="field"><div class="field__label"><label for="profile-nickname">Nickname</label></div><div class="field__control"><input id="profile-nickname" name="nickname" type="text" maxlength="30" pattern="[A-Za-z0-9_.-]*" placeholder="optional_handle" value="{nickname}"></div><p class="field__help" id="profile-nickname-help"></p></div>
        <button class="btn btn--primary" type="submit">Save profile</button>
        <p class="form-status" role="status" aria-live="polite"></p>
      </form>
    </div>
    <div class="ah-card">
      <dl class="account__facts">
        <dt>Email</dt><dd id="ah-email-val">{email} <span class="chip chip--{'ok' if verified else 'pending'}">{'Confirmed' if verified else 'Not confirmed'}</span></dd>
        <dt>Sign-in method</dt><dd>{'Google' if google else 'Email and password'}</dd>
        <dt>Member since</dt><dd class="measured">{created}</dd>
        <dt>Plan</dt><dd>{escape(plan['name'])} · {plan['api_daily_limit']:,} req/day</dd>
      </dl>
      {confirm_email}
      {email_change}
    </div>
  </section>

  <section class="ah-pane" data-ah-pane="security" hidden aria-labelledby="ah-t-security">
    <div class="ah-pane__head"><h2 id="ah-t-security">Security &amp; 2FA</h2></div>
    <div class="ah-card">
      <h3 class="ah-subhead">Password</h3>
      {password_block}
    </div>
    <div class="ah-card" id="ah-2fa-box">
      <div class="ah-row-between">
        <h3 class="ah-subhead">Two-factor authentication (TOTP)</h3>
        <span class="chip" id="ah-2fa-badge">Off</span>
      </div>
      <div id="ah-2fa-body"></div>
      <p class="form-status" id="ah-2fa-status" role="status" aria-live="polite"></p>
    </div>
  </section>

  <section class="ah-pane" data-ah-pane="devices" hidden aria-labelledby="ah-t-devices">
    <div class="ah-pane__head">
      <h2 id="ah-t-devices">Devices &amp; sessions</h2>
      <div class="ah-actions">
        <button type="button" class="btn" id="ah-revoke-others">Sign out other devices</button>
        <form method="post" data-route="logout" data-everywhere novalidate><button class="btn btn--danger" type="submit">Sign out everywhere</button><p class="form-status" role="status" aria-live="polite"></p></form>
      </div>
    </div>
    <div class="ah-card">
      <div id="ah-devices-list" class="ah-list"></div>
      <p class="form-status" id="ah-devices-status" role="status" aria-live="polite"></p>
    </div>
  </section>

  <section class="ah-pane" data-ah-pane="api-keys" hidden aria-labelledby="ah-t-keys">
    <div class="ah-pane__head">
      <h2 id="ah-t-keys">Developer API Keys</h2>
      <a class="btn" href="/api-docs">API documentation</a>
    </div>
    <div class="ah-card" id="ah-keys-box">
      <div class="ah-row-between"><span class="ah-metric-inline" id="ah-keys-plan">{escape(plan['name'])} · {plan['api_daily_limit']:,} req/day</span><span class="ah-muted" id="ah-keys-slots"></span></div>
      <form class="ah-inline-form" id="ah-key-create">
        <input name="label" type="text" maxlength="40" placeholder="Key label (e.g. Portfolio script)" aria-label="API key label">
        <button class="btn btn--primary" type="submit">Create key</button>
      </form>
      <div class="ah-secret-reveal" id="ah-key-reveal" hidden>
        <code id="ah-key-val"></code>
        <button type="button" class="btn" id="ah-key-copy">Copy</button>
      </div>
      <div class="table-wrap"><table class="ah-table"><thead><tr><th>Label</th><th>Prefix</th><th>Created</th><th id="ah-keys-usage-h">Used Today</th><th></th></tr></thead><tbody id="ah-keys-tbody"></tbody></table></div>
      <p class="form-status" id="ah-keys-status" role="status" aria-live="polite"></p>
    </div>
  </section>

  <section class="ah-pane" data-ah-pane="usage" hidden aria-labelledby="ah-t-usage">
    <div class="ah-pane__head"><h2 id="ah-t-usage">Usage</h2></div>
    <div class="ah-metrics" id="ah-usage-metrics"></div>
    <div class="ah-card">
      <h3 class="ah-subhead">Last 7 days (UTC)</h3>
      <div class="ah-bars" id="ah-usage-bars"></div>
    </div>
  </section>

  <section class="ah-pane" data-ah-pane="billing" hidden aria-labelledby="ah-t-billing">
    <div class="ah-pane__head">
      <h2 id="ah-t-billing">Billing &amp; Credits</h2>
      <a class="btn" href="/pricing">Full plan comparison</a>
    </div>
    <div class="ah-card">
      <div class="ah-row-between">
        <h3 class="ah-subhead">Subscription plan</h3>
        <span class="chip chip--ok" id="ah-plan-chip">{escape(plan['name'])}</span>
      </div>
      <div class="ah-plan-grid" id="ah-plan-grid"></div>
      <p class="form-status" id="ah-billing-status" role="status" aria-live="polite"></p>
    </div>
    <div class="ah-card">
      <div class="ah-row-between">
        <h3 class="ah-subhead">Overage credits</h3>
        <strong class="measured" id="ah-credit-balance">0 credits</strong>
      </div>
      <p class="ah-note">1 credit = 1 extra API request automatically used when your daily plan limit is reached.</p>
      <div class="ah-pack-grid" id="ah-pack-grid"></div>
      <div id="ah-credit-ledger"></div>
    </div>
  </section>

  <section class="ah-pane" data-ah-pane="connectors" hidden aria-labelledby="ah-t-connectors">
    <div class="ah-pane__head"><h2 id="ah-t-connectors">Connectors</h2></div>
    <div class="ah-conn-grid" id="ah-conn-grid"></div>
  </section>

  <section class="ah-pane" data-ah-pane="danger" hidden aria-labelledby="ah-t-danger">
    <div class="ah-pane__head"><h2 id="ah-t-danger" class="ah-danger-text">Delete Account</h2></div>
    <div class="ah-card ah-card--danger">
      <p class="ah-note">Permanently erases your profile, sessions, API keys, credits, watchlist, and alerts. Cannot be undone.</p>
      <form method="post" class="auth__form ah-form" data-route="delete" novalidate>
        {field('delete-confirm', 'Type your email to confirm', 'email', 'off', 'maxlength="254"')}
        {confirm_del}
        <div class="field" id="ah-delete-2fa-wrap" hidden><div class="field__label"><label for="delete-code">2FA code</label></div><div class="field__control"><input id="delete-code" name="code" type="text" inputmode="numeric" autocomplete="one-time-code" maxlength="12" placeholder="6-digit or recovery code"></div><p class="field__help" id="delete-code-help"></p></div>
        <button class="btn btn--danger" type="submit">Delete account permanently</button>
        <p class="form-status" role="status" aria-live="polite"></p>
      </form>
    </div>
  </section>
</div>
</div>
<script type="module" src="/account-hub.js?v=1"></script>'''


def account_page(view='', user=None, token=''):
    """view is '' (sign in), 'new' (create account) or 'reset'; user is (uid, user) from session_user."""
    back = '<a href="/account">Back to sign in</a>'
    if view == 'verify':
        try:
            done = accounts_ready() and verify_email(token)
        except Exception:
            done = False
        body = auth_shell('Email confirmed', 'Your email address is verified and recovery is active.', '', '<a href="/account">Return to account</a>') if done else auth_shell(
            'Link expired', 'This verification link is no longer valid. Sign in to request a fresh link.', '', '<a href="/account">Return to account</a>')
        return simple('Confirm email | Artha', 'Confirm your Artha email address.', '/account/verify', body, True, 'workspace-account')
    if view == 'reset':
        if not (accounts_ready() and contact_ready()):
            body = auth_shell('Password reset unavailable', 'Email-based password recovery is currently offline. Contact support if you need help accessing your account.', '', back)
        elif token:
            body = auth_shell('Set a new password', 'Saving a new password signs out all other active sessions.', '<form method="post" class="auth__form" data-route="reset" novalidate><input type="hidden" name="token" value="' + escape(token, quote=True) + '">' + field(
                'reset-password', 'New password', 'password', 'new-password', PASSWORD_RULE) + '<button class="btn btn--primary btn--block" type="submit">Update password</button></form>', back)
        else:
            body = auth_shell('Reset password', 'Enter your account email to receive a 30-minute recovery link.', '<form method="post" class="auth__form" data-route="forgot" data-done="If an account matches that email address, a recovery link has been sent." novalidate>' + field(
                'forgot-email', 'Email address', 'email', 'email', 'maxlength="254" autofocus') + '<button class="btn btn--primary btn--block" type="submit">Send recovery link</button></form>', back)
        return simple('Reset password | Artha', 'Reset your Artha account password.', '/account/reset', body, True, 'workspace-account')
    if user:
        return simple('Account settings | Artha', 'Manage your Artha account settings.', '/account', dashboard(*user), True, 'workspace-account')
    if view == 'new':
        body = auth_shell('Create an account', 'Sync your watchlist, price thresholds, and post-close filing digests.', register_form(), 'Already registered? <a href="/account">Sign in</a>')
        return simple('Create account | Artha', 'Create a free Artha account.', '/account/new', body, True, 'workspace-account')
    body = auth_shell('Sign in to Artha', 'Access your synced watchlist, alerts, and filing digests.', signin_form(), 'New to Artha? <a href="/account/new">Create an account</a>')
    return simple('Sign in | Artha', 'Sign in to your Artha account.', '/account', body, True, 'workspace-account')


def contact_page():
    body = '<div class="ac-card" style="max-width:680px;margin:12px auto"><h1>Contact Artha</h1><p>Send feedback, report a data issue, or ask about your privacy. Please do not include passwords or sensitive financial information.</p>'
    if contact_ready():
        body += '''<form id="contact-form"><label>Your name<input name="name" required maxlength="100" autocomplete="name"></label><label>Email address<input name="email" type="email" required maxlength="254" autocomplete="email"></label><label>Message<textarea name="message" required minlength="10" maxlength="5000" rows="7"></textarea></label><label class="honeypot" aria-hidden="true">Leave blank<input name="website" tabindex="-1" autocomplete="off"></label><p>We use your details to respond. Read our <a href="/privacy">privacy policy</a>.</p><button class="btn btn--primary" type="submit">Send message</button><p id="contact-status" role="status" aria-live="polite"></p></form>'''
    else:
        body += '<p>The contact form is currently unavailable. Please email us instead.</p>'
    body += f'<p>You can contact support directly at <a href="mailto:{SUPPORT_EMAIL}">{SUPPORT_EMAIL}</a>. Do not send passwords or sensitive financial information.</p></div>'
    return simple('Contact Artha | Feedback and Support', 'Contact Artha about company research, data corrections, account support or privacy.', '/contact', body)


def api_docs_page():
    from api_keys import DAILY_API_LIMIT, DAILY_EXPORT_LIMIT, MAX_KEYS_PER_USER

    endpoints = (
        ('health', 'Check API status, version and access.'),
        ('sectors', 'List sectors, company counts and subtypes.'),
        ('indices', 'List index symbols and available history.'),
        ('indices/{symbol}', 'Weekly index prices. Use start, end, limit and offset.'),
        ('companies', 'Search by q, sector, subtype or has_research (true or false). Page with limit and offset.'),
        ('companies/{symbol}', 'Look up a company, its sector and research coverage.'),
        ('companies/{symbol}/fundamentals', 'Financial statements, annual figures, ratios and metrics.'),
        ('companies/{symbol}/shareholding', 'Official NSE XBRL shareholding, named major holders and pledges.'),
        ('companies/{symbol}/reports', 'Brokerage reports from the last 100 days and analyst consensus. Use limit and offset.'),
        ('companies/{symbol}/valuation', 'Archetype model, five-year valuation bands and guardrails.'),
        ('companies/{symbol}/prices', 'Daily prices and volume. Use start and end (YYYY-MM-DD), limit and offset.'),
        ('companies/{symbol}/news', 'News and filings, newest first. Use limit and offset.'),
        ('companies/{symbol}/research', 'Full company research snapshot.'),
        ('companies/{symbol}/export.xlsx', 'Download a formatted 7-sheet Excel workbook.'),
        ('ipos', 'List open, upcoming, closed and listed Indian IPOs.'),
        ('screener', 'Combine filters such as sector, min_roe and max_pe. Order with sort and dir (asc or desc). Page with limit and offset.'),
    )
    rows = ''.join(f'<tr><td><code>GET /api/v1/{path}</code></td><td>{description}</td></tr>' for path, description in endpoints)
    base = escape(site_url()) + '/api/v1'
    opts = ''.join(f'<option value="{escape(opt, quote=True)}">{escape(opt)}</option>' for opt in BETA_USECASES)
    form_html = (
        f'''<form method="post" class="auth__form beta-form" data-route="beta" data-done="You are on the Artha API &amp; MCP Beta waitlist. We will reach out with early access details." novalidate>
{field('beta-name', 'Full name', 'text', 'name', 'maxlength="100"')}
{field('beta-email', 'Email address', 'email', 'email', 'maxlength="254"')}
<div class="field"><div class="field__label"><label for="beta-org">Role or organization (optional)</label></div><div class="field__control"><input id="beta-org" name="org" type="text" autocomplete="organization" maxlength="120" aria-describedby="beta-org-help"></div><p class="field__help" id="beta-org-help"></p></div>
<div class="field"><div class="field__label"><label for="beta-usecase">Primary interest</label></div><div class="field__control"><select id="beta-usecase" name="usecase">{opts}</select></div></div>
<div class="field"><div class="field__label"><label for="beta-notes">What are you building or reviewing? (optional)</label></div><div class="field__control"><textarea id="beta-notes" name="notes" rows="3" maxlength="1000" placeholder="e.g. Excel DCF templates, MCP tools for Claude/Gemini, research feedback..."></textarea></div></div>
<label class="honeypot" aria-hidden="true">Leave blank<input id="beta-website" name="website" tabindex="-1" autocomplete="off" aria-describedby="beta-website-help"></label><span id="beta-website-help" hidden></span>
<button class="btn btn--primary btn--block" type="submit">Request Beta Access</button>
<p class="form-status" role="status" aria-live="polite"></p>
</form>'''
        if accounts_ready()
        else '<p class="auth__notice">Waitlist signup is temporarily offline while storage is configured. Please write directly below.</p>'
    )
    fb_icon = '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/></svg>'
    body = f'''<section class="api-hero">
<div>
<h1>Artha REST API v1</h1>
<div class="api-meta-pills">
<span class="api-pill">{DAILY_API_LIMIT} req/day free</span>
<span class="api-pill">{MAX_KEYS_PER_USER} keys/account</span>
<span class="api-pill">{DAILY_EXPORT_LIMIT} .xlsx exports/day</span>
<span class="api-pill">CORS on /api/v1/*</span>
</div>
<div class="api-actions">
<a class="btn btn--primary" href="#api-key-manager">Generate API key</a>
<button type="button" class="btn btn--ghost" data-open-feedback data-topic="API / Developer Docs">Send API feedback {fb_icon}</button>
<noscript><a class="btn btn--ghost" href="/feedback?topic=API+%2F+Developer+Docs">Send API feedback</a></noscript>
</div>
</div>
<div class="api-console">
<div class="code-block"><div class="code-head"><span>curl</span><button type="button" class="btn btn--quiet" data-copy-target="api-curl">Copy</button></div>
<pre tabindex="0"><code id="api-curl">curl -H "Authorization: Bearer $ARTHA_API_KEY" \\
  "{base}/companies/HDFCBANK/fundamentals"</code></pre></div>
<div class="code-block"><div class="code-head"><span>Python · requests</span><button type="button" class="btn btn--quiet" data-copy-target="api-python">Copy</button></div>
<pre tabindex="0"><code id="api-python">import os
import requests

response = requests.get(
    "{base}/screener",
    headers={{"Authorization": "Bearer " + os.environ["ARTHA_API_KEY"]}},
    params={{"min_roe": 15, "sort": "roe", "dir": "desc", "limit": 10}},
    timeout=30,
)
response.raise_for_status()
print(response.json()["data"])</code></pre></div>
</div>
</section>

<section class="ac-card api-key-box" id="api-key-manager" data-max-keys="{MAX_KEYS_PER_USER}">
<div class="api-key-top">
<h2>API keys</h2>
</div>
<noscript><p class="auth__notice">Enable JavaScript to create and manage keys.</p></noscript>
<p id="api-key-status" class="ac-muted" role="status">Checking account access…</p>
<div id="api-key-login" class="api-actions" hidden><a class="btn btn--primary" href="/account">Sign in</a><a class="btn" href="/account/new">Create free account</a></div>
<fieldset id="api-key-controls" hidden>
<form class="api-key-create" method="post">
<label class="field">Key label<input name="label" required maxlength="40" placeholder="Research notebook" autocomplete="off"></label>
<button class="btn btn--primary" type="submit">Generate API Key</button>
</form>
<div class="api-reveal" id="api-key-reveal" role="status" hidden>
<strong>Save this key now — it is hashed at rest and will not be shown again.</strong>
<div class="api-actions"><code id="api-key-value"></code><button class="btn btn--quiet" type="button" data-copy-target="api-key-value">Copy</button></div>
</div>
<p><strong>Active keys</strong> · <span id="api-key-slots" class="mono"></span></p>
<div class="table-wrap" tabindex="0" role="region" aria-label="Active API keys"><table class="api-table">
<thead><tr><th>Label</th><th>Prefix</th><th>Created</th><th id="api-key-usage">Used Today / {DAILY_API_LIMIT}</th><th>Action</th></tr></thead>
<tbody></tbody></table></div>
</fieldset></section>

<section class="ac-section">
<div class="ac-section-head">
<h2>Endpoint reference</h2>
<span class="ac-muted">Replace <code>{{symbol}}</code> with a URL-encoded NSE ticker · paginate with <code>limit</code> (1–500) &amp; <code>meta.next_offset</code></span>
</div>
<div class="table-wrap" tabindex="0" role="region" aria-label="REST endpoints"><table class="api-table">
<thead><tr><th>Endpoint</th><th>Data and query parameters</th></tr></thead><tbody>{rows}</tbody></table></div>
</section>

<section class="api-lower-grid">
<div class="ac-card">
<h2>Authentication &amp; rate limits</h2>
<ul class="api-spec-list">
<li><strong>Authorization header</strong>Send <code>Authorization: Bearer artha_...</code> with each request. Store keys only in <code>ARTHA_API_KEY</code> environment variables, never client code.</li>
<li><strong>Daily quota headers</strong>Inspect <code>X-RateLimit-Limit</code> and <code>X-RateLimit-Remaining</code> on responses. When HTTP <code>429</code> occurs, wait until <code>X-RateLimit-Reset</code> (midnight UTC Unix timestamp).</li>
<li><strong>Browser Excel export</strong>Signed-in web sessions may also download up to {DAILY_EXPORT_LIMIT} formatted 7-sheet workbooks/day directly from company pages.</li>
</ul>
<div class="table-wrap" tabindex="0" role="region" aria-label="HTTP status codes" style="margin-top:12px"><table class="api-table">
<thead><tr><th>HTTP Status</th><th>Error Code &amp; Recovery</th></tr></thead>
<tbody>
<tr><td><code>400</code></td><td>Invalid query parameter or malformed filter bounds.</td></tr>
<tr><td><code>401</code></td><td>Missing or invalid <code>Authorization: Bearer</code> token.</td></tr>
<tr><td><code>403</code></td><td>Endpoint requires an active plan or admin key scope.</td></tr>
<tr><td><code>404</code></td><td>Unknown NSE symbol or missing resource path.</td></tr>
<tr><td><code>429</code></td><td>Daily quota exceeded; retry after <code>X-RateLimit-Reset</code>.</td></tr>
</tbody></table></div>
<p class="beta-foot">Questions or institutional requests? Email <a href="mailto:{SUPPORT_EMAIL}">{SUPPORT_EMAIL}</a> or use <a href="/contact">contact support</a>.</p>
</div>
<div class="ac-card" id="beta-waitlist">
<h2>Artha API &amp; MCP (Beta)</h2>
{form_html}
</div>
</section>'''
    return simple('Artha REST API v1 | API keys and documentation',
                  'Generate API keys and query NSE company fundamentals, ownership, prices, valuations and Excel exports.',
                  '/api-docs', body, page='artha-chrome api-docs')


def pricing_page():
    from api_keys import PLANS

    free, pro, builder = plans = (PLANS['free'], PLANS['pro'], PLANS['builder'])

    def icon(path, size=16):
        return (f'<svg width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
                f'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
                f'<path d="{path}"/></svg>')

    def mark(enabled):
        if enabled:
            return f'<span class="pr-check" role="img" aria-label="Included">{icon("M5 12l4 4L19 6")}</span>'
        return '<span class="pr-dash" role="img" aria-label="Not included">—</span>'

    def bar(plan, key):
        ratio = plan[key] / max(p[key] for p in plans)
        return f'<span class="pr-bar" aria-hidden="true"><i style="--p:{ratio:.2%}"></i></span>'

    tiers = (
        (free, 'Create free account', '/account/new', 'M3 12 12 4l9 8-9 8z'),
        (pro, 'Request Pro access', '/api-docs#beta-waitlist', 'M3 8l9-5 9 5-9 5zM3 12l9 5 9-5M3 16l9 5 9-5'),
        (builder, 'Request Ultra access', '/api-docs#beta-waitlist', 'M7 7l-5 5 5 5m10-10 5 5-5 5M14 4l-4 16'),
    )
    cols = []
    for p, cta, href, symbol in tiers:
        featured = p is pro
        cls = 'pr-tier pr-tier--featured' if featured else 'pr-tier'
        btn_cls = 'btn btn--primary btn--block' if featured else 'btn btn--block'
        unit = '<span class="pr-unit">/mo</span>' if p['price_inr_monthly'] else ''
        badge = ''
        if featured:
            api = pro['api_daily_limit'] / free['api_daily_limit']
            excel = pro['export_daily_limit'] / free['export_daily_limit']
            badge = f'<span class="pr-scale" title="Compared with Free">{api:g}× API · {excel:g}× Excel</span>'
        items = (
            (True, f"<strong>{p['api_daily_limit']:,}</strong> REST API req/day{bar(p, 'api_daily_limit')}"),
            (True, f"<strong>{p['export_daily_limit']:,}</strong> Excel .xlsx exports/day{bar(p, 'export_daily_limit')}"),
            (True, f"<strong>{p['max_keys']}</strong> API keys{bar(p, 'max_keys')}"),
            (True, 'Stock screener, watchlists &amp; alerts'),
            (p is not free, 'Expanded API &amp; Excel quotas'),
            (p['mcp_access'], 'MCP server access'),
        )
        checks = ''.join(
            f'<li{"" if on else " class=\"is-off\""}>{mark(on)}<span class="pr-item">{text}</span></li>'
            for on, text in items
        )
        cols.append(f'''<article class="{cls}">
<div class="pr-tier-head"><h2>{icon(symbol, 18)}{escape(p['name'])}</h2>{badge}</div>
<p class="pr-price">₹{p['price_inr_monthly']:,}{unit}</p>
<a class="{btn_cls}" href="{escape(href, quote=True)}">{escape(cta)}{icon('M4 12h16m-6-6 6 6-6 6')}</a>
<ul class="pr-checks">{checks}</ul>
</article>''')

    body = f'''<section class="pr-hero">
<div><h1>Pricing</h1></div>
<svg class="pr-hero-art" viewBox="0 0 660 220" fill="none" aria-hidden="true">
<defs>
<linearGradient id="pr-metal" x1="0" y1="0" x2="1" y2=".12">
<stop stop-color="currentColor" stop-opacity="0"/>
<stop offset=".18" stop-color="currentColor" stop-opacity=".42"/>
<stop offset=".26" stop-color="currentColor"/>
<stop offset=".34" stop-color="currentColor" stop-opacity=".18"/>
<stop offset=".42" stop-color="currentColor" stop-opacity=".65"/>
<stop offset=".49" stop-color="currentColor" stop-opacity=".08"/>
<stop offset=".59" stop-color="currentColor" stop-opacity=".35"/>
<stop offset=".68" stop-color="currentColor"/>
<stop offset=".78" stop-color="currentColor" stop-opacity=".24"/>
<stop offset=".86" stop-color="currentColor" stop-opacity=".85"/>
<stop offset="1" stop-color="currentColor" stop-opacity="0"/>
</linearGradient>
<pattern id="pr-grid" width="40" height="40" patternUnits="userSpaceOnUse">
<path d="M40 0H0V40" stroke="currentColor" stroke-opacity=".15"/>
</pattern>
<path id="pr-curve" d="M0 182C94 182 125 69 203 100S291 188 370 131 457 27 524 59 598 73 660 13"/>
</defs>
<rect x="40" y="20" width="580" height="180" fill="url(#pr-grid)"/>
<g stroke="currentColor">
<ellipse cx="337" cy="111" rx="265" ry="69" transform="rotate(-13 337 111)" opacity=".24"/>
<ellipse cx="337" cy="111" rx="291" ry="54" transform="rotate(-13 337 111)" opacity=".35" stroke-dasharray="2 5"/>
<path d="M80 75v10m-5-5h10m70 80h10m-5-5v10m155-85h10m-5-5v10m155 80h10m-5-5v10m75-40h10m-5-5v10" opacity=".54"/>
</g>
<path fill="url(#pr-metal)" d="M0 182C94 182 125 69 203 100S291 188 370 131 457 27 524 59 598 73 660 13
C587 161 521 39 449 131S335 201 260 134 91 215 0 182Z"/>
<g stroke="url(#pr-metal)">
<path d="M0 182C120 211 161 74 239 121S341 213 423 132 566 157 660 13"/>
<path d="M0 182C99 198 144 71 221 110S319 202 396 131 540 130 660 13"/>
<path d="M0 182C91 215 185 67 260 134S377 223 449 131 587 161 660 13"/>
<path d="M0 168C95 168 122 50 207 85S285 169 366 115 452 9 526 42 596 57 660 13"/>
</g>
<g stroke="var(--ac-good)">
<path d="M203 100v100m167-69v69M524 59v141" stroke-dasharray="2 4" opacity=".48"/>
<path d="M406 28v52m14-67v55m14-43v42m14-58v38M90 119v50m14-63v41m14-60v48" opacity=".85"/>
<path d="M406 41v26m14-42v25m14-12v17m14-39v17M90 133v22m14-39v19m14-36v23" stroke-width="6"/>
<use href="#pr-curve" stroke-width="2"/>
<use class="pr-trace" href="#pr-curve" stroke="var(--ac-ink)" stroke-width="2.5" stroke-dasharray="52 800"/>
<g fill="var(--ac-bg)" stroke-width="2.5">
<circle cx="203" cy="100" r="5"/><circle cx="370" cy="131" r="5"/><circle cx="524" cy="59" r="5"/>
</g>
<circle class="pr-node" cx="203" cy="100" r="10"/>
<circle class="pr-node" cx="370" cy="131" r="10"/>
<circle class="pr-node" cx="524" cy="59" r="10"/>
</g>
</svg>
</section>
<section class="pr-tiers" aria-label="Plans">{''.join(cols)}</section>'''
    return simple('Pricing | Artha',
                  'Artha Free, Pro and Ultra plans for Indian equity research, Excel exports and NSE REST API access.',
                  '/pricing', body, page='artha-chrome')


def feedback_page():
    opts = ''.join(f'<option value="{escape(t, quote=True)}">{escape(t)}</option>' for t in FEEDBACK_TOPICS)
    pills = ''.join(f'<button type="button" value="{n}" aria-pressed="false">{n}</button>' for n in range(1, 6))
    form_html = (
        f'''<form method="post" class="auth__form beta-form" data-route="feedback" data-done="Thank you! Your feedback has reached the Artha team.">
<input type="hidden" name="page" id="feedback-page" value="">
<div class="field"><div class="field__label"><label for="feedback-topic">Topic</label></div><div class="field__control"><select id="feedback-topic" name="topic">{opts}</select></div></div>
<fieldset class="fb-rating-group"><legend>Rating (optional)</legend>
<input type="hidden" name="rating" id="feedback-rating" value="">
<div class="fb-rating-pills">{pills}</div>
</fieldset>
<div class="field"><div class="field__label"><label for="feedback-message">Your feedback</label></div><div class="field__control"><textarea id="feedback-message" name="message" rows="5" required minlength="10" maxlength="3000" placeholder="What works well, what looks inconsistent, or which API/company metric needs fixing..."></textarea></div></div>
<div class="fb-two-col">
<div class="field"><div class="field__label"><label for="feedback-name">Name (optional)</label></div><div class="field__control"><input id="feedback-name" name="name" type="text" autocomplete="name" maxlength="100" aria-describedby="feedback-name-help"></div><p class="field__help" id="feedback-name-help"></p></div>
<div class="field"><div class="field__label"><label for="feedback-email">Email (optional)</label></div><div class="field__control"><input id="feedback-email" name="email" type="email" autocomplete="email" maxlength="254" aria-describedby="feedback-email-help"></div><p class="field__help" id="feedback-email-help"></p></div>
</div>
<label class="honeypot" aria-hidden="true">Leave blank<input id="feedback-website" name="website" tabindex="-1" autocomplete="off" aria-describedby="feedback-website-help"></label><span id="feedback-website-help" hidden></span>
<button class="btn btn--primary btn--block" type="submit">Send feedback</button>
<p class="form-status" role="status" aria-live="polite"></p>
</form>'''
        if accounts_ready()
        else f'<p class="auth__notice">The feedback form is temporarily offline. Please email <a href="mailto:{SUPPORT_EMAIL}">{SUPPORT_EMAIL}</a>.</p>'
    )
    body = f'''<div class="fb-workspace">
<aside>
<h1>Feedback</h1>
<p class="fb-foot-note">Direct email: <a href="mailto:{SUPPORT_EMAIL}">{SUPPORT_EMAIL}</a>. Never include passwords or sensitive personal information.</p>
</aside>
<section class="ac-card" aria-label="Feedback submission form">
{form_html}
</section>
</div>'''
    return simple('Feedback | Artha Indian Stock Research Engine', 'Share feedback, report data issues, or request features for Artha, the Indian stock research engine.', '/feedback', body, page='artha-chrome feedback-page')


def privacy_page():
    operator = escape(os.environ.get('SITE_OPERATOR', 'Artha'))
    body = f'''<h1>Privacy policy</h1><p>Updated 2 November 2026. This notice explains how {operator} handles information on this website.</p>
<h2>Browsing and hosting</h2><p>Public research can be read without an account. Our hosting provider, Vercel, processes requests and technical information such as IP addresses, browser details and access times to deliver and protect the website.</p>
<h2>Account data</h2><p>If you create an account we store your name, email address, whether you have confirmed it, the date you joined and your password. We email a link to confirm your address; the link works once, for 24 hours. Your password is stored only as a salted scrypt hash; nobody at Artha can read it. Account records are kept in a private database hosted by Upstash, which is never published and has no public profiles. Your details are visible only to you when signed in, and we do not sell or share them. To limit password guessing we briefly keep counts of sign-in attempts per email address and IP address, which expire within an hour.</p>
<h2>Google sign-in</h2><p>If you choose Google sign-in, Google shares your Google account identifier, name and email address with Artha to authenticate you. We do not receive your Google password.</p>
<h2>Sessions</h2><p>A secure, HTTP-only cookie holds a random session key that keeps you signed in for up to seven days. It contains none of your account details. Signing out ends the session on our side as well as in your browser, and you can sign out of every device from your account page.</p>
<h2>Contact messages</h2><p>When the contact form is enabled, we send your name, email address and message through our email provider to the Artha inbox to respond to your request. The same provider sends password reset emails. Messages remain in that inbox until deleted by its operator. Do not send sensitive personal or financial information.</p>
<h2>Optional analytics</h2><p>If Google Analytics is configured, it loads only after you choose to allow analytics. It measures page visits and website usage. Advertising signals and advertising personalization are disabled. Your choice is stored in your browser. You may change it using Cookie settings; declining analytics does not prevent browsing or signing in. Google may process analytics information outside your country.</p>
<h2>Your choices</h2><p>You can browse without an account, decline analytics and sign out at any time. You can see everything we hold about your account on your account page, and delete your account there: deletion erases your name, email and password hash immediately and ends all your sessions. Contact us through the <a href="/contact">contact page</a> for any other request about your information. We may need to verify your identity before responding.</p>
<h2>External links and changes</h2><p>Links to exchanges, company filings and Google lead to services with their own privacy policies. We may update this notice when our services change.</p>'''
    links = []
    for title in re.findall(r'<h2>([^<]+)</h2>', body):
        anchor = title.lower().replace(' ', '-')
        body = body.replace(f'<h2>{title}</h2>', f'<h2 id="{anchor}">{title}</h2>')
        links.append(f'<li><a href="/privacy#{anchor}">{title}</a></li>')
    body = body.replace('<h2 ', '<div class="privacy-shell"><nav aria-label="Privacy policy sections"><ul>' + ''.join(links) + '</ul></nav><div class="privacy-body"><h2 ', 1) + '</div></div>'
    return simple('Privacy Policy | Artha', 'How Artha handles accounts, sign-in, cookies, optional analytics and contact messages.', '/privacy', body)
