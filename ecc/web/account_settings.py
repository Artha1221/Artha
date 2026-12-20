"""Private profile, session details and opt-in verification for password accounts."""
import base64
import io
import json
import os
import re
import secrets
import time
from urllib.parse import urlsplit

import site_services as db

FIELDS = {'role': 70, 'bio': 320, 'website': 250, 'social': 250, 'phone': 24,
          'contactEmail': 254, 'city': 80, 'avatarAlt': 100, 'coverAlt': 120}
OPTIONS = {
    'dates': ('en-IN', 'en-GB', 'en-US', 'iso'),
    'zone': ('Asia/Kolkata', 'UTC', 'America/New_York', 'Asia/Singapore', 'Europe/London', 'local'),
    'motion': ('system', 'reduce'), 'contrast': ('standard', 'high'),
    'size': ('standard', 'large'), 'clock': ('12', '24'),
    'appearance': ('dark', 'light', 'system'),
    'privacy': ('visible', 'masked')
}


def device(headers):
    ua = headers.get('User-Agent', '')
    browser = next((label for tag, label in [('Edg', 'Edge'), ('Firefox', 'Firefox'),
                    ('FxiOS', 'Firefox'), ('Chrome', 'Chrome'), ('CriOS', 'Chrome'),
                    ('Safari', 'Safari')] if tag in ua), 'Browser')
    platform = next((p for p in ['iPhone', 'iPad', 'Android', 'Windows', 'Macintosh', 'Linux'] if p in ua), '')
    country = headers.get('X-Vercel-IP-Country', '')
    return {'browser': browser, 'platform': platform, 'at': int(time.time()),
            'country': country if re.fullmatch('[A-Z]{2}', country) else ''}


def sessions(uid, token):
    hashes = db.redis(['SMEMBERS', 'sessions:' + uid])[0]
    current = db.digest(token)
    result = []
    for i in range(0, len(hashes), 40):
        batch = hashes[i:i+40]
        rows = db.redis(*[['GET', prefix + h] for h in batch for prefix in ('sess:', 'device:')])
        for h, owner, meta in zip(batch, rows[::2], rows[1::2]):
            if owner == uid:
                result.append({**json.loads(meta or '{}'), 'current': h == current})
            elif not owner:
                db.redis(['SREM', 'sessions:' + uid, h])
    return sorted(result, key=lambda x: (x['current'], x.get('at', 0)), reverse=True)


def photo(data, field):
    if not data:
        return ''
    from PIL import Image
    try:
        if not data.startswith('data:image/jpeg;base64,') or len(data) > 350000:
            raise ValueError()
        raw = base64.b64decode(data.split(',', 1)[1], validate=True)
        with Image.open(io.BytesIO(raw), formats=['JPEG']) as image:
            if image.size != ((256, 256) if field == 'avatar' else (1120, 280)):
                raise ValueError()
            out = io.BytesIO()
            image.convert('RGB').save(out, 'JPEG', quality=86, optimize=True)
            return 'data:image/jpeg;base64,' + base64.b64encode(out.getvalue()).decode()
    except (ValueError, OSError, Image.DecompressionBombError):
        raise ValueError('Choose a smaller photo and crop it again.') from None


def save_profile(uid, data, user):
    name = ' '.join(data.get('name', '').split())
    colour = data.get('colour', 'green')
    handle = data.get('handle', '').strip().lower()
    if not 1 <= len(name) <= 100 or colour not in ('green', 'lilac', 'gold', 'blue'):
        raise ValueError('Check your name and profile colour.')
    if handle and not re.fullmatch('[a-z][a-z0-9_]{2,23}', handle):
        raise ValueError('Use 3–24 letters, numbers or underscores, starting with a letter.')
    if handle and not user.get('verified'):
        raise ValueError('Confirm your email before claiming a handle.')
    info = {key: data.get(key, '').strip() for key in FIELDS}
    if any(len(info[k]) > n for k, n in FIELDS.items()):
        raise ValueError('One of your fields exceeds its length limit.')
    for field in ('website', 'social'):
        if info[field]:
            url = urlsplit(info[field])
            if url.scheme != 'https' or not url.hostname or url.username:
                raise ValueError('Use a full https:// link.')
    if info['contactEmail'] and not db.EMAIL.fullmatch(info['contactEmail']):
        raise ValueError('Check your private contact email.')
    if info['phone'] and not re.fullmatch(r'\+?[\d ().-]{6,23}', info['phone']):
        raise ValueError('Check your phone number.')
    for key in ('avatar', 'cover'):
        info[key] = photo(data.get(key), key)
    # Reserve the handle and write identity in one operation.
    script = """local raw=redis.call('GET',KEYS[1])
    if not raw then return 0 end
    local u=cjson.decode(raw)
    if u.handle and u.handle~=ARGV[3] then return 0 end
    if ARGV[3]~='' and not u.handle then
      if not redis.call('SET',KEYS[3],ARGV[4],'NX') then return 0 end
      u.handle=ARGV[3]
    end
    u.displayName=ARGV[1]
    u.colour=ARGV[2]
    u.hasAvatar=ARGV[6]=='yes'
    redis.call('SET',KEYS[1],cjson.encode(u))
    redis.call('SET',KEYS[2],ARGV[5])
    return 1"""
    if not db.redis(['EVAL', script, 3, 'user:' + uid, 'identity:' + uid, 'handle:' + handle,
                     name, colour, handle, uid, json.dumps(info), 'yes' if info['avatar'] else 'no'])[0]:
        raise ValueError('That handle is taken or already locked.')
    return {'name': name, 'colour': colour, 'handle': handle, 'hasAvatar': bool(info['avatar'])}


