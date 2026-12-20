"""Daily End-of-Day NSE Bhavcopy updater for Artha equity price snapshots (with missed-day catch-up & Yahoo fallback)."""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import nse  # noqa: E402

IST = timezone(timedelta(hours=5, minutes=30))
DEFAULT_PRICES_DIR = ROOT.parent / "web" / "data" / "prices"
YAHOO_CHART = "https://query1.finance.yahoo.com/v8/finance/chart/{}.NS?range=1mo&interval=1d"


def to_trade_date(raw: str | None) -> date:
    if raw:
        return date.fromisoformat(raw)
    now_ist = datetime.now(IST)
    d = now_ist.date()
    if d.weekday() < 5 and (now_ist.hour, now_ist.minute) < (15, 45):
        d -= timedelta(days=1)
    while d.weekday() >= 5:
        d -= timedelta(days=1)
    return d


def _normalize_row(row: tuple) -> list[float | int] | None:
    o, h, low, c, vol = row[:5]
    if min(o, h, low, c) <= 0:
        return None
    o_r, c_r = round(float(o), 2), round(float(c), 2)
    h_r = round(max(float(h), o_r, c_r), 2)
    l_r = round(min(float(low), o_r, c_r), 2)
    return [o_r, h_r, l_r, c_r, max(0, int(vol))]


def _fetch_yahoo_bars(symbol: str, target: date) -> dict[date, tuple]:
    url = YAHOO_CHART.format(urllib.parse.quote(symbol.upper()))
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=6) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        res = (payload.get("chart") or {}).get("result") or []
        if not res:
            return {}
        ts_list = res[0].get("timestamp") or []
        quote = ((res[0].get("indicators") or {}).get("quote") or [{}])[0]
        out: dict[date, tuple] = {}
        for i, stamp in enumerate(ts_list):
            d = datetime.fromtimestamp(stamp, IST).date()
            if d > target:
                continue
            vals = [quote.get(k, [None] * len(ts_list))[i] for k in ("open", "high", "low", "close")]
            if not all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in vals):
                continue
            vol = quote.get("volume", [0] * len(ts_list))[i]
            norm = _normalize_row((vals[0], vals[1], vals[2], vals[3], vol if isinstance(vol, (int, float)) and not isinstance(vol, bool) else 0))
            if norm:
                out[d] = tuple(norm)
        return out
    except Exception:
        return {}


def _earliest_latest_date(prices_dir: Path, trade_date: date | None = None) -> date | None:
    dates: list[date] = []
    for path in prices_dir.glob("*.json"):
        if path.stem.startswith("_"):
            continue
        try:
            bars = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(bars, list) and bars and bars[-1]:
                dates.append(datetime.fromtimestamp(bars[-1][0], timezone.utc).date())
        except Exception:
            continue
    if not dates:
        return None
    if trade_date:
        recent = [d for d in dates if d >= trade_date - timedelta(days=45)]
        if recent:
            return min(recent)
    return min(dates)


def upsert_prices_multi(
    prices_dir: Path,
    rows_by_date: dict[date, dict[str, tuple]],
    dry_run: bool = False,
) -> dict[str, int]:
    counts = {"updated": 0, "unchanged": 0, "missing_bhav": 0}
    ts_map = {
        d: int(datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp())
        for d in sorted(rows_by_date)
    }
    for path in sorted(prices_dir.glob("*.json")):
        if path.stem.startswith("_"):
            continue
        symbol = path.stem.upper()
        bars = json.loads(path.read_text(encoding="utf-8"))
        by_ts = {b[0]: b for b in bars}
        file_changed = False
        had_symbol = False
        for d, ts in ts_map.items():
            rows = rows_by_date[d]
            if symbol not in rows:
                continue
            had_symbol = True
            norm = _normalize_row(rows[symbol])
            if not norm:
                continue
            new_bar = [ts, *norm]
            if by_ts.get(ts) != new_bar:
                by_ts[ts] = new_bar
                file_changed = True
        if not had_symbol:
            counts["missing_bhav"] += 1
            continue
        if not file_changed:
            counts["unchanged"] += 1
            continue
        merged = [by_ts[ts] for ts in sorted(by_ts)]
        if not dry_run:
            path.write_text(json.dumps(merged, separators=(",", ":")), encoding="utf-8")
        counts["updated"] += 1
    return counts


