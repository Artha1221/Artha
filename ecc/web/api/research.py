"""Public research tools over published snapshots; scenario requests are stateless."""
import json
import os
from http.server import BaseHTTPRequestHandler
from urllib.parse import parse_qs, unquote, urlsplit

from research_data import company, compare, directory, screener, signal_feed
from research_scenarios import calculate, public_config
from public_snapshot import snapshot
from site_pages import SITE


class handler(BaseHTTPRequestHandler):
    def reply(self, status, value, cache_control='no-store'):
        body = json.dumps(value, allow_nan=False).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', cache_control)
        self.send_header('X-Content-Type-Options', 'nosniff')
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
            if not path.startswith('scenario/'):
                return self.reply(405, {'error': 'Only scenario calculations accept POST.'})
            result = calculate(path.removeprefix('scenario/'), body)
        elif path == 'directory':
            result = directory()
            cache_control = 'public, max-age=60, s-maxage=600, stale-while-revalidate=3600'
        elif path == 'screener':
            qs = parse_qs(route.query, max_num_fields=30)
            result = screener({k: v[0] for k, v in qs.items() if v})
            cache_control = 'public, max-age=60, s-maxage=600, stale-while-revalidate=3600'
        elif path == 'feed':
            qs = parse_qs(route.query, max_num_fields=10)
            result = signal_feed({k: v[0] for k, v in qs.items() if v})
            cache_control = 'public, max-age=60, s-maxage=300, stale-while-revalidate=1800'
        elif path.startswith('company/'):
            qs = parse_qs(route.query, max_num_fields=5)
            fast = qs.get('mode', [''])[0] == 'fast'
            result = company(path.removeprefix('company/'), live=not fast)
            cache_control = 'public, max-age=60, s-maxage=300, stale-while-revalidate=3600' if fast else 'public, max-age=30, s-maxage=180, stale-while-revalidate=900'
        elif path.startswith('scenario/'):
            result = public_config(path.removeprefix('scenario/'))
            cache_control = 'public, max-age=60, s-maxage=300, stale-while-revalidate=3600'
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
            cache_control = 'public, max-age=60, s-maxage=300, stale-while-revalidate=3600'
        elif path == 'compare':
            qs = parse_qs(route.query, max_num_fields=5)
            result = compare(qs.get('symbols', [''])[0].split(','), qs.get('period', [None])[0])
            cache_control = 'public, max-age=60, s-maxage=180, stale-while-revalidate=900'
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
        if self.headers.get('Origin') != SITE:
            return self.reply(403, {'error': 'Request origin is not allowed.'})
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
