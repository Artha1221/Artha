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
import xml.etree.ElementTree as ET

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


def all_registry_symbols() -> list[str]:
    rows = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
    return [r[0] for r in rows if r]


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


NSE_HEADERS = {
    "User-Agent": UA,
    "Referer": "https://www.nseindia.com/",
    "Accept": "application/json, text/xml, */*",
    "Accept-Language": "en-US,en;q=0.9",
}
_PROMOTER_CTXS = (
    "IndividualsOrHUF_",
    "OthersIndianShareholders_",
    "OtherForeignShareholders_",
    "OthersForeignShareholders_",
    "NonResidentIndividualsOrForeignIndividuals_",
    "IndividualsNonResidentIndividualsOrForeignIndividuals_",
    "CentralGovernmentOrStateGovernments_",
    "FinancialInstitutionsOrBanks_",
    "ForeignPortfolioInvestor_",
    "Institutions_",
    "AnyOtherPromoter",
    "DetailsOfSharesHeldByPromoter",
)
_DII_CTXS = (
    "MutualFundsOrUTI_",
    "InsuranceCompanies_",
    "ProvidentFundsOrPensionFunds_",
    "Banks_",
    "AlternativeInvestmentFunds_",
    "SovereignWealthFundsDomestic_",
    "NBFCsRegisteredWithRBI_",
    "VentureCapitalFunds_",
    "OtherFinancialInstitutions_",
    "DetailsOfSharesHeldByInstitutionsDomestic",
)
_FII_MARKERS = (
    "ForeignPortfolioInvestorOne",
    "ForeignPortfolioInvestorTwo",
    "OtherInstitutionsForeign",
    "SovereignWealthFundsForeign",
    "ForeignVentureCapital",
    "ForeignDirectInvestment",
)
_GOVT_CTXS = (
    "CentralGovernmentOrPresidentOfIndia_",
    "StateGovernmentsOrGovernors_",
    "ShareholdingByCompaniesOrBodiesCorporateWhereCentralOrStateGovernmentIsPromoter_",
)


def _fetch_nse_bytes(url: str, timeout: int = 15, retries: int = 4) -> bytes | None:
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers=NSE_HEADERS)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                return None
            if exc.code in (403, 429) or exc.code >= 500:
                time.sleep(2.0 * (attempt + 1) + random.uniform(0.3, 1.2))
                continue
            return None
        except Exception:
            if attempt == retries - 1:
                return None
            time.sleep(1.0 + attempt)
    return None


def _parse_nse_date(date_str: str) -> tuple[str, str] | None:
    try:
        dt = datetime.strptime((date_str or "").strip().title(), "%d-%b-%Y")
        return dt.strftime("%Y-%m"), dt.strftime("%b %Y")
    except ValueError:
        return None


def classify_nse_holder_group(mctx: str) -> str:
    if mctx.startswith(_PROMOTER_CTXS):
        return "promoter"
    if mctx.startswith(("DetailsOfSharesHeldByDirectorsAndDirectorsRelatives_", "KeyManagerialPersonnel_")):
        return "founder"
    if mctx.startswith(_DII_CTXS):
        return "dii"
    if any(m in mctx for m in _FII_MARKERS):
        return "fii"
    if mctx.startswith(_GOVT_CTXS):
        return "govt"
    return "public"


