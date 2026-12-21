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


def _refresh_company(row: list, with_news: bool, reports_only: bool, tl_reports: list[dict]) -> tuple[str, dict, int]:
    symbol, name = row[0], row[1]
    ref_price = _ref_price(symbol)
    consensus, fundamentals = (None, None) if reports_only else live_market.fetch_yahoo_summary(symbol, timeout=8)
    rss_reports = live_market.fetch_broker_reports(symbol, name, ref_price=ref_price, timeout=8)
    bundle = {}
    if consensus:
        bundle["consensus"] = consensus
    if fundamentals:
        bundle["fundamentals"] = fundamentals
    if tl_reports or rss_reports:
        bundle["reports"] = (tl_reports or []) + (rss_reports or [])

    news_updated = 0
    if with_news and not reports_only:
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
            except Exception as exc:
                print(f"Warning: NSE news refresh failed for {symbol} ({exc})")
    return symbol, bundle, news_updated


def _compact_reports(reports: list[dict]) -> list[dict]:
    return [{**r, "thesis": (r.get("thesis") or "")[:180]} for r in reports[:12]]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--symbols", help="Optional comma-separated NSE symbols (defaults to all covered companies)")
    parser.add_argument("--with-news", action="store_true", help="Refresh NSE corporate announcements for covered stocks")
    parser.add_argument("--with-prices", action="store_true", help="Also run EOD Bhavcopy price snapshot updater")
    parser.add_argument("--reports-only", action="store_true", help="Refresh broker research reports only (skip Yahoo summary & NSE news)")
    parser.add_argument("--reports-days", type=int, default=14, help="Trendlyne lookback window in days (default: 14)")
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

    if not args.reports_only:
        # Warm Yahoo cookie+crumb session once before parallel workers
        try:
            live_market._yahoo_opener(force_refresh=True)
        except Exception as exc:
            print(f"Warning: Yahoo session warmup failed ({exc}); continuing with fallbacks.")

    allowed_syms = {r[0].upper() for r in covered}
    tl_pages = 220 if args.reports_days > 30 else 35
    tl_by_sym = live_market.fetch_trendlyne_recent_reports(
        days=args.reports_days,
        max_pages=tl_pages,
        workers=4,
        timeout=10,
        allowed_symbols=allowed_syms,
    )
    print(
        f"Trendlyne fetched {sum(len(v) for v in tl_by_sym.values())} reports across {len(tl_by_sym)} symbols ({args.reports_days}d).",
        flush=True,
    )

    results = dict(existing)
    if not args.symbols:
        for sym_k, prev_entry in list(results.items()):
            if prev_entry.get("reports"):
                cleaned = _compact_reports(
                    live_market.merge_papers(prev_entry["reports"], [], ref_price=_ref_price(sym_k))
                )
                if cleaned:
                    results[sym_k] = {**prev_entry, "reports": cleaned}
                else:
                    nxt = {k: v for k, v in prev_entry.items() if k != "reports"}
                    if nxt:
                        results[sym_k] = nxt
                    else:
                        results.pop(sym_k, None)

    stats = {
        "total": len(covered), "fetched_companies": 0, "worker_errors": 0,
        "consensus": 0, "fundamentals": 0, "reports": 0, "total_report_rows": 0, "news_updated": 0,
    }
    started = time.monotonic()

    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        futs = {
            pool.submit(_refresh_company, row, args.with_news, args.reports_only, tl_by_sym.get(row[0].upper(), [])): row[0]
            for row in covered
        }
        for i, fut in enumerate(as_completed(futs), 1):
            sym = futs[fut]
            try:
                symbol, bundle, n_upd = fut.result()
                prev = existing.get(symbol, {})
                merged_reports = _compact_reports(
                    live_market.merge_papers(
                        prev.get("reports") or [],
                        bundle.get("reports") or [],
                        ref_price=_ref_price(symbol),
                    )
                )
                merged = {
                    "consensus": bundle.get("consensus") or prev.get("consensus"),
                    "fundamentals": bundle.get("fundamentals") or prev.get("fundamentals"),
                    "reports": merged_reports,
                }
                merged = {k: v for k, v in merged.items() if v}
                if merged:
                    results[symbol] = merged
                if bundle:
                    stats["fetched_companies"] += 1
                if merged.get("consensus"):
                    stats["consensus"] += 1
                if merged.get("fundamentals"):
                    stats["fundamentals"] += 1
                if merged.get("reports"):
                    stats["reports"] += 1
                    stats["total_report_rows"] += len(merged["reports"])
                stats["news_updated"] += n_upd
            except Exception as exc:
                stats["worker_errors"] += 1
                print(f"Warning: {sym} failed ({exc})")
            if i % 40 == 0 or i == len(covered):
                print(f"Refreshed {i}/{len(covered)} covered companies ({time.monotonic() - started:.1f}s)", flush=True)

    # Expiring or reformatting cached reports alone is not a successful refresh.
    if not stats["fetched_companies"] or results == existing:
        print(json.dumps({**stats, "snapshot": "unchanged"}))
        return 0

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
