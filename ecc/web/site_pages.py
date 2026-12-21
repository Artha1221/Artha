"""Public HTML rendering; independent of the private research API."""
import json
import os
import re
from datetime import datetime, timezone
from functools import lru_cache
from html import escape
from pathlib import Path
from urllib.parse import quote

import data_store
from research_data import safe_html

ROOT = Path(__file__).resolve().parent
DEFAULT_SITE = "https://artha-ruddy.vercel.app"


def site_url():
    return (os.environ.get("SITE_URL") or DEFAULT_SITE).strip().rstrip("/")


SITE = site_url()


@lru_cache(maxsize=16)
def _tpl(name):
    return (ROOT / name).read_text(encoding="utf-8-sig")


@lru_cache(maxsize=1)
def _registry_data():
    return tuple(tuple(r) for r in json.loads((ROOT / "data/registry.json").read_text(encoding="utf-8")))


@lru_cache(maxsize=1)
def _screener_map():
    return {r['symbol']: r for r in (load('screener.json', {}) or {}).get('rows', [])}


def registry():
    return _registry_data()


def company_url(symbol):
    return "/companies/" + quote(symbol, safe="")


def load(name, default=None):
    """A data file the server reads; /data itself is not served to browsers."""
    try:
        return data_store.load_json(name, default, data_root=ROOT / "data")
    except ValueError:
        return default


def structured(value):
    return '<script type="application/ld+json">' + json.dumps(value).replace("<", "\\u003c") + '</script>'


def metadata(title, description, path, noindex=False):
    base = site_url()
    url = base + path
    data = f'''<title>{escape(title)}</title>
<meta name="description" content="{escape(description, quote=True)}">
<link rel="canonical" href="{escape(url, quote=True)}">
<meta property="og:type" content="website"><meta property="og:site_name" content="Artha">
<meta property="og:title" content="{escape(title, quote=True)}">
<meta property="og:description" content="{escape(description, quote=True)}">
<meta property="og:url" content="{escape(url, quote=True)}">
<meta property="og:image" content="{base}/social-card.png">
<meta property="og:image:width" content="1200"><meta property="og:image:height" content="630">
<meta property="og:image:alt" content="Artha — Indian company research, fundamentals and charts">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{escape(title, quote=True)}">
<meta name="twitter:description" content="{escape(description, quote=True)}">
<meta name="twitter:image" content="{base}/social-card.png">'''
    if noindex:
        data += '<meta name="robots" content="noindex,follow">'
    verification = os.environ.get("GOOGLE_SITE_VERIFICATION", "")
    if verification:
        data += f'<meta name="google-site-verification" content="{escape(verification, quote=True)}">'
    return data


def current(body, title, description, path, *, styles=(), scripts=(), page="current", private=False):
    links = ''.join(f'<link rel="stylesheet" href="/{name}.css">' for name in (*styles, 'shell', 'shared'))
    modules = ''.join(f'<script type="module" src="/{name}.js"></script>' for name in scripts)
    if path != '/':
        body = '{{header}}' + body
    return (_tpl('layout.html').replace('{{metadata}}', metadata(title, description, path, private))
            .replace('{{links}}', links).replace('{{scripts}}', modules).replace('{{class}}', page)
            .replace('{{body}}', body.replace('{{header}}', _tpl('nav.html'), 1)))


def current_view(path, reference=''):
    if path == '/watchlist':
        return current(_tpl('directory.html').replace('</main>', '<a class="source watch-tools" href="/watchlist/tools">Portfolio, alerts and news</a></main>'), 'Watchlist | Artha', 'Track saved companies and prices.', path,
                       styles=('current', 'browse'), scripts=('directory',), private=True)
    if path == '/api-docs':
        api = _tpl('api.html').replace('href="/api-docs"', 'href="#endpoints"').replace('Read API docs', 'Full API reference')
        api = api.replace('<h2>Public API<span>.</span></h2>', '<h1>Public API<span>.</span></h1>')
        body = '<main id="main">' + api + _tpl('developer.html') + '<div class="wrap api-reference">'+reference+'</div></main>'
        return current(body, 'Public API | Artha', 'Indian equity research for developers and agents.', path,
                       styles=('style','site','chrome-pages','current'), scripts=('examples',), page='current artha-chrome api-docs')
    title = {'/login':'Log in', '/signup':'Sign up', '/profile':'Profile'}[path]
    return current(_tpl('account.html'), title+' | Artha', 'Manage your Artha account.', path,
                   styles=('current', 'account'), scripts=('account',), private=True)