def upsert_prices(prices_dir: Path, trade_date: date, rows: dict[str, tuple], dry_run: bool = False) -> dict[str, int]:
    return upsert_prices_multi(prices_dir, {trade_date: rows}, dry_run=dry_run)


def catchup_dates(prices_dir: Path, trade_date: date, max_trading_days: int = 10) -> list[date]:
    earliest = _earliest_latest_date(prices_dir, trade_date)
    start_d = max(earliest + timedelta(days=1), trade_date - timedelta(days=16)) if earliest else (trade_date - timedelta(days=16))
    if start_d > trade_date:
        start_d = trade_date
    weekdays = [
        start_d + timedelta(days=i)
        for i in range((trade_date - start_d).days + 1)
        if (start_d + timedelta(days=i)).weekday() < 5
    ]
    return weekdays[-max_trading_days:] if len(weekdays) > max_trading_days else weekdays


def main() -> int:
    parser = argparse.ArgumentParser(description="Update Artha EOD equity prices from NSE CM Bhavcopy.")
    parser.add_argument("--date", help="Trading date in YYYY-MM-DD (defaults to latest completed NSE session IST).")
    parser.add_argument("--prices-dir", type=Path, default=DEFAULT_PRICES_DIR, help="Directory holding <SYMBOL>.json bars.")
    parser.add_argument("--dry-run", action="store_true", help="Compute updates without writing JSON files.")
    args = parser.parse_args()

    trade_date = to_trade_date(args.date)
    dates = [trade_date] if args.date else catchup_dates(args.prices_dir, trade_date)
    rows_by_date: dict[date, dict[str, tuple]] = {}
    missing_dates: list[date] = []

    for d in dates:
        try:
            rows = nse.bhav_all(d)
            if rows:
                rows_by_date[d] = rows
        except (urllib.error.HTTPError, urllib.error.URLError, OSError) as exc:
            if isinstance(exc, urllib.error.HTTPError) and exc.code != 404:
                raise
            missing_dates.append(d)

    # Probe Yahoo Finance for missing dates so pre-publish 15:45 IST sessions fall back to Yahoo while holidays skip
    if missing_dates:
        active_syms: list[str] = []
        fallback_syms: list[str] = []
        for p in sorted(args.prices_dir.glob("*.json")):
            if p.stem.startswith("_"):
                continue
            fallback_syms.append(p.stem.upper())
            try:
                bars = json.loads(p.read_text(encoding="utf-8"))
                if isinstance(bars, list) and bars and bars[-1]:
                    if datetime.fromtimestamp(bars[-1][0], timezone.utc).date() >= trade_date - timedelta(days=45):
                        active_syms.append(p.stem.upper())
            except Exception:
                continue
            if len(active_syms) >= 3:
                break
        probe_syms = active_syms or fallback_syms[:3]
        active_missing: set[date] = set()
        for sym in probe_syms:
            ybars = _fetch_yahoo_bars(sym, trade_date)
            for d in missing_dates:
                if d in ybars:
                    active_missing.add(d)
        if active_missing:
            symbols = [p.stem.upper() for p in sorted(args.prices_dir.glob("*.json")) if not p.stem.startswith("_")]
            with ThreadPoolExecutor(max_workers=8) as pool:
                for sym, ybars in zip(symbols, pool.map(lambda s: _fetch_yahoo_bars(s, trade_date), symbols)):
                    for d in active_missing:
                        if d in ybars:
                            rows_by_date.setdefault(d, {})[sym] = ybars[d]

    if not rows_by_date:
        print(f"NSE Bhavcopy unavailable (holiday or pre-publish) for {trade_date.isoformat()}; skipping.")
        return 0

    counts = upsert_prices_multi(args.prices_dir, rows_by_date, dry_run=args.dry_run)
    applied = ",".join(d.isoformat() for d in sorted(rows_by_date))
    print(f"EOD [{applied}]: updated={counts['updated']}, unchanged={counts['unchanged']}, missing_bhav={counts['missing_bhav']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
