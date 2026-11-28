"""Audit published research without changing snapshots or contacting data providers.

Supply an exchange-verified completed session, not today's calendar date:
python ecc/data_export/audit_research_integrity.py --expected-session 2026-11-16
The audit distinguishes file presence and numerical consistency from source accuracy.
"""
import argparse
import collections
import json
import math
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / 'ecc' / 'web' / 'data'
REQUIRED = ('Summary', 'Profile and quote', 'Observations', 'Peer screen',
            'Quarterly', 'Annual', 'Forecast', 'Valuation', 'Scenarios',
            'Reconciliation', 'Research', 'Sources')
GAP_WORDS = ('unavailable', 'missing', 'not disclosed', 'not available', 'not sourced')


def read(path, default=None):
    return json.loads(path.read_text(encoding='utf-8')) if path.exists() else default


def price_errors(bars):
    """Check schema, finite prices, OHLC ordering and strictly ascending dates."""
    errors, previous = [], None
    if not isinstance(bars, list):
        return ['price dataset is not an array']
    for i, bar in enumerate(bars):
        if not isinstance(bar, list) or len(bar) != 6:
            errors.append(f'bar {i}: expected [timestamp, open, high, low, close, volume]')
            continue
        if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in bar):
            errors.append(f'bar {i}: non-finite or non-numeric value')
            continue
        stamp, opening, high, low, close, volume = bar
        try:
            datetime.fromtimestamp(stamp, timezone.utc)
        except (OverflowError, OSError, ValueError):
            errors.append(f'bar {i}: invalid timestamp')
            continue
        if previous is not None and stamp <= previous:
            errors.append(f'bar {i}: duplicate or out-of-order timestamp')
        previous = stamp
        if min(opening, high, low, close) <= 0 or not low <= min(opening, close) <= max(opening, close) <= high:
            errors.append(f'bar {i}: invalid positive OHLC bounds')
        if volume < 0 or volume != int(volume):
            errors.append(f'bar {i}: invalid volume')
    return errors


def audit(data, expected_session):
    rows, invalid = [], []
    registry = read(data / 'registry.json', [])
    for entry in registry:
        if not entry[4]:
            continue
        symbol = entry[0]
        try:
            research = read(data / 'research' / f'{symbol}.json', {})
            bars = read(data / 'prices' / f'{symbol}.json', [])
            news = read(data / 'news' / f'{symbol}.json')
        except (ValueError, OSError) as exc:
            invalid.append({'symbol': symbol, 'error': type(exc).__name__})
            continue
        sections = research.get('sections', [])
        named = {s.get('name'): s for s in sections}
        errors = price_errors(bars)
        last = None
        if bars and not errors:
            last = datetime.fromtimestamp(bars[-1][0], timezone.utc).date()
        missing = [name for name in REQUIRED if not named.get(name, {}).get('markdown', '').strip()]
        gap_sections = [s['name'] for s in sections if any(w in s.get('markdown', '').lower() for w in GAP_WORDS)]
        statuses = {name: named.get(name, {}).get('status', 'Unclassified') for name in ('Forecast', 'Valuation', 'Scenarios')}
        rows.append({'symbol': symbol, 'sector': entry[2], 'subtype': entry[3],
                     'latestPriceSession': last.isoformat() if last else None,
                     'priceFreshness': 'invalid' if errors else 'missing' if not last else 'stale' if last < expected_session else 'current' if last == expected_session else 'after_expected_session',
                     'priceErrors': errors, 'missingSections': missing,
                     'newsFilePresent': news is not None,
                     'latestNewsDate': max((n.get('date', '') for n in (news or [])), default=None),
                     'sectionStatuses': statuses, 'gapMarkerSections': gap_sections})
    counts = lambda values: dict(sorted(collections.Counter(values).items()))
    summary = {'registryCompanies': len(registry), 'publishedResearchCompanies': sum(bool(r[4]) for r in registry),
               'auditedCompanies': len(rows), 'expectedCompletedSession': expected_session.isoformat(),
               'sectors': counts(r['sector'] for r in rows),
               'latestPriceSessions': counts(r['latestPriceSession'] or 'missing' for r in rows),
               'priceFreshness': counts(r['priceFreshness'] for r in rows),
               'priceIntegrityErrors': sum(bool(r['priceErrors']) for r in rows),
               'missingRequiredSections': sum(bool(r['missingSections']) for r in rows),
               'missingNewsFiles': sum(not r['newsFilePresent'] for r in rows),
               'companiesWithGapMarkers': sum(bool(r['gapMarkerSections']) for r in rows),
               'forecastStatuses': counts(r['sectionStatuses']['Forecast'] for r in rows),
               'valuationStatuses': counts(r['sectionStatuses']['Valuation'] for r in rows),
               'unreadableCompanies': invalid}
    return {'summary': summary, 'companies': rows,
            'limits': ['Published research means registry has_research=true; it does not certify completeness.',
                       'Gap markers require analyst review; a disclosure may correctly say not disclosed.',
                       'OHLC checks establish internal consistency, not agreement with exchange files.',
                       'Latest announcement date is not the ingestion or refresh date.',
                       'An explicit expected session must be verified with the exchange calendar, including special sessions.',
                       'This read-only audit does not verify every financial fact or the appropriate valuation method.']}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data', type=Path, default=DATA)
    parser.add_argument('--expected-session', type=date.fromisoformat, required=True)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    result = audit(args.data, args.expected_session)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(result['summary'], indent=2))
    summary = result['summary']
    blocked = (summary['unreadableCompanies'] or summary['priceIntegrityErrors'] or summary['missingRequiredSections']
               or summary['missingNewsFiles'] or any(r['priceFreshness'] != 'current' for r in result['companies']))
    return 1 if blocked else 0


if __name__ == '__main__':
    raise SystemExit(main())
