"""Calendar-gated local EOD preparation/application. No commit, deployment or publication.

python ecc/data_export/daily_refresh.py --download --apply --report deliverables/orchestration/daily-refresh.json
Without --apply, only a validated staging batch and report are produced.
"""
import argparse
import json
import hashlib
import subprocess
import sys
import tempfile
import re
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

from audit_research_integrity import DATA, audit
import refresh_eod as eod
import nse

IST = timezone(timedelta(hours=5, minutes=30))
CALENDAR = eod.CALENDAR


class DailySource(eod.Source):
    """A download request must observe HTTP now, never silently reuse an old cache/404."""
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.observed, self.fresh = [], {}

    def get(self, url):
        if not self.download:
            return super().get(url)
        if url in self.fresh:
            return self.fresh[url]
        cache, unavailable = self.cache, self.unavailable
        try:
            with tempfile.TemporaryDirectory(prefix='artha-official-') as temporary:
                self.cache, self.unavailable = Path(temporary), set()
                payload = super().get(url)
        finally:
            self.cache, self.unavailable = cache, unavailable
        if payload is not None:
            if 'corporateActions?' in url:
                records = json.loads(payload)
                if not isinstance(records, list):
                    raise ValueError('Malformed fresh corporate-action response')
                eod.pending_actions(records, {row['symbol'] for row in records}, date.min, date.max)
            elif match := re.search(r'_(\d{8})_F_0000\.csv\.zip$', url):
                eod.bhav(payload, datetime.strptime(match[1], '%Y%m%d').date())
            else:
                raise ValueError('Unexpected official daily source URL')
            path = cache / re.sub(r'[^\w.-]', '_', url.split('//', 1)[1])[:180]
            eod.atomic_bytes(path, payload)
        self.fresh[url] = payload
        self.observed.append({'url':url, 'status':404 if payload is None else 200,
                              'observedAt':datetime.now(timezone.utc).isoformat(),
                              **({'sha256':hashlib.sha256(payload).hexdigest()} if payload is not None else {})})
        return payload


def verify_current_quotes(data, session, payload):
    if payload is None:
        raise ValueError('Expected-session official file is not published; old snapshots retained')
    rows = eod.bhav(payload, session)
    registry = json.loads((data/'registry.json').read_text(encoding='utf-8'))
    for row in registry:
        if not row[4]:
            continue
        symbol = row[0]
        bars = json.loads((data/'prices'/(symbol+'.json')).read_text(encoding='utf-8'))
        if bars and bars[-1][0] == eod.timestamp(session):
            official = rows.get(symbol)
            if official is None or bars[-1][1:] != official:
                raise ValueError(symbol+': revised current-session quote conflicts with saved data; reconcile revision before applying')


def verify_checkout():
    root = Path(__file__).resolve().parents[2]
    def git(*args):
        return subprocess.run(['git','-C',str(root),*args],check=True,capture_output=True,text=True,timeout=10).stdout.strip()
    remote = git('remote','get-url','origin').lower().removesuffix('.git').rstrip('/')
    if not remote.endswith('/artha1221/artha') and not remote.endswith(':artha1221/artha'):
        raise ValueError('Refusing refresh outside Artha1221/Artha')
    if git('branch','--show-current') != 'worktree/bank-research-views':
        raise ValueError('Refusing refresh outside worktree/bank-research-views')


def expected_session(now, calendar):
    if now.tzinfo is None:
        raise ValueError('An aware clock is required')
    local = now.astimezone(IST)
    start, end = (date.fromisoformat(calendar[k]) for k in ('valid_from', 'valid_through'))
    reviewed = date.fromisoformat(calendar['reviewed_on'])
    if not start <= local.date() <= end or not 0 <= (local.date()-reviewed).days <= calendar['review_max_age_days']:
        raise ValueError('Exchange calendar is unreviewed, expired or outside its supported date range')
    for key in ('holidays','special_sessions'):
        values = calendar[key]
        if not isinstance(values,list) or any(not isinstance(value,str) for value in values):
            raise ValueError('Exchange session lists must contain ISO dates')
        for value in values:
            day = date.fromisoformat(value)
            if day.isoformat() != value or not start <= day <= end:
                raise ValueError('Exchange session date is malformed or outside the reviewed range')
    candidate = local.date() if local.time() >= time.fromisoformat(calendar['publication_cutoff_ist']) else local.date()-timedelta(days=1)
    while candidate >= start:
        if eod.trading_session(candidate, calendar):
            return candidate
        candidate -= timedelta(days=1)
    raise ValueError('No verified completed session in the calendar range')


def merge_ledger(existing, manifest):
    """Merge only supported, validated new events; reject an inconsistent pre-existing basis."""
    merged = json.loads(json.dumps(existing))
    source = next((s['url'] for s in manifest['sources'] if 'corporateActions' in s['url']), None)
    for symbol, records in manifest['newCorporateActions'].items():
        if not source:
            raise ValueError('Corporate-action source evidence missing')
        target = merged.setdefault('events', {}).setdefault(symbol, [])
        for stamp, factor in records:
            ex_date = datetime.fromtimestamp(stamp, timezone.utc).date().isoformat()
            old = next((e for e in target if e['ex_date'] == ex_date), None)
            if old and old['price_factor'] != factor:
                raise ValueError('Conflicting corporate-action factor for '+symbol)
            if not old:
                target.append({'ex_date':ex_date, 'price_factor':factor, 'source':source,
                               'subject':'Verified supported split/bonus from EOD source manifest'})
        target.sort(key=lambda e:e['ex_date'])
    merged['as_of'] = manifest['expectedSession']
    return merged