def parse_nse_shp_xbrl(xml_bytes: bytes, date_str: str, extract_holders: bool = False) -> tuple[dict | None, list[dict]]:
    parsed_date = _parse_nse_date(date_str)
    if not parsed_date or not xml_bytes:
        return None, []
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError:
        return None, []

    ym, label = parsed_date
    by_ctx: dict[str, dict[str, str]] = {}
    for elem in root:
        ctx = elem.get("contextRef")
        if ctx:
            tag = elem.tag.split("}")[-1]
            by_ctx.setdefault(ctx, {})[tag] = (elem.text or "").strip()

    def pct_val(ctx_name: str, *tags: str) -> float | None:
        ctx_map = by_ctx.get(ctx_name)
        if not ctx_map:
            return None
        for tag in tags:
            val = _parse_num(ctx_map.get(tag, ""))
            if val is not None:
                return round(float(val) * 100.0, 2)
        return None

    promoters = pct_val("ShareholdingOfPromoterAndPromoterGroup_ContextI", "ShareholdingAsAPercentageOfTotalNumberOfShares") or 0.0
    diis = pct_val("InstitutionsDomestic_ContextI", "ShareholdingAsAPercentageOfTotalNumberOfShares") or 0.0
    fiis = pct_val("InstitutionsForeign_ContextI", "ShareholdingAsAPercentageOfTotalNumberOfShares") or 0.0
    govt = pct_val("Governments_ContextI", "ShareholdingAsAPercentageOfTotalNumberOfShares") or 0.0
    pub_raw = pct_val("NonInstitutions_ContextI", "ShareholdingAsAPercentageOfTotalNumberOfShares")
    public = pub_raw if pub_raw is not None else max(0.0, round(100.0 - promoters - fiis - diis - govt, 2))

    pledge = pct_val(
        "ShareholdingOfPromoterAndPromoterGroup_ContextI",
        "EncumberedSharesHeldAsPercentageOfTotalNumberOfShares",
        "EncumberedShareUnderPledgedAsPercentageOfTotalNumberOfShares",
    )
    if pledge is None and promoters > 0:
        flag = (by_ctx.get("MainI", {}).get("WhetherAnySharesHeldByPromotersAreEncumberedUnderPledged") or "").lower()
        if flag == "false":
            pledge = 0.0

    sh_count = _parse_num(by_ctx.get("ShareholdingPattern_ContextI", {}).get("NumberOfShareholders", ""))
    if not any(v > 0 for v in (promoters, diis, fiis, govt, public)):
        return None, []

    quarter: dict = {
        "date": ym,
        "label": label,
        "promoters": promoters,
        "fiis": fiis,
        "diis": diis,
        "govt": govt,
        "public": public,
    }
    if pledge is not None:
        quarter["pledge"] = pledge
    if sh_count is not None:
        quarter["shareholders"] = int(round(sh_count))

    holders: list[dict] = []
    if extract_holders:
        merged: dict[tuple[str, str], dict] = {}
        for ctx, vals in by_ctx.items():
            if not ctx.startswith("D_") or not vals.get("NameOfTheShareholder"):
                continue
            if vals.get("WhetherACategoryOrMoreThan1PercentageOfShareholding") == "Category":
                continue
            name = re.sub(r"\s+", " ", vals["NameOfTheShareholder"]).strip()
            low = name.lower()
            if low in ("", "******", "nil", "na", "n/a", "total") or set(name) == {"*"}:
                continue
            mctx = ctx[2:]
            hpct = pct_val(mctx, "ShareholdingAsAPercentageOfTotalNumberOfShares")
            if hpct is None or hpct <= 0:
                continue
            hpledge = pct_val(
                mctx,
                "EncumberedSharesHeldAsPercentageOfTotalNumberOfShares",
                "EncumberedShareUnderPledgedAsPercentageOfTotalNumberOfShares",
            )
            group = classify_nse_holder_group(mctx)
            key = (group, low)
            cur = merged.get(key)
            if cur is None:
                item: dict = {"name": name, "group": group, "pct": hpct}
                if hpledge is not None and hpledge > 0:
                    item["pledge"] = hpledge
                merged[key] = item
            else:
                cur["pct"] = round(min(100.0, cur["pct"] + hpct), 2)
                if hpledge is not None and hpledge > 0:
                    cur["pledge"] = round(max(cur.get("pledge", 0.0), hpledge), 2)
        ranked = sorted(merged.values(), key=lambda x: (-x["pct"], x["name"]))
        if len(ranked) > 20:
            proms = [h for h in ranked if h["group"] == "promoter"][:8]
            others = [h for h in ranked if h["group"] != "promoter"][:12]
            ranked = sorted(proms + others, key=lambda x: (-x["pct"], x["name"]))[:20]
        holders = ranked

    return quarter, holders


