from http.server import BaseHTTPRequestHandler
from urllib.parse import parse_qs, unquote, urlsplit

from ipo_pages import ipo_detail_page, ipos_index_page
from site_pages import current_view, company_url, directory, not_found, registry, render_company, render_home, render_sector, robots, screener_page, sectors_index, sitemap, workspace_page
from site_services import account_page, api_docs_page, contact_page, feedback_page, pricing_page, privacy_page, read_cookie, session_user


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        url = urlsplit(self.path)
        path = unquote(url.path).rstrip('/') or '/'
        target = None
        subview = None
        company_symbol = None
        if path == '/account/new':
            target = '/signup'
        elif path == '/index.html':
            target = '/'
        elif path == '/company.html':
            symbol = parse_qs(url.query).get('s', [''])[0].upper()
            if render_company(symbol):
                target = company_url(symbol)
        elif path.startswith('/companies/'):
            rest = path[len('/companies/'):]
            if '/' in rest:
                company_symbol, _, subview = rest.partition('/')
                if subview not in ('news', 'business'):
                    company_symbol, subview = None, None
            else:
                company_symbol = rest
            if company_symbol and company_symbol != company_symbol.upper() and render_company(company_symbol.upper(), subview):
                target = company_url(company_symbol.upper()) + (f'/{subview}' if subview else '')
        private = path.startswith('/account') or path in ('/login','/signup','/profile','/watchlist')
        if target:
            self.send_response(302 if private else 301)
            self.send_header('Location', target)
            self.end_headers()
            return
        routes = {'/': render_home, '/companies': directory, '/sectors': sectors_index, '/ipos': ipos_index_page, '/privacy': privacy_page,
                  '/contact': contact_page, '/support': contact_page, '/sitemap.xml': sitemap,
                  '/robots.txt': robots,
                  '/watchlist/tools': lambda: workspace_page('/watchlist/tools',title='Watchlist tools | Artha'),
                  '/search': lambda: workspace_page('/search', title='Search companies | Artha'),
                  '/screener': screener_page,
                  '/api-docs': api_docs_page, '/api-beta': api_docs_page,
                  '/pricing': pricing_page,
                  '/feedback': feedback_page,
                  '/compare': lambda: workspace_page('/compare'),
                  **{key: lambda key=key: current_view(key) for key in ('/login','/signup','/profile','/watchlist')}}
        if path in ('/account', '/account/reset', '/account/verify'):
            token = read_cookie(self.headers.get('Cookie'), '__Host-artha-session')
            routes[path] = lambda: account_page(path[len('/account/'):], session_user(token),
                                                parse_qs(url.query).get('token', [''])[0])
        html = routes[path]() if path in routes else render_company(company_symbol, subview) if company_symbol else ipo_detail_page(path[len('/ipos/'):]) if path.startswith('/ipos/') else render_sector(path[len('/sectors/'):]) if path.startswith('/sectors/') else None
        status = 200 if html is not None else 404
        body = (html if html is not None else not_found()).encode('utf-8')
        self.send_response(status)
        ctype = 'text/plain' if path == '/robots.txt' else 'application/xml' if path == '/sitemap.xml' else 'text/html'
        self.send_header('Content-Type', ctype + '; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        cache = 'no-store' if (status != 200 or private) else 'public, max-age=60, s-maxage=1800, stale-while-revalidate=86400'
        self.send_header('Cache-Control', cache)
        self.send_header('X-Content-Type-Options', 'nosniff')
        if private:
            self.send_header('Referrer-Policy', 'no-referrer')
        if status == 404 or private:
            self.send_header('X-Robots-Tag', 'noindex')
        self.end_headers()
        if self.command != 'HEAD':
            self.wfile.write(body)

    do_HEAD = do_GET