def simple(title, description, path, body, noindex=False, page=''):
    css = ['style', 'site', 'navigation']
    if 'artha-chrome' in page:
        css.append('chrome-pages')
    if 'workspace-account' in page:
        css.append('account-workspace')
    return current('<main id="main" class="wrap prose-page">'+body+'</main>', title, description, path,
                   styles=css, page='service '+page, private=noindex)


def breadcrumbs(items):
    base = site_url()
    nav = '<nav class="breadcrumbs" aria-label="Breadcrumb"><ol>' + ''.join(
        f'<li><a href="{escape(path, quote=True)}">{escape(name)}</a></li>' for name, path in items) + '</ol></nav>'
    return nav + structured({"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": i + 1, "name": name, "item": base + path} for i, (name, path) in enumerate(items)]})


def workspace_page(path, fallback='', title='Artha research workspace', description='Search, compare and explore Indian company research.'):
    content = _tpl('workspace.html')
    if fallback:
        content = content.replace('</main>', '<noscript>'+fallback+'</noscript></main>')
    return current(content, title, description, path,
                   styles=('style', 'workspace', 'integration', 'navigation', 'visual-research',
                           'visual-statements', 'company-research', 'screener', 'watchlist-feed', 'site'),
                   scripts=('workspace',), page='research-workspace service', private=path in ('/compare','/search','/watchlist/tools'))


def research_html(section):
    md = re.sub(r'^#\s+', '## ', section.get("markdown", ""), flags=re.M)
    # Keep the attribution in older snapshots when rendering publisher estimates.
    md = md.replace("Dated price target", "Publisher’s dated estimate")
    md = md.replace("an Artha fair value", "an Artha estimate")
    md = re.sub(r"\b(?:share-)?price target(s?)\b", r"share price forecast\1", md, flags=re.I)
    return safe_html(md)


def render_company(symbol, subview=None):
    row = next((r for r in registry() if r[0] == symbol), None)
    if not row:
        return None
    if subview not in (None, "news", "business"):
        return None
    _, name, sector, subtype, covered = row
    base_path = company_url(symbol)
    if subview == "news":
        path = f"{base_path}/news"
        title = f"{name} ({symbol}) Signal News & Exchange Filings | Artha"
        description = f"Latest curated NSE exchange filings, Reg 30 disclosures, and news signals for {name} ({symbol}) on Artha."
    elif subview == "business":
        path = f"{base_path}/business"
        title = f"{name} ({symbol}) Business Overview, Thesis & Shareholding | Artha"
        description = f"Business overview, summaries of exchange filings and NSE XBRL shareholding data for {name} ({symbol})."
    else:
        path = base_path
        title = f"{name} ({symbol}) Research, Financials & Charts | Artha"
        description = f"Explore {name} ({symbol}) on Artha: {'company research, financials, valuation and' if covered else ''} price charts and exchange announcements. {sector} research for Indian investors."
    research = load(f"research/{symbol}.json") or {}
    sections = research.get("sections", [])
    content = ''.join(f'<section data-research-name="{escape(s["name"], quote=True)}" data-server-rendered="true"><h2>{escape(s.get("title") or s["name"])}</h2>{research_html(s)}</section>' for s in sections)
    head = f'<h1 id="name">{escape(name)}</h1><p>NSE · {escape(symbol)} · {escape(sector)}</p>'
    crumbs = breadcrumbs([("Home","/"),("Companies","/companies"),(name,path)])
    sub = f' data-initial-subview="{subview}"' if subview else ''
    body = f'<main id="main"{sub} tabindex="-1"><div class="loading">{head}<p role="status">Loading research…</p></div><noscript>{crumbs}{content}</noscript></main>'
    scripts = ['research']
    if symbol == 'INFY':
        body += '<template id="detail-margin">' + _tpl('margin.html') + '</template>'
        scripts.append('infosys')
    page = current(body, title, description, path, page='research-workspace', scripts=scripts,
                   styles=('style','workspace','integration','navigation','company-research','visual-research',
                           'visual-statements','company-current','report','inline'))
    return page.replace('</head>', structured({"@context": "https://schema.org", "@type": "Corporation", "name": name, "tickerSymbol": f"NSE:{symbol}", "url": site_url() + path}) + '</head>', 1)


