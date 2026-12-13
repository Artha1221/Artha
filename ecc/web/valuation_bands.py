"""5-year historical valuation bands (P/E, P/B, EV/EBITDA) and quarterly shareholding helper."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import math
from pathlib import Path
import re
import statistics

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
IST = timezone(timedelta(hours=5, minutes=30))

_CACHE: dict[str, tuple[float, dict]] = {}
_FINANCIAL_FAMILIES = {
    "banks", "nbfc_hfc", "life_insurance", "general_insurance",
    "financial_services", "asset_management",
}
_FINANCIAL_TOKENS = (
    "bank", "lending", "insurance", "asset management", "broking",
    "wealth", "exchange", "credit card", "financial", "nbfc", "reinsurance",
)
_CAPS = {"pe": 200.0, "pb": 60.0, "ev_ebitda": 120.0}
_LABELS = {"pe": "P/E", "pb": "P/B", "ev_ebitda": "EV/EBITDA"}


def _load_cached_json(name: str) -> dict:
    path = DATA / name
    if not path.exists():
        return {}
    mtime = path.stat().st_mtime
    hit = _CACHE.get(name)
    if hit and hit[0] == mtime:
        return hit[1]
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            _CACHE[name] = (mtime, data)
            return data
    except Exception:
        pass
    return {}


def _num(val) -> float | None:
    if isinstance(val, (int, float)) and not isinstance(val, bool):
        return float(val) if math.isfinite(val) else None
    if val is None:
        return None
    cleaned = re.sub(r"[₹,%\s]", "", str(val).replace("−", "-"))
    if not cleaned:
        return None
    try:
        v = float(cleaned)
        return v if math.isfinite(v) else None
    except ValueError:
        return None


def _pick(row: dict, aliases: tuple[str, ...]) -> float | None:
    for alias in aliases:
        if alias in row:
            v = _num(row[alias])
            if v is not None:
                return v
    low_map = {k.lower(): v for k, v in row.items()}
    for alias in aliases:
        al = alias.lower()
        if al in low_map:
            v = _num(low_map[al])
            if v is not None:
                return v
    return None


def _is_financial(family: str | None, annual: dict) -> bool:
    fam_l = (family or "").strip().lower()
    if fam_l in _FINANCIAL_FAMILIES or any(tok in fam_l for tok in _FINANCIAL_TOKENS):
        return True
    for row in (annual or {}).values():
        if isinstance(row, dict) and ("Net interest income" in row or "Loans on balance sheet" in row or "Gross premium income" in row or "Gross premiums written" in row):
            if "Operating Profit" not in row and "EBITDA" not in row:
                return True
    return False


def _monthly_closes(symbol: str, bars: list) -> tuple[list[tuple[str, float]], str | None]:
    hist = _load_cached_json("valuation_history.json").get((symbol or "").upper()) or []
    by_ym: dict[str, float] = {}
    for pt in hist:
        if isinstance(pt, (list, tuple)) and len(pt) >= 2 and isinstance(pt[1], (int, float)) and pt[1] > 0:
            by_ym[str(pt[0])[:7]] = round(float(pt[1]), 2)

    as_of_date = None
    for b in bars or []:
        if isinstance(b, (list, tuple)) and len(b) >= 5 and isinstance(b[0], (int, float)) and isinstance(b[4], (int, float)) and b[4] > 0:
            dt = datetime.fromtimestamp(b[0], IST).date()
            by_ym[dt.strftime("%Y-%m")] = round(float(b[4]), 2)
            as_of_date = dt.isoformat()

    series = sorted(by_ym.items())[-60:]
    return series, as_of_date


def _extract_period_fundamentals(annual: dict, current_price: float | None, live_fundamentals: dict | None) -> dict[str, dict[str, float | None]]:
    periods = sorted(annual or {})
    if not periods:
        return {}
    lf = live_fundamentals or {}
    shares_now = None
    if _num(lf.get("marketCapCr")) and current_price and current_price > 0:
        shares_now = _num(lf.get("marketCapCr")) / current_price  # type: ignore[operator]

    raw: dict[str, dict[str, float | None]] = {}
    for p in periods:
        row = annual.get(p) or {}
        pat = _pick(row, ("Net Profit", "Profit after tax", "Net profit", "Profit attributable to parent"))
        eps_adj = _pick(row, ("EPS (Rs, bonus-adjusted)",))
        eps_raw = eps_adj if eps_adj is not None else _pick(row, ("EPS in Rs", "Basic EPS · ₹", "Basic EPS", "EPS"))
        bvps_direct = _pick(row, ("Book value per share (Rs)", "Book value per share"))
        eq_cap = _pick(row, ("Equity Capital", "Equity capital", "Capital"))
        reserves = _pick(row, ("Reserves", "Other equity"))
        total_eq = _pick(row, ("Total equity", "Net worth", "Net worth (capital + reserves)"))
        if total_eq is None and (eq_cap is not None or reserves is not None):
            total_eq = (eq_cap or 0.0) + (reserves or 0.0)
        ebitda = _pick(row, ("Operating Profit", "EBITDA"))
        debt = _pick(row, ("Borrowings (excl. lease liabilities)", "Borrowings"))
        if debt is None:
            cb = _pick(row, ("Current borrowings", "Debt securities"))
            ncb = _pick(row, ("Non-current borrowings", "Borrowings excluding debt securities"))
            if cb is not None or ncb is not None:
                debt = (cb or 0.0) + (ncb or 0.0)
        cash = _pick(row, ("Cash and cash equivalents",))
        cur_inv = _pick(row, ("Current investments",))
        if cash is not None and cur_inv is not None:
            cash = cash + cur_inv
        elif cash is None:
            cash = _num(lf.get("totalCashCr")) or 0.0
        implied_shares = (pat / eps_raw) if (pat and eps_raw and abs(eps_raw) > 1e-6) else None
        raw[p] = {
            "pat": pat, "eps_raw": eps_raw, "eps_is_adj": eps_adj is not None,
            "bvps_direct": bvps_direct, "total_eq": total_eq,
            "ebitda": ebitda, "debt": debt or 0.0, "cash": cash or 0.0,
            "implied_shares": implied_shares,
        }

    if shares_now is None:
        for p in reversed(periods):
            if raw[p]["implied_shares"] and raw[p]["implied_shares"] > 0:  # type: ignore[operator]
                shares_now = raw[p]["implied_shares"]
                break

    out: dict[str, dict[str, float | None]] = {}
    for p in periods:
        item = raw[p]
        imp = item["implied_shares"]
        # Normalize historical EPS/BVPS to split/bonus-adjusted share count when a large share-count jump occurs.
        use_now_shares = bool(shares_now and (not imp or imp <= 0 or shares_now / imp > 1.5 or imp / shares_now > 1.5))
        eff_shares = shares_now if use_now_shares else imp
        eps = item["eps_raw"]
        if not item["eps_is_adj"] and use_now_shares and item["pat"] is not None and shares_now:
            eps = item["pat"] / shares_now
        bvps = item["bvps_direct"]
        if bvps is None and item["total_eq"] is not None and eff_shares and eff_shares > 0:
            bvps = item["total_eq"] / eff_shares
        out[p] = {
            "eps": eps,
            "bvps": bvps,
            "ebitda": item["ebitda"],
            "debt": item["debt"],
            "cash": item["cash"],
            "shares": shares_now or eff_shares,
        }
    return out


def _zone(current: float, median: float, minus1sd: float, plus1sd: float, std: float) -> str:
    if current < minus1sd:
        return "Cheap"
    if current > plus1sd:
        return "Expensive"
    band = max(0.05, 0.15 * std)
    if current < median - band:
        return "Below Median"
    if current > median + band:
        return "Above Median"
    return "Fair"


def _summarize_metric(key: str, series: list[list], current: float | None) -> dict | None:
    if len(series) < 6:
        return None
    vals = [pt[1] for pt in series]
    cur = round(float(current if current is not None else vals[-1]), 2)
    med = round(statistics.median(vals), 2)
    mean = round(statistics.fmean(vals), 2)
    std = round(statistics.pstdev(vals), 2)
    plus1 = round(mean + std, 2)
    minus1 = round(max(0.0, mean - std), 2)
    pct_rank = round(sum(1 for v in vals if v <= cur) / len(vals) * 100)
    return {
        "label": _LABELS[key],
        "series": series,
        "current": cur,
        "median": med,
        "mean": mean,
        "std": std,
        "plus1sd": plus1,
        "minus1sd": minus1,
        "min": round(min(vals), 2),
        "max": round(max(vals), 2),
        "percentile": int(pct_rank),
        "zone": _zone(cur, med, minus1, plus1, std),
    }


def build_valuation_bands(symbol, annual, ratios, bars, family, live_fundamentals) -> dict | None:
    """Compute 5Y historical P/E, P/B, and EV/EBITDA bands (skipping EV/EBITDA for Banks/Financials)."""
    monthly, as_of_date = _monthly_closes(symbol, bars or [])
    if len(monthly) < 6 or not annual:
        return None

    cur_price = monthly[-1][1]
    fundamentals_by_period = _extract_period_fundamentals(annual, cur_price, live_fundamentals)
    if not fundamentals_by_period:
        return None

    periods = sorted(fundamentals_by_period)
    skip_ev = _is_financial(family, annual)
    lf = live_fundamentals or {}

    def period_for_ym(ym: str) -> str:
        chosen = periods[0]
        for p in periods:
            if p <= ym:
                chosen = p
            else:
                break
        return chosen

    series_map: dict[str, list[list]] = {"pe": [], "pb": []}
    if not skip_ev:
        series_map["ev_ebitda"] = []

    for ym, px in monthly:
        f = fundamentals_by_period[period_for_ym(ym)]
        eps, bvps = f["eps"], f["bvps"]
        if eps and eps > 0:
            pe = round(px / eps, 2)
            if 0 < pe <= _CAPS["pe"]:
                series_map["pe"].append([ym, pe])
        if bvps and bvps > 0:
            pb = round(px / bvps, 2)
            if 0 < pb <= _CAPS["pb"]:
                series_map["pb"].append([ym, pb])
        if not skip_ev and f["ebitda"] and f["ebitda"] > 0 and f["shares"] and f["shares"] > 0:
            ev = px * f["shares"] + (f["debt"] or 0.0) - (f["cash"] or 0.0)
            ev_eb = round(ev / f["ebitda"], 2)
            if 0 < ev_eb <= _CAPS["ev_ebitda"]:
                series_map["ev_ebitda"].append([ym, ev_eb])

    latest_f = fundamentals_by_period[periods[-1]]
    cur_pe = None
    if _num(lf.get("trailingEps")) and _num(lf.get("trailingEps")) > 0:  # type: ignore[operator]
        cur_pe = cur_price / _num(lf.get("trailingEps"))  # type: ignore[operator]
    elif _num(lf.get("trailingPe")):
        cur_pe = _num(lf.get("trailingPe"))
    elif latest_f["eps"] and latest_f["eps"] > 0:
        cur_pe = cur_price / latest_f["eps"]
    if cur_pe is not None and not (0 < cur_pe <= _CAPS["pe"]):
        cur_pe = None

    cur_pb = None
    if _num(lf.get("bookValue")) and _num(lf.get("bookValue")) > 0:  # type: ignore[operator]
        cur_pb = cur_price / _num(lf.get("bookValue"))  # type: ignore[operator]
    elif _num(lf.get("priceToBook")):
        cur_pb = _num(lf.get("priceToBook"))
    elif latest_f["bvps"] and latest_f["bvps"] > 0:
        cur_pb = cur_price / latest_f["bvps"]
    if cur_pb is not None and not (0 < cur_pb <= _CAPS["pb"]):
        cur_pb = None

    cur_ev = None
    if not skip_ev:
        ebitda_cur = _num(lf.get("ebitdaCr")) or latest_f["ebitda"]
        shares_cur = latest_f["shares"]
        debt_cur = _num(lf.get("totalDebtCr")) if _num(lf.get("totalDebtCr")) is not None else latest_f["debt"]
        cash_cur = _num(lf.get("totalCashCr")) if _num(lf.get("totalCashCr")) is not None else latest_f["cash"]
        if ebitda_cur and ebitda_cur > 0 and shares_cur and shares_cur > 0:
            cand = (cur_price * shares_cur + (debt_cur or 0.0) - (cash_cur or 0.0)) / ebitda_cur
            if 0 < cand <= _CAPS["ev_ebitda"]:
                cur_ev = cand

    # Ensure last series point reflects current multiple when valid.
    last_ym = monthly[-1][0]
    for key, cur_val in (("pe", cur_pe), ("pb", cur_pb), ("ev_ebitda", cur_ev)):
        if key in series_map and cur_val is not None and series_map[key]:
            if series_map[key][-1][0] == last_ym:
                series_map[key][-1][1] = round(cur_val, 2)
            else:
                series_map[key].append([last_ym, round(cur_val, 2)])

    metrics: dict[str, dict] = {}
    cur_map = {"pe": cur_pe, "pb": cur_pb, "ev_ebitda": cur_ev}
    order = ("pb", "pe") if skip_ev else ("pe", "pb", "ev_ebitda")
    for key in order:
        summary = _summarize_metric(key, series_map.get(key, []), cur_map[key])
        if summary:
            metrics[key] = summary

    if not metrics:
        return None
    return {
        "windowYears": 5,
        "asOfDate": as_of_date or last_ym,
        "skipEvEbitda": skip_ev,
        "available": list(metrics.keys()),
        "metrics": metrics,
    }


_HOLDER_GROUPS = {"promoter", "founder", "dii", "fii", "govt", "public"}


def get_shareholding(symbol: str) -> dict | None:
    """Return normalized quarterly shareholding pattern, QoQ deltas, takeaway, and named holders."""
    return normalize_shareholding(_load_cached_json("shareholding.json").get((symbol or "").upper()))


def normalize_shareholding(raw) -> dict | None:
    if not isinstance(raw, dict):
        return None
    quarters_in = raw.get("quarters") or []
    if not quarters_in:
        return None

    quarters = []
    for q in quarters_in:
        quarters.append({
            "date": q.get("date", ""),
            "label": q.get("label", q.get("date", "")),
            "promoters": round(float(q.get("promoters", 0.0)), 2),
            "fiis": round(float(q.get("fiis", 0.0)), 2),
            "diis": round(float(q.get("diis", 0.0)), 2),
            "govt": round(float(q.get("govt", 0.0)), 2),
            "public": round(float(q.get("public", 0.0)), 2),
            "pledge": round(float(q["pledge"]), 2) if isinstance(q.get("pledge"), (int, float)) else None,
            "shareholders": int(q["shareholders"]) if isinstance(q.get("shareholders"), (int, float)) else None,
        })

    latest = quarters[-1]
    prev = quarters[-2] if len(quarters) >= 2 else None
    deltas: dict[str, float | None] = {}
    for k in ("promoters", "fiis", "diis", "govt", "public"):
        deltas[k] = round(latest[k] - prev[k], 2) if prev is not None else None
    deltas["pledge"] = (
        round(latest["pledge"] - prev["pledge"], 2)
        if prev is not None and latest["pledge"] is not None and prev["pledge"] is not None
        else None
    )

    notes = []
    if prev is not None:
        for lbl, key in (("DIIs", "diis"), ("FIIs", "fiis"), ("Promoters", "promoters")):
            d = deltas[key]
            if d is not None and abs(d) >= 0.15:
                verb = "increased" if d > 0 else "trimmed"
                notes.append(f"{lbl} {verb} stake ({d:+.2f} pp QoQ)")
    if latest["pledge"] is not None and latest["pledge"] > 0:
        notes.append(f"promoter pledge at {latest['pledge']:.2f}%")
    takeaway = "; ".join(notes) + f" in {latest['label']}." if notes else f"Institutional and promoter ownership remained broadly steady QoQ in {latest['label']}."
    takeaway = takeaway[0].upper() + takeaway[1:]

    holders = []
    for h in raw.get("holders") or []:
        if not isinstance(h, dict):
            continue
        name = str(h.get("name") or "").strip()
        pct = h.get("pct")
        group = str(h.get("group") or "public").lower()
        if not name or not isinstance(pct, (int, float)) or pct <= 0:
            continue
        if group not in _HOLDER_GROUPS:
            group = "public"
        item = {"name": name, "group": group, "pct": round(float(pct), 2)}
        if isinstance(h.get("pledge"), (int, float)) and h["pledge"] > 0:
            item["pledge"] = round(float(h["pledge"]), 2)
        holders.append(item)

    return {
        "quarters": quarters,
        "latest": latest,
        "deltas": deltas,
        "takeaway": takeaway,
        "holders": holders,
        "holdersDate": str(raw.get("holdersDate") or latest["label"]),
    }
