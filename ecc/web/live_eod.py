"""Automatic live End-of-Day stock price updater (3:45 PM IST cutoff, NSE Bhavcopy + Yahoo Finance fallback)."""

from __future__ import annotations

import csv
import io
import json
import os
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from datetime import date, datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))
BHAV = "https://nsearchives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_{:%Y%m%d}_F_0000.csv.zip"
YAHOO_CHART = "https://query1.finance.yahoo.com/v8/finance/chart/{}.NS?range=1mo&interval=1d"
HEADERS = {"User-Agent": "Mozilla/5.0", "Referer": "https://www.nseindia.com/"}
SUPPORTED_SERIES = ("EQ", "BE", "RR", "IV")

_LOCK = threading.Lock()
_CACHE: dict[str, object] = {"trade_date": None, "rows": None, "fetched_at": 0.0, "fail_until": 0.0}
_BHAV_CACHE: dict[date, tuple[float, dict[str, tuple] | None]] = {}
_YAHOO_CACHE: dict[str, tuple[float, dict[date, tuple]]] = {}


def latest_market_date(now_utc: datetime | None = None) -> date:
    """Latest completed NSE cash-market session in IST (>= 15:45 IST counts today on weekdays)."""
    now_ist = (now_utc or datetime.now(timezone.utc)).astimezone(IST)
    d = now_ist.date()
    if d.weekday() < 5 and (now_ist.hour, now_ist.minute) < (15, 45):
        d -= timedelta(days=1)
    while d.weekday() >= 5:
        d -= timedelta(days=1)
    return d


def _normalize_bar(o: float, h: float, low: float, c: float, vol: float | int) -> tuple | None:
    if min(o, h, low, c) <= 0:
        return None
    o_r, c_r = round(float(o), 2), round(float(c), 2)
    h_r = round(max(float(h), o_r, c_r), 2)
    l_r = round(min(float(low), o_r, c_r), 2)
    return (o_r, h_r, l_r, c_r, max(0, int(vol)))


def _parse_bhav_zip(raw: bytes) -> dict[str, tuple]:
    with zipfile.ZipFile(io.BytesIO(raw)) as zf:
        text = zf.read(zf.namelist()[0]).decode("utf-8", errors="ignore")
    rows: dict[str, tuple] = {}
    for r in csv.DictReader(io.StringIO(text)):
        srs = (r.get("SctySrs") or "").strip().upper()
        sym = (r.get("TckrSymb") or "").strip().upper()
        if not sym or srs not in SUPPORTED_SERIES or (sym in rows and srs != "EQ"):
            continue
        try:
            bar = _normalize_bar(
                float(r["OpnPric"]),
                float(r["HghPric"]),
                float(r["LwPric"]),
                float(r["ClsPric"]),
                float(r.get("TtlTradgVol") or 0),
            )
        except (KeyError, TypeError, ValueError):
            continue
        if bar:
            rows[sym] = bar
    return rows


def _fetch_bhav_day(d: date) -> tuple[dict[str, tuple] | None, bool]:
    """Return (rows, network_error) for a single NSE Bhavcopy date, using in-memory cache."""
    now = time.monotonic()
    with _LOCK:
        hit = _BHAV_CACHE.get(d)
        if hit and (hit[1] is not None or now < hit[0]):
            return hit[1], False
    try:
        req = urllib.request.Request(BHAV.format(d), headers=HEADERS)
        with urllib.request.urlopen(req, timeout=4) as resp:
            rows = _parse_bhav_zip(resp.read())
        with _LOCK:
            _BHAV_CACHE[d] = (now + (86400.0 if rows else 900.0), rows or None)
        return (rows or None), False
    except urllib.error.HTTPError as exc:
        with _LOCK:
            _BHAV_CACHE[d] = (now + 900.0, None)
        return None, exc.code != 404
    except Exception:
        with _LOCK:
            _BHAV_CACHE[d] = (now + 300.0, None)
        return None, True


def _fetch_bhav_rows(trade_date: date) -> tuple[date, dict[str, tuple]] | tuple[None, None]:
    for offset in range(5):
        d = trade_date - timedelta(days=offset)
        if d.weekday() >= 5:
            continue
        rows, _ = _fetch_bhav_day(d)
        if rows:
            return d, rows
    return None, None


def get_latest_eod_rows() -> tuple[date | None, dict[str, tuple]]:
    """Return cached latest NSE CM Bhavcopy rows, retrying every 15 min until target date publishes."""
    if os.environ.get("ARTHA_DISABLE_LIVE_EOD") == "1":
        return None, {}
    target = latest_market_date()
    now = time.monotonic()
    with _LOCK:
        cached_date = _CACHE["trade_date"]
        if isinstance(cached_date, date) and cached_date >= target and isinstance(_CACHE["rows"], dict):
            return cached_date, _CACHE["rows"]
        if now < float(_CACHE["fail_until"]):
            return (cached_date if isinstance(cached_date, date) else None), (_CACHE["rows"] or {})  # type: ignore[return-value]

    d, rows = _fetch_bhav_rows(target)
    with _LOCK:
        if d and rows:
            _CACHE["trade_date"] = d
            _CACHE["rows"] = rows
            _CACHE["fetched_at"] = now
            # If today's session closed at 3:45 PM IST but NSE hasn't published Bhavcopy yet, retry in 15 min
            _CACHE["fail_until"] = 0.0 if d >= target else now + 900.0
            return d, rows
        _CACHE["fail_until"] = now + 900.0
        return (_CACHE["trade_date"] if isinstance(_CACHE["trade_date"], date) else None), (_CACHE["rows"] or {})  # type: ignore[return-value]