def save_options(uid, data):
    prefs = {k: data[k] for k in OPTIONS if k in data}
    if not prefs or any(v not in OPTIONS[k] for k, v in prefs.items()):
        raise ValueError('Check your preferences.')
    script = """local raw=redis.call('GET',KEYS[1])
    if not raw then return 0 end
    local u=cjson.decode(raw)
    u.preferences=u.preferences or {}
    for k,v in pairs(cjson.decode(ARGV[1])) do u.preferences[k]=v end
    redis.call('SET',KEYS[1],cjson.encode(u))
    return 1"""
    if not db.redis(['EVAL', script, 1, 'user:' + uid, json.dumps(prefs)])[0]:
        raise ValueError('Sign in again.')
    return {'ok': True}


def details(uid, user, token):
    identity, mfa = db.redis(['GET', 'identity:' + uid], ['GET', 'mfa:' + uid])
    return {'identity': json.loads(identity or '{}'), 'handle': user.get('handle', ''),
            'sessions': sessions(uid, token), 'emailDigest': db.get_alerts(uid)['emailDigest'],
            'mfa': bool(mfa), 'canEnroll': bool(os.getenv('ARTHA_MFA_KEY'))}


def erase(uid):
    user = db.get_user(uid) or {}
    keys = [prefix + uid for prefix in ('identity:', 'mfa:', 'enrolling:')]
    if user.get('handle'):
        keys.append('handle:' + user['handle'])
    db.redis(['DEL', *keys])


def cipher():
    from cryptography.fernet import Fernet
    return Fernet(os.environ['ARTHA_MFA_KEY'].strip().encode())


def begin(uid, user, token):
    import pyotp
    import qrcode
    from qrcode.image.svg import SvgPathImage
    if not user.get('verified') or not uid.startswith('e:'):
        raise ValueError('Verify your sign-in email first.')
    if db.redis(['GET', 'mfa:' + uid])[0]:
        raise ValueError('Two-factor authentication is already on.')
    secret = pyotp.random_base32()
    uri = pyotp.TOTP(secret).provisioning_uri(name=user['email'], issuer_name='Artha')
    svg = qrcode.make(uri, image_factory=SvgPathImage).to_string()
    pending = {'session': db.digest(token), 'key': cipher().encrypt(secret.encode()).decode()}
    db.redis(['SET', 'enrolling:' + uid, json.dumps(pending), 'EX', 600])
    return {'secret': secret, 'qr': 'data:image/svg+xml;base64,' + base64.b64encode(svg).decode()}


def valid_code(uid, key, code):
    import pyotp
    if not re.fullmatch('[0-9]{6}', code):
        return False
    auth = pyotp.TOTP(cipher().decrypt(key.encode()).decode())
    now = int(time.time())
    for offset in (0, -30, 30):
        if auth.verify(code, for_time=now + offset):
            marker = 'used:' + db.digest(key) + ':' + str((now + offset) // 30)
            return bool(db.redis(['SET', marker, '1', 'NX', 'EX', 120])[0])
    return False


def enable(uid, token, code):
    raw = db.redis(['GET', 'enrolling:' + uid])[0]
    pending = json.loads(raw or '{}')
    if pending.get('session') != db.digest(token):
        raise ValueError('Setup expired. Start again.')
    if not valid_code(uid, pending['key'], code.strip()):
        raise ValueError('Enter a fresh six-digit code from your app.')
    codes = [secrets.token_hex(6) for _ in range(8)]
    value = json.dumps({'key': pending['key'], 'codes': [db.digest(c) for c in codes]})
    script = """if redis.call('GET',KEYS[1])~=ARGV[1] then return 0 end
    if not redis.call('SET',KEYS[2],ARGV[2],'NX') then return 0 end
    redis.call('DEL',KEYS[1])
    return 1"""
    if not db.redis(['EVAL', script, 2, 'enrolling:' + uid, 'mfa:' + uid, raw, value])[0]:
        raise ValueError('Setup changed. Reload your settings.')
    db.end_sessions(uid, keep=token)
    return {'codes': codes}


def check_factor(uid, raw, code):
    data = json.loads(raw)
    code = code.strip().lower()
    if valid_code(uid, data['key'], code):
        return True
    hashed = db.digest(code)
    if hashed not in data['codes']:
        return False
    data['codes'].remove(hashed)
    script = """if redis.call('GET',KEYS[1])~=ARGV[1] then return 0 end
    redis.call('SET',KEYS[1],ARGV[2])
    return 1"""
    return bool(db.redis(['EVAL', script, 1, 'mfa:' + uid, raw, json.dumps(data)])[0])
