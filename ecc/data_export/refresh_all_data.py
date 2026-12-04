"""Unified auto-updater for Artha: live consensus, broker/SEBI reports, TTM fundamentals, NSE filings, and EOD prices."""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
WEB = HERE.parent / "web"
DATA = WEB / "data"

for p in (str(HERE), str(WEB)):
    if p not in sys.path:
        sys.path.insert(0, p)

import fetch_news  # noqa: E402
import live_market  # noqa: E402
import update_eod_prices  # noqa: E402

IST = timezone(timedelta(hours=5, minutes=30))


def _atomic_json(path: Path, payload) -> None:
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False), encoding="utf-8")
    tmp.replace(path)


def _ref_price(symbol: str) -> float | None:
    p = DATA / "prices" / f"{symbol}.json"
    if not p.exists():
        return None
    try:
        bars = json.loads(p.read_text(encoding="utf-8"))
        return float(bars[-1][4]) if bars else None
    except Exception:
        return None


def _refresh_company(row: list, with_news: bool) -> tuple[str, dict, int]:
    symbol, name = row[0], row[1]
    ref_price = _ref_price(symbol)
    consensus, fundamentals = live_market.fetch_yahoo_summary(symbol, timeout=8)
    reports = live_market.fetch_broker_reports(symbol, name, ref_price=ref_price, timeout=8)
    # Trim reports to 10 compact items to keep bundle lean for serverless cold starts
    compact_reports = [
        {**r, "thesis": (r.get("thesis") or "")[:180]}
        for r in reports[:10]
    ]
    bundle = {}
    if consensus:
        bundle["consensus"] = consensus
    if fundamentals:
        bundle["fundamentals"] = fundamentals
    if compact_reports:
        bundle["reports"] = compact_reports

    news_updated = 0
    if with_news:
        news_path = DATA / "news" / f"{symbol}.json"
        if True:
            try:
                old = json.loads(news_path.read_text(encoding="utf-8")) if news_path.exists() else []
                url = fetch_news.URL.format(urllib.parse.quote(symbol))
                req = urllib.request.Request(url, headers=fetch_news.HEADERS)
                with urllib.request.urlopen(req, timeout=8) as r:
                    raw = json.loads(r.read().decode("utf-8"))
                since = datetime.now(IST).replace(tzinfo=None) - timedelta(days=365)
                incoming = fetch_news.items(raw, since)
                saved = {(row_old.get("pdf") or (row_old.get("date"), row_old.get("text", ""))): row_old for row_old in old}
                for item in incoming:
                    key = item.get("pdf") or (item["date"], item.get("text", ""))
                    prev = saved.get(key, {})
                    kept = {k: prev[k] for k in ("summary", "url") if k in prev and prev.get("text") == item["text"]}
                    saved[key] = {**item, **kept}
                merged = sorted(saved.values(), key=lambda x: x.get("date", ""), reverse=True)[:100]
                if merged != old:
                    _atomic_json(news_path, merged)
                    news_updated = 1
            except Exception:
                pass
    return symbol, bundle, news_updated


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--symbols", help="Optional comma-separated NSE symbols (defaults to all covered companies)")
    parser.add_argument("--with-news", action="store_true", help="Refresh NSE corporate announcements for covered stocks")
    parser.add_argument("--with-prices", action="store_true", help="Also run EOD Bhavcopy price snapshot updater")
    parser.add_argument("--workers", type=int, default=6, help="Worker thread count (default: 6)")
    args = parser.parse_args()

    if args.with_prices:
        sys.argv = ["update_eod_prices.py"]
        update_eod_prices.main()

    registry = json.loads((DATA / "registry.json").read_text(encoding="utf-8"))
    covered = [r for r in registry if r[4]]
    if args.symbols:
        wanted = {s.strip().upper() for s in args.symbols.split(",") if s.strip()}
        covered = [r for r in registry if r[0].upper() in wanted]

    existing = {}
    if live_market.SNAPSHOT_PATH.exists():
        try:
            existing = json.loads(live_market.SNAPSHOT_PATH.read_text(encoding="utf-8")).get("companies", {})
        except Exception:
            existing = {}

    # Warm Yahoo cookie+crumb session once before parallel workers
    try:
        live_market._yahoo_opener(force_refresh=True)
    except Exception as exc:
        print(f"Warning: Yahoo session warmup failed ({exc}); continuing with fallbacks.")

    results = dict(existing)
    stats = {"total": len(covered), "consensus": 0, "fundamentals": 0, "reports": 0, "news_updated": 0}
    started = time.monotonic()

    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        futs = {pool.submit(_refresh_company, row, args.with_news): row[0] for row in covered}
        for i, fut in enumerate(as_completed(futs), 1):
            sym = futs[fut]
            try:
                symbol, bundle, n_upd = fut.result()
                prev = existing.get(symbol, {})
                merged = {
                    "consensus": bundle.get("consensus") or prev.get("consensus"),
                    "fundamentals": bundle.get("fundamentals") or prev.get("fundamentals"),
                    "reports": bundle.get("reports") or prev.get("reports") or [],
                }
                merged = {k: v for k, v in merged.items() if v}
                if merged:
                    results[symbol] = merged
                if merged.get("consensus"):
                    stats["consensus"] += 1
                if merged.get("fundamentals"):
                    stats["fundamentals"] += 1
                if merged.get("reports"):
                    stats["reports"] += 1
                stats["news_updated"] += n_upd
            except Exception as exc:
                print(f"Warning: {sym} failed ({exc})")
            if i % 40 == 0 or i == len(covered):
                print(f"Refreshed {i}/{len(covered)} covered companies ({time.monotonic() - started:.1f}s)", flush=True)

    snapshot = {
        "updatedAt": datetime.now(IST).isoformat(timespec="seconds"),
        "coveredCount": len(covered),
        "companies": dict(sorted(results.items())),
    }
    _atomic_json(live_market.SNAPSHOT_PATH, snapshot)
    size_kb = live_market.SNAPSHOT_PATH.stat().st_size / 1024
    print(json.dumps({**stats, "snapshotKB": round(size_kb, 1)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
