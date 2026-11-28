"""Daily End-of-Day NSE Bhavcopy updater for Artha equity price snapshots."""

from __future__ import annotations

import argparse
import json
import sys
import urllib.error
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import nse  # noqa: E402

IST = timezone(timedelta(hours=5, minutes=30))
DEFAULT_PRICES_DIR = ROOT.parent / "web" / "data" / "prices"


def to_trade_date(raw: str | None) -> date:
    if not raw:
        return datetime.now(IST).date()
    return date.fromisoformat(raw)


def upsert_prices(prices_dir: Path, trade_date: date, rows: dict[str, tuple], dry_run: bool = False) -> dict[str, int]:
    ts = int(datetime(trade_date.year, trade_date.month, trade_date.day, tzinfo=timezone.utc).timestamp())
    counts = {"updated": 0, "unchanged": 0, "missing_bhav": 0}
    for path in sorted(prices_dir.glob("*.json")):
        symbol = path.stem.upper()
        if symbol not in rows:
            counts["missing_bhav"] += 1
            continue
        o, h, low, c, vol, _ = rows[symbol]
        new_bar = [ts, o, h, low, c, vol]
        bars = json.loads(path.read_text(encoding="utf-8"))
        idx = next((i for i, b in enumerate(bars) if b[0] == ts), None)
        if idx is not None:
            if bars[idx] == new_bar:
                counts["unchanged"] += 1
                continue
            bars[idx] = new_bar
        else:
            bars.append(new_bar)
            bars.sort(key=lambda b: b[0])
        if not dry_run:
            path.write_text(json.dumps(bars, separators=(",", ":")), encoding="utf-8")
        counts["updated"] += 1
    return counts


def main() -> int:
    parser = argparse.ArgumentParser(description="Update Artha EOD equity prices from NSE CM Bhavcopy.")
    parser.add_argument("--date", help="Trading date in YYYY-MM-DD (defaults to today IST).")
    parser.add_argument("--prices-dir", type=Path, default=DEFAULT_PRICES_DIR, help="Directory holding <SYMBOL>.json bars.")
    parser.add_argument("--dry-run", action="store_true", help="Compute updates without writing JSON files.")
    args = parser.parse_args()

    trade_date = to_trade_date(args.date)
    try:
        rows = nse.bhav_all(trade_date)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            print(f"NSE Bhavcopy unavailable (holiday or pre-publish) for {trade_date.isoformat()}; skipping.")
            return 0
        raise

    counts = upsert_prices(args.prices_dir, trade_date, rows, dry_run=args.dry_run)
    print(f"EOD {trade_date.isoformat()}: updated={counts['updated']}, unchanged={counts['unchanged']}, missing_bhav={counts['missing_bhav']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
