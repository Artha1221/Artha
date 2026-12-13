"""Account API keys and UTC daily quotas backed by the account store."""
import json
import secrets
import threading
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

import site_services

DAILY_API_LIMIT = 500
DAILY_EXPORT_LIMIT = 25
MAX_KEYS_PER_USER = 3


def _utc_day_ttl():
    now = datetime.now(timezone.utc)
    tomorrow = now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
    return now.date().isoformat(), int(tomorrow.timestamp()) - int(now.timestamp()) + 3600


def _records(uid):
    raw = site_services.redis(['GET', 'user_apikeys:' + uid])[0]
    return json.loads(raw) if raw else []


@contextmanager
def key_mutation(uid, token):
    """Serialize changes to the JSON list across requests, including account deletion."""
    # shortcut: the lease covers bounded Redis calls only. Renew it before adding slower work.
    lock = 'apikey_mutating:' + uid
    acquired, owner = site_services.redis(['SET', lock, '1', 'NX', 'EX', 60],
                                          ['GET', 'sess:' + site_services.digest(token)])
    if not acquired:
        raise RuntimeError('Another API key change is in progress.')
    try:
        # A concurrent account deletion may have finished since the first session check.
        if owner != uid:
            raise RuntimeError('Session ended.')
        yield
    finally:
        site_services.redis(['DEL', lock])


def list_keys(uid):
    records = _records(uid)
    if not records:
        return []
    day, _ = _utc_day_ttl()
    counts = site_services.redis(*(['GET', f"rl:api:{r['hash']}:{day}"] for r in records))
    return [{**{k: r[k] for k in ('id', 'label', 'prefix', 'created')},
             'usedToday': int(count or 0), 'limit': DAILY_API_LIMIT}
            for r, count in zip(records, counts)]


def create_key(uid, label='Default'):
    if label is None:
        label = 'Default'
    if not isinstance(label, str) or not label.isprintable() or not 1 <= len(label.strip()) <= 40:
        raise ValueError('Use 1 to 40 printable characters for the API key label.')
    records = _records(uid)
    if len(records) >= MAX_KEYS_PER_USER:
        raise ValueError(f'Maximum {MAX_KEYS_PER_USER} API keys per account.')
    raw = 'artha_' + secrets.token_urlsafe(24)
    digest = site_services.digest(raw)
    record = {'id': secrets.token_urlsafe(12), 'label': label.strip(), 'prefix': raw[:12] + '...',
              'created': datetime.now(timezone.utc).date().isoformat()}
    records.append({**record, 'hash': digest})
    site_services.redis(['SET', 'apikey:' + digest, json.dumps({'uid': uid, **record})],
                        ['SET', 'user_apikeys:' + uid, json.dumps(records)])
    return raw, record


def revoke_key(uid, key_id):
    records = _records(uid)
    for record in records:
        if record['id'] == key_id:
            records.remove(record)
            site_services.redis(['DEL', 'apikey:' + record['hash']],
                                ['SET', 'user_apikeys:' + uid, json.dumps(records)])
            return True
    return False


def revoke_all_keys(uid):
    records = _records(uid)
    site_services.redis(['DEL', 'user_apikeys:' + uid, *('apikey:' + r['hash'] for r in records)])


def _consume(bucket, limit):
    day, ttl = _utc_day_ttl()
    key = f'rl:{bucket}:{day}'
    count, _ = site_services.redis(['INCR', key], ['EXPIRE', key, ttl, 'NX'])
    return _quota(day, count, limit)


def _quota(day, count, limit):
    reset = datetime.fromisoformat(day).replace(tzinfo=timezone.utc) + timedelta(days=1)
    return count <= limit, {
        'X-RateLimit-Limit': str(limit),
        'X-RateLimit-Remaining': str(max(0, limit - count)),
        'X-RateLimit-Reset': str(int(reset.timestamp())),
    }


_local_lock = threading.Lock()
_local_exports = {}


def consume_configured_export(token):
    bucket = 'api:' + site_services.digest(token)
    if site_services.accounts_ready():
        return _consume(bucket, DAILY_API_LIMIT)
    # shortcut: without Redis the configured key's quota lasts one process. Configure Redis for shared limits.
    day, _ = _utc_day_ttl()
    with _local_lock:
        count = _local_exports.get((bucket, day), 0) + 1
        _local_exports.clear()
        _local_exports[bucket, day] = count
    return _quota(day, count, DAILY_API_LIMIT)


def authenticate_key(raw_key):
    if not raw_key.startswith('artha_') or not site_services.accounts_ready():
        return False, 'unauthorized', {}
    digest = site_services.digest(raw_key)
    raw = site_services.redis(['GET', 'apikey:' + digest])[0]
    if not raw:
        return False, 'unauthorized', {}
    meta = json.loads(raw)
    allowed, headers = _consume('api:' + digest, DAILY_API_LIMIT)
    return allowed, meta if allowed else 'rate_limited', headers


def consume_session_export(uid):
    return _consume('export:' + uid, DAILY_EXPORT_LIMIT)
