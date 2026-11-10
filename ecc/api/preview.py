"""Run the website locally: python ecc/api/preview.py [--port 8787]."""
import argparse
import json
import mimetypes
import sys
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

WEB = Path(__file__).resolve().parents[1] / 'web'
sys.path.insert(0, str(WEB))
from api.pages import handler as Pages
from api.research import handler as Research
from site_pages import SITE


class Preview(Research, Pages):
    def local(self):
        hosts = {f'localhost:{self.server.server_port}', f'127.0.0.1:{self.server.server_port}'}
        origins = {'http://' + host for host in hosts}
        return self.headers.get('Host') in hosts and self.headers.get('Origin') in (None, *origins)

    def do_GET(self):
        if not self.local():
            return Research.reply(self, 403, {'error': 'Local preview accepts loopback requests only.'})
        path = urlsplit(self.path).path
        if path.startswith('/api/research/'):
            return Research.do_GET(self)
        if path == '/api/site/config':
            return Research.reply(self, 200, {'csrf':'preview','signedIn':False,'analyticsId':'','googleClientId':''})
        if path.startswith('/api/'):
            return Research.reply(self, 404, {'error':'This preview serves public research tools only.'})
        file = (WEB / path.lstrip('/')).resolve()
        parts = Path(path).parts
        public = not any(p.startswith('.') or p in ('data','research_models') for p in parts)
        if public and file.is_relative_to(WEB) and file.is_file() and file.suffix in ('.css','.js','.woff2','.svg','.png'):
            body = file.read_bytes()
            self.send_response(200)
            self.send_header('Content-Type', mimetypes.guess_type(file.name)[0] or 'application/octet-stream')
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            if self.command != 'HEAD':
                self.wfile.write(body)
            return
        return Pages.do_GET(self)

    do_HEAD = do_GET

    def do_POST(self):
        allowed = {f'http://localhost:{self.server.server_port}', f'http://127.0.0.1:{self.server.server_port}'}
        if not self.local() or self.headers.get('Origin') not in allowed:
            return Research.reply(self, 403, {'error':'Use the local preview origin.'})
        if not urlsplit(self.path).path.startswith('/api/research/'):
            return Research.reply(self, 503, {'error':'Accounts and email delivery are not enabled in this preview.'})
        self.headers.replace_header('Origin', SITE)
        return Research.do_POST(self)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8787)
    args = parser.parse_args()
    with ThreadingHTTPServer(('127.0.0.1', args.port), Preview) as server:
        print(f'Artha preview: http://localhost:{server.server_port}/companies/HDFCBANK', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == '__main__':
    main()
