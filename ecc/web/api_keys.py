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

PLANS = {
    'free': {'id': 'free', 'name': 'Free', 'price_inr_monthly': 0,
             'api_daily_limit': DAILY_API_LIMIT, 'export_daily_limit': DAILY_EXPORT_LIMIT,
             'max_keys': MAX_KEYS_PER_USER, 'mcp_access': False},
    'pro': {'id': 'pro', 'name': 'Pro', 'price_inr_monthly': 399,
            'api_daily_limit': 2500, 'export_daily_limit': 150, 'max_keys': 5, 'mcp_access': False},
    'builder': {'id': 'builder', 'name': 'Ultra', 'price_inr_monthly': 1999,
                'api_daily_limit': 25000, 'export_daily_limit': 500, 'max_keys': 10, 'mcp_access': True},
}


def get_plan(uid):
    if not uid or not site_services.accounts_ready():
        return PLANS['free'].copy()
    try:
        raw = site_services.redis(['GET', 'plan:' + uid])[0]
        if not isinstance(raw, str):
            return PLANS['free'].copy()
        value = raw if raw in PLANS else json.loads(raw)
    except (OSError, RuntimeError, ValueError):
        return PLANS['free'].copy()
    plan_id = value.get('plan') if isinstance(value, dict) else value
    if not isinstance(plan_id, str) or plan_id not in PLANS:
        plan_id = 'free'
    return PLANS[plan_id].copy()


def set_plan(uid, plan_id):
    if not isinstance(plan_id, str) or plan_id not in PLANS:
        raise ValueError('Unknown plan.')
    data = {'plan': plan_id, 'updated': datetime.now(timezone.utc).date().isoformat()}
    site_services.redis(['SET', 'plan:' + uid, json.dumps(data)])
    return PLANS[plan_id].copy()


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


def list_keys(uid, *, plan=None):
    records = _records(uid)
    if not records:
        return []
    if plan is None:
        plan = get_plan(uid)
    day, _ = _utc_day_ttl()
    counts = site_services.redis(*(['GET', f"rl:api:{r['hash']}:{day}"] for r in records))
    return [{**{k: r[k] for k in ('id', 'label', 'prefix', 'created')},
             'usedToday': int(count or 0), 'limit': plan['api_daily_limit']}
            for r, count in zip(records, counts)]


def create_key(uid, label='Default'):
    if label is None:
        label = 'Default'
    if not isinstance(label, str) or not label.isprintable() or not 1 <= len(label.strip()) <= 40:
        raise ValueError('Use 1 to 40 printable characters for the API key label.')
    records = _records(uid)
    plan = get_plan(uid)
    if len(records) >= plan['max_keys']:
        raise ValueError(f"Maximum {plan['max_keys']} API keys on the {plan['name']} plan.")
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
    uid = meta.get('uid')
    plan = get_plan(uid)
    day, ttl = _utc_day_ttl()
    allowed, headers = _consume('api:' + digest, plan['api_daily_limit'])
    headers['X-Artha-Plan'] = plan['id']
    if not allowed and uid and site_services.consume_credit(uid):
        allowed = True
        headers['X-Artha-Credit-Used'] = '1'
        over_key = f'rl:credit_used:{uid}:{day}'
        site_services.redis(['INCR', over_key], ['EXPIRE', over_key, 8 * 86400, 'NX'])
    if allowed and uid:
        user_day = f'rl:api_user:{uid}:{day}'
        site_services.redis(['INCR', user_day], ['EXPIRE', user_day, 8 * 86400, 'NX'])
    return allowed, meta if allowed else 'rate_limited', headers


def usage_summary(uid):
    plan = get_plan(uid)
    today = datetime.now(timezone.utc).date()
    days = [(today - timedelta(days=i)).isoformat() for i in range(6, -1, -1)]
    today_iso = days[-1]
    records = _records(uid)
    cmds = [['GET', f'rl:api_user:{uid}:{d}'] for d in days]
    cmds.append(['GET', f'rl:export:{uid}:{today_iso}'])
    cmds.append(['GET', f'rl:credit_used:{uid}:{today_iso}'])
    cmds.extend(['GET', f"rl:api:{r['hash']}:{today_iso}"] for r in records)
    res = site_services.redis(*cmds)
    day_counts = [int(v or 0) for v in res[:7]]
    export_today = int(res[7] or 0)
    overage_today = int(res[8] or 0)
    key_sum_today = sum(int(v or 0) for v in res[9:])
    api_today = max(day_counts[-1], key_sum_today)
    day_counts[-1] = api_today
    return {
        'plan': plan,
        'apiUsedToday': api_today,
        'apiLimit': plan['api_daily_limit'],
        'exportUsedToday': export_today,
        'exportLimit': plan['export_daily_limit'],
        'overageToday': overage_today,
        'creditsBalance': site_services.get_credit_balance(uid),
        'history7d': [{'date': d, 'requests': c} for d, c in zip(days, day_counts)],
    }


def consume_session_export(uid):
    plan = get_plan(uid)
    allowed, headers = _consume('export:' + uid, plan['export_daily_limit'])
    headers['X-Artha-Plan'] = plan['id']
    return allowed, headers