def fetch_nse_shareholding_symbol(symbol: str, existing: dict | None = None, refresh: bool = False) -> tuple[str, dict | None]:
    sym = symbol.upper()
    existing_quarters = list((existing or {}).get("quarters") or [])
    if existing_quarters and (existing or {}).get("holders") and not refresh:
        return sym, existing

    raw = _fetch_nse_bytes(f"https://www.nseindia.com/api/corporate-share-holdings-master?index=equities&symbol={urllib.parse.quote(sym)}")
    rows: list[dict] = []
    if raw:
        try:
            payload = json.loads(raw.decode("utf-8", errors="replace"))
            if isinstance(payload, list):
                rows = payload
        except Exception:
            rows = []

    unique_rows: list[tuple[str, str, str]] = []
    seen_ym: set[str] = set()
    for row in rows:
        if not isinstance(row, dict):
            continue
        xbrl_url = (row.get("xbrl") or "").strip()
        dstr = (row.get("date") or "").strip()
        pdate = _parse_nse_date(dstr)
        if xbrl_url and pdate and pdate[0] not in seen_ym:
            seen_ym.add(pdate[0])
            unique_rows.append((pdate[0], dstr, xbrl_url))

    # Already has Screener quarters: fetch only latest 1 XBRL for named holders + pledge/quarter sync.
    if existing_quarters and not refresh:
        for _, dstr, xurl in unique_rows[:2]:
            xml_bytes = _fetch_nse_bytes(xurl, timeout=20)
            q, holders = parse_nse_shp_xbrl(xml_bytes or b"", dstr, extract_holders=True)
            if not q:
                continue
            by_date = {item.get("date"): dict(item) for item in existing_quarters if item.get("date")}
            cur = by_date.get(q["date"])
            if cur is None:
                by_date[q["date"]] = q
            else:
                if "pledge" in q:
                    cur["pledge"] = q["pledge"]
                for fld in ("promoters", "fiis", "diis", "govt", "public", "shareholders"):
                    if cur.get(fld) is None and fld in q:
                        cur[fld] = q[fld]
            merged_quarters = [by_date[d] for d in sorted(by_date)[-8:]]
            out: dict = {"quarters": merged_quarters}
            if holders:
                out["holders"] = holders
                out["holdersDate"] = q["label"]
            return sym, out
        return sym, existing

    parsed_quarters: list[dict] = []
    latest_holders: list[dict] = []
    latest_holders_date = ""
    for _, dstr, xurl in unique_rows[:8]:
        xml_bytes = _fetch_nse_bytes(xurl, timeout=20)
        want_holders = not latest_holders
        q, holders = parse_nse_shp_xbrl(xml_bytes or b"", dstr, extract_holders=want_holders)
        if q:
            parsed_quarters.append(q)
            if holders and not latest_holders:
                latest_holders = holders
                latest_holders_date = q["label"]

    if parsed_quarters:
        parsed_quarters.sort(key=lambda x: x["date"])
        out = {"quarters": parsed_quarters[-8:]}
        if latest_holders:
            out["holders"] = latest_holders
            out["holdersDate"] = latest_holders_date
        return sym, out

    _, fallback = fetch_shareholding_symbol(sym)
    return sym, fallback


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
    ap.add_argument("--nse-fill", action="store_true")
    ap.add_argument("--all-registry", action="store_true")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--symbols", default="")
    args = ap.parse_args()

    explicit = [s.strip().upper() for s in args.symbols.split(",") if s.strip()]
    syms = explicit or (all_registry_symbols() if args.all_registry else covered_symbols())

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
        shp = _load_json(SHAREHOLDING_PATH)
        if args.refresh and not args.nse_fill:
            shp = {}
        priority = ["SUNPHARMA", "HDFCBANK", "TCS", "ICICIBANK", "INFY", "LT", "SBIN", "BAJFINANCE"]
        if args.nse_fill:
            def _needs_nse(sym: str) -> bool:
                entry = shp.get(sym)
                if args.refresh:
                    return True
                return not (isinstance(entry, dict) and entry.get("quarters") and "holders" in entry)

            todo = [s for s in priority if s in syms and _needs_nse(s)] + [s for s in syms if s not in priority and _needs_nse(s)]
            print(f"Fetching NSE XBRL shareholding + holders for {len(todo)}/{len(syms)} companies (workers={args.workers})...", flush=True)
            lock = threading.Lock()
            missing = []
            with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
                futs = {pool.submit(fetch_nse_shareholding_symbol, s, shp.get(s), args.refresh): s for s in todo}
                for i, fut in enumerate(as_completed(futs), 1):
                    sym, parsed = fut.result()
                    with lock:
                        if parsed:
                            shp[sym] = parsed
                        else:
                            missing.append(sym)
                        if i % 25 == 0 or i == len(todo):
                            _save_json(SHAREHOLDING_PATH, dict(sorted(shp.items())))
                            print(f"  nse-shareholding: {i}/{len(todo)} done ({len(shp)} saved, {len(missing)} missing)", flush=True)
            if not todo:
                _save_json(SHAREHOLDING_PATH, dict(sorted(shp.items())))
        else:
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
