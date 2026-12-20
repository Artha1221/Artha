"""Prepare/apply a validated EOD price batch for published research companies only.

Default is cache-only preparation. --download permits bounded official-source GETs.
Previously applied corporate actions are never applied again. New split/bonus
events after each symbol's saved session adjust the combined old/new history once.
Unsupported corporate actions require a separately reconciled raw-history rebuild.
"""
import argparse
import csv
import hashlib
import io
import json
import math
import os
import re
import shutil
import tempfile
import time
import urllib.error
import urllib.request
import zipfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from audit_research_integrity import DATA, price_errors
from fetch_prices import adjusted, factor
import nse


CALENDAR = Path(__file__).with_name('nse_calendar_2026.json')


def trading_session(day, calendar):
    stamp = day.isoformat()
    if not calendar['valid_from'] <= stamp <= calendar['valid_through']:
        raise ValueError('Incremental date is outside the reviewed exchange calendar: ' + stamp)
    return stamp in calendar['special_sessions'] or (day.weekday() < 5 and stamp not in calendar['holidays'])


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def atomic_bytes(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=path.name + '.', dir=path.parent)
    try:
        with os.fdopen(descriptor, 'wb') as output:
            output.write(content)
            output.flush()
            os.fsync(output.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


class Source:
    def __init__(self, cache, download=False, timeout=15, max_seconds=180, unavailable=()):
        self.cache, self.download, self.timeout = cache, download, timeout
        self.deadline = time.monotonic() + max_seconds
        self.unavailable = set(unavailable)

    def get(self, url):
        path = self.cache / re.sub(r'[^\w.-]', '_', url.split('//', 1)[1])[:180]
        if path.exists():
            return path.read_bytes()
        if url in self.unavailable:
            return None
        if not self.download:
            raise ValueError('Official source not cached: ' + url)
        for attempt in range(2):
            remaining = self.deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError('Refresh download deadline exceeded')
            try:
                request = urllib.request.Request(url, headers=nse.HEADERS)
                with urllib.request.urlopen(request, timeout=min(self.timeout, remaining)) as response:
                    chunks, size = [], 0
                    while True:
                        if time.monotonic() >= self.deadline:
                            raise TimeoutError('Refresh download deadline exceeded')
                        chunk = response.read(1_000_000)
                        if not chunk:
                            break
                        size += len(chunk)
                        if size > 20_000_000:
                            raise ValueError('Official source exceeds20MB bound')
                        chunks.append(chunk)
                    data = b''.join(chunks)
                atomic_bytes(path, data)
                return data
            except urllib.error.HTTPError as error:
                if error.code == 404:
                    return None  # never cache a delayed publication as a permanent holiday
                if attempt:
                    raise
            except OSError:
                if attempt:
                    raise
        raise RuntimeError('Source download failed')


def timestamp(day):
    return int(datetime(day.year, day.month, day.day, tzinfo=timezone.utc).timestamp())


def pending_actions(records, symbols, since, expected):
    if not isinstance(records, list):
        raise ValueError('Corporate-action response must be an array')
    blocked, supported, seen = [], {}, set()
    for item in records:
        if not isinstance(item, dict) or not item.get('symbol') or 'subject' not in item or 'exDate' not in item:
            raise ValueError('Malformed corporate-action record')
        if item['symbol'] not in symbols or item['exDate'] == '-':
            continue
        ex = nse.day(item['exDate'])
        if not since <= ex <= expected:
            continue
        subject = ' '.join(item['subject'].lower().split())
        key = (item['symbol'], ex, subject)
        if key in seen:
            continue
        seen.add(key)
        risky = re.search(r'bonus|split|sub.division|rights|merger|scheme|consolidat|capital reduction|face value', subject)
        try:
            adjustment = factor(subject)
        except (ValueError, ZeroDivisionError) as error:
            raise ValueError('Invalid corporate-action factor') from error
        unsupported = re.search(r'rights|merger|scheme|consolidat|capital reduction', subject)
        if adjustment is not None and not unsupported and math.isfinite(adjustment) and adjustment > 0:
            supported.setdefault(item['symbol'], []).append((timestamp(ex), adjustment))
        elif risky or not re.search(r'dividend|interest payment', subject):
            blocked.append({'symbol': item['symbol'], 'exDate': ex.isoformat(), 'subject': item['subject']})
    return supported, blocked


def bhav(data, expected):
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        names = [n for n in archive.namelist() if n.lower().endswith('.csv')]
        if len(names) != 1:
            raise ValueError('Expected one bhavcopy CSV')
        if archive.getinfo(names[0]).file_size > 100_000_000:
            raise ValueError('Expanded bhavcopy exceeds100MB')
        with archive.open(names[0]) as stream:
            rows = csv.DictReader(io.TextIOWrapper(stream, encoding='utf-8-sig'))
            result = {}
            for row in rows:
                if row['TradDt'] != expected.isoformat():
                    raise ValueError('Bhavcopy trade date does not match requested session')
                if row['SctySrs'] not in ('EQ', 'BE', 'RR', 'IV'):
                    continue
                symbol = row['TckrSymb']
                if symbol in result:
                    raise ValueError('Ambiguous series for symbol: ' + symbol)
                quote = [float(row[k]) for k in ('OpnPric', 'HghPric', 'LwPric', 'ClsPric')]
                volume = row['TtlTradgVol']
                if not volume or not volume.isascii() or not volume.isdecimal():
                    raise ValueError(f'{symbol}: missing or invalid exchange trading volume')
                quote.append(int(volume))
                if price_errors([[timestamp(expected), *quote]]):
                    raise ValueError(f'{symbol}: invalid exchange price row')
                result[symbol] = quote
            if not result:
                raise ValueError('No supported equity rows in exchange archive')
            return result


def prepare(data, stage, expected, source, calendar=None):
    if calendar is None:
        calendar = json.loads(CALENDAR.read_text(encoding='utf-8'))
    if not trading_session(expected, calendar):
        raise ValueError('Expected close falls outside a calendar trading session: ' + expected.isoformat())
    registry = json.loads((data / 'registry.json').read_text(encoding='utf-8'))
    symbols = [r[0] for r in registry if r[4]]
    if not symbols or len(set(symbols)) != len(symbols):
        raise ValueError('Published registry must be nonempty with unique symbols')
    if stage.exists():
        raise ValueError('Stage already exists; use a new path to preserve review evidence')
    series, baseline, latest = {}, {}, {}
    for symbol in symbols:
        path = data / 'prices' / (symbol + '.json')
        bars = json.loads(path.read_text(encoding='utf-8'))
        errors = price_errors(bars)
        if errors or not bars:
            raise ValueError(symbol + ': invalid existing history')
        if any(b[0] % 86400 for b in bars):
            raise ValueError(symbol + ': expected UTC-midnight daily bars')
        latest[symbol] = datetime.fromtimestamp(bars[-1][0], timezone.utc).date()
        if latest[symbol] > expected:
            raise ValueError(symbol + ': existing history is after expected session')
        series[symbol], baseline[symbol] = bars, digest(path)
    since = min(latest.values()) + timedelta(days=1)
    absent, evidence, adjustments = [], [], {}
    if since <= expected:
        if (expected - since).days > 45:
            raise ValueError('Incremental gap exceeds45days; rebuild raw histories instead')
        url = nse.API + f'corporates-corporateActions?index=equities&from_date={since:%d-%m-%Y}&to_date={expected:%d-%m-%Y}'
        payload = source.get(url)
        if payload is None:
            raise ValueError('Corporate-action source unavailable; no prices changed')
        supported, blocked = pending_actions(json.loads(payload), symbols, since, expected)
        blocked = [event for event in blocked if date.fromisoformat(event['exDate']) > latest[event['symbol']]]
        if blocked:
            raise ValueError('Raw-history rebuild required for corporate actions: ' + json.dumps(blocked))
        adjustments = {symbol: [(ex, f) for ex, f in events if ex > timestamp(latest[symbol])]
                       for symbol, events in supported.items()}
        adjustments = {symbol: events for symbol, events in adjustments.items() if events}
        evidence.append({'url': url, 'sha256': hashlib.sha256(payload).hexdigest()})
        for offset in range((expected - since).days + 1):
            day = since + timedelta(days=offset)
            url = nse.BHAV.format(day)
            scheduled = trading_session(day, calendar)
            payload = source.get(url)
            if payload is None:
                if scheduled:
                    raise ValueError('Missing archive for exchange session ' + day.isoformat() + '; retry or reconcile')
                absent.append(day.isoformat())
                evidence.append({'url': url, 'httpStatus': 404})
                continue
            rows = bhav(payload, day)
            if not scheduled:
                raise ValueError('Official archive conflicts with reviewed trading calendar on ' + day.isoformat())
            evidence.append({'url': url, 'sha256': hashlib.sha256(payload).hexdigest()})
            for symbol in symbols:
                if day <= latest[symbol]:
                    continue
                if symbol not in rows:
                    raise ValueError(f'{symbol}: missing quote in {day} archive on the way to expected session {expected}; reconcile trading status')
                series[symbol].append([timestamp(day), *rows[symbol]])
    for symbol, events in adjustments.items():
        series[symbol] = adjusted(series[symbol], events)
    for symbol, bars in series.items():
        if price_errors(bars) or bars[-1][0] != timestamp(expected):
            raise ValueError(symbol + ': batch does not reach verified expected session; old prices retained')
    manifest = {'expectedSession': expected.isoformat(), 'preparedAt': datetime.now(timezone.utc).isoformat(),
                'symbols': symbols, 'baselineSha256': baseline, 'pricesSha256': {},
                'sources': evidence, 'unavailableDates': absent,
                'newCorporateActions': adjustments,
                'adjustmentPolicy': 'Only split/bonus events after each saved session are applied once to combined old/new history; unsupported actions block.'}
    stage.parent.mkdir(parents=True, exist_ok=True)
    temporary = Path(tempfile.mkdtemp(prefix=stage.name + '.', dir=stage.parent))
    try:
        (temporary / 'prices').mkdir()
        for symbol, bars in series.items():
            path = temporary / 'prices' / (symbol + '.json')
            path.write_text(json.dumps(bars, separators=(',', ':'), allow_nan=False), encoding='utf-8')
            manifest['pricesSha256'][symbol] = digest(path)
        (temporary / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
        os.replace(temporary, stage)
    except BaseException:
        shutil.rmtree(temporary, ignore_errors=True)
        raise
    return manifest


def apply(data, stage):
    manifest = json.loads((stage / 'manifest.json').read_text(encoding='utf-8'))
    expected = date.fromisoformat(manifest['expectedSession'])
    symbols = [r[0] for r in json.loads((data / 'registry.json').read_text(encoding='utf-8')) if r[4]]
    if symbols != manifest['symbols']:
        raise ValueError('Published scope changed since preparation')
    for symbol in symbols:
        original, staged = data / 'prices' / (symbol + '.json'), stage / 'prices' / (symbol + '.json')
        if digest(original) != manifest['baselineSha256'][symbol] or digest(staged) != manifest['pricesSha256'][symbol]:
            raise ValueError(symbol + ': source or staged file changed; re-prepare')
        bars = json.loads(staged.read_text(encoding='utf-8'))
        if price_errors(bars) or not bars or bars[-1][0] != timestamp(expected):
            raise ValueError(symbol + ': staged price validation failed')
    backup = stage / 'previous-prices'
    if backup.exists():
        raise ValueError('Batch was previously applied or attempted; keep backups and re-prepare')
    backup.mkdir()
    for symbol in symbols:
        shutil.copy2(data / 'prices' / (symbol + '.json'), backup / (symbol + '.json'))
    replaced = []
    try:
        for symbol in symbols:
            atomic_bytes(data / 'prices' / (symbol + '.json'), (stage / 'prices' / (symbol + '.json')).read_bytes())
            replaced.append(symbol)
    except BaseException:
        for symbol in reversed(replaced):
            atomic_bytes(data / 'prices' / (symbol + '.json'), (backup / (symbol + '.json')).read_bytes())
        raise
    return {'updatedCompanies': len(symbols), 'expectedSession': expected.isoformat(), 'backupDirectory': str(backup)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data', type=Path, default=DATA)
    parser.add_argument('--stage', type=Path, required=True)
    parser.add_argument('--expected-session', type=date.fromisoformat)
    parser.add_argument('--cache', type=Path, default=nse.CACHE)
    parser.add_argument('--download', action='store_true')
    parser.add_argument('--cache-only', action='store_true', help='Explicit offline mode; missing files are errors without observed404 evidence')
    parser.add_argument('--source-manifest', type=Path, help='Observed source responses: {checkedAt, responses:[{url,status}]}')
    parser.add_argument('--apply', action='store_true', help='Apply an already prepared batch to local snapshots only')
    parser.add_argument('--timeout', type=int, choices=range(1, 61), default=15)
    parser.add_argument('--max-seconds', type=int, choices=range(1, 1801), default=180)
    args = parser.parse_args()
    if args.download and args.cache_only:
        parser.error('--download and --cache-only are mutually exclusive')
    try:
        if args.apply:
            result = apply(args.data, args.stage)
        else:
            if args.expected_session is None:
                parser.error('--expected-session is required for preparation')
            observed = json.loads(args.source_manifest.read_text(encoding='utf-8')) if args.source_manifest else {}
            if args.source_manifest and (not observed.get('checkedAt') or not isinstance(observed.get('responses'), list)):
                raise ValueError('Source manifest needs checkedAt and responses')
            unavailable = [r['url'] for r in observed.get('responses', []) if r.get('status') == 404]
            result = prepare(args.data, args.stage, args.expected_session, Source(args.cache, args.download, args.timeout, args.max_seconds, unavailable))
        summary = result if args.apply else {'preparedCompanies': len(result['symbols']),
                    'expectedSession': result['expectedSession'], 'newCorporateActions': result['newCorporateActions'],
                    'unavailableDates': result['unavailableDates'], 'manifest': str(args.stage / 'manifest.json')}
        print(json.dumps(summary, indent=2))
    except (ValueError, OSError, KeyError, csv.Error, zipfile.BadZipFile) as error:
        print(json.dumps({'error': str(error), 'pricesChanged': False if not args.apply else 'Inspect retained backups if apply failed'}))
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