def apply_with_ledger(data, stage, ledger, validate=None):
    verify_checkout()
    path = data/'corporate_actions.json'
    previous = path.read_bytes() if path.exists() else None
    result = eod.apply(data, stage)
    try:
        eod.atomic_bytes(path, (json.dumps(ledger, indent=2)+'\n').encode())
        if validate is not None:
            validate()
    except BaseException:
        # Ordinary write or post-validation failures restore both prices and ledger.
        for symbol in json.loads((stage/'manifest.json').read_text())['symbols']:
            eod.atomic_bytes(data/'prices'/(symbol+'.json'), (stage/'previous-prices'/(symbol+'.json')).read_bytes())
        if previous is not None:
            eod.atomic_bytes(path, previous)
        raise
    return result


def ledger_for_batch(existing, manifest, source):
    expected = date.fromisoformat(manifest['expectedSession'])
    covered = date.fromisoformat(existing['as_of'])
    if covered > expected:
        raise ValueError('Model corporate-action ledger is ahead of the requested price session')
    ledger = merge_ledger(existing,manifest)
    if covered < expected:
        # Check the ledger gap even when prices were refreshed by a different process already.
        start = covered+timedelta(days=1)
        url = nse.API+f'corporates-corporateActions?index=equities&from_date={start:%d-%m-%Y}&to_date={expected:%d-%m-%Y}'
        payload = source.get(url)
        if payload is None:
            raise ValueError('Corporate-action ledger source unavailable')
        events, blocked = eod.pending_actions(json.loads(payload),set(manifest['symbols']),start,expected)
        if blocked:
            raise ValueError('Unsupported corporate action prevents a complete model share-basis ledger')
        evidence = {'expectedSession':expected.isoformat(), 'newCorporateActions':events,
                    'sources':[{'url':url,'sha256':hashlib.sha256(payload).hexdigest()}]}
        ledger = merge_ledger(ledger,evidence)
    return ledger


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--calendar', type=Path, default=CALENDAR)
    parser.add_argument('--data', type=Path, default=DATA)
    parser.add_argument('--cache', type=Path, default=nse.CACHE)
    parser.add_argument('--report', type=Path, required=True)
    parser.add_argument('--download', action='store_true')
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--with-news', action='store_true', help='Include a separately reported official-announcement refresh')
    parser.add_argument('--source-manifest', type=Path)
    args = parser.parse_args()
    now = datetime.now(timezone.utc)
    report = {'startedAt':now.isoformat(), 'mode':'apply_local' if args.apply else 'prepare_only',
              'publication':'not_attempted', 'scheduledExecutionVerified':False}
    source = None
    try:
        verify_checkout()
        calendar = json.loads(args.calendar.read_text(encoding='utf-8'))
        session = expected_session(now,calendar)
        stage = Path(__file__).resolve().parents[2]/'.codex-work'/'daily-refresh'/('eod-stage-'+now.strftime('%Y%m%dT%H%M%S%fZ'))
        observed = json.loads(args.source_manifest.read_text()) if args.source_manifest else {}
        absent = [r['url'] for r in observed.get('responses',[]) if r['status'] == 404]
        source = DailySource(args.cache, args.download, timeout=15, max_seconds=180, unavailable=absent)
        report['priceSourceMode'] = 'fresh_official_http' if args.download else 'cached_source_read'
        verify_current_quotes(args.data,session,source.get(nse.BHAV.format(session)))
        manifest = eod.prepare(args.data,stage,session,source,calendar)
        ledger_path = args.data/'corporate_actions.json'
        if not ledger_path.exists():
            raise ValueError('A reviewed initial model corporate-action ledger is required')
        old_ledger = json.loads(ledger_path.read_text())
        ledger = ledger_for_batch(old_ledger,manifest,source)
        (stage/'corporate_actions.json').write_text(json.dumps(ledger,indent=2)+'\n')
        report.update(expectedSession=session.isoformat(), calendarSources=calendar['sources'],
                      stage=str(stage), preparedCompanies=len(manifest['symbols']))
        if args.apply:
            def validate():
                check = audit(args.data,session)
                if check['summary']['unreadableCompanies'] or any(c['priceFreshness']!='current' for c in check['companies']):
                    raise ValueError('Post-apply freshness audit failed; restored prior prices and ledger')
                report['integrity'] = check['summary']
            report['application'] = apply_with_ledger(args.data,stage,ledger,validate)
        if args.with_news:
            news_report = args.report.with_name(args.report.stem+'-news.json')
            command = [sys.executable,str(Path(__file__).with_name('refresh_news.py')),
                       '--data',str(args.data),'--cache',str(args.cache),'--report',str(news_report)]
            if args.download:
                command.append('--download')
            if args.apply:
                command.append('--apply')
            completed = subprocess.run(command,capture_output=True,text=True,timeout=630)
            report['news'] = {'report':str(news_report),'exitCode':completed.returncode}
            if completed.returncode:
                raise ValueError('News refresh failed; retained failing companies and blocked publication readiness')
        report['status'] = 'local_batch_applied' if args.apply else 'prepared'
        report['remaining'] = ['Recurring scheduler has not been activated or observed.',
                               'This runner does not publish or deploy.',
                               'News refresh was included.' if args.with_news else 'News refresh was not requested.']
    except Exception as error:
        report.update(status='failed', error=str(error))
    if source is not None:
        report['priceSourceObservations'] = source.observed
    args.report.parent.mkdir(parents=True,exist_ok=True)
    eod.atomic_bytes(args.report,(json.dumps(report,indent=2)+'\n').encode('utf-8'))
    print(json.dumps({k:report[k] for k in ('status','mode','publication')}))
    return report['status']=='failed'


if __name__ == '__main__':
    raise SystemExit(main())