def _fetch_yahoo_eod_bars(symbol: str, target: date) -> dict[date, tuple]:
    """Fetch up to 1 month of daily OHLCV bars from Yahoo Finance as fallback/backfill."""
    sym = (symbol or "").upper()
    now = time.monotonic()
    with _LOCK:
        hit = _YAHOO_CACHE.get(sym)
        if hit and now < hit[0]:
            return {d: row for d, row in hit[1].items() if d <= target}
    try:
        req = urllib.request.Request(YAHOO_CHART.format(urllib.parse.quote(sym)), headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=4) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        res = (payload.get("chart") or {}).get("result") or []
        if not res:
            raise ValueError("No chart result")
        ts_list = res[0].get("timestamp") or []
        quote = ((res[0].get("indicators") or {}).get("quote") or [{}])[0]
        bars_by_date: dict[date, tuple] = {}
        for i, stamp in enumerate(ts_list):
            d = datetime.fromtimestamp(stamp, IST).date()
            if d > target:
                continue
            vals = [quote.get(k, [None] * len(ts_list))[i] for k in ("open", "high", "low", "close")]
            if not all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in vals):
                continue
            vol = quote.get("volume", [0] * len(ts_list))[i]
            bar = _normalize_bar(vals[0], vals[1], vals[2], vals[3], vol if isinstance(vol, (int, float)) and not isinstance(vol, bool) else 0)
            if bar:
                bars_by_date[d] = bar
        with _LOCK:
            _YAHOO_CACHE[sym] = (now + 900.0, bars_by_date)
        return bars_by_date
    except Exception:
        with _LOCK:
            _YAHOO_CACHE[sym] = (now + 900.0, {})
        return {}


def _fetch_yahoo_eod_bar(symbol: str, target: date) -> tuple[date | None, tuple | None]:
    """Compatibility helper returning the single latest Yahoo bar up to target."""
    bars = _fetch_yahoo_eod_bars(symbol, target)
    if not bars:
        return None, None
    best_d = max(bars)
    return best_d, bars[best_d]


def _apply_date_bars(bars: list, by_date: dict[date, tuple]) -> list:
    if not by_date:
        return bars
    by_ts: dict[int, list] = {int(b[0]): list(b) for b in bars if isinstance(b, list) and len(b) >= 5}
    changed = False
    for d in sorted(by_date):
        ts = int(datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp())
        o, h, low, c, vol = by_date[d]
        new_bar = [ts, o, h, low, c, vol]
        if by_ts.get(ts) != new_bar:
            by_ts[ts] = new_bar
            changed = True
    if not changed:
        return bars
    return [by_ts[ts] for ts in sorted(by_ts)]


def merge_cached_bars(symbol: str, bars: list) -> list:
    """Merge any already-cached EOD bars without performing network I/O (used by fast mode)."""
    if os.environ.get("ARTHA_DISABLE_LIVE_EOD") == "1":
        return bars
    sym = (symbol or "").upper()
    target = latest_market_date()
    last_bar_date = datetime.fromtimestamp(bars[-1][0], timezone.utc).date() if bars else (target - timedelta(days=30))
    by_date: dict[date, tuple] = {}
    with _LOCK:
        yhit = _YAHOO_CACHE.get(sym)
        if yhit:
            for d, row in yhit[1].items():
                if last_bar_date < d <= target:
                    by_date[d] = row
        for d, (_exp, rows) in _BHAV_CACHE.items():
            if rows and sym in rows and last_bar_date <= d <= target:
                by_date[d] = rows[sym]
        cached_date, cached_rows = _CACHE.get("trade_date"), _CACHE.get("rows")
        if isinstance(cached_date, date) and isinstance(cached_rows, dict) and sym in cached_rows and last_bar_date <= cached_date <= target:
            by_date[cached_date] = cached_rows[sym]
    return _apply_date_bars(bars, by_date)


def merge_live_bars(symbol: str, bars: list) -> list:
    """Backfill missed trading days and append/update up to the latest completed NSE EOD bar (3:45 PM IST+)."""
    if os.environ.get("ARTHA_DISABLE_LIVE_EOD") == "1":
        return bars
    sym = (symbol or "").upper()
    target = latest_market_date()
    last_bar_date = datetime.fromtimestamp(bars[-1][0], timezone.utc).date() if bars else (target - timedelta(days=30))

    latest_d, latest_rows = get_latest_eod_rows()
    by_date: dict[date, tuple] = {}
    if latest_d and sym in latest_rows and last_bar_date <= latest_d <= target:
        by_date[latest_d] = latest_rows[sym]

    # Backfill every missing trading day chronologically when static JSON lags behind target
    if last_bar_date < target:
        start_d = max(last_bar_date + timedelta(days=1), target - timedelta(days=28))
        missing_weekdays = [
            start_d + timedelta(days=i)
            for i in range((target - start_d).days + 1)
            if (start_d + timedelta(days=i)).weekday() < 5
        ]
        net_errors = 0
        for d in missing_weekdays:
            if d in by_date:
                continue
            if net_errors >= 2:
                break
            rows_d, is_net_err = _fetch_bhav_day(d)
            if is_net_err:
                net_errors += 1
            elif rows_d and sym in rows_d:
                by_date[d] = rows_d[sym]

        if any(d not in by_date for d in missing_weekdays):
            for d, yrow in _fetch_yahoo_eod_bars(sym, target).items():
                if last_bar_date < d <= target and d not in by_date:
                    by_date[d] = yrow

    return _apply_date_bars(bars, by_date)
