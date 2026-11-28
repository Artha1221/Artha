"""Merge cached official announcements into published-company news, retaining saved summaries.

Downloads are separate; this command never replaces existing news with an empty or failed feed.
Run: python ecc/data_export/refresh_news.py [--apply]
"""
import argparse
import json
import re
import urllib.request
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote

import nse
from fetch_news import items
from refresh_eod import atomic_bytes

DATA = Path(__file__).resolve().parents[1] / 'web' / 'data'
IST = timezone(timedelta(hours=5, minutes=30))


def merge(existing, raw, symbol, since):
    if not isinstance(raw, list) or not raw:
        raise ValueError('Empty or invalid announcement feed; retained saved news.')
    if any(not isinstance(row, dict) or row.get('symbol') != symbol for row in raw):
        raise ValueError('Announcement symbol does not match requested company.')
    for row in raw:
        if any(not isinstance(row.get(key), str) for key in ('an_dt','desc','attchmntText')) or not isinstance(row.get('attchmntFile'), (str,type(None))):
            raise ValueError('Malformed official announcement fields; retained saved news.')
    if not isinstance(existing, list) or any(not isinstance(row,dict) or not isinstance(row.get('date'),str) or
            not isinstance(row.get('text'),str) or not isinstance(row.get('pdf',''),str) for row in existing):
        raise ValueError('Malformed saved announcement history; retained original file.')
    for row in existing:
        datetime.fromisoformat(row['date'])
        if any(key in row and not isinstance(row[key],str) for key in ('summary','url')):
            raise ValueError('Malformed saved announcement summary; retained original file.')
    incoming = items(sorted(raw,key=lambda row:datetime.strptime(row['an_dt'],'%d-%b-%Y %H:%M:%S'),reverse=True), since)
    saved = {row.get('pdf') or (row['date'], row.get('text', '')): row for row in sorted(existing,key=lambda row:row['date'])}
    for row in incoming:
        key = row.get('pdf') or (row['date'], row.get('text', ''))
        old = saved.get(key, {})
        # A saved summary is valid only when its original announcement text is unchanged.
        kept = {k: old[k] for k in ('summary', 'url') if k in old and old.get('text') == row['text']}
        saved[key] = {**row, **kept}
    return sorted(saved.values(), key=lambda row: row['date'], reverse=True), len(incoming)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--download', action='store_true', help='Poll fresh official feeds with bounded requests; failures retain saved news')
    parser.add_argument('--data', type=Path, default=DATA)
    parser.add_argument('--cache', type=Path, default=nse.CACHE)
    parser.add_argument('--max-seconds', type=int, choices=range(1,1801), default=600)
    parser.add_argument('--report', type=Path, required=True)
    args = parser.parse_args()
    registry = json.loads((args.data / 'registry.json').read_text(encoding='utf-8'))
    since = datetime.now(IST).replace(tzinfo=None) - timedelta(days=365)
    results = []
    deadline = time.monotonic()+args.max_seconds
    for symbol, *rest in registry:
        if not rest[-1]:
            continue
        target = args.data / 'news' / (symbol + '.json')
        url = 'https://www.nseindia.com/api/corporate-announcements?index=equities&symbol=' + quote(symbol)
        cached = args.cache / re.sub(r'[^\w.-]', '_', url.split('//', 1)[1])[:180]
        try:
            if args.download:
                if time.monotonic() >= deadline:
                    raise TimeoutError('Announcement refresh deadline exceeded; saved company news retained')
                with urllib.request.urlopen(urllib.request.Request(url,headers=nse.HEADERS),timeout=15) as response:
                    chunks, size = [], 0
                    while True:
                        if time.monotonic() >= deadline:
                            raise TimeoutError('Announcement refresh deadline exceeded')
                        chunk = response.read(1_000_000)
                        if not chunk:break
                        size += len(chunk)
                        if size > 20_000_000:raise ValueError('Announcement feed exceeds 20MB bound')
                        chunks.append(chunk)
                    payload = b''.join(chunks)
                raw = json.loads(payload)
            else:
                raw = json.loads(cached.read_text(encoding='utf-8'))
            old = json.loads(target.read_text(encoding='utf-8'))
            merged, incoming = merge(old, raw, symbol, since)
            if args.download:
                atomic_bytes(cached,payload)
            changed = merged != old
            if args.apply and changed:
                atomic_bytes(target,json.dumps(merged, ensure_ascii=False, allow_nan=False).encode('utf-8'))
            results.append({'symbol': symbol, 'status': 'applied' if args.apply else 'validated',
                            'incoming': incoming, 'total': len(merged), 'changed': changed,
                            'latest': merged[0]['date'] if merged else None,
                            'source':url, 'observedAt':datetime.now(timezone.utc).isoformat() if args.download else None})
        except Exception as error:
            results.append({'symbol': symbol, 'status': 'retained', 'reason': str(error)})
    report = {'checked_at': datetime.now(timezone.utc).isoformat(), 'applied': args.apply,
              'source_mode':'fresh_official_http' if args.download else 'cached_source_read',
              'companies': len(results), 'failed': sum(r['status'] == 'retained' for r in results),
              'results': results}
    args.report.parent.mkdir(parents=True, exist_ok=True)
    atomic_bytes(args.report,(json.dumps(report, indent=2) + '\n').encode('utf-8'))
    print(json.dumps({k: v for k, v in report.items() if k != 'results'}))
    return bool(report['failed'])


if __name__ == '__main__':
    raise SystemExit(main())
