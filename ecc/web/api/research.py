"""Public research tools over published snapshots; scenario requests are stateless."""
import json
from http.server import BaseHTTPRequestHandler
from urllib.parse import parse_qs, unquote, urlsplit

from research_data import company, compare, directory
from research_scenarios import calculate, public_config
from site_pages import SITE
from research_views import explorer, custom_valuation


class handler(BaseHTTPRequestHandler):
    def reply(self, status, value):
        body = json.dumps(value, allow_nan=False).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.end_headers()
        if self.command != 'HEAD':
            self.wfile.write(body)

    def dispatch(self, body=None):
        route = urlsplit(self.path)
        path = unquote(route.path).removeprefix('/api/research/')
        if body is not None:
            if path.startswith('valuation/'):
                return self.reply(200, custom_valuation(path.removeprefix('valuation/'), body))
            if not path.startswith('scenario/'):
                return self.reply(405, {'error': 'Only scenario calculations accept POST.'})
            result = calculate(path.removeprefix('scenario/'), body)
        elif path == 'directory':
            result = directory()
        elif path.startswith('explorer/'):
            result = explorer(path.removeprefix('explorer/'))
        elif path.startswith('company/'):
            result = company(path.removeprefix('company/'))
        elif path.startswith('scenario/'):
            result = public_config(path.removeprefix('scenario/'))
        elif path == 'compare':
            qs = parse_qs(route.query, max_num_fields=5)
            result = compare(qs.get('symbols', [''])[0].split(','), qs.get('period', [None])[0])
        else:
            return self.reply(404, {'error': 'Research route not found.'})
        return self.reply(200, result)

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
