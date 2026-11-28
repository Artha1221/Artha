"""Read the isolated, public Artha snapshot. No network or credentials."""
import json
import re
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit
from research_forward import eps_reference, sections as forward_sections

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


def period(text):
    m = re.fullmatch(r'FY(\d{2})', text)
    if m:
        return '20' + m[1] + '-03'
    m = re.fullmatch(r'(Mar|Dec) (\d{4})', text)
    return m[2] + ('-03' if m[1]=='Mar' else '-12') if m else None


def safe_html(text):
    text = re.sub(r'^([^|\n].*)\n(?=\|)', r'\1\n\n', text, flags=re.M)
    html = markdown.markdown(text, extensions=['tables', 'fenced_code'])
    return bleach.clean(html, tags=set(bleach.sanitizer.ALLOWED_TAGS) | {'p','h1','h2','h3','h4','h5','ul','ol','li','strong','em','a','table','thead','tbody','tr','th','td','blockquote','code','pre','hr','br'},
                        attributes={'a': ['href', 'title'], 'th': ['align'], 'td': ['align']}, protocols=['https','http','mailto'], strip=True)


def family(row):
    return FINANCIAL_PROFILES.get(row[0], {}).get('family') or IT_PROFILES.get(row[0], {}).get('family') or CONSTRUCTION_PROFILES.get(row[0], 'Banks' if row[3] in ('PRIVATE_BANK', 'PSU_BANK') else row[3])


def news_items(items):
    result = []
    for item in items:
        text = ' '.join((item.get('summary') or item.get('text') or '').split())
        text = re.sub(r'\bhas informed the Exchange (?:regarding|about)\b', 'announced', text)
        text = re.sub(r'\bhas informed the Exchange that\b', 'said that', text)
        # Keep full sentences; periods inside figures and common names do not end a sentence.
        sentences = re.split(r'(?<!\bLtd\.)(?<!\bMr\.)(?<!\bDr\.)(?<!\bRs\.)(?<=[.!?])\s+(?=[A-Z₹])',text)
        url = item.get('url') or item.get('pdf') or ''
        try:
            source = urlsplit(url)
            valid = source.scheme in ('https','http') and bool(source.netloc)
        except ValueError:
            valid = False
        if text and valid:
            result.append({**item, 'summary':' '.join(sentences[:3]), 'url':url})
    return result


@lru_cache(maxsize=600)
def company(symbol):
    row = next((r for r in REGISTRY if r[0] == symbol), None)
    if not row:
        raise KeyError(symbol)
    research = read(DATA / 'research' / (symbol + '.json'), {})
    sections = research.get('sections', [])
    fiscal_end = (FINANCIAL_PROFILES.get(symbol) or IT_PROFILES.get(symbol, {})).get('fiscal_year_end_month', 3)
    annual, ratios = {}, {}
    for section in sections:
        if section['name'] not in ('Annual','Ratios','Cash flow','Balance sheet','Birlasoft','Zensar','eClerx','Cash conversion'):
            continue
        # IT exports keep the statements together under the company short name.
        for table in tables(section['markdown']):
            header = table[0]
            cols = {i: p for i,h in enumerate(header) if (p := period(h)) and int(p[-2:]) == fiscal_end}
            if len(cols) < (1 if row[3] == 'IT_SERVICES' or symbol in FINANCIAL_PROFILES else 2):
                continue
            destination = ratios if section['name'] == 'Ratios' else annual
            for values in table[1:]:
                label = plain(values[0])
                for i, p in cols.items():
                    if i < len(values) and number(values[i]) is not None:
                        destination.setdefault(p, {}).setdefault(label, values[i])
    if row[3] == 'IT_SERVICES':
        annual = {p: values for p, values in annual.items() if 'Sales' in values or 'Revenue' in values}
    if symbol in FINANCIAL_PROFILES:
        annual = {p:values for p,values in annual.items() if financial_metrics(row[3])[0][0] in values}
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
            'basis':basis, 'bars':bars, 'news':news_items(read(DATA/'news'/(symbol+'.json'), [])),
            'reviewedSourceFacts':REVIEWED_SOURCE_FACTS.get(symbol),
            'scenarioAvailable': any(s['name']=='Model assumptions' for s in displayed) or symbol in EXECUTION_INPUTS or symbol in LENDER_INPUTS or bool(eps_reference(symbol, FORWARD)),
            'forwardAvailable': bool(FORWARD.get('companies', {}).get(symbol)),
            'financialMetrics':financial_metrics(row[3]) if symbol in FINANCIAL_PROFILES else []}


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
