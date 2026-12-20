"""Read the isolated, public Artha snapshot. No network or credentials."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
import math
import re
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit
from research_forward import eps_reference, sections as forward_sections
import live_eod
import live_market
import signal_news
import valuation_bands

import bleach
import markdown

ROOT = Path(__file__).parent
DATA = ROOT / 'data'


def read(path, default=None):
    return json.loads(path.read_text(encoding='utf-8')) if path.exists() else default


def tables(text):
    result, current = [], []
    for line in text.splitlines() + ['']:
        if line.strip().startswith('|'):
            row = [c.strip() for c in line.strip().strip('|').split('|')]
            if not all(re.fullmatch(r'[:\-\s]+', c or '-') for c in row):
                current.append(row)
        elif current:
            result.append(current)
            current = []
    return result


def plain(text):
    text = re.sub(r'\[([^\]]+)\]\([^)]+\)', r'\1', text)
    return re.sub(r'[*_`#]', '', text).strip()


def number(text):
    try:
        return float(re.sub(r'[₹,%\s]', '', text.replace(',', '')))
    except (ValueError, AttributeError):
        return None


_MONTHS = {'Jan': '01', 'Feb': '02', 'Mar': '03', 'Apr': '04', 'May': '05', 'Jun': '06',
           'Jul': '07', 'Aug': '08', 'Sep': '09', 'Oct': '10', 'Nov': '11', 'Dec': '12'}


def period(text):
    m = re.fullmatch(r'FY(\d{2})', text)
    if m:
        return '20' + m[1] + '-03'
    m = re.fullmatch(r'([A-Za-z]{3}) (\d{4})', text)
    return m[2] + '-' + _MONTHS[m[1]] if (m and m[1] in _MONTHS) else None


def safe_html(text):
    text = re.sub(r'^([^|\n].*)\n(?=\|)', r'\1\n\n', text, flags=re.M)
    html = markdown.markdown(text, extensions=['tables', 'fenced_code'])
    return bleach.clean(html, tags=set(bleach.sanitizer.ALLOWED_TAGS) | {'p','h1','h2','h3','h4','h5','ul','ol','li','strong','em','a','table','thead','tbody','tr','th','td','blockquote','code','pre','hr','br'},
                        attributes={'a': ['href', 'title'], 'th': ['align'], 'td': ['align']}, protocols=['https','http','mailto'], strip=True)


def family(row):
    return FINANCIAL_PROFILES.get(row[0], {}).get('family') or IT_PROFILES.get(row[0], {}).get('family') or CONSTRUCTION_PROFILES.get(row[0], 'Banks' if row[3] in ('PRIVATE_BANK', 'PSU_BANK') else row[3])


def news_items(items, symbol='', name='', sector=''):
    return signal_news.clean_filings(items, symbol=symbol, name=name, sector=sector)


def extract_research_papers(symbol, sections):
    papers, seen = [], set()
    sources = FORWARD.get('sources', {})
    for entry in sorted(FORWARD.get('companies', {}).get(symbol, []), key=lambda e: sources.get(e['source'], {}).get('date', ''), reverse=True):
        src = sources.get(entry['source'], {})
        url = src.get('url') or ''
        title = src.get('title') or entry.get('kind') or 'Broker research note'
        publisher = src.get('publisher') or 'Research Desk'
        key = (publisher.lower(), title.lower())
        seen.add(key)
        if url:
            seen.add(url)
        val = entry.get('valuation') or {}
        target = val.get('target') if isinstance(val.get('target'), (int, float)) else None
        note = ' '.join(x for x in (entry.get('basis', ''), src.get('note', ''), entry.get('note', '')) if x).strip()
        stance = 'Buy' if re.search(r'\bbuy\b|\boutperform\b|\boverweight\b|\badd\b', note, re.I) else \
                 'Sell' if re.search(r'\bsell\b|\bunderperform\b|\breduce\b', note, re.I) else \
                 'Hold' if re.search(r'\bhold\b|\bneutral\b', note, re.I) else ''
        papers.append({
            'kind': entry.get('kind') or 'Broker Estimates',
            'publisher': publisher,
            'title': title,
            'date': src.get('date') or '',
            'url': url,
            'target': float(target) if target is not None else None,
            'horizon': val.get('basis') or '',
            'stance': stance,
            'thesis': note,
        })

    sec = next((s for s in (sections or []) if s.get('name') == 'Research'), None)
    if sec and sec.get('markdown'):
        blocks = re.split(r'(?=^###\s+)', sec['markdown'], flags=re.M)
        for block in blocks:
            hdr = re.match(r'^###\s+(.+)$', block, flags=re.M)
            if not hdr:
                continue
            head = hdr.group(1).strip()
            kv = {}
            summary_parts = []
            url = ''
            for tbl in tables(block):
                h0 = tbl[0][0].lower() if tbl and tbl[0] else ''
                for r in tbl[1:]:
                    if len(r) < 2:
                        continue
                    k_clean = plain(r[0])
                    v_raw = r[1]
                    m_url = re.search(r'\((https?://[^)\s]+)\)', v_raw)
                    if m_url and not url:
                        url = m_url.group(1)
                    v_clean = plain(v_raw)
                    if h0 in ('summary', 'key takeaways') or any(w in k_clean.lower() for w in ('thesis', 'overall view', 'profitability', 'margin', 'capital', 'growth', 'asset quality')):
                        summary_parts.append(f"{k_clean}: {v_clean}")
                    kv.setdefault(k_clean.lower(), v_clean)
            publisher = kv.get('publisher') or (head.split(':', 1)[-1].strip() if ':' in head else head)
            title = kv.get('title') or head
            key = (publisher.lower(), title.lower())
            if key in seen or (url and url in seen):
                continue
            seen.add(key)
            if url:
                seen.add(url)
            label = kv.get('label') or (head.split(':', 1)[0].strip() if ':' in head else 'Research Report')
            dt = kv.get('date') or ''
            tp_match = re.findall(r'(?:target\s*price|price\s*target|\btp\b)[^\n₹\d]{0,20}(?:₹|Rs\.?|INR)\s*([\d,]+(?:\.\d+)?)', block, re.I)
            target = float(tp_match[-1].replace(',', '')) if tp_match else None
            thesis = kv.get('thesis') or kv.get('overall view') or ' '.join(summary_parts[:2]) or ''
            papers.append({
                'kind': label,
                'publisher': publisher,
                'title': title,
                'date': dt,
                'url': url,
                'target': target,
                'horizon': kv.get('sebi registration') or '',
                'stance': 'Report',
                'thesis': thesis[:340],
            })
    return papers


def statement_values(research, subtype, fiscal_end=3, financial=False, min_cols=1):
    annual, ratios = {}, {}
    for section in research.get('sections', []):
        if section['name'] not in ('Annual','Ratios','Cash flow','Balance sheet','Birlasoft','Zensar','eClerx','Cash conversion'):
            continue
        # IT exports keep the statements together under the company short name.
        for table in tables(section['markdown']):
            header = table[0]
            cols = {i: p for i, h in enumerate(header) if (p := period(h)) and int(p[-2:]) == fiscal_end}
            if len(cols) < min_cols and research.get('autoGenerated'):
                parsed_cols = {i: p for i, h in enumerate(header) if (p := period(h))}
                if parsed_cols:
                    mons = {}
                    for i, p in parsed_cols.items():
                        mons.setdefault(p[-2:], []).append((i, p))
                    cols = dict(max(mons.values(), key=lambda g: (len(g), g[-1][1])))
            if len(cols) < min_cols:
                continue
            destination = ratios if section['name'] == 'Ratios' else annual
            for values in table[1:]:
                label = plain(values[0])
                for i, p in cols.items():
                    if i < len(values) and number(values[i]) is not None:
                        destination.setdefault(p, {}).setdefault(label, values[i])
    if subtype == 'IT_SERVICES':
        annual = {p: values for p, values in annual.items() if 'Sales' in values or 'Revenue' in values}
    if financial:
        annual = {p:values for p,values in annual.items() if financial_metrics(subtype)[0][0] in values}
    return annual, ratios


@lru_cache(maxsize=600)
def _company_base(symbol):
    row = next((r for r in REGISTRY if r[0] == symbol), None)
    if not row:
        raise KeyError(symbol)
    research = read(DATA / 'research' / (symbol + '.json'), {})
    sections = research.get('sections', [])
    fiscal_end = (FINANCIAL_PROFILES.get(symbol) or IT_PROFILES.get(symbol, {})).get('fiscal_year_end_month', 3)
    financial = symbol in FINANCIAL_PROFILES
    annual, ratios = statement_values(research, row[3], fiscal_end, financial,
                                      min_cols=1 if row[3] == 'IT_SERVICES' or financial else 2)
    observations = next((s['markdown'] for s in sections if s['name'] == 'Observations'), '')
    strengths, risks = [], []
    for table in tables(observations):
        pro_col = next((i for i,c in enumerate(table[0]) if 'Pro / Con' in c), None)
        if pro_col is None:
            continue
        for r in table[1:]:
            if len(r) > pro_col:
                item = {'title': plain(r[0]), 'detail': plain(' · '.join(r[pro_col+1:pro_col+3]))}
                if r[pro_col].lower().startswith('pro'): strengths.append(item)
                elif r[pro_col].lower().startswith(('con','watch','risk')): risks.append(item)
    for s in sections:
        if s['name'] in ('Prospects and risks',):
            for table in tables(s['markdown']):
                for r in table[1:]:
                    if len(r)>1:
                        (risks if any(w in r[0].lower() for w in ['risk','con','watch']) else strengths).append({'title':plain(r[0]),'detail':plain(' · '.join(r[1:]))})
    sources = next((s['markdown'] for s in sections if s['name'] == 'Sources'), '')
    if not sources:
        sources = '\n'.join(s['markdown'] for s in sections if 'input reconciliation' in s['name'])
    dates = sorted(set(re.findall(r'\b20\d{2}-\d{2}-\d{2}\b', sources)))
    bars = read(DATA / 'prices' / (symbol + '.json'), [])
    profile = next((s['markdown'] for s in sections if s['name'] == 'Profile and quote'), '')
    basis = 'Standalone' if 'standalone' in profile.lower() or family(row)=='Banks' else 'Consolidated' if 'consolidated' in profile.lower() else 'See filing'
    summary = next((s['markdown'] for s in sections if s['name'] == 'Summary'), observations)
    intro = ''
    for text in (observations, summary):
        for paragraph in re.split(r'\n\s*\n', text):
            if paragraph.strip() and not paragraph.lstrip().startswith(('#', '|', '- ', '* ', '```', 'Data as of')):
                intro = plain(paragraph.split('\n|', 1)[0])
                break
        if intro:
            break
    displayed = sections if sections else forward_sections(symbol, [], FORWARD)
    return {'symbol': symbol, 'name': row[1], 'sector':row[2], 'subtype':row[3], 'family':family(row), 'coverage': bool(sections),
            'sections': [{**s,'html':safe_html(s['markdown'])} for s in displayed], 'annual':annual, 'ratios':ratios,
            'strengths': strengths[:3], 'risks':risks[:3], 'intro':intro, 'sourceDates':dates,
            'basis':basis, 'bars':bars, 'news':news_items(read(DATA/'news'/(symbol+'.json'), []), symbol=symbol, name=row[1], sector=row[2]),
            'researchPapers': extract_research_papers(symbol, displayed),
            'reviewedSourceFacts':REVIEWED_SOURCE_FACTS.get(symbol),
            'scenarioAvailable': any(s['name']=='Model assumptions' for s in displayed) or symbol in EXECUTION_INPUTS or symbol in LENDER_INPUTS or bool(eps_reference(symbol, FORWARD)),
            'forwardAvailable': bool(FORWARD.get('companies', {}).get(symbol)),
            'financialMetrics':financial_metrics(row[3]) if symbol in FINANCIAL_PROFILES else []}


def _bar_date(bars):
    if not bars or not bars[-1]:
        return None
    return datetime.fromtimestamp(bars[-1][0], timezone.utc).date().isoformat()


def company(symbol, live=True):
    base = _company_base(symbol)
    if not live:
        bars = live_eod.merge_cached_bars(symbol, base['bars'])
        snap = live_market.cached_bundle(symbol)
        ref_price = bars[-1][4] if bars and len(bars[-1]) > 4 else None
        papers = live_market.merge_papers(base['researchPapers'], snap.get('reports') or [], ref_price=ref_price)
        consensus = live_market.compute_consensus(snap.get('consensus'), papers)
        press = live_market.cached_company_news(symbol)
        if press:
            press_clean = news_items(press, symbol=symbol, name=base['name'], sector=base['sector'])
            seen_urls = {x['url'] for x in base['news']}
            news = sorted(base['news'] + [p for p in press_clean if p['url'] not in seen_urls], key=lambda x: x.get('date', ''), reverse=True)
        else:
            news = base['news']
        price_date = _bar_date(bars)
        return {
            **base,
            'bars': bars,
            'priceDate': price_date,
            'asOfDate': price_date,
            'researchPapers': papers,
            'analystConsensus': consensus,
            'liveFundamentals': snap.get('fundamentals'),
            'news': news,
            'valuationBands': valuation_bands.build_valuation_bands(
                symbol, base['annual'], base['ratios'], bars, base['family'], snap.get('fundamentals')
            ),
            'shareholding': valuation_bands.get_shareholding(symbol),
        }

    with ThreadPoolExecutor(max_workers=4) as pool:
        f_bars = pool.submit(live_eod.merge_live_bars, symbol, base['bars'])
        f_news = pool.submit(live_market.merge_live_news, symbol, base['news'])
        f_press = pool.submit(live_market.fetch_company_news, symbol, base['name'])
        merged_bars = f_bars.result()
        ref_price = merged_bars[-1][4] if merged_bars and len(merged_bars[-1]) > 4 else None
        f_bundle = pool.submit(live_market.get_live_bundle, symbol, base['name'], ref_price=ref_price)
        live_news = f_news.result()
        press = f_press.result()
        bundle = f_bundle.result()

    papers = live_market.merge_papers(base['researchPapers'], bundle.get('reports') or [], ref_price=ref_price)
    consensus = live_market.compute_consensus(bundle.get('consensus'), papers)
    filings = base['news'] if live_news is base['news'] else news_items(live_news, symbol=symbol, name=base['name'], sector=base['sector'])
    if press:
        press_clean = news_items(press, symbol=symbol, name=base['name'], sector=base['sector'])
        seen_urls = {x['url'] for x in filings}
        news = sorted(filings + [p for p in press_clean if p['url'] not in seen_urls], key=lambda x: x.get('date', ''), reverse=True)
    else:
        news = filings
    price_date = _bar_date(merged_bars)
    return {
        **base,
        'bars': merged_bars,
        'priceDate': price_date,
        'asOfDate': price_date,
        'researchPapers': papers,
        'analystConsensus': consensus,
        'liveFundamentals': bundle.get('fundamentals'),
        'news': news,
        'valuationBands': valuation_bands.build_valuation_bands(
            symbol, base['annual'], base['ratios'], merged_bars, base['family'], bundle.get('fundamentals')
        ),
        'shareholding': valuation_bands.get_shareholding(symbol),
    }


REGISTRY = read(DATA / 'registry.json')
SUBTYPES = read(DATA / 'subtypes.json', {})
CONSTRUCTION_PROFILES = read(DATA / 'construction_profiles.json', {})
IT_PROFILES = read(DATA / 'it_services_profiles.json', {})
FINANCIAL_PROFILES = read(DATA / 'financial_services_profiles.json', {})
FORWARD = read(DATA / 'forward_research.json', {})
EXECUTION_INPUTS = read(DATA / 'construction_execution.json', {})
LENDER_INPUTS = read(ROOT / 'research_models/lender_equity_inputs.json', {})
REVIEWED_SOURCE_FACTS = read(DATA / 'reviewed_source_facts.json', {})


def financial_metrics(subtype):
    if subtype == 'LIFE_INSURANCE':
        labels = ['Gross premium income','Net profit','Renewal premium','Single premium','First-year premium','Net premium income']
    elif subtype == 'GENERAL_INSURANCE':
        labels = ['Gross premiums written','Net profit','Net premium earned','Net premiums written','Claims incurred']
    elif subtype == 'NBFC_HFC':
        labels = ['Revenue from operations','Net profit','Interest earned','Impairment of financial instruments','Loans on balance sheet','Total equity']
    else:
        labels = ['Revenue from operations','Net profit','Other income','Total equity']
    return [(label,(label,),'₹ crore') for label in labels]


def directory():
    return [{'symbol':r[0], 'name':r[1], 'sector':r[2], 'subtype':r[3], 'typeName':SUBTYPES.get(r[3],r[3].replace('_',' ').title()),
             'coverage':bool(r[4]), 'family':family(r), 'forwardAvailable':bool(FORWARD.get('companies', {}).get(r[0]))} for r in REGISTRY]


BANK_METRICS = [('Net interest income', ('Net interest income',), '₹ crore'), ('Profit after tax', ('Profit after tax','Net profit'), '₹ crore'),
                ('ROA', ('ROA','ROA (PAT / avg assets)'), '%'), ('ROE', ('ROE','ROE (PAT / avg equity)'), '%'),
                ('NIM · average total assets', ('NIM (net interest income ÷ average total assets)','NIM (NII / avg total assets)'), '%'),
                ('Credit-deposit ratio', ('Credit-deposit ratio',), '%')]
OPERATING_METRICS = [('Revenue', ('Sales','Revenue'), '₹ crore'), ('Operating margin', ('OPM %','Operating margin'), '%'),
                     ('Net profit', ('Net Profit','Net profit','Profit after tax'), '₹ crore'),
                     ('ROCE', ('ROCE %','ROCE'), '%'), ('ROE', ('ROE %','ROE'), '%'),
                     ('Operating cash flow', ('Cash from Operating Activity','Cash from operations'), '₹ crore')]
CONSTRUCTION_METRICS = OPERATING_METRICS + [
    ('CFO / positive PAT', ('CFO / positive PAT (x)',), 'x'),
    ('Current receivable days · year-end', ('Current receivable days (year-end)',), 'days'),
    ('Current trade receivables', ('Current trade receivables',), '₹ crore')]
IT_METRICS = [OPERATING_METRICS[0], ('EBITDA proxy margin', ('OPM %',), '%'), OPERATING_METRICS[2],
              ('Operating cash flow', ('Operating cash flow',), '₹ crore'),
              ('CFO / positive PAT', ('CFO / positive PAT (x)',), 'x'),
              ('Current trade-receivable days · year-end', ('Current trade-receivable days · year-end',), 'days')]


def metric(c, p, aliases):
    values = {**c['annual'].get(p,{}), **c['ratios'].get(p,{})}
    for alias in aliases:
        if alias in values:
            return values[alias]
    # Full bank labels sometimes carry the calculation basis after the name.
    for alias in aliases:
        for k,v in values.items():
            if k.startswith(alias+' ('):
                return v
    return None


@lru_cache(maxsize=1)
def _screener_snapshot():
    return read(DATA / 'screener.json', {'updatedAt': '', 'total': 0, 'covered': 0, 'sectors': [], 'methods': [], 'rows': []})


SCREENER_BOUNDS = [
    ('min_mcap', 'marketCapCr', 'min'),
    ('max_mcap', 'marketCapCr', 'max'),
    ('min_pe', 'pe', 'min'),
    ('max_pe', 'pe', 'max'),
    ('min_pb', 'pb', 'min'),
    ('max_pb', 'pb', 'max'),
    ('min_roe', 'roe', 'min'),
    ('min_roce', 'roce', 'min'),
    ('max_de', 'de', 'max'),
    ('min_opm', 'opm', 'min'),
    ('min_rev_growth', 'revGrowth', 'min'),
    ('min_pat_growth', 'patGrowth', 'min'),
    ('min_rev_cagr_3y', 'revCagr3Y', 'min'),
    ('max_from_52w_high', 'pctFrom52wHigh', 'max'),
    ('min_promoter', 'promoterPct', 'min'),
    ('min_cfo_pat', 'cfoPat', 'min'),
    ('min_artha_upside', 'arthaUpside', 'min'),
    ('max_artha_upside', 'arthaUpside', 'max'),
    ('min_analyst_upside', 'analystUpside', 'min'),
    ('min_analysts', 'analystCount', 'min'),
    ('min_prof_score', 'profScore', 'min'),
    ('min_solv_score', 'solvScore', 'min'),
]
SCREENER_SORT_KEYS = {
    'symbol', 'name', 'sector', 'typeName', 'price', 'chg1d', 'chg1y', 'pctFrom52wHigh',
    'marketCapCr', 'pe', 'fwdPe', 'pb', 'roe', 'roce', 'opm', 'netMargin',
    'de', 'revGrowth', 'patGrowth', 'revCagr3Y', 'cfoPat', 'fcfCr', 'promoterPct',
    'arthaFv', 'arthaUpside', 'analystTarget', 'analystUpside', 'analystCount',
    'profScore', 'solvScore',
}


def screener(params=None, *, snapshot=None):
    params = params or {}
    snap = _screener_snapshot() if snapshot is None else snapshot
    rows = snap.get('rows', [])
    q = (params.get('q') or '').strip().lower()
    sector = (params.get('sector') or '').strip()
    subtype = (params.get('subtype') or '').strip()
    method = (params.get('method') or '').strip()
    coverage = (params.get('coverage') or 'all').strip().lower()

    bounds = []
    for pkey, rkey, op in SCREENER_BOUNDS:
        raw = params.get(pkey)
        if raw is None or raw == '':
            continue
        try:
            val = float(raw)
        except (TypeError, ValueError) as exc:
            raise ValueError(f'Invalid numeric filter for {pkey}.') from exc
        if not math.isfinite(val):
            raise ValueError(f'Invalid numeric filter for {pkey}.')
        bounds.append((rkey, op, val))

    filtered = []
    for r in rows:
        if coverage == 'full' and not r.get('coverage'):
            continue
        if coverage == 'core' and r.get('coverage'):
            continue
        if sector and r.get('sector') != sector:
            continue
        if subtype and r.get('subtype') != subtype:
            continue
        if method and r.get('modelMethod') != method:
            continue
        if q and q not in f"{r.get('symbol','')} {r.get('name','')} {r.get('sector','')} {r.get('typeName','')}".lower():
            continue
        ok = True
        for rkey, op, val in bounds:
            rv = r.get(rkey)
            if rv is None or (op == 'min' and rv < val) or (op == 'max' and rv > val):
                ok = False
                break
        if ok:
            filtered.append(r)

    sort_key = params.get('sort') or ''
    if sort_key and sort_key in SCREENER_SORT_KEYS:
        reverse = (params.get('dir') or 'desc').lower() != 'asc'
        present = [r for r in filtered if r.get(sort_key) is not None]
        missing = [r for r in filtered if r.get(sort_key) is None]
        present.sort(
            key=lambda r: r[sort_key].lower() if isinstance(r[sort_key], str) else r[sort_key],
            reverse=reverse,
        )
        filtered = present + missing

    return {
        'updatedAt': snap.get('updatedAt', ''),
        'total': snap.get('total', len(rows)),
        'covered': snap.get('covered', 0),
        'matched': len(filtered),
        'sectors': snap.get('sectors', []),
        'methods': snap.get('methods', []),
        'rows': filtered,
    }


@lru_cache(maxsize=1)
def _signal_feed_snapshot():
    return read(DATA / 'signal_feed.json', {'updatedAt': '', 'items': []})


def signal_feed(params=None):
    params = params or {}
    raw_syms = [s.strip().upper() for s in (params.get('symbols') or '').split(',') if s.strip()]
    by_sym = {r[0]: r for r in REGISTRY}
    syms = [s for s in dict.fromkeys(raw_syms) if s in by_sym][:40]

    if syms:
        pool = []
        for s in syms:
            row = by_sym[s]
            raw = read(DATA / 'news' / f'{s}.json', []) or []
            pool.extend(news_items(raw, symbol=s, name=row[1], sector=row[2]))
            cached_press = live_market.cached_company_news(s)
            if cached_press:
                pool.extend(news_items(cached_press, symbol=s, name=row[1], sector=row[2]))
        pool.sort(key=lambda x: x.get('date') or '', reverse=True)
        updated_at = pool[0]['date'][:10] if pool and pool[0].get('date') else ''
        mode = 'watchlist'
    else:
        snap = _signal_feed_snapshot()
        pool = list(snap.get('items', []))
        updated_at = snap.get('updatedAt', '')
        mode = 'market'

    source = (params.get('source') or 'all').strip().lower()
    tag = (params.get('tag') or '').strip()
    q = (params.get('q') or '').strip().lower()
    include_noise = (params.get('include_noise') or '').strip().lower() in ('1', 'true', 'yes')

    try:
        limit = max(1, min(150, int(params.get('limit') or 40)))
        offset = max(0, int(params.get('offset') or 0))
    except ValueError as exc:
        raise ValueError('limit and offset must be integers.') from exc

    pre_noise = []
    for it in pool:
        if source != 'all' and it.get('sourceType', 'filing') != source:
            continue
        if tag and it.get('tag') != tag:
            continue
        if q and q not in f"{it.get('symbol','')} {it.get('name','')} {it.get('sector','')} {it.get('headline','')} {it.get('summary','')} {it.get('category','')}".lower():
            continue
        pre_noise.append(it)

    hidden_noise = sum(1 for it in pre_noise if it.get('isNoise'))
    matched = pre_noise if include_noise else [it for it in pre_noise if not it.get('isNoise')]
    tags = sorted({it.get('tag') for it in pool if it.get('tag') and (include_noise or not it.get('isNoise'))})

    return {
        'updatedAt': updated_at,
        'mode': mode,
        'total': len(pool),
        'matched': len(matched),
        'hiddenNoise': hidden_noise,
        'tags': tags,
        'items': matched[offset:offset + limit],
    }


def compare(symbols, selected_period=None):
    if not 2 <= len(symbols) <= 4 or len(set(symbols)) != len(symbols):
        raise ValueError('Choose two to four different companies.')
    cs = [company(s) for s in symbols]
    if len({c['family'] for c in cs}) != 1:
        raise ValueError('Choose the same business type for comparable metrics. Banks may be compared across ownership types.')
    if len({c['basis'] for c in cs}) != 1:
        raise ValueError('These filings have different consolidation bases. Choose companies with the same basis.')
    periods = sorted(set.intersection(*[set(c['annual']) for c in cs]))
    if not periods:
        raise ValueError('No common complete annual period is available. Choose companies with research coverage.')
    p = selected_period or periods[-1]
    if p not in periods:
        raise ValueError('Choose a common annual period from the list.')
    definitions = cs[0]['financialMetrics'] or (BANK_METRICS if cs[0]['family']=='Banks' else CONSTRUCTION_METRICS if cs[0]['sector']=='Construction' else IT_METRICS if cs[0]['subtype']=='IT_SERVICES' else OPERATING_METRICS)
    rows = [{'label':label, 'unit':unit, 'values':[metric(c,p,aliases) for c in cs]} for label,aliases,unit in definitions]
    return {'period':p,'periods':periods,'basis':cs[0]['basis'],'family':cs[0]['family'],'rows':rows,
            'metricNote': 'Financial statements retain their filed scope. Premiums, managed assets, payment volume and exchange turnover are not interchangeable with revenue. Issuer-defined operating KPIs remain in each company’s research.' if cs[0]['financialMetrics'] else 'Current receivable days exclude contract assets and non-current balances. CFO / PAT is omitted when PAT is not positive. Order books are not compared because their dates and scopes differ.' if cs[0]['sector']=='Construction' else 'NIM uses average total assets, not reported interest-earning assets.' if cs[0]['family']=='Banks' else 'EBITDA proxy is calculated from filed expenses; it is not adjusted EBIT. Trade-receivable days are a year-end ratio, not management DSO.' if cs[0]['subtype']=='IT_SERVICES' else '',
            'companies':[{'symbol':c['symbol'],'name':c['name'],'sourceDates':c['sourceDates']} for c in cs]}
