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
import live_eod
from research_data import safe_html

ROOT = Path(__file__).resolve().parent
DEFAULT_SITE = "https://artha-ruddy.vercel.app"


def site_url():
    return (os.environ.get("SITE_URL") or DEFAULT_SITE).strip().rstrip("/")


SITE = site_url()


@lru_cache(maxsize=8)
def _tpl(name):
    return (ROOT / name).read_text(encoding="utf-8")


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


def embed(value):
    """A page's own data, inline, so the browser never fetches the raw files."""
    return '<script type="application/json" id="page-data">' + json.dumps(value, separators=(",", ":")).replace("<", "\\u003c") + '</script>'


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


def _links_span(html):
    m = re.search(r'<div\s+class="links">', html)
    if not m:
        return None
    depth = 1
    for tag in re.finditer(r'<(/?)div\b[^>]*>', html[m.end():]):
        depth += -1 if tag.group(1) else 1
        if depth == 0:
            return m.end(), m.end() + tag.start()
    return None


def enhance(html, title, description, path, noindex=False):
    span = _links_span(html)
    if span:
        s, e = span
        html = html[:s] + re.sub(r'<a\b[^>]*href="/companies"[^>]*>Companies</a>', '', html[s:e]) + html[e:]
    html = re.sub(r'<title>.*?</title>', '', html, flags=re.S)
    html = re.sub(r'<meta name="description"[^>]*>', '', html)
    is_chrome = 'class="artha-chrome' in html
    if is_chrome:
        html = html.replace('<meta charset="utf-8">', '<meta charset="utf-8"><script src="/research-theme.js"></script>', 1)
        html = html.replace('<a class="logo" href="/">Artha<span>.</span></a>', '<a class="logo" href="/"><span class="brand-pip" aria-hidden="true"></span>Artha<span>.</span></a>', 1)
    html = html.replace('<head>', '<head><base href="/">' + metadata(title, description, path, noindex))
    extra_css = '<link rel="stylesheet" href="/chrome-pages.css?v=sub5">' if is_chrome else ''
    html = html.replace('</head>', f'<link rel="icon" href="/favicon.svg" type="image/svg+xml"><link rel="stylesheet" href="/site.css?v=sub5"><link rel="stylesheet" href="/navigation.css">{extra_css}<script type="module" src="/site.js?v=sub5"></script></head>')
    nav_search_html = '<div class="nav-search"><input type="search" id="global-nav-search" placeholder="Search NSE stocks…" autocomplete="off" aria-label="Search NSE companies"><kbd>/</kbd><ul class="nav-search-dd" hidden></ul></div>'
    if 'id="global-nav-search"' not in html:
        if 'href="/search"' in html:
            html = re.sub(r'<a\b[^>]*href="/search"[^>]*>.*?</a>', nav_search_html, html, count=1, flags=re.S)
        else:
            html = html.replace('<div class="links">', '<div class="links">' + nav_search_html + '<a href="/screener">Screener</a><a href="/watchlist">Watchlist</a><a href="/ipos">IPOs</a><a href="/api-docs">API Docs</a><a href="/pricing">Pricing</a>', 1)
    if 'class="workspace-account"' in html:
        html = html.replace('</head>', '<link rel="stylesheet" href="/account-workspace.css?v=p4"></head>')
    theme_bar = '<div class="research-theme-bar" role="group" aria-label="Theme"><button type="button" data-theme-opt="light" aria-pressed="false">Light · Ribbon Glass</button><button type="button" data-theme-opt="dark" aria-pressed="true">Obsidian &amp; Chrome</button></div>' if is_chrome else ''
    actions = f'{theme_bar}<a href="/feedback">Feedback</a><a class="btn btn--ghost" href="/account" data-account-link>Sign in</a>'
    span = _links_span(html)
    if span:
        html = html[:span[1]] + actions + html[span[1]:]
    footer = '<div class="utility-bar"><div class="wrap utility-links"><a href="/companies">All companies</a><a href="/sectors">Sectors</a><a href="/ipos">IPOs</a><a href="/api-docs">API Docs</a><a href="/pricing">Pricing</a><a href="/feedback">Feedback</a><a href="/privacy">Privacy</a><a href="/contact">Contact</a><button type="button" data-cookie-settings>Cookie settings</button></div></div>'
    return html.replace('</body>', footer + '</body>')


def simple(title, description, path, body, noindex=False, page=''):
    html = '''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><link rel="stylesheet" href="/style.css"></head><body''' + (f' class="{page}"' if page else '') + '''>
<a class="skip" href="#main">Skip to content</a><nav><div class="wrap"><a class="logo" href="/">Artha<span>.</span></a><div class="links"><a href="/companies">Companies</a></div></div></nav>
<main id="main" class="wrap prose-page">''' + body + '</main></body></html>'
    return enhance(html, title, description, path, noindex)


