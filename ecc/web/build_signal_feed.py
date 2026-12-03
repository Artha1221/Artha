"""Offline builder for ecc/web/data/signal_feed.json across all NSE companies."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from signal_news import clean_filings

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"


def build():
    registry = json.loads((DATA / "registry.json").read_text(encoding="utf-8"))
    raw_total = 0
    dedup_total = 0
    signal_all = []
    noise_all = []
    sample_stats = {}

    for symbol, name, sector, _subtype, _covered in registry:
        p = DATA / "news" / f"{symbol}.json"
        if not p.exists():
            continue
        raw = json.loads(p.read_text(encoding="utf-8"))
        raw_total += len(raw)
        cleaned = clean_filings(raw, symbol=symbol, name=name, sector=sector)
        dedup_total += len(cleaned)
        if symbol in ("SUNPHARMA", "HDFCBANK", "TCS", "BSE"):
            sample_stats[symbol] = {
                "raw": len(raw),
                "clean": len(cleaned),
                "noise": sum(1 for x in cleaned if x["isNoise"]),
                "sample": [(x["tag"], x["signal"], x["headline"]) for x in cleaned[:3]],
            }
        for item in cleaned:
            compact = {
                "symbol": item["symbol"],
                "name": item["name"],
                "sector": item["sector"],
                "date": item["date"],
                "tag": item["tag"],
                "category": item["category"],
                "signal": item["signal"],
                "isNoise": item["isNoise"],
                "sourceType": item["sourceType"],
                "publisher": item["publisher"],
                "headline": item["headline"],
                "summary": item["summary"],
                "url": item["url"],
            }
            (noise_all if item["isNoise"] else signal_all).append(compact)

    signal_all.sort(key=lambda x: x["date"], reverse=True)
    noise_all.sort(key=lambda x: x["date"], reverse=True)
    combined = sorted(signal_all[:360] + noise_all[:90], key=lambda x: x["date"], reverse=True)
    updated_at = combined[0]["date"][:10] if combined else ""
    tags = sorted({x["tag"] for x in combined})

    out = {
        "updatedAt": updated_at,
        "rawTotal": raw_total,
        "dedupTotal": dedup_total,
        "tags": tags,
        "items": combined,
    }
    out_path = DATA / "signal_feed.json"
    out_path.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    tag_counts = Counter(x["tag"] for x in signal_all[:360])
    size_kb = out_path.stat().st_size / 1024
    print(f"Generated signal_feed.json ({size_kb:.1f} KB): raw={raw_total} -> dedup={dedup_total}, kept={len(combined)} (signal={min(360, len(signal_all))}, noise={min(90, len(noise_all))}), updatedAt={updated_at}")
    print("Top signal tags:", tag_counts.most_common())
    for sym, st in sample_stats.items():
        print(f"  {sym}: raw={st['raw']} -> clean={st['clean']} (noise={st['noise']}) | top={st['sample']}")


if __name__ == "__main__":
    build()
