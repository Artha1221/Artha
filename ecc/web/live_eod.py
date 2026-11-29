"""Automatic live End-of-Day NSE Bhavcopy fetcher and bar merger (stdlib only)."""

from __future__ import annotations

import csv
import io
import os
import threading
import time
import urllib.request
import zipfile
from datetime import date, datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))
BHAV = "https://nsearchives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_{:%Y%m%d}_F_0000.csv.zip"
HEADERS = {"User-Agent": "Mozilla/5.0", "Referer": "https://www.nseindia.com/"}

_LOCK = threading.Lock()
_CACHE: dict[str, object] = {"trade_date": None, "rows": None, "fetched_at": 0.0, "fail_until": 0.0}


def latest_market_date(now_utc: datetime | None = None) -> date:
    """Latest completed NSE cash-market session in IST (>= 18:30 IST counts today on weekdays)."""
    now_ist = (now_utc or datetime.now(timezone.utc)).astimezone(IST)
    d = now_ist.date()
    if d.weekday() < 5 and (now_ist.hour, now_ist.minute) < (18, 30):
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
            with urllib.request.urlopen(req, timeout=5) as resp:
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
    """Return cached latest NSE CM Bhavcopy rows, refreshing cleanly when a new session closes."""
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
            _CACHE["fail_until"] = 0.0
            return d, rows
        _CACHE["fail_until"] = now + 1800.0  # 30-min negative cache on holiday/offline failure
        return (_CACHE["trade_date"] if isinstance(_CACHE["trade_date"], date) else None), (_CACHE["rows"] or {})  # type: ignore[return-value]


def merge_live_bars(symbol: str, bars: list) -> list:
    """Append or update the latest completed NSE EOD bar if newer than stored static JSON."""
    d, rows = get_latest_eod_rows()
    sym = (symbol or "").upper()
    if not d or sym not in rows:
        return bars
    ts = int(datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp())
    last_ts = bars[-1][0] if bars else 0
    if ts < last_ts:
        return bars
    o, h, low, c, vol = rows[sym]
    new_bar = [ts, o, h, low, c, vol]
    out = list(bars)
    if out and out[-1][0] == ts:
        if out[-1] == new_bar:
            return bars
        out[-1] = new_bar
    else:
        out.append(new_bar)
    return out
