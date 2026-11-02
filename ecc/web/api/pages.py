from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler
from urllib.parse import parse_qs, unquote, urlsplit

from site_pages import SITE, company_url, directory, not_found, render_company, render_home, sitemap
from site_services import account_page, contact_page, privacy_page, session_user


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        url = urlsplit(self.path)
        path = unquote(url.path).rstrip('/') or '/'
        target = None
        if path == '/index.html':
            target = '/'
        elif path == '/company.html':
            symbol = parse_qs(url.query).get('s', [''])[0].upper()
            if render_company(symbol):
                target = company_url(symbol)
        elif path.startswith('/companies/'):
            symbol = path[len('/companies/'):]
            if symbol != symbol.upper() and render_company(symbol.upper()):
                target = company_url(symbol.upper())
        if target:
            self.send_response(301)
            self.send_header('Location', target)
            self.end_headers()
            return
        routes = {'/': render_home, '/companies': directory, '/privacy': privacy_page,
                  '/contact': contact_page, '/sitemap.xml': sitemap}
        if path in ('/account', '/account/new', '/account/reset', '/account/verify'):
            cookie = SimpleCookie(self.headers.get('Cookie', '')).get('__Host-artha-session')
            routes[path] = lambda: account_page(path[len('/account/'):], session_user(cookie and cookie.value),
                                                parse_qs(url.query).get('token', [''])[0])
        html = routes[path]() if path in routes else render_company(path[len('/companies/'):]) if path.startswith('/companies/') else None
        status = 200 if html is not None else 404
        body = (html if html is not None else not_found()).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', ('application/xml' if path == '/sitemap.xml' else 'text/html') + '; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        if status == 404 or path.startswith('/account'):
            self.send_header('X-Robots-Tag', 'noindex')
        self.end_headers()
        if self.command != 'HEAD':
            self.wfile.write(body)

    do_HEAD = do_GET
