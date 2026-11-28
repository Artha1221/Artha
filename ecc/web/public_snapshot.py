"""Developer-facing reads of already-published research, with explicit data limits."""
from datetime import datetime, timedelta, timezone
import math

from research_data import REGISTRY, company
from research_scenarios import public_config

MARKET_TIMEZONE = timezone(timedelta(hours=5,minutes=30))


def snapshot(symbol, dataset):
    symbol = symbol.upper()
    if not any(row[0] == symbol and row[4] for row in REGISTRY):
        raise KeyError(symbol)
    try:
        c = company(symbol)
    except (ValueError, OSError) as error:
        raise RuntimeError('Published research could not be read.') from error
    if not c['coverage']:
        raise KeyError(symbol)
    # Source corruption is a server failure, not invalid client input or a partial price row.
    if not isinstance(c['bars'], list):
        raise RuntimeError('Invalid published price dataset.')
    stamps = set()
    for bar in c['bars']:
        if (not isinstance(bar, list) or len(bar) != 6 or
                any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in bar)):
            raise RuntimeError('Invalid published price dataset.')
        stamp, opening, high, low, close, volume = bar
        if (stamp in stamps or stamp % 86400 or min(opening, high, low, close) <= 0 or
                not low <= min(opening, close) <= max(opening, close) <= high or volume < 0 or volume != int(volume)):
            raise RuntimeError('Invalid published price dataset.')
        try:
            datetime.fromtimestamp(stamp, timezone.utc)
        except (OverflowError, OSError, ValueError) as error:
            raise RuntimeError('Invalid published price dataset.') from error
        stamps.add(stamp)
    bars = sorted(c['bars'], key=lambda b: b[0])
    now = datetime.now(timezone.utc)
    quote_time = datetime.fromtimestamp(bars[-1][0], timezone.utc) if bars else None
    quoted = quote_time.date() if quote_time else None
    age = (now.astimezone(MARKET_TIMEZONE).date() - quoted).days if quoted else None
    metadata = {
        'data_mode': 'snapshot', 'currency': 'INR', 'basis': c['basis'],
        'quote_as_of': quoted.isoformat() if quoted else None,
        'quote_age_calendar_days': age,
        'quote_age_timezone': 'Asia/Kolkata',
        'quote_status': ('unavailable' if quoted is None else 'invalid_future_quote' if quote_time > now
                         else 'stale_snapshot' if age > 4 else 'dated_snapshot'),
        'freshness_note': 'India-time calendar age only; no exchange-calendar or daily-refresh guarantee. Model reference prices may differ from the latest stored quote.',
        'financial_periods': sorted(c['annual']), 'source_dates': c['sourceDates'],
        'coverage': 'published_research', 'accuracy_status': 'not_independently_verified',
    }
    identity = {k: c[k] for k in ('symbol', 'name', 'sector', 'subtype', 'family')}
    if dataset == 'fundamentals':
        data = {**identity, 'annual': c['annual'], 'ratios': c['ratios'],
                'reviewed_source_facts': c.get('reviewedSourceFacts'),
                'statements': [{k:s[k] for k in ('name','title','markdown')} for s in c['sections']
                               if s['name'] in ('Quarterly','Annual','Balance sheet','Cash flow')],
                'financial_metrics': c['financialMetrics'],
                'unit_policy': 'Statement cells retain their reported strings and original labels. Refer to each source section for units, scope and per-share exceptions; no unit conversion is applied.',
                'sources': [s for s in c['sections'] if 'source' in s['name'].lower() or 'reconciliation' in s['name'].lower()]}
    elif dataset == 'analysis':
        cfg = public_config(c['symbol'])
        output = cfg.get('output')
        interpretation = ('unavailable' if not cfg.get('kind') else
                          'historical_equity_scenario' if cfg.get('currentComparisonAvailable') is False else
                          'operating_cash_sensitivity' if output == 'execution' else
                          'source_multiple_sensitivity' if output in ('earnings_multiple', 'book_multiple') else
                          'illustrative_intrinsic_valuation')
        data = {**identity, 'model': cfg, 'interpretation': interpretation,
                'intrinsic_value_available': interpretation == 'illustrative_intrinsic_valuation',
                'historical_equity_value_available': interpretation == 'historical_equity_scenario',
                'valuation_as_of': cfg.get('valuationAsOf'),
                'model_reference_dates': cfg.get('referenceDates'),
                'current_comparison_available': cfg.get('currentComparisonAvailable', False),
                'strengths': c['strengths'], 'risks': c['risks'],
                'sections': [s for s in c['sections'] if s['name'] in ('Forecast', 'Model assumptions', 'Valuation', 'Scenarios')]}
    elif dataset == 'news':
        data = sorted(c['news'], key=lambda n: n.get('date', ''), reverse=True)
        metadata['news_type'] = 'published_announcements_and_source_summaries'
        metadata['total'] = len(data)
    elif dataset == 'prices':
        data = [dict(zip(('timestamp', 'open', 'high', 'low', 'close', 'volume'), b)) for b in bars]
        metadata.update(interval='daily', timestamp_unit='unix_seconds', total=len(data))
    else:
        raise ValueError('Unknown public dataset.')
    return {'data': data, 'meta': metadata}