def breadcrumbs(items):
    base = site_url()
    nav = '<nav class="breadcrumbs" aria-label="Breadcrumb"><ol>' + ''.join(
        f'<li><a href="{escape(path, quote=True)}">{escape(name)}</a></li>' for name, path in items) + '</ol></nav>'
    return nav + structured({"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": i + 1, "name": name, "item": base + path} for i, (name, path) in enumerate(items)]})


def _company_skeleton():
    return '''<div class="cr-page ar-skel-shell" role="status" aria-label="Loading company research">
<div class="ar-skel-card ar-skel-head"><div class="ar-skel-row"><div class="ar-skel-line w-40 h-28"></div><div class="ar-skel-line w-20 h-28"></div></div><div class="ar-skel-line w-60"></div><div class="ar-skel-tabs"><span></span><span></span><span></span><span></span><span></span></div></div>
<div class="ar-skel-grid"><div class="ar-skel-card ar-skel-tall"></div><div class="ar-skel-card ar-skel-tall"></div></div>
</div>'''


def workspace_page(path, fallback='', title='Artha research workspace', description='Search, compare and explore Indian company research.'):
    html = _tpl('workspace.html')
    html = html.replace('<meta charset="utf-8">', '<meta charset="utf-8"><script src="/research-theme.js"></script>', 1)
    subview_match = re.search(r'data-initial-subview="(news|business)"', fallback or '')
    if subview_match:
        html = html.replace('<body class="research-workspace">', f'<body class="research-workspace" data-initial-subview="{subview_match.group(1)}">', 1)
    if '<main' in fallback:
        data = re.search(r'<script type="application/json" id="page-data">.*?</script>', fallback, re.S)
        if data:
            html = html.replace('</body>', data[0] + '</body>')
        fallback = re.search(r'<main\b[^>]*>(.*?)</main>', fallback, re.S)[1]
    loading = '<div class="loading" role="status">Loading your research workspace…</div>'
    if path in ('/companies', '/screener') and fallback:
        fallback = loading + '<noscript>' + fallback + '</noscript>'
    elif path.startswith('/companies/') and fallback:
        fallback = _company_skeleton() + '<noscript>' + fallback + '</noscript>'
    if fallback:
        html = html.replace(loading, fallback)
    return enhance(html, title, description, path, path in ('/compare', '/watchlist', '/search'))


def research_html(section):
    md = re.sub(r'^#\s+', '## ', section.get("markdown", ""), flags=re.M)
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
        description = f"Business model summary, key investment merits and risks, and official NSE XBRL shareholding for {name} ({symbol})."
    else:
        path = base_path
        title = f"{name} ({symbol}) Research, Financials & Charts | Artha"
        description = f"Explore {name} ({symbol}) on Artha: {'company research, financials, valuation and' if covered else ''} price charts and exchange announcements. {sector} research for Indian investors."
    html = _tpl("company.html")
    html = re.sub(r'<h1 id="name">.*?</h1>', f'<h1 id="name">{escape(name)}</h1>', html)
    sub_attr = f' data-initial-subview="{subview}"' if subview else ''
    html = html.replace('<body class="company-page">', f'<body class="company-page" data-symbol="{escape(symbol, quote=True)}"{sub_attr}>')
    html = html.replace('<div class="sub" id="sub"></div>', f'<div class="sub" id="sub">NSE: {escape(symbol)} · {escape(sector)} · {escape(subtype.replace("_", " ").lower())}</div>')
    bars = load(f'prices/{symbol}.json', []) or []
    if bars:
        last = bars[-1]
        day = datetime.fromtimestamp(last[0], timezone.utc).date().isoformat()
        html = html.replace('<div class="price" id="price"></div>', f'<div class="price" id="price"><b>₹{last[4]:,.2f}</b><div class="sub">Exported close on {day}</div></div>')
    html = html.replace('<div class="head">', breadcrumbs([("Home", "/"), ("Companies", "/companies"), (name, path)]) + '<div class="head">', 1)
    research = load(f"research/{symbol}.json")
    sections = (research or {}).get("sections", [])
    content = ''.join(f'<section data-research-name="{escape(s["name"], quote=True)}" data-server-rendered="true"><h2>{escape(s.get("title") or s["name"])}</h2>{research_html(s)}</section>' for s in sections)
    if not content:
        content = f'<h2>About this listing</h2><p>{escape(name)} is listed in Artha’s {escape(sector)} directory. Full research is being prepared. Price charts and exchange announcements are available where exported.</p>'
    html = html.replace('<div class="section" id="section"></div>', f'<div class="section" id="section">{content}</div>')
    peers = [r for r in registry() if r[3] == subtype and r[0] != symbol][:8]
    links = '<aside class="related"><h2>Explore related companies</h2><ul>' + ''.join(f'<li><a href="{company_url(r[0])}">{escape(r[1])}</a></li>' for r in peers) + '</ul></aside>' if peers else ''
    html = html.replace('<footer>', links + '<footer>', 1)
    html = html.replace('</body>', embed({"registry": [row, *peers], "registryPartial": True, "research": research, "bars": bars, "news": load(f"news/{symbol}.json")}) + '</body>')
    page = workspace_page(path, html, title, description)
    return page.replace('</head>', structured({"@context": "https://schema.org", "@type": "Corporation", "name": name, "tickerSymbol": f"NSE:{symbol}", "url": site_url() + path}) + '</head>', 1)


