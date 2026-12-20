"""Build two years of daily prices for every registry company from NSE's official daily bhavcopy files.

Run from repo root: python3 ecc/data_export/fetch_prices.py [SYMBOL ...]
End-of-day data; re-run after the 3:30 PM IST close. Each day's file is downloaded once (and cached) for all companies.
Bonus issues and splits are adjusted using NSE's own corporate-action records, so no third-party data is needed.
"""

import csv
import json
import re
import sys
import urllib.error
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
import nse  # noqa: E402

ROOT = HERE.parents[1]
OUT = HERE.parent / "web" / "data" / "prices"
DAYS = 730


def factor(subject):
    """Price factor for a bonus or split corporate action, or None. "Bonus a:b" = a new shares for every b held."""
    if m := re.search(r"Bonus\s+(\d+)\s*:\s*(\d+)", subject, re.I):
        a, b = map(int, m.groups())
        return b / (a + b)
    if m := re.search(r"From\s+R[es]\.?\s*([\d.]+).*?To\s+R[es]\.?\s*([\d.]+)", subject, re.I):
        return float(m.group(2)) / float(m.group(1))
    return None


def actions(since):
    """{symbol: [(ex_date_unix, factor)]} for every bonus and split on NSE since `since` (one market-wide request)."""
    out = {}
    for a in nse.api(f"corporates-corporateActions?index=equities&from_date={since:%d-%m-%Y}&to_date={date.today():%d-%m-%Y}"):
        f = factor(a["subject"])
        if f and a["exDate"] != "-":
            ex = nse.day(a["exDate"])
            out.setdefault(a["symbol"], []).append((int(datetime(ex.year, ex.month, ex.day, tzinfo=timezone.utc).timestamp()), f))
    return out


def adjusted(bars, acts):
    """bars: [[t, o, h, l, c, v, ...]] oldest first → [[t, o, h, l, c, v]] with every bar before a bonus or split
    ex-date scaled by its factor (prices × f, volume ÷ f), so the chart doesn't show the share-count change as a crash."""
    out = []
    for b in bars:
        f = 1.0
        for ex, k in acts:
            if b[0] < ex:
                f *= k
        out.append([b[0]] + [round(x * f, 2) for x in b[1:5]] + [round(b[5] / f)])
    return out


def main(symbols):
    OUT.mkdir(parents=True, exist_ok=True)
    series = {s: [] for s in symbols}
    days = [date.today() - timedelta(days=d) for d in range(DAYS, -1, -1)]
    # Special sessions (for example Muhurat trading) may occur on weekends.
    for i, day in enumerate(days):
        try:
            rows = nse.bhav_all(day)
        except urllib.error.HTTPError as e:
            if e.code == 404:  # market holiday
                continue
            raise
        t = int(datetime(day.year, day.month, day.day, tzinfo=timezone.utc).timestamp())
        for s in symbols:
            if s in rows:
                series[s].append([t, *rows[s]])
        if i % 100 == 99:
            print(f"  {day}: {i + 1} calendar days checked", flush=True)
    failed = {s: "not traded on NSE in the window (renamed or delisted?)" for s, b in series.items() if len(b) < 2}
    acts = actions(days[0])
    for s, b in series.items():
        if s not in failed:
            (OUT / f"{s}.json").write_text(json.dumps(adjusted(b, acts.get(s, [])), separators=(",", ":")), encoding="utf-8")
    (OUT / "_failed.json").write_text(json.dumps(failed, indent=1), encoding="utf-8")
    print(f"Wrote {OUT}: {len(symbols) - len(failed)} of {len(symbols)} companies; {len(failed)} without NSE prices")


if __name__ == "__main__":
    assert factor("Bonus 1:1") == 0.5 and factor("Bonus 1:2") == 2 / 3
    assert factor("Face Value Split (Sub-Division) - From Rs 10/- Per Share To Rs 2/- Per Share") == 0.2
    assert factor("Face Value Split (Sub-Division) - From Rs 5/- Per Share To Re 1/- Per Share") == 0.2
    assert factor("Interim Dividend - Rs 6 Per Share") is None
    # 1:1 bonus with ex-date at t=3: earlier bars halve and their volume doubles.
    assert adjusted([[1, 100, 100, 100, 100, 10], [3, 51, 51, 51, 51, 20]], [(3, 0.5)]) == \
        [[1, 50, 50, 50, 50, 20], [3, 51, 51, 51, 51, 20]]
    registry = [r["ticker"].removesuffix(".NS") for r in csv.DictReader((ROOT / "companies" / "registry.csv").open(encoding="utf-8"))]
    main(sys.argv[1:] or registry)
