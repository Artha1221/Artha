"""Fetch quarterly shareholding patterns (Screener) and 5Y monthly closes (Yahoo) for covered companies.

Run from repo root:
  python ecc/data_export/fetch_shareholding.py
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
import html as html_lib
import json
from pathlib import Path
import random
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "ecc" / "web" / "data"
REGISTRY_PATH = DATA_DIR / "registry.json"
SHAREHOLDING_PATH = DATA_DIR / "shareholding.json"
HISTORY_PATH = DATA_DIR / "valuation_history.json"

IST = timezone(timedelta(hours=5, minutes=30))
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
MONTH_MAP = {
    "jan": "01", "feb": "02", "mar": "03", "apr": "04", "may": "05", "jun": "06",
    "jul": "07", "aug": "08", "sep": "09", "oct": "10", "nov": "11", "dec": "12",
}
ROW_KEYS = {
    "promoters": "promoters",
    "fiis": "fiis",
    "diis": "diis",
    "government": "govt",
    "public": "public",
    "no. of shareholders": "shareholders",
}


def covered_symbols() -> list[str]:
    rows = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
    return [r[0] for r in rows if len(r) > 4 and r[4]]


def _fetch_text(url: str, timeout: int = 15, retries: int = 4) -> str | None:
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                return None
            if exc.code == 429 or exc.code >= 500:
                delay = 12.0 * (attempt + 1) + random.uniform(0.5, 2.0)
                time.sleep(delay)
                continue
            return None
        except Exception:
            if attempt == retries - 1:
                return None
            time.sleep(1.5 + attempt)
    return None


def _parse_quarter_ym(label: str) -> str | None:
    m = re.match(r"^([A-Za-z]{3})\s+(\d{4})$", label.strip())
    if not m:
        return None
    mon = MONTH_MAP.get(m.group(1).lower())
    return f"{m.group(2)}-{mon}" if mon else None


def _parse_num(raw: str) -> float | int | None:
    cleaned = re.sub(r"[,%\s]", "", raw or "")
    if not cleaned or cleaned in ("-", "—", "NA"):
        return None
    try:
        val = float(cleaned)
        return val
    except ValueError:
        return None


def parse_screener_shareholding(page_html: str, max_quarters: int = 8) -> dict | None:
    """Parse Screener's #quarterly-shp table into normalized chronological quarters."""
    sec_match = re.search(r'<div[^>]*id=["\']quarterly-shp["\'][^>]*>(.*?)</div>', page_html, re.S | re.I)
    if not sec_match:
        sec_match = re.search(r'<section[^>]*id=["\']shareholding["\'][^>]*>.*?(<table[^>]*>.*?</table>)', page_html, re.S | re.I)
    if not sec_match:
        return None
    tbl_match = re.search(r"<table[^>]*>(.*?)</table>", sec_match.group(0), re.S | re.I)
    if not tbl_match:
        return None
    rows = re.findall(r"<tr[^>]*>(.*?)</tr>", tbl_match.group(1), re.S | re.I)
    if len(rows) < 2:
        return None

    def cells(row_html: str) -> list[str]:
        raw_cells = re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", row_html, re.S | re.I)
        out = []
        for c in raw_cells:
            txt = html_lib.unescape(re.sub(r"<[^>]+>", "", c))
            txt = re.sub(r"\s+", " ", txt).replace("\xa0", " ").strip()
            txt = re.sub(r"\s*\+\s*$", "", txt).strip()
            out.append(txt)
        return out

    headers = cells(rows[0])
    if len(headers) < 2:
        return None
    quarters: list[dict] = []
    for idx, lbl in enumerate(headers[1:], start=1):
        ym = _parse_quarter_ym(lbl)
        if ym:
            quarters.append({"_idx": idx, "date": ym, "label": lbl})
    if not quarters:
        return None

    for row_html in rows[1:]:
        cs = cells(row_html)
        if not cs:
            continue
        key = ROW_KEYS.get(cs[0].lower())
        if not key:
            continue
        for q in quarters:
            if q["_idx"] >= len(cs):
                continue
            val = _parse_num(cs[q["_idx"]])
            if val is None:
                continue
            q[key] = int(round(val)) if key == "shareholders" else round(float(val), 2)

    cleaned = []
    for q in quarters[-max_quarters:]:
        q.pop("_idx", None)
        if any(k in q for k in ("promoters", "fiis", "diis", "public")):
            q.setdefault("promoters", 0.0)
            q.setdefault("fiis", 0.0)
            q.setdefault("diis", 0.0)
            q.setdefault("govt", 0.0)
            q.setdefault("public", 0.0)
            cleaned.append(q)
    return {"quarters": cleaned} if cleaned else None


