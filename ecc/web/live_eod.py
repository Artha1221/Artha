"""Automatic live End-of-Day stock price updater (3:45 PM IST cutoff, NSE Bhavcopy + Yahoo Finance fallback)."""

from __future__ import annotations

import csv
import io
import json
import os
import threading
import time
import urllib.parse
import urllib.request
import zipfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

IST = timezone(timedelta(hours=5, minutes=30))
BHAV = "https://nsearchives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_{:%Y%m%d}_F_0000.csv.zip"
YAHOO_CHART = "https://query1.finance.yahoo.com/v8/finance/chart/{}.NS?range=5d&interval=1d"
HEADERS = {"User-Agent": "Mozilla/5.0", "Referer": "https://www.nseindia.com/"}

_LOCK = threading.Lock()
_CACHE: dict[str, object] = {"trade_date": None, "rows": None, "fetched_at": 0.0, "fail_until": 0.0}
_YAHOO_CACHE: dict[str, tuple[float, date | None, tuple | None]] = {}


def latest_market_date(now_utc: datetime | None = None) -> date:
    """Latest completed NSE cash-market session in IST (>= 15:45 IST counts today on weekdays)."""
    now_ist = (now_utc or datetime.now(timezone.utc)).astimezone(IST)
    d = now_ist.date()
    if d.weekday() < 5 and (now_ist.hour, now_ist.minute) < (15, 45):
        d -= timedelta(days=1)
    while d.weekday() >= 5:
        d -= timedelta(days=1)
    return d


def _fetch_bhav_rows(trade_date: date) -> tuple[date, dict[str, tuple]] | tuple[None, None]:
    for offset in range(4):
        d = trade_date - timedelta(days=offset)
        if d.weekday() >= 5:
            continue
        url = BHAV.format(d)
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=4) as resp:
                raw = resp.read()
            with zipfile.ZipFile(io.BytesIO(raw)) as zf:
                text = zf.read(zf.namelist()[0]).decode("utf-8", errors="ignore")
            rows: dict[str, tuple] = {}
            for r in csv.DictReader(io.StringIO(text)):
                if r.get("SctySrs") == "EQ" and r.get("TckrSymb"):
                    sym = r["TckrSymb"].strip().upper()
                    rows[sym] = (
                        float(r["OpnPric"]),
                        float(r["HghPric"]),
                        float(r["LwPric"]),
                        float(r["ClsPric"]),
                        int(float(r["TtlTradgVol"])),
                    )
            if rows:
                return d, rows
        except Exception:
            continue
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


def _fetch_yahoo_eod_bar(symbol: str, target: date) -> tuple[date | None, tuple | None]:
    """Fetch immediate post-close daily OHLCV bar (used right after 3:45 PM IST before NSE Bhavcopy publishes)."""
    sym = (symbol or "").upper()
    now = time.monotonic()
    with _LOCK:
        hit = _YAHOO_CACHE.get(sym)
        if hit and now < hit[0]:
            return hit[1], hit[2]
    try:
        req = urllib.request.Request(YAHOO_CHART.format(urllib.parse.quote(sym)), headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=4) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        res = (payload.get("chart") or {}).get("result") or []
        if not res:
            raise ValueError("No chart result")
        ts_list = res[0].get("timestamp") or []
        quote = ((res[0].get("indicators") or {}).get("quote") or [{}])[0]
        best_d, best_bar = None, None
        for i, stamp in enumerate(ts_list):
            d = datetime.fromtimestamp(stamp, IST).date()
            if d > target:
                continue
            vals = [quote.get(k, [None] * len(ts_list))[i] for k in ("open", "high", "low", "close")]
            if not all(isinstance(v, (int, float)) for v in vals):
                continue
            vol = quote.get("volume", [0] * len(ts_list))[i]
            if best_d is None or d >= best_d:
                best_d = d
                best_bar = (
                    round(float(vals[0]), 2),
                    round(float(vals[1]), 2),
                    round(float(vals[2]), 2),
                    round(float(vals[3]), 2),
                    int(vol) if isinstance(vol, (int, float)) else 0,
                )
        with _LOCK:
            _YAHOO_CACHE[sym] = (now + 900.0, best_d, best_bar)
        return best_d, best_bar
    except Exception:
        with _LOCK:
            _YAHOO_CACHE[sym] = (now + 900.0, None, None)
        return None, None


def merge_live_bars(symbol: str, bars: list) -> list:
    """Append or update the latest completed NSE EOD bar (3:45 PM IST+) if newer than stored static JSON."""
    if os.environ.get("ARTHA_DISABLE_LIVE_EOD") == "1":
        return bars
    sym = (symbol or "").upper()
    target = latest_market_date()
    d, rows = get_latest_eod_rows()
    chosen_d, chosen_row = (d, rows[sym]) if (d and sym in rows) else (None, None)

    if chosen_d is None or chosen_d < target:
        yd, yrow = _fetch_yahoo_eod_bar(sym, target)
        if yd and yrow and (chosen_d is None or yd > chosen_d):
            chosen_d, chosen_row = yd, yrow

    if not chosen_d or not chosen_row:
        return bars
    ts = int(datetime(chosen_d.year, chosen_d.month, chosen_d.day, tzinfo=timezone.utc).timestamp())
    last_ts = bars[-1][0] if bars else 0
    if ts < last_ts:
        return bars
    o, h, low, c, vol = chosen_row
    new_bar = [ts, o, h, low, c, vol]
    out = list(bars)
    if out and out[-1][0] == ts:
        if out[-1] == new_bar:
            return bars
        out[-1] = new_bar
    else:
        out.append(new_bar)
    return out
