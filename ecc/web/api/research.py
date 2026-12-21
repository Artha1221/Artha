"""Public research tools over published snapshots; scenario requests are stateless."""
import json
import os
import time
from collections import deque
from http.server import BaseHTTPRequestHandler
from urllib.parse import parse_qs, unquote, urlsplit

from datetime import datetime, timezone
from community_screens import evaluate_screen
from research_data import DATA, REGISTRY, read, company, compare, directory, screener, signal_feed
from research_scenarios import calculate, public_config
from public_snapshot import snapshot
from site_pages import site_url

_SCENARIO_LIMIT = 60
_SCENARIO_WINDOW = 60
_SCENARIO_BUCKETS = {}


def _allow_scenario_post(ip):
    # shortcut: in-memory per-instance rate limit; move to Redis if scenario POST traffic outgrows single-instance windows.
    now = time.monotonic()
    q = _SCENARIO_BUCKETS.get(ip)
    if q is None:
        if len(_SCENARIO_BUCKETS) >= 1000:
            _SCENARIO_BUCKETS.clear()
        q = _SCENARIO_BUCKETS[ip] = deque()
    cutoff = now - _SCENARIO_WINDOW
    while q and q[0] < cutoff:
        q.popleft()
    if len(q) >= _SCENARIO_LIMIT:
        return False
    q.append(now)
    return True


class handler(BaseHTTPRequestHandler):
    def reply(self, status, value, cache_control='no-store'):
        body = json.dumps(value, allow_nan=False).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', cache_control)
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('X-Robots-Tag', 'noindex')
        if self.command in ('GET', 'HEAD') and getattr(self, 'public_api', False):
            self.send_header('Access-Control-Allow-Origin', '*')
        self.end_headers()
        if self.command != 'HEAD':
            self.wfile.write(body)

    def dispatch(self, body=None):
        self.public_api = False
        cache_control = 'no-store'
        route = urlsplit(self.path)
        if not route.path.startswith('/api/research/'):
            return self.reply(404, {'error': 'Research route not found.'})
        path = unquote(route.path).removeprefix('/api/research/')
        if body is not None:
            if path == 'screen/evaluate':
                result = evaluate_screen(body)
            elif path.startswith('scenario/'):
                result = calculate(path.removeprefix('scenario/'), body)
            else:
                return self.reply(405, {'error': 'Only scenario and screen calculations accept POST.'})
        elif path == 'directory':
            result = directory()
            cache_control = 'public, max-age=60, s-maxage=1800, stale-while-revalidate=86400'
        elif path == 'quotes':
            query = parse_qs(route.query, max_num_fields=3)
            symbols = list(dict.fromkeys(query.get('symbols', [''])[0].split(',')))
            known = {row[0] for row in REGISTRY}
            if len(symbols) > 40 or not all(symbol in known for symbol in symbols):
                return self.reply(400, {'error': 'Choose up to 40 listed symbols.'})
            result = []
            for symbol in symbols:
                bars = read(DATA / 'prices' / (symbol+'.json'), []) or []
                if bars:
                    closes = [bar[4] for bar in bars[-20:]]
                    change = (closes[-1]/closes[-2]-1)*100 if len(closes)>1 and closes[-2] else None
                    day = datetime.fromtimestamp(bars[-1][0], timezone.utc).date().isoformat()
                    result.append([symbol, day, closes[-1], change, closes])
            cache_control = 'public, max-age=30, s-maxage=180'
        elif path == 'screener':
            qs = parse_qs(route.query, max_num_fields=30)
            result = screener({k: v[0] for k, v in qs.items() if v})
            cache_control = 'public, max-age=60, s-maxage=1800, stale-while-revalidate=86400'
        elif path == 'feed':
            qs = parse_qs(route.query, max_num_fields=10)
            result = signal_feed({k: v[0] for k, v in qs.items() if v})
            cache_control = 'public, max-age=60, s-maxage=600, stale-while-revalidate=3600'
        elif path == 'briefing':
            from watchlist_briefing import briefing
            qs = parse_qs(route.query, keep_blank_values=True, max_num_fields=3)
            if any(len(values) != 1 for values in qs.values()) or qs.keys() - {'symbols', 'since', 'path'}:
                raise ValueError('Use one symbols list and an optional since date.')
            result = briefing(qs.get('symbols', [''])[0].split(','), qs.get('since', [None])[0], data_root=DATA)
        elif path.startswith('company/'):
            qs = parse_qs(route.query, max_num_fields=5)
            live = qs.get('mode', [''])[0] == 'live'
            result = company(path.removeprefix('company/'), live=live)
            cache_control = ('public, max-age=30, s-maxage=180, stale-while-revalidate=900' if live else
                             'public, max-age=60, s-maxage=1800, stale-while-revalidate=86400')
        elif path.startswith('scenario/'):
            result = public_config(path.removeprefix('scenario/'))
            cache_control = 'public, max-age=60, s-maxage=1800, stale-while-revalidate=86400'
        elif path.partition('/')[0] in ('fundamentals', 'analysis', 'news', 'prices'):
            if os.environ.get('ARTHA_PUBLIC_API_ENABLED') != 'true':
                return self.reply(404, {'error': 'Public API is not released.'})
            self.public_api = True
            dataset, _, symbol = path.partition('/')
            if route.query:
                # Vercel may supply only its route capture; other parameters are not supported.
                qs = parse_qs(route.query, keep_blank_values=True, max_num_fields=5)
                if qs not in ({}, {'path': [path]}):
                    raise ValueError('This snapshot route does not accept query parameters.')
            result = snapshot(symbol, dataset)
            cache_control = 'public, max-age=60, s-maxage=1800, stale-while-revalidate=86400'
        elif path == 'compare':
            qs = parse_qs(route.query, max_num_fields=5)
            result = compare(qs.get('symbols', [''])[0].split(','), qs.get('period', [None])[0])
            cache_control = 'public, max-age=60, s-maxage=600, stale-while-revalidate=3600'
        else:
            return self.reply(404, {'error': 'Research route not found.'})
        return self.reply(200, result, cache_control=cache_control)

    def safely(self, body=None):
        try:
            return self.dispatch(body)
        except KeyError:
            return self.reply(404, {'error': 'Company not found.'})
        except ValueError as error:
            return self.reply(400, {'error': str(error)})
        except (TypeError, IndexError):
            return self.reply(400, {'error': 'Invalid comparison or assumptions. Check the companies, periods and input bounds.'})
        except Exception:
            self.log_error('Research calculation failed')
            return self.reply(500, {'error': 'Research is temporarily unavailable. Please try again.'})

    def do_GET(self):
        return self.safely()

    do_HEAD = do_GET

    def do_POST(self):
        if self.headers.get('Origin') != site_url():
            return self.reply(403, {'error': 'Request origin is not allowed.'})
        raw_ip = self.headers.get('X-Vercel-Forwarded-For') or self.headers.get('X-Real-IP') or self.headers.get('X-Forwarded-For', '')
        ip = raw_ip.split(',')[0].strip() or self.client_address[0]
        if not _allow_scenario_post(ip):
            return self.reply(429, {'error': 'Too many calculation requests. Please wait a minute and try again.'})
        try:
            size = int(self.headers.get('Content-Length', '0'))
            if not 0 < size <= 8000 or self.headers.get('Content-Type', '').split(';')[0] != 'application/json':
                raise ValueError()
            body = json.loads(self.rfile.read(size))
            if not isinstance(body, dict):
                raise ValueError()
        except (ValueError, UnicodeDecodeError):
            return self.reply(400, {'error': 'Invalid calculation request.'})
        return self.safely(body)