def render_home():
    html = current(_tpl('home.html').replace('{{api}}', _tpl('api.html')),
                   'Artha — Know what you own | Indian Stock Research Engine & NSE Stock Screener',
                   'Research Indian companies, financial statements, valuation, analyst targets and exchange filings.',
                   '/', styles=('current',), scripts=('infosys','examples'))
    base = site_url()
    schema = [
        {"@context": "https://schema.org", "@type": "Organization", "@id": base + "/#organization", "name": "Artha", "url": base, "logo": base + "/social-card.png"},
        {"@context": "https://schema.org", "@type": "WebSite", "@id": base + "/#website", "name": "Artha", "url": base,
         "potentialAction": {"@type": "SearchAction", "target": base + "/companies?q={search_term_string}", "query-input": "required name=search_term_string"}},
    ]
    return html.replace('</head>', structured(schema) + '</head>')


def screener_page():
    rows = registry()
    total, covered = len(rows), sum(1 for r in rows if r[4])
    links = ''.join(f'<li><a href="{company_url(r[0])}">{escape(r[1])} ({escape(r[0])})</a></li>' for r in [r for r in rows if r[4]][:20])
    desc = f"Screen {total} NSE-listed Indian stocks ({covered} with full research) by ROE, ROCE, P/E, P/B, debt and cash conversion."
    body = breadcrumbs([("Home", "/"), ("Stock Screener", "/screener")]) + f'<h1>Indian Stock Screener</h1><p>{escape(desc)}</p><ul>{links}</ul>'
    html = workspace_page('/screener', body, f'Indian Stock Screener — Screen {total} NSE Stocks | Artha', desc)
    return html.replace('</head>', structured({"@context": "https://schema.org", "@type": "WebApplication", "name": "Artha Indian Stock Screener", "url": site_url() + "/screener", "applicationCategory": "FinanceApplication", "operatingSystem": "All"}) + '</head>', 1)


def directory():
    rows = registry()
    body = breadcrumbs([("Home", "/"), ("Companies", "/companies")]) + '<h1>Indian companies by sector</h1><p>Explore NSE-listed companies and their research coverage.</p>'
    for sector in sorted({r[2] for r in rows}):
        body += f'<section><h2>{escape(sector)}</h2><ul class="company-directory">'
        body += ''.join(f'<li><a href="{company_url(r[0])}">{escape(r[1])} ({escape(r[0])})</a>{" — Full research" if r[4] else ""}</li>' for r in rows if r[2] == sector)
        body += '</ul></section>'
    return workspace_page('/companies', body, 'NSE Company Directory by Sector | Artha',
                          f'Explore {len(rows)} NSE-listed equities organized across Indian industry sectors with fundamental research, financial statements, valuation models, and NSE filings on Artha.')


def sector_slug(name):
    return re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-')