def render_home():
    html = _tpl("index.html")
    rows = registry()
    links = '<div class="directory-teaser"><h2>Explore company research</h2><ul>' + ''.join(
        f'<li><a href="{company_url(r[0])}">{escape(r[1])}</a></li>' for r in rows if r[4]) + '</ul><a href="/companies">Browse every company by sector</a></div>'
    html = html.replace('<div id="sectors"></div>', '<div id="sectors">' + links + '</div>')
    featured = ("HDFCBANK", "SUNPHARMA", "BSE")
    views = {}
    bars = {}
    latest_news = {}
    for s in featured:
        res = load(f"research/{s}.json") or {}
        keep = ("Summary", "Annual", "Balance sheet", "Cash flow", "Ratios", "Sources")
        views[s] = {"sections": [{"name": x["name"], "markdown": x["markdown"] if x["name"] in keep else ""} for x in res.get("sections", [])]}
        raw_bars = live_eod.merge_cached_bars(s, load(f"prices/{s}.json", []) or [])
        if raw_bars:
            step = max(1, len(raw_bars) // 24)
            sampled = [round(r[4], 2) for r in raw_bars[::step]]
            if raw_bars[-1][4] != sampled[-1]:
                sampled.append(round(raw_bars[-1][4], 2))
            bars[s] = {"series": sampled, "last": raw_bars[-1], "first": raw_bars[0]}
        n = load(f"news/{s}.json") or []
        if n:
            latest_news[s] = n[0]
    html = html.replace('</body>', embed({"registry": rows, "subtypes": load("subtypes.json", {}), "research": views,
                                          "bars": bars, "latestNews": latest_news, "news": (load("news/HDFCBANK.json") or [])[:1]}) + '</body>')
    base = site_url()
    schema = [
        {"@context": "https://schema.org", "@type": "Organization", "@id": base + "/#organization", "name": "Artha", "url": base, "logo": base + "/social-card.png"},
        {"@context": "https://schema.org", "@type": "WebSite", "@id": base + "/#website", "name": "Artha", "url": base,
         "potentialAction": {"@type": "SearchAction", "target": base + "/companies?q={search_term_string}", "query-input": "required name=search_term_string"}},
    ]
    html = html.replace('</head>', structured(schema) + '</head>')
    return enhance(html, "Artha — Indian Stock Research Engine & NSE Stock Screener",
                   f"Fundamental research engine and stock screener for {len(rows)} NSE-listed Indian companies: intrinsic value models, financial statements, shareholding patterns, and NSE filings.", "/")


def screener_page():
    rows = registry()
    total, covered = len(rows), sum(1 for r in rows if r[4])
    links = ''.join(f'<li><a href="{company_url(r[0])}">{escape(r[1])} ({escape(r[0])})</a></li>' for r in [r for r in rows if r[4]][:20])
    desc = f"Screen {total} NSE-listed Indian stocks ({covered} with full research) by Artha Fair Value upside, ROE, ROCE, P/E, P/B, debt, cash conversion, and analyst targets."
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
        cards.append(f'<li><a href="/sectors/{sector_slug(sec)}"><strong>{escape(sec)}</strong></a> · {len(sec_rows)} companies ({cov} full research) · Median P/E {med_pe} · Median ROE {med_roe}</li>')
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
    stats = f'<p><b>{len(sec_rows)}</b> NSE companies ({cov} Full Research) · Median P/E <b>{f"{_median(pes):.1f}x" if pes else "—"}</b> · Median ROE <b>{f"{_median(roes):.1f}%" if roes else "—"}</b> · <a href="/screener?sector={quote(sector)}">Screen {escape(sector)} stocks →</a></p>'
    items = ''.join(f'<li><a href="{company_url(r[0])}">{escape(r[1])} ({escape(r[0])})</a>{" — Full research" if r[4] else ""}</li>' for r in sec_rows)
    desc = f'{sector} sector on Artha: {len(sec_rows)} NSE companies ({cov} with full research), median P/E and ROE benchmarks, financial statements, and filings.'
    body = breadcrumbs([("Home", "/"), ("Sectors", "/sectors"), (sector, f"/sectors/{slug}")]) + f'<h1>{escape(sector)} Stocks &amp; Research</h1>{stats}<ul class="company-directory">{items}</ul>'
    html = simple(f'{sector} Stocks — NSE Research &amp; Screener | Artha', desc, f'/sectors/{slug}', body)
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
    return f"User-agent: *\nAllow: /\nDisallow: /account\nDisallow: /api/\n\nSitemap: {site_url()}/sitemap.xml\n"


def not_found():
    return simple("Page not found | Artha", "Find Indian company research in the Artha company directory.", "/404", '<h1>Page not found</h1><p>This page may have moved, or the address may be incorrect.</p><p><a href="/companies">Find a company</a> or <a href="/">return to Artha</a>.</p>', True)