def fetch_shareholding_symbol(symbol: str) -> tuple[str, dict | None]:
    sym = symbol.upper()
    time.sleep(random.uniform(2.2, 2.8))
    for suffix in ("/consolidated/", "/"):
        url = f"https://www.screener.in/company/{urllib.parse.quote(sym)}{suffix}"
        page = _fetch_text(url)
        if page:
            parsed = parse_screener_shareholding(page)
            if parsed:
                return sym, parsed
    return sym, None


def fetch_yahoo_5y_monthly(symbol: str) -> tuple[str, list[list]]:
    sym = symbol.upper()
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(sym)}.NS?range=5y&interval=1mo"
    raw = _fetch_text(url, timeout=15, retries=3)
    if not raw:
        return sym, []
    try:
        payload = json.loads(raw)
        res = (payload.get("chart") or {}).get("result") or []
        if not res:
            return sym, []
        ts_list = res[0].get("timestamp") or []
        closes = ((res[0].get("indicators") or {}).get("quote") or [{}])[0].get("close") or []
        by_ym: dict[str, float] = {}
        for t, c in zip(ts_list, closes):
            if isinstance(t, (int, float)) and isinstance(c, (int, float)) and c > 0:
                ym = datetime.fromtimestamp(t, IST).strftime("%Y-%m")
                by_ym[ym] = round(float(c), 2)
        series = [[ym, by_ym[ym]] for ym in sorted(by_ym)]
        return sym, series
    except Exception:
        return sym, []


def _load_json(path: Path) -> dict:
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except Exception:
            pass
    return {}


def _save_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only-history", action="store_true")
    ap.add_argument("--only-shareholding", action="store_true")
    ap.add_argument("--refresh", action="store_true")
    ap.add_argument("--symbols", default="")
    args = ap.parse_args()

    syms = [s.strip().upper() for s in args.symbols.split(",") if s.strip()] or covered_symbols()

    if not args.only_shareholding:
        hist = {} if args.refresh else _load_json(HISTORY_PATH)
        todo = [s for s in syms if not hist.get(s)]
        print(f"Fetching 5Y monthly closes for {len(todo)}/{len(syms)} companies...", flush=True)
        with ThreadPoolExecutor(max_workers=8) as pool:
            futs = {pool.submit(fetch_yahoo_5y_monthly, s): s for s in todo}
            for i, fut in enumerate(as_completed(futs), 1):
                sym, series = fut.result()
                if series:
                    hist[sym] = series
                if i % 50 == 0 or i == len(todo):
                    print(f"  history: {i}/{len(todo)} done ({len(hist)} total)", flush=True)
        _save_json(HISTORY_PATH, dict(sorted(hist.items())))
        print(f"Wrote {HISTORY_PATH} ({HISTORY_PATH.stat().st_size / 1024:.1f} KB, {len(hist)} symbols)")

    if not args.only_history:
        shp = {} if args.refresh else _load_json(SHAREHOLDING_PATH)
        priority = ["SUNPHARMA", "HDFCBANK", "TCS", "ICICIBANK", "INFY", "LT", "SBIN", "BAJFINANCE"]
        todo = [s for s in priority if s in syms and not shp.get(s)] + [s for s in syms if s not in priority and not shp.get(s)]
        print(f"Fetching Screener shareholding for {len(todo)}/{len(syms)} companies...", flush=True)
        missing = []
        consec_miss = 0
        for i, s in enumerate(todo, 1):
            sym, parsed = fetch_shareholding_symbol(s)
            if parsed:
                shp[sym] = parsed
                consec_miss = 0
            else:
                missing.append(sym)
                consec_miss += 1
            if i % 5 == 0 or i == len(todo):
                _save_json(SHAREHOLDING_PATH, dict(sorted(shp.items())))
                print(f"  shareholding: {i}/{len(todo)} done ({len(shp)} saved, {len(missing)} missing)", flush=True)
            if consec_miss >= 8:
                print(f"Stopping early after {consec_miss} consecutive failures (saved {len(shp)}).", flush=True)
                break
        print(f"Wrote {SHAREHOLDING_PATH} ({SHAREHOLDING_PATH.stat().st_size / 1024:.1f} KB, {len(shp)} symbols)")
        if missing:
            print(f"Missing ({len(missing)}): {', '.join(missing[:20])}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
