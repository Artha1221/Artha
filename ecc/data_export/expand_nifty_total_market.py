"""Expand Artha's NSE universe with official Nifty Total Market 750 EQ constituents.

Preserves all existing registry entries verbatim, maps new sectors/subtypes,
backfills 2Y daily split-adjusted OHLCV bars and TTM fundamentals, and keeps
companies/registry.csv and ecc/web/data/registry.json in 1:1 parity.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import sys
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
WEB = HERE.parent / "web"
DATA = WEB / "data"

for p in (str(HERE), str(WEB)):
    if p not in sys.path:
        sys.path.insert(0, p)

import live_market  # noqa: E402
import nse  # noqa: E402
import update_eod_prices  # noqa: E402

NTM_CSV_URL = "https://niftyindices.com/IndexConstituent/ind_niftytotalmarket_list.csv"
YAHOO_CHART_2Y = "https://query1.finance.yahoo.com/v8/finance/chart/{}.NS?range=2y&interval=1d"
IST = timezone(timedelta(hours=5, minutes=30))

SECTOR_DEFAULT_SUBTYPE = {
    "Automobile and Auto Components": "AUTO_ANCILLARY",
    "Capital Goods": "ROLLING_STOCK_CAPGOODS",
    "Chemicals": "SPECIALTY_CHEMICALS",
    "Construction": "EPC_CONTRACTOR",
    "Construction Materials": "CEMENT",
    "Consumer Durables": "CONSUMER_PRODUCTS",
    "Consumer Services": "CONSUMER_SERVICES",
    "Diversified": "CONGLOMERATE",
    "Fast Moving Consumer Goods": "FMCG_STAPLES",
    "Financial Services": "NBFC_HFC",
    "Forest Materials": "FOREST_MATERIALS",
    "Healthcare": "GENERICS_FORMULATIONS",
    "Information Technology": "IT_SERVICES",
    "Media Entertainment & Publication": "MEDIA",
    "Metals & Mining": "METAL_PRODUCTS",
    "Oil Gas & Consumable Fuels": "OIL_SERVICES_LUBES",
    "Power": "POWER_MERCHANT",
    "Realty": "RESIDENTIAL_DEVELOPER",
    "Services": "LOGISTICS",
    "Telecommunication": "TELECOM_INFRA",
    "Textiles": "TEXTILES",
    "Utilities": "ENGINEERING_SERVICES",
}

PSU_BANK_HINTS = ("central bank", "punjab & sind", "uco bank", "bank of maharashtra", "iob", "indian overseas")


def infer_subtype(industry: str, name: str, valid_subtypes: set[str] | None = None) -> str:
    ind = (industry or "").strip()
    nm = (name or "").lower()
    sub = SECTOR_DEFAULT_SUBTYPE.get(ind, "CONGLOMERATE")

    if ind == "Financial Services":
        if "bank" in nm:
            sub = "PSU_BANK" if any(k in nm for k in PSU_BANK_HINTS) else "PRIVATE_BANK"
        elif "asset management" in nm or "mutual" in nm or nm.endswith("amc ltd."):
            sub = "ASSET_MANAGEMENT"
        elif "life" in nm and "insur" in nm:
            sub = "LIFE_INSURANCE"
        elif "insur" in nm:
            sub = "GENERAL_INSURANCE"
        elif any(k in nm for k in ("brok", "wealth", "securit", "invest", "share", "exchange", "rating", "depository", "kfintech", "cams")):
            sub = "FINANCIAL_SERVICES"
        else:
            sub = "NBFC_HFC"
    elif ind == "Automobile and Auto Components":
        if "tyre" in nm or "tire" in nm:
            sub = "TYRES"
        elif any(k in nm for k in ("motors ltd", "ashok leyland", "force motors")):
            sub = "AUTO_OEM"
    elif ind == "Capital Goods":
        if any(k in nm for k in ("cable", "wire", "transformer", "switchgear", "electric", "power")):
            sub = "POWER_EQUIPMENT"
        elif any(k in nm for k in ("steel", "forging", "casting", "tubes", "metal")):
            sub = "METAL_PRODUCTS"
    elif ind == "Chemicals":
        if any(k in nm for k in ("fertil", "agro", "pesticid", "crop")):
            sub = "FERTILISERS_AGROCHEMICALS"
    elif ind == "Consumer Durables":
        if any(k in nm for k in ("jewel", "gold", "diamond", "bluestone", "ethos")):
            sub = "RETAIL"
    elif ind == "Consumer Services":
        if "hotel" in nm or "resort" in nm or "hospitalit" in nm:
            sub = "HOTELS"
        elif "restaurant" in nm or "food" in nm or "burger" in nm or "pizza" in nm:
            sub = "RESTAURANTS"
        elif any(k in nm for k in ("fashion", "retail", "mart", "stores", "bazaar", "vision", "lifestyle")):
            sub = "RETAIL"
    elif ind == "Fast Moving Consumer Goods":
        if any(k in nm for k in ("brew", "distill", "liquor", "wine", "spirit", "alcobev")):
            sub = "ALCOBEV"
        elif any(k in nm for k in ("agro", "sugar", "oil", "foods", "dairy", "tea", "coffee", "exports", "feeds")):
            sub = "AGRI_PROCESSING"
    elif ind == "Healthcare":
        if "hospital" in nm or "medicare" in nm or "healthcare" in nm:
            sub = "HOSPITALS"
        elif "diagnos" in nm or "patholog" in nm:
            sub = "DIAGNOSTICS"
        elif any(k in nm for k in ("medical", "device", "instrument")):
            sub = "MEDICAL_DEVICES"
        elif any(k in nm for k in ("crams", "custom", "contract", "blue jet")):
            sub = "CDMO_CRAMS"
    elif ind == "Information Technology":
        if any(k in nm for k in ("online", "platform", "internet", "digital", "media labs", "networks")):
            sub = "INTERNET_PLATFORM"
    elif ind == "Power":
        if "ptc india" in nm or "transmission" in nm:
            sub = "POWER_REGULATED"

    if valid_subtypes and sub not in valid_subtypes:
        sub = SECTOR_DEFAULT_SUBTYPE.get(ind, "CONGLOMERATE")
    return sub


def _atomic_json(path: Path, payload, compact: bool = True) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    text = (
        json.dumps(payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        if compact
        else json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False)
    )
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def fetch_ntm_constituents(timeout: int = 20) -> list[dict]:
    req = urllib.request.Request(NTM_CSV_URL, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        text = resp.read().decode("utf-8", errors="ignore")
    out = []
    for row in csv.DictReader(io.StringIO(text)):
        sym = (row.get("Symbol") or "").strip().upper()
        series = (row.get("Series") or "").strip().upper()
        name = (row.get("Company Name") or "").strip()
        industry = (row.get("Industry") or "").strip()
        if series != "EQ" or not sym or not name or sym.startswith("DUMMY"):
            continue
        out.append({"symbol": sym, "name": name, "sector": industry})
    return out


def sanitize_ohlc_bars(ts_list: list, quote: dict) -> list[list]:
    by_day: dict[int, list] = {}
    opens = quote.get("open") or []
    highs = quote.get("high") or []
    lows = quote.get("low") or []
    closes = quote.get("close") or []
    vols = quote.get("volume") or []
    n = len(ts_list)
    for i, stamp in enumerate(ts_list):
        if i >= len(closes):
            break
        o = opens[i] if i < len(opens) else None
        h = highs[i] if i < len(highs) else None
        low = lows[i] if i < len(lows) else None
        c = closes[i]
        if not all(isinstance(v, (int, float)) and v > 0 for v in (o, h, low, c)):
            continue
        d = datetime.fromtimestamp(stamp, IST).date()
        ts_utc = int(datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp())
        o_r, h_r, l_r, c_r = round(float(o), 2), round(float(h), 2), round(float(low), 2), round(float(c), 2)
        hi = round(max(o_r, h_r, l_r, c_r), 2)
        lo = round(min(o_r, h_r, l_r, c_r), 2)
        vol = int(vols[i]) if i < len(vols) and isinstance(vols[i], (int, float)) and vols[i] >= 0 else 0
        by_day[ts_utc] = [ts_utc, o_r, hi, lo, c_r, vol]
    return [by_day[k] for k in sorted(by_day)]


def fetch_yahoo_bars_2y(symbol: str, timeout: int = 10) -> list[list]:
    url = YAHOO_CHART_2Y.format(urllib.parse.quote(symbol))
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    res = (payload.get("chart") or {}).get("result") or []
    if not res:
        return []
    ts_list = res[0].get("timestamp") or []
    quote = ((res[0].get("indicators") or {}).get("quote") or [{}])[0]
    return sanitize_ohlc_bars(ts_list, quote)


def _fetch_price_one(symbol: str, prices_dir: Path) -> tuple[str, int]:
    out_path = prices_dir / f"{symbol}.json"
    if out_path.exists():
        try:
            existing = json.loads(out_path.read_text(encoding="utf-8"))
            if len(existing) >= 2:
                return symbol, len(existing)
        except Exception:
            pass
    try:
        bars = fetch_yahoo_bars_2y(symbol, timeout=12)
        if len(bars) >= 2:
            _atomic_json(out_path, bars, compact=True)
            return symbol, len(bars)
    except Exception:
        pass
    return symbol, 0


def _fetch_fund_one(symbol: str) -> tuple[str, dict]:
    try:
        cons, fund = live_market.fetch_yahoo_summary(symbol, timeout=8)
        bundle = {}
        if cons:
            bundle["consensus"] = cons
        if fund:
            bundle["fundamentals"] = fund
        return symbol, bundle
    except Exception:
        return symbol, {}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="Compute additions without writing files.")
    parser.add_argument("--workers", type=int, default=8, help="Concurrent worker count.")
    parser.add_argument("--all-directory-fundamentals", action="store_true", help="Also populate missing fundamentals for existing directory-only stocks.")
    args = parser.parse_args()

    subtypes_path = DATA / "subtypes.json"
    subtypes = json.loads(subtypes_path.read_text(encoding="utf-8"))
    valid_subtypes = set(subtypes.keys())

    reg_json_path = DATA / "registry.json"
    registry_rows: list[list] = json.loads(reg_json_path.read_text(encoding="utf-8"))
    existing_syms = {r[0].upper() for r in registry_rows}

    reg_csv_path = ROOT / "companies" / "registry.csv"
    with reg_csv_path.open(encoding="utf-8", newline="") as fh:
        csv_reader = csv.DictReader(fh)
        csv_fieldnames = list(csv_reader.fieldnames or ["ticker", "name", "sector", "subtype", "valuation_type_override", "notes"])
        csv_rows = list(csv_reader)

    constituents = fetch_ntm_constituents()
    candidates = [c for c in constituents if c["symbol"] not in existing_syms]
    print(f"Nifty Total Market EQ: {len(constituents)}, new candidates (non-DUMMY): {len(candidates)}", flush=True)

    if args.dry_run:
        return 0

    prices_dir = DATA / "prices"
    prices_dir.mkdir(parents=True, exist_ok=True)

    # 1. Fetch 2Y price bars first; skip candidates with no tradeable price history on NSE/Yahoo.
    fetched_bars: dict[str, int] = {}
    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        futs = {pool.submit(_fetch_price_one, c["symbol"], prices_dir): c["symbol"] for c in candidates}
        for i, fut in enumerate(as_completed(futs), 1):
            sym, n_bars = fut.result()
            fetched_bars[sym] = n_bars
            if i % 50 == 0 or i == len(candidates):
                ok = sum(1 for v in fetched_bars.values() if v >= 2)
                print(f"Price bars {i}/{len(candidates)}: {ok} active", flush=True)

    added = []
    skipped = []
    for c in candidates:
        sym = c["symbol"]
        if fetched_bars.get(sym, 0) < 2:
            skipped.append(sym)
            continue
        sub = infer_subtype(c["sector"], c["name"], valid_subtypes)
        registry_rows.append([sym, c["name"], c["sector"], sub, False])
        csv_rows.append({
            "ticker": f"{sym}.NS",
            "name": c["name"],
            "sector": c["sector"],
            "subtype": sub,
            "valuation_type_override": "",
            "notes": "Nifty Total Market 750",
        })
        added.append(sym)

    # Sort registry consistently by (sector, subtype, symbol) while keeping existing row contents untouched.
    registry_rows.sort(key=lambda r: (r[2], r[3], r[0]))
    _atomic_json(reg_json_path, registry_rows, compact=True)

    csv_tmp = reg_csv_path.with_suffix(".csv.tmp")
    with csv_tmp.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=csv_fieldnames)
        writer.writeheader()
        writer.writerows(csv_rows)
    csv_tmp.replace(reg_csv_path)
    print(f"Registry updated: {len(registry_rows)} total (+{len(added)} added, {len(skipped)} skipped={skipped})", flush=True)

    # 2. Reconcile latest NSE Bhavcopy close across newly added tickers.
    target = update_eod_prices.to_trade_date(None)
    bhav_reconciled = 0
    for off in range(4):
        d = target - timedelta(days=off)
        if d.weekday() >= 5:
            continue
        try:
            bhav = nse.bhav_all(d)
            added_bhav = {s: bhav[s] for s in added if s in bhav}
            res = update_eod_prices.upsert_prices(prices_dir, d, added_bhav, dry_run=False)
            bhav_reconciled = res["updated"] + res["unchanged"]
            print(f"NSE Bhavcopy reconciliation ({d.isoformat()}) for new symbols: {res}", flush=True)
            break
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                continue
            raise

    # 3. Populate compact TTM fundamentals & consensus into live_market.json.
    existing_lm = {}
    if live_market.SNAPSHOT_PATH.exists():
        existing_lm = json.loads(live_market.SNAPSHOT_PATH.read_text(encoding="utf-8"))
    lm_companies = dict(existing_lm.get("companies") or {})

    fund_targets = list(added)
    if args.all_directory_fundamentals:
        for r in registry_rows:
            sym = r[0]
            if not r[4] and sym not in lm_companies and sym not in added:
                fund_targets.append(sym)

    try:
        live_market._yahoo_opener(force_refresh=True)
    except Exception as exc:
        print(f"Warning: Yahoo warmup failed ({exc})", flush=True)

    got_fund = 0
    with ThreadPoolExecutor(max_workers=max(1, min(8, args.workers))) as pool:
        futs = {pool.submit(_fetch_fund_one, sym): sym for sym in fund_targets}
        for i, fut in enumerate(as_completed(futs), 1):
            sym, bundle = fut.result()
            if bundle:
                prev = lm_companies.get(sym, {})
                merged = {
                    **prev,
                    **{k: v for k, v in bundle.items() if v},
                }
                lm_companies[sym] = merged
                if merged.get("fundamentals"):
                    got_fund += 1
            if i % 60 == 0 or i == len(fund_targets):
                print(f"Fundamentals {i}/{len(fund_targets)}: {got_fund} populated", flush=True)

    snapshot = {
        "updatedAt": datetime.now(IST).isoformat(timespec="seconds"),
        "coveredCount": sum(1 for r in registry_rows if r[4]),
        "totalCount": len(registry_rows),
        "companies": dict(sorted(lm_companies.items())),
    }
    _atomic_json(live_market.SNAPSHOT_PATH, snapshot, compact=True)
    print(f"live_market.json updated: {len(lm_companies)} entries, {live_market.SNAPSHOT_PATH.stat().st_size / 1024:.1f} KB, bhav_reconciled={bhav_reconciled}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