def _median(vals):
    s = sorted(vals)
    return s[len(s) // 2] if s else None


def sectors_index():
    rows = registry()
    sc = _screener_map()
    cards = []
    for sec in sorted({r[2] for r in rows}):
        sec_rows = [r for r in rows if r[2] == sec]
        cov = sum(1 for r in sec_rows if r[4])
        pes = [sc[r[0]]['pe'] for r in sec_rows if r[0] in sc and sc[r[0]].get('pe') and sc[r[0]]['pe'] > 0]
        roes = [sc[r[0]]['roe'] for r in sec_rows if r[0] in sc and sc[r[0]].get('roe') is not None]
        med_pe = f'{_median(pes):.1f}x' if pes else '—'
        med_roe = f'{_median(roes):.1f}%' if roes else '—'
        noun = 'company' if len(sec_rows) == 1 else 'companies'
        cards.append(f'<li><a href="/sectors/{sector_slug(sec)}"><strong>{escape(sec)}</strong></a> · {len(sec_rows)} {noun} ({cov} full research) · Median P/E {med_pe} · Median ROE {med_roe}</li>')
    body = breadcrumbs([("Home", "/"), ("Sectors", "/sectors")]) + f'<h1>Indian Equity Sectors</h1><p>Explore all {len(cards)} NSE sectors covered on Artha with median valuation multiples, ROE benchmarks, and company research links.</p><ul>{"".join(cards)}</ul>'
    html = simple('NSE Sectors — Valuation & Fundamental Benchmarks | Artha',
                  f'Browse {len(rows)} NSE stocks across {len(cards)} Indian sectors by median P/E, ROE, and research coverage.', '/sectors', body)
    return html.replace('</head>', structured({"@context": "https://schema.org", "@type": "CollectionPage", "name": "Indian Equity Sectors", "url": site_url() + "/sectors"}) + '</head>', 1)


def render_sector(slug):
    rows = registry()
    sector = next((r[2] for r in rows if sector_slug(r[2]) == slug), None)
    if not sector:
        return None
    sec_rows = [r for r in rows if r[2] == sector]
    sc = _screener_map()
    sec_rows.sort(key=lambda r: (not r[4], -(sc.get(r[0], {}).get('marketCapCr') or 0), r[1]))
    pes = [sc[r[0]]['pe'] for r in sec_rows if r[0] in sc and sc[r[0]].get('pe') and sc[r[0]]['pe'] > 0]
    roes = [sc[r[0]]['roe'] for r in sec_rows if r[0] in sc and sc[r[0]].get('roe') is not None]
    cov = sum(1 for r in sec_rows if r[4])
    noun = 'company' if len(sec_rows) == 1 else 'companies'
    stats = f'<p><b>{len(sec_rows)}</b> NSE {noun} ({cov} Full Research) · Median P/E <b>{f"{_median(pes):.1f}x" if pes else "—"}</b> · Median ROE <b>{f"{_median(roes):.1f}%" if roes else "—"}</b> · <a href="/screener?sector={quote(sector)}">Screen {escape(sector)} stocks →</a></p>'
    items = ''.join(f'<li><a href="{company_url(r[0])}">{escape(r[1])} ({escape(r[0])})</a>{" — Full research" if r[4] else ""}</li>' for r in sec_rows)
    desc = f'{sector} sector on Artha: {len(sec_rows)} NSE {noun} ({cov} with full research), median P/E and ROE benchmarks, financial statements, and filings.'
    body = breadcrumbs([("Home", "/"), ("Sectors", "/sectors"), (sector, f"/sectors/{slug}")]) + f'<h1>{escape(sector)} Stocks &amp; Research</h1>{stats}<ul class="company-directory">{items}</ul>'
    html = simple(f'{sector} Stocks — NSE Research & Screener | Artha', desc, f'/sectors/{slug}', body)
    return html.replace('</head>', structured({"@context": "https://schema.org", "@type": "CollectionPage", "name": f"{sector} Stocks", "url": site_url() + f"/sectors/{slug}"}) + '</head>', 1)


def sitemap():
    base = site_url()
    rows = registry()
    # Vercel resets file mtimes on build, so the registry mtime reads as 2018; use the build day instead.
    lastmod = datetime.now(timezone.utc).date().isoformat()
    sec_paths = [f"/sectors/{sector_slug(s)}" for s in sorted({r[2] for r in rows})]
    ipo_paths = [f"/ipos/{r['slug']}" for r in (load("ipos.json", {}) or {}).get("ipos", []) if r.get("slug")]
    paths = ["/", "/screener", "/companies", "/sectors", "/ipos", "/api-docs", "/pricing", "/feedback", "/privacy", "/contact"] + sec_paths + ipo_paths + [company_url(r[0]) for r in rows]
    return '<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' + ''.join(f'<url><loc>{escape(base + path)}</loc><lastmod>{lastmod}</lastmod></url>' for path in paths) + '</urlset>'


def robots():
    bots = ("GPTBot", "CCBot", "ClaudeBot", "Google-Extended", "Bytespider", "Amazonbot")
    return ("User-agent: *\nDisallow: /account\nDisallow: /api/\nAllow: /\n\n"
            + "".join(f"User-agent: {bot}\nDisallow: /\n\n" for bot in bots)
            + f"Sitemap: {site_url()}/sitemap.xml\n")


def not_found():
    return simple("Page not found | Artha", "Find Indian company research in the Artha company directory.", "/404", '<h1>Page not found</h1><p>This page may have moved, or the address may be incorrect.</p><p><a href="/companies">Find a company</a> or <a href="/">return to Artha</a>.</p>', True)
