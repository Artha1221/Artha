"""Since-last-visit briefing from the published feed and company snapshots."""
import math
import re
from datetime import date, datetime, timedelta
from hashlib import sha256
from pathlib import Path

from live_eod import IST
from research_data import DATA, REGISTRY, number, period, plain, read, tables
from signal_news import clean_filings

_CORRECTION = re.compile(r'\b(revised|corrigendum|rectification|restated|clarification|revision to)\b', re.I)
_EVENT = re.compile(r'\b(board meeting intimation|notice of .*meeting|meeting schedule|earnings call invite)\b', re.I)
_METRICS = {
    'net profit': 'Profit after tax for the quarter.',
    'profit after tax': 'Profit after tax for the quarter.',
    'net interest income': 'Interest earned less interest paid.',
    'sales': 'Sales reported for the quarter.',
    'revenue from operations': 'Revenue from the company’s operating activities.',
    'opm %': 'Operating profit as a percentage of sales.',
}


def _day(value):
    try:
        stamp = datetime.fromisoformat(value)
        return (stamp.astimezone(IST) if stamp.tzinfo else stamp).date()
    except (TypeError, ValueError, OverflowError):
        return None


def _basis(text):
    return set(re.findall(r'\b(?:standalone|consolidated)\b', text.lower()))


def _quarter(label):
    # Number quarters from March, with Q1 FY27 ending in June 2026.
    fiscal = re.fullmatch(r'Q([1-4])\s*FY(\d{2})', label, re.I)
    if fiscal:
        return (1999 + int(fiscal[2])) * 4 + int(fiscal[1]) + 1
    month = period(label)
    if month and month[-2:] in ('03', '06', '09', '12') and not label.startswith('FY'):
        return int(month[:4]) * 4 + int(month[-2:]) // 3


def _matches_quarter(text, quarter):
    year, index = divmod(quarter - 1, 4)
    month = (index + 1) * 3
    end = date(year, month, 31 if month in (3, 12) else 30)
    dates = (end.isoformat(), end.strftime('%B %d, %Y'), end.strftime('%b %d, %Y'),
             end.strftime('%d %B %Y'), end.strftime('%d %b %Y'))
    fy = year + 1 if index else year
    fiscal = rf'Q{index or 4}\s*FY{fy % 100:02}'
    return re.search(r'\b(?:' + fiscal + '|(?:ended|ending) (?:' + '|'.join(dates) + r'))\b', text, re.I)


def _quarter_changes(sections, results, missing):
    quarterly = sections.get('Quarterly', {})
    data = tables(quarterly.get('markdown', ''))
    if not data or len(data[0][0]) < 3:
        missing.append('Two quarterly figures are unavailable.')
        return []
    header, *rows = data[0]
    profile = sections.get('Profile and quote', {}).get('markdown', '').split('|')[0]
    bases = _basis(' '.join([quarterly.get('title', ''), quarterly['markdown'], profile]))
    if len(bases) != 1:
        missing.append('Quarterly basis mismatch or unknown accounting basis. Comparison withheld.')
        return []
    previous, current = map(_quarter, header[-2:])
    if not previous or current != previous + 1:
        missing.append('The latest quarters are unrecognized or nonconsecutive. Comparison withheld.')
        return []

    # Period ends are not publication dates. Link only the filing for this quarter.
    match = next(((item, text) for item, text in results if _matches_quarter(text, current)), None)
    if not match:
        missing.append('Results filing and latest quarterly period could not be matched.')
        return []
    filing, text = match
    filing_bases = _basis(text)
    if filing_bases and bases.isdisjoint(filing_bases):
        missing.append('Accounting basis mismatch between results filing and quarterly figures.')
        return []
    if filing['isCorrection']:
        missing.append('Corrected quarterly figures need verification. Comparison withheld.')
        return []

    changes = []
    for row in rows:
        label = plain(row[0])
        meaning = _METRICS.get(label.lower())
        if not meaning or len(row) != len(header):
            continue
        old, new = map(plain, row[-2:])
        percent = label.lower() == 'opm %'
        if percent:
            if not (old.endswith('%') and new.endswith('%')):
                continue
            old, new = old[:-1], new[:-1]
        elif '₹ crore' not in header[0] or '%' in old + new:
            continue
        values = [number(old), number(new)]
        if not all(v is not None and math.isfinite(v) for v in values) or values[0] == values[1]:
            continue
        metric = label.lower().rstrip(' %').replace(' ', '-')
        changes.append(dict(filing, id=filing['id'] + '-' + metric,
                            kind='quarter_change', headline=label,
                            whatChanged=f'{label} from {header[-2]} to {header[-1]}',
                            previousValue=old, currentValue=new, unit='%' if percent else '₹ crore',
                            basis=next(iter(bases)).title(), significance=meaning,
                            companyTab=filing['companyTab'].split('#')[0] + '#financial-overview'))
    return changes


