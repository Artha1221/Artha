"""Fetch each registry company's official NSE announcements from the last 12 months, keeping only material categories.

Run from repo root: python3 ecc/data_export/fetch_news.py [SYMBOL ...]
Source is the exchange itself, so every item is a confirmed company disclosure. Stdlib only.
"""

import csv
import json
import re
import sys
import time
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import quote

HERE = Path(__file__).parent
ROOT = HERE.parents[1]
OUT = HERE.parent / "web" / "data" / "news"
URL = "https://www.nseindia.com/api/corporate-announcements?index=equities&symbol={}"
HEADERS = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) Chrome/130.0 Safari/537.36", "Referer": "https://www.nseindia.com/"}
# Allowlist of material categories; ESOP allotments, lost share certificates, newspaper copies etc. are dropped as noise.
GROUPS = [
    ("Results", r"financial result|outcome of board meeting|board meeting intimation"),
    ("Corporate actions", r"dividend|record date|bonus|split|buy ?back|rights issue"),
    ("Deals", r"merger|amalgamation|acquisition|scheme of arrangement|demerger|joint venture|fund raising|qip"),
    ("Leadership", r"director|appointment|resignation|cessation|management|kmp"),
    ("Ratings", r"credit rating"),
    ("Clarifications", r"news verification|clarification"),
    ("Press and presentations", r"press release|investor presentation"),
    ("Legal", r"litigation|dispute|penalt|order"),
]


def group(category):
    return next((g for g, pat in GROUPS if re.search(pat, category, re.I)), None)


def items(raw, since):
    out = {}
    for a in raw:
        when = datetime.strptime(a["an_dt"], "%d-%b-%Y %H:%M:%S")
        g = group(a["desc"])
        if when >= since and g:
            n = {"date": when.strftime("%Y-%m-%d %H:%M"), "group": g, "category": a["desc"],
                 "text": " ".join(a["attchmntText"].split()), "pdf": a["attchmntFile"] or ""}
            # Companies often file one PDF under two categories (dividend + board outcome): show it once.
            if (same := out.get(n["pdf"])) and n["pdf"]:
                if n["category"] not in same["category"]:
                    same["category"] += " · " + n["category"]
            else:
                out[n["pdf"] or id(n)] = n
    return sorted(out.values(), key=lambda x: x["date"], reverse=True)


def main(symbols):
    OUT.mkdir(parents=True, exist_ok=True)
    since, failed = datetime.now() - timedelta(days=365), {}
    for i, symbol in enumerate(symbols):
        try:
            req = urllib.request.Request(URL.format(quote(symbol)), headers=HEADERS)
            with urllib.request.urlopen(req, timeout=20) as r:
                news = items(json.loads(r.read()), since)
            (OUT / f"{symbol}.json").write_text(json.dumps(news, ensure_ascii=False), encoding="utf-8")
        except Exception as e:  # one bad symbol must not stop the rest
            failed[symbol] = str(e)[:200]
        if i % 50 == 49:
            print(f"  {i + 1}/{len(symbols)} done, {len(failed)} failed", flush=True)
        time.sleep(1)
    (OUT / "_failed.json").write_text(json.dumps(failed, indent=1), encoding="utf-8")
    print(f"Wrote {OUT}: {len(symbols) - len(failed)} of {len(symbols)} companies; {len(failed)} failed")


if __name__ == "__main__":
    assert group("Outcome of Board Meeting") == "Results" and group("Loss of Share Certificates") is None
    raw = [{"an_dt": "01-Oct-2026 10:00:00", "desc": d, "attchmntText": "t", "attchmntFile": "a.pdf"} for d in ("Dividend", "Outcome of Board Meeting")]
    assert [n["category"] for n in items(raw, datetime(2026, 1, 1))] == ["Dividend · Outcome of Board Meeting"]
    registry = [r["ticker"].removesuffix(".NS") for r in csv.DictReader((ROOT / "companies" / "registry.csv").open(encoding="utf-8"))]
    main(sys.argv[1:] or registry)