def _filings(symbol, rows, since, as_of, counts, missing):
    seen_urls, seen_titles = {}, {}
    unique = []
    for raw in rows:
        day = _day(raw.get('date'))
        if not day:
            missing.append('Filing date unavailable.')
            continue
        if not since < day <= as_of or raw.get('sourceType', 'filing') not in ('filing', 'event'):
            continue
        # Batch cleaning also merges different headlines with the same text prefix.
        try:
            cleaned = clean_filings([raw])
        except (AttributeError, TypeError, ValueError):
            cleaned = []
        if not cleaned or not cleaned[0]['url'].startswith('https://'):
            missing.append('Filing source unavailable.')
            continue
        row = cleaned[0]
        text = ' '.join((row['category'], row['headline'], row['summary'], row.get('text') or ''))
        correction = bool(_CORRECTION.search(text))
        event = row['sourceType'] == 'event' or bool(_EVENT.search(row['category']))
        if (row['isNoise'] or row['signal'] == 'noise') and not (correction or event):
            continue
        url = row['url']
        title = day, re.sub(r'[\W_]+', ' ', row['headline'].casefold()).strip()
        index = seen_urls.get(url, seen_titles.get(title))
        if index is None:
            index = len(unique)
            unique.append((row, day, text, correction, event))
        else:
            counts['duplicatesRemoved'] += 1
            if correction and not unique[index][3]:
                unique[index] = row, day, text, correction, event
        seen_urls[url] = seen_titles[title] = index

    items, results = [], []
    for row, day, text, correction, event in sorted(unique, key=lambda entry: entry[1], reverse=True):
        kind = 'revision' if correction else 'event' if event else 'filing'
        bases = _basis(text)
        item = {
            'id': symbol + '-' + sha256(row['url'].encode()).hexdigest()[:20],
            'kind': kind, 'date': day.isoformat(), 'headline': row['headline'],
            'whatChanged': row['summary'], 'previousValue': None, 'currentValue': None, 'unit': '',
            'basis': next(iter(bases)).title() if len(bases) == 1 else 'See filing',
            'isCorrection': correction, 'sourceUrl': row['url'],
            'significance': ('The disclosure mentions a revision or clarification.' if correction else
                             f"Company disclosure classified as {row['category']}."),
            'companyTab': f'/companies/{symbol}#filings-overview',
        }
        items.append(item)
        if not event and (row.get('group') == 'Results' or re.search(r'\bfinancial results?\b', text, re.I)):
            results.append((item, text))
    return items, results


def briefing(symbols, since=None, *, data_root=DATA, today=None, stale_days=7):
    if not 1 <= len(symbols) <= 40 or not all(re.fullmatch(r'[A-Z0-9][A-Z0-9&-]{0,19}', s) for s in symbols):
        raise ValueError('Choose 1 to 40 uppercase NSE symbols.')
    symbols = list(dict.fromkeys(symbols))
    start = _day(since)
    if since is not None and (not start or start.isoformat() != since):
        raise ValueError('Use YYYY-MM-DD for since.')
    today = today or datetime.now(IST).date()
    root = Path(data_root)
    try:
        feed = read(root / 'signal_feed.json')
        updated = _day(feed['updatedAt'])
        rows = feed['items']
        if not updated or updated > today or not isinstance(rows, list):
            raise ValueError
        if not all(isinstance(r, dict) and r.get('symbol') and _day(r.get('date')) for r in rows):
            raise ValueError
    except (OSError, ValueError, TypeError, KeyError):
        updated, rows = None, []
    as_of = updated or today
    start = start or as_of - timedelta(days=7)
    names = {r[0]: r[1] for r in REGISTRY}
    counts = dict(changes=0, revisions=0, duplicatesRemoved=0, missingSymbols=0)
    groups = []
    for symbol in symbols:
        missing, items, results, sections = [], [], [], {}
        if symbol not in names:
            missing.append(f'Unknown company symbol {symbol}.')
        else:
            try:
                news = read(root / 'news' / f'{symbol}.json')
                if not isinstance(news, list) or not all(isinstance(row, dict) and row.get('symbol', symbol) == symbol for row in news):
                    raise ValueError
            except (OSError, ValueError):
                missing.append('Company filings snapshot missing or unreadable.')
                news = []
            try:
                research = read(root / 'research' / f'{symbol}.json')
                if research.get('symbol', symbol) != symbol:
                    raise ValueError
                sections = {s['name']: s for s in research['sections']
                            if isinstance(s.get('markdown'), str) and isinstance(s.get('title', ''), str)}
                if not sections:
                    raise ValueError
            except (OSError, ValueError, KeyError, AttributeError, TypeError):
                missing.append('Company research snapshot missing or unreadable.')
            news.extend(row for row in rows if row['symbol'] == symbol)
            items, results = _filings(symbol, news, start, as_of, counts, missing)
        counts['missingSymbols'] += bool(missing)
        if results and sections:
            items.extend(_quarter_changes(sections, results, missing))
        counts['changes'] += len(items)
        counts['revisions'] += sum(item['isCorrection'] for item in items)
        groups.append(dict(symbol=symbol, name=names.get(symbol, symbol),
                           items=sorted(items, key=lambda item: item['date'], reverse=True),
                           missingData=list(dict.fromkeys(missing))))

    if not updated:
        status, note = 'outage', 'Signal feed missing or unreadable. Coverage cannot be confirmed.'
    elif (today - updated).days > stale_days:
        status, note = 'stale', f'Stale signal feed. Showing last known changes through {updated}.'
    elif counts['changes']:
        status, note = 'changes', f'Material changes reported through {updated}.'
    elif counts['missingSymbols']:
        status, note = 'outage', 'Incomplete company snapshots. Changes cannot be ruled out.'
    else:
        status, note = 'quiet', f'No material changes in the requested window through {updated}.'
    return dict(asOf=as_of.isoformat(), since=start.isoformat(), status=status, statusNote=note,
                symbols=symbols, counts=counts, groups=groups)
