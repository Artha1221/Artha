"""Automated Full-Research generator for top uncovered NSE companies.

Fetches audited annual and quarterly statements (Yahoo fundamentals-timeseries)
plus 5Y monthly close history, validates accounting completeness, writes
ecc/web/data/research/<SYMBOL>.json using the exact section/row schema consumed
by research_data.py, research-engine.js, and valuation_bands.py, and marks
validated symbols as covered in registry.json without touching curated reports.
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
WEB = HERE.parent / "web"
DATA = WEB / "data"
RESEARCH_DIR = DATA / "research"
PRICES_DIR = DATA / "prices"
IST = timezone(timedelta(hours=5, minutes=30))

if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import fetch_shareholding as fsh  # noqa: E402

ANNUAL_TYPES = (
    "annualTotalRevenue",
    "annualOperatingRevenue",
    "annualOperatingIncome",
    "annualEBITDA",
    "annualNormalizedEBITDA",
    "annualNetIncome",
    "annualNetIncomeCommonStockholders",
    "annualDilutedEPS",
    "annualBasicEPS",
    "annualBasicAverageShares",
    "annualOrdinarySharesNumber",
    "annualShareIssued",
    "annualInterestExpense",
    "annualTaxProvision",
    "annualPretaxIncome",
    "annualReconciledDepreciation",
    "annualStockholdersEquity",
    "annualCommonStockEquity",
    "annualTotalDebt",
    "annualCashAndCashEquivalents",
    "annualCashCashEquivalentsAndShortTermInvestments",
    "annualTotalAssets",
    "annualCurrentAssets",
    "annualCurrentLiabilities",
    "annualOperatingCashFlow",
    "annualCapitalExpenditure",
    "annualFreeCashFlow",
    "annualInvestingCashFlow",
    "annualFinancingCashFlow",
)

QUARTERLY_TYPES = (
    "quarterlyTotalRevenue",
    "quarterlyOperatingRevenue",
    "quarterlyOperatingIncome",
    "quarterlyEBITDA",
    "quarterlyNormalizedEBITDA",
    "quarterlyNetIncome",
    "quarterlyInterestExpense",
    "quarterlyPretaxIncome",
    "quarterlyTaxProvision",
    "quarterlyReconciledDepreciation",
    "quarterlyDilutedEPS",
)

MON_ABBR = {1: "Jan", 2: "Feb", 3: "Mar", 4: "Apr", 5: "May", 6: "Jun",
            7: "Jul", 8: "Aug", 9: "Sep", 10: "Oct", 11: "Nov", 12: "Dec"}


def _atomic_json(path: Path, payload, compact: bool = True) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    text = (
        json.dumps(payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        if compact
        else json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False)
    )
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def _fmt_cr(v: float | None) -> str:
    if v is None:
        return ""
    if abs(v) >= 10:
        return f"{round(v):,}"
    return f"{v:.1f}"


def _fmt_pct(v: float | None, dec: int = 1) -> str:
    return f"{v:.{dec}f}%" if v is not None else ""


def _fmt_mult(v: float | None, dec: int = 1) -> str:
    return f"{v:.{dec}f}x" if v is not None else ""


def _col_hdr(as_of: str) -> str:
    dt = datetime.strptime(as_of, "%Y-%m-%d")
    return f"{MON_ABBR[dt.month]} {dt.year}"


def _md_table(headers: list[str], rows: list[list[str]]) -> str:
    if not rows:
        return ""
    lines = [
        "| " + " | ".join(headers) + " |",
        "|" + "|".join(["---"] * len(headers)) + "|",
    ]
    for r in rows:
        lines.append("| " + " | ".join(str(c) for c in r) + " |")
    return "\n".join(lines)


def fetch_timeseries(symbol: str, types: tuple[str, ...], p1: int = 1546300800, timeout: int = 12) -> dict[str, dict[str, float]]:
    p2 = int(datetime.now(timezone.utc).timestamp()) + 86400
    url = (
        f"https://query1.finance.yahoo.com/ws/fundamentals-timeseries/v1/finance/timeseries/"
        f"{urllib.parse.quote(symbol)}.NS?type={','.join(types)}&period1={p1}&period2={p2}"
    )
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    out: dict[str, dict[str, float]] = {}
    for item in (data.get("timeseries") or {}).get("result") or []:
        t = ((item.get("meta") or {}).get("type") or [None])[0]
        if not t:
            continue
        by_date: dict[str, float] = {}
        for pt in item.get(t) or []:
            dt = pt.get("asOfDate")
            raw = (pt.get("reportedValue") or {}).get("raw")
            if dt and isinstance(raw, (int, float)):
                by_date[dt] = float(raw)
        if by_date:
            out[t] = by_date
    return out


def _pick(ts: dict[str, dict[str, float]], dt: str, *keys: str, scale: float = 1e-7) -> float | None:
    for k in keys:
        v = (ts.get(k) or {}).get(dt)
        if v is not None:
            return v * scale
    return None


def _select_fiscal_dates(ann_ts: dict[str, dict[str, float]]) -> list[str]:
    valid = sorted({
        d for key in ("annualTotalRevenue", "annualOperatingRevenue")
        for d, value in (ann_ts.get(key) or {}).items() if (value or 0) > 0
    })
    mar_dates = [d for d in valid if d[5:7] == "03"][-5:]
    if len(mar_dates) >= 3:
        return mar_dates
    by_mon: dict[str, list[str]] = {}
    for d in valid:
        by_mon.setdefault(d[5:7], []).append(d)
    if not by_mon:
        return []
    best_mon = max(by_mon, key=lambda m: (len(by_mon[m]), by_mon[m][-1]))
    if len(by_mon[best_mon]) >= 3:
        return by_mon[best_mon][-5:]
    return valid[-5:] if len(valid) >= 3 else []


def build_company_doc(
    row: list,
    ann_ts: dict[str, dict[str, float]],
    qtr_ts: dict[str, dict[str, float]],
    bars: list,
    live_bundle: dict,
    today_str: str,
) -> dict | None:
    symbol, name, sector, subtype, _ = row
    mar_dates = _select_fiscal_dates(ann_ts)
    if len(mar_dates) < 3:
        return None

    ann_records = []
    for d in mar_dates:
        sales = _pick(ann_ts, d, "annualTotalRevenue", "annualOperatingRevenue")
        ebitda = _pick(ann_ts, d, "annualEBITDA", "annualNormalizedEBITDA")
        op_inc = _pick(ann_ts, d, "annualOperatingIncome")
        dep = _pick(ann_ts, d, "annualReconciledDepreciation")
        if ebitda is None and op_inc is not None:
            ebitda = op_inc + (dep or 0.0)
        interest = _pick(ann_ts, d, "annualInterestExpense")
        pbt = _pick(ann_ts, d, "annualPretaxIncome")
        tax = _pick(ann_ts, d, "annualTaxProvision")
        pat = _pick(ann_ts, d, "annualNetIncome", "annualNetIncomeCommonStockholders")
        equity = _pick(ann_ts, d, "annualStockholdersEquity", "annualCommonStockEquity")
        debt = _pick(ann_ts, d, "annualTotalDebt")
        cash = _pick(ann_ts, d, "annualCashCashEquivalentsAndShortTermInvestments", "annualCashAndCashEquivalents")
        assets = _pick(ann_ts, d, "annualTotalAssets")
        cur_a = _pick(ann_ts, d, "annualCurrentAssets")
        cur_l = _pick(ann_ts, d, "annualCurrentLiabilities")
        cfo = _pick(ann_ts, d, "annualOperatingCashFlow")
        capex_raw = _pick(ann_ts, d, "annualCapitalExpenditure")
        ppe = abs(capex_raw) if capex_raw is not None else None
        fcf = _pick(ann_ts, d, "annualFreeCashFlow")
        if fcf is None and cfo is not None and ppe is not None:
            fcf = cfo - ppe
        cfi = _pick(ann_ts, d, "annualInvestingCashFlow")
        cff = _pick(ann_ts, d, "annualFinancingCashFlow")
        shares_cr = _pick(ann_ts, d, "annualBasicAverageShares", "annualOrdinarySharesNumber", "annualShareIssued")
        eps = _pick(ann_ts, d, "annualDilutedEPS", "annualBasicEPS", scale=1.0)
        if eps is None and pat is not None and shares_cr and shares_cr > 0:
            eps = round(pat / shares_cr, 2)

        if sales is None or sales <= 0 or (pat is None and ebitda is None) or (equity is None and assets is None):
            continue

        exp = (sales - ebitda) if ebitda is not None else None
        opm = (ebitda / sales * 100.0) if (ebitda is not None and sales > 0) else None
        ebit = (ebitda - (dep or 0.0)) if ebitda is not None else op_inc
        roe = (pat / equity * 100.0) if (pat is not None and equity and equity > 0) else None
        cap_emp = (equity or 0.0) + (debt or 0.0)
        roce = (ebit / cap_emp * 100.0) if (ebit is not None and cap_emp > 1.0) else None
        de = (debt / equity) if (debt is not None and equity and equity > 0) else None
        nd_ebitda = ((debt - (cash or 0.0)) / ebitda) if (debt is not None and ebitda and ebitda > 0) else None
        cfo_pat = (cfo / pat) if (cfo is not None and pat and pat > 0) else None
        cur_rat = (cur_a / cur_l) if (cur_a is not None and cur_l and cur_l > 0) else None

        ann_records.append({
            "date": d,
            "col": _col_hdr(d),
            "sales": sales,
            "exp": exp,
            "ebitda": ebitda,
            "opm": opm,
            "interest": interest,
            "dep": dep,
            "pbt": pbt,
            "tax": tax,
            "pat": pat,
            "eps": eps,
            "shares_cr": shares_cr,
            "equity": equity,
            "debt": debt,
            "cash": cash,
            "assets": assets,
            "cur_a": cur_a,
            "cur_l": cur_l,
            "cfo": cfo,
            "ppe": ppe,
            "fcf": fcf,
            "cfi": cfi,
            "cff": cff,
            "roe": roe,
            "roce": roce,
            "de": de,
            "nd_ebitda": nd_ebitda,
            "cfo_pat": cfo_pat,
            "cur_rat": cur_rat,
        })

    if len(ann_records) < 3:
        return None

    latest = ann_records[-1]
    prev = ann_records[-2]
    first = ann_records[0]
    lf = live_bundle.get("fundamentals") or {}
    cmp_price = bars[-1][4] if bars and len(bars[-1]) > 4 else None
    yr_bars = bars[-252:] if bars else []
    hi52 = max((b[2] for b in yr_bars), default=cmp_price)
    lo52 = min((b[3] for b in yr_bars), default=cmp_price)
    shares_cr = latest["shares_cr"] or (
        lf["marketCapCr"] / cmp_price if (lf.get("marketCapCr") and cmp_price and cmp_price > 0) else None
    )
    mcap_cr = lf.get("marketCapCr") or (cmp_price * shares_cr if (cmp_price and shares_cr) else None)
    bvps = lf.get("bookValue") or (latest["equity"] / shares_cr if (latest["equity"] and shares_cr and shares_cr > 0) else None)
    pe = lf.get("trailingPe") or (
        cmp_price / latest["eps"] if (cmp_price and latest["eps"] and latest["eps"] > 0) else None
    )
    pb = lf.get("priceToBook") or (cmp_price / bvps if (cmp_price and bvps and bvps > 0) else None)

    n_yrs = len(ann_records) - 1
    sales_cagr = ((latest["sales"] / first["sales"]) ** (1.0 / n_yrs) - 1.0) * 100.0 if (n_yrs >= 1 and first["sales"] > 0 and latest["sales"] > 0) else None
    pat_cagr = ((latest["pat"] / first["pat"]) ** (1.0 / n_yrs) - 1.0) * 100.0 if (n_yrs >= 1 and first["pat"] and latest["pat"] and first["pat"] > 0 and latest["pat"] > 0) else None
    sales_yoy = ((latest["sales"] / prev["sales"]) - 1.0) * 100.0 if (prev["sales"] > 0 and latest["sales"] > 0) else None
    pat_yoy = ((latest["pat"] / prev["pat"]) - 1.0) * 100.0 if (prev["pat"] and latest["pat"] and prev["pat"] > 0 and latest["pat"] > 0) else None

    # Build Sections
    cols = [r["col"] for r in ann_records]

    summary_rows = [
        ["Latest fiscal sales", f"₹{_fmt_cr(latest['sales'])} crore", f"Audited FY ({latest['col']}) consolidated figure."],
    ]
    if latest["opm"] is not None:
        summary_rows.append(["EBITDA operating margin", f"{latest['opm']:.1f}%", "Operating profit (EBITDA) as % of sales."])
    if latest["pat"] is not None:
        summary_rows.append(["Latest net profit", f"₹{_fmt_cr(latest['pat'])} crore", f"Net income reported for {latest['col']}."])
    if latest["roce"] is not None:
        summary_rows.append(["ROCE", f"{latest['roce']:.1f}%", "Pre-tax EBIT divided by equity plus debt."])
    summary_md = (
        f"{name} ({symbol}) operates in India's {sector} industry. "
        f"In {latest['col']}, it generated consolidated sales of ₹{_fmt_cr(latest['sales'])} crore"
        + (f" and net profit of ₹{_fmt_cr(latest['pat'])} crore" if latest["pat"] is not None else "")
        + ".\n\n"
        + _md_table(["Headline", "Value", "Read it as"], summary_rows)
    )

    prof_rows = [
        ["Market Cap", "Share price × shares outstanding.", f"₹ {_fmt_cr(mcap_cr)} Cr." if mcap_cr else ""],
        ["Current Price", "Latest official NSE closing price.", f"₹ {cmp_price:,.2f}" if cmp_price else ""],
        ["High / Low", "52-week NSE high and low.", f"₹ {hi52:,.0f} / {lo52:,.0f}" if (hi52 and lo52) else ""],
        ["Stock P/E", "Price ÷ trailing or FY earnings per share.", f"{pe:.1f}" if pe else ""],
        ["P/B", "Price ÷ book value per share.", f"{pb:.2f}" if pb else ""],
        ["Book Value", "Shareholders' equity per share.", f"₹ {bvps:,.0f}" if bvps else ""],
        ["ROCE", "Operating profit (EBIT) per ₹100 of capital employed.", _fmt_pct(latest["roce"])],
        ["ROE", "Net profit per ₹100 of shareholders' equity.", _fmt_pct(latest["roe"])],
    ]
    prof_rows = [r for r in prof_rows if r[2]]
    growth_rows = [
        ["Sales (compounded)", f"{sales_cagr:.0f}%" if sales_cagr is not None else "", f"{sales_yoy:.0f}%" if sales_yoy is not None else ""],
        ["Net profit (compounded)", f"{pat_cagr:.0f}%" if pat_cagr is not None else "", f"{pat_yoy:.0f}%" if pat_yoy is not None else ""],
    ]
    price_date = datetime.fromtimestamp(bars[-1][0], timezone.utc).date().isoformat() if bars else today_str
    prof_md = (
        f"Price reflects the official NSE close on {price_date}. Figures are consolidated from audited financial statements.\n\n"
        + _md_table(["Measure", "What it means", "Value"], prof_rows)
        + "\n\n"
        + _md_table(["Growth", f"{n_yrs} years", "Last year"], growth_rows)
    )

    # Number-backed Pro / Con Observations
    obs_rows = []
    if latest["roce"] is not None:
        if latest["roce"] >= 15:
            obs_rows.append(["Healthy return on capital", "Pro", f"ROCE {latest['roce']:.1f}% ({latest['col']})", "Capital efficiency sits comfortably above the cost of capital.", "Sustained ROCE > 15% supports compounding."])
        elif latest["roce"] < 10:
            obs_rows.append(["Sub-par return on capital", "Con", f"ROCE {latest['roce']:.1f}% ({latest['col']})", "Operating profit relative to invested capital trails a ~11% cost of capital hurdle.", "Watch asset turns and margin recovery."])
    if latest["cfo_pat"] is not None:
        if latest["cfo_pat"] >= 0.85:
            obs_rows.append(["Strong earnings cash conversion", "Pro", f"CFO / PAT {latest['cfo_pat']:.2f}x", "Accounting profit converts cleanly into operating cash flow.", "Supports internal funding without equity dilution."])
        else:
            obs_rows.append(["Modest operating cash conversion", "Con", f"CFO / PAT {latest['cfo_pat']:.2f}x", "Working capital absorption held operating cash below reported net profit.", "Track receivable and inventory discipline."])
    if latest["nd_ebitda"] is not None:
        if latest["nd_ebitda"] <= 0.5:
            obs_rows.append(["Conservative balance sheet", "Pro", f"Net debt / EBITDA {latest['nd_ebitda']:.1f}x", "Debt sits comfortably covered by cash and annual operating profit.", "Preserves flexibility through cyclical slowdowns."])
        elif latest["nd_ebitda"] >= 2.5:
            obs_rows.append(["Elevated balance-sheet leverage", "Con", f"Net debt / EBITDA {latest['nd_ebitda']:.1f}x", "Net borrowings exceed 2.5x annual EBITDA, raising interest sensitivity.", "Monitor debt reduction and free cash flow."])
    if sales_cagr is not None and sales_cagr >= 12:
        obs_rows.append(["Double-digit top-line compounding", "Pro", f"{n_yrs}Y Sales CAGR {sales_cagr:.1f}%", "Revenue expanded steadily over the multi-year audited window.", "Scale reinforces operating leverage."])
    elif sales_cagr is not None and sales_cagr < 5:
        obs_rows.append(["Muted multi-year revenue growth", "Con", f"{n_yrs}Y Sales CAGR {sales_cagr:.1f}%", "Top-line growth over the audited period has lagged nominal GDP.", "Track demand recovery or pricing catalysts."])
    obs_md = _md_table(["Point", "Pro / Con", "The number", "What it means (plain English)", "Sector context"], obs_rows) if obs_rows else ""

    # Sector-specific Operating metrics section (picked up by subsectorEvidence)
    asset_turn = (latest["sales"] / latest["assets"]) if latest["assets"] else None
    capex_pct = (latest["ppe"] / latest["sales"] * 100.0) if (latest["ppe"] is not None and latest["sales"] > 0) else None
    wc_pct = ((latest["cur_a"] - latest["cur_l"]) / latest["sales"] * 100.0) if (latest["cur_a"] is not None and latest["cur_l"] is not None and latest["sales"] > 0) else None
    op_rows = [
        [f"{n_yrs}-year revenue CAGR", f"{sales_cagr:.1f}%" if sales_cagr is not None else "—", "Compounded top-line trajectory across audited periods"],
        ["Operating margin (EBITDA)", _fmt_pct(latest["opm"]) or "—", f"EBITDA ₹{_fmt_cr(latest['ebitda'])} Cr on ₹{_fmt_cr(latest['sales'])} Cr sales"],
        ["Asset turnover (Sales / Assets)", f"{asset_turn:.2f}x" if asset_turn is not None else "—", f"Capital velocity on ₹{_fmt_cr(latest['assets'])} Cr total assets"],
        ["Capex intensity (% of sales)", f"{capex_pct:.1f}%" if capex_pct is not None else "—", f"Capital expenditure ₹{_fmt_cr(latest['ppe'])} Cr in {latest['col']}" if latest["ppe"] is not None else "Not separately disclosed"],
        ["Net working capital / sales", f"{wc_pct:.1f}%" if wc_pct is not None else "—", "Current assets less current liabilities as % of sales"],
        ["FCF conversion (FCF / EBITDA)", f"{latest['fcf'] / latest['ebitda'] * 100:.0f}%" if (latest["fcf"] is not None and latest["ebitda"] and latest["ebitda"] > 0) else "—", f"Free cash flow ₹{_fmt_cr(latest['fcf'])} Cr" if latest["fcf"] is not None else "See cash flow statement"],
    ]
    op_md = _md_table(["Operating metric", latest["col"], "Context"], op_rows)

    # Annual table
    ann_rows = [
        ["Sales", *[_fmt_cr(r["sales"]) for r in ann_records]],
        ["Expenses", *[_fmt_cr(r["exp"]) for r in ann_records]],
        ["Operating Profit", *[_fmt_cr(r["ebitda"]) for r in ann_records]],
        ["OPM %", *[_fmt_pct(r["opm"], 1) for r in ann_records]],
        ["Interest", *[_fmt_cr(r["interest"]) for r in ann_records]],
        ["Depreciation", *[_fmt_cr(r["dep"]) for r in ann_records]],
        ["Profit before tax", *[_fmt_cr(r["pbt"]) for r in ann_records]],
        ["Tax", *[_fmt_cr(r["tax"]) for r in ann_records]],
        ["Net Profit", *[_fmt_cr(r["pat"]) for r in ann_records]],
        ["EPS in Rs", *[f"{r['eps']:.2f}" if r["eps"] is not None else "" for r in ann_records]],
    ]
    ann_md = _md_table(["₹ crore", *cols], ann_rows) + "\n\nOperating profit reflects EBITDA (operating revenue less operating expenses before interest, tax and depreciation)."

    # Quarterly table
    q_dates = sorted({
        d for key in ("quarterlyTotalRevenue", "quarterlyOperatingRevenue")
        for d, value in (qtr_ts.get(key) or {}).items() if (value or 0) > 0
    })[-5:]
    q_md = ""
    if len(q_dates) >= 2:
        q_cols = [_col_hdr(d) for d in q_dates]
        q_recs = []
        for d in q_dates:
            qs = _pick(qtr_ts, d, "quarterlyTotalRevenue", "quarterlyOperatingRevenue")
            qe = _pick(qtr_ts, d, "quarterlyEBITDA", "quarterlyNormalizedEBITDA")
            qo = _pick(qtr_ts, d, "quarterlyOperatingIncome")
            qd = _pick(qtr_ts, d, "quarterlyReconciledDepreciation")
            if qe is None and qo is not None:
                qe = qo + (qd or 0.0)
            q_recs.append({
                "sales": qs,
                "exp": (qs - qe) if (qs is not None and qe is not None) else None,
                "ebitda": qe,
                "opm": (qe / qs * 100.0) if (qe is not None and qs and qs > 0) else None,
                "interest": _pick(qtr_ts, d, "quarterlyInterestExpense"),
                "pbt": _pick(qtr_ts, d, "quarterlyPretaxIncome"),
                "tax": _pick(qtr_ts, d, "quarterlyTaxProvision"),
                "pat": _pick(qtr_ts, d, "quarterlyNetIncome"),
                "eps": _pick(qtr_ts, d, "quarterlyDilutedEPS", scale=1.0),
            })
        q_rows = [
            ["Sales", *[_fmt_cr(r["sales"]) for r in q_recs]],
            ["Expenses", *[_fmt_cr(r["exp"]) for r in q_recs]],
            ["Operating Profit", *[_fmt_cr(r["ebitda"]) for r in q_recs]],
            ["OPM %", *[_fmt_pct(r["opm"], 1) for r in q_recs]],
            ["Interest", *[_fmt_cr(r["interest"]) for r in q_recs]],
            ["Profit before tax", *[_fmt_cr(r["pbt"]) for r in q_recs]],
            ["Tax", *[_fmt_cr(r["tax"]) for r in q_recs]],
            ["Net Profit", *[_fmt_cr(r["pat"]) for r in q_recs]],
        ]
        if any(r["eps"] is not None for r in q_recs):
            q_rows.append(["EPS in Rs", *[f"{r['eps']:.2f}" if r["eps"] is not None else "" for r in q_recs]])
        q_md = _md_table(["₹ crore", *q_cols], q_rows)

    # Balance Sheet table
    bs_rows = [
        ["Total equity", *[_fmt_cr(r["equity"]) for r in ann_records]],
        ["Borrowings", *[_fmt_cr(r["debt"]) for r in ann_records]],
        ["Cash and cash equivalents", *[_fmt_cr(r["cash"]) for r in ann_records]],
        ["Current Assets", *[_fmt_cr(r["cur_a"]) for r in ann_records]],
        ["Current Liabilities", *[_fmt_cr(r["cur_l"]) for r in ann_records]],
        ["Total Assets", *[_fmt_cr(r["assets"]) for r in ann_records]],
    ]
    bs_md = _md_table(["₹ crore", *cols], bs_rows)

    # Cash Flow table
    cf_rows = [
        ["Cash from Operating Activity", *[_fmt_cr(r["cfo"]) for r in ann_records]],
        ["PPE purchases", *[_fmt_cr(r["ppe"]) for r in ann_records]],
        ["Free Cash Flow (CFO − capex)", *[_fmt_cr(r["fcf"]) for r in ann_records]],
        ["Cash from Investing Activity", *[_fmt_cr(r["cfi"]) for r in ann_records]],
        ["Cash from Financing Activity", *[_fmt_cr(r["cff"]) for r in ann_records]],
    ]
    cf_md = _md_table(["₹ crore", *cols], cf_rows)

    # Ratios table
    rat_rows = [
        ["ROCE %", "Operating profit (EBIT) divided by equity plus borrowings.", *[_fmt_pct(r["roce"], 1) for r in ann_records]],
        ["ROE %", "Net profit divided by total shareholders' equity.", *[_fmt_pct(r["roe"], 1) for r in ann_records]],
        ["OPM %", "Operating profit (EBITDA) divided by sales.", *[_fmt_pct(r["opm"], 1) for r in ann_records]],
        ["Debt / Equity", "Total borrowings divided by total equity.", *[_fmt_mult(r["de"], 2) for r in ann_records]],
        ["Net debt / EBITDA", "Borrowings minus cash divided by EBITDA.", *[_fmt_mult(r["nd_ebitda"], 1) for r in ann_records]],
        ["CFO / positive PAT (x)", "Operating cash flow divided by net profit.", *[_fmt_mult(r["cfo_pat"], 2) for r in ann_records]],
        ["Current Ratio", "Current assets divided by current liabilities.", *[_fmt_mult(r["cur_rat"], 2) for r in ann_records]],
    ]
    rat_md = _md_table(["Ratio", "What it means", *cols], rat_rows)

    sources_md = (
        f"- Automated audited annual and quarterly statement extraction via Yahoo Finance (`{symbol}.NS`) as of {today_str}.\n"
        f"- Official NSE CM equity Bhavcopy daily OHLCV closes up to {price_date}."
    )

    sections = [
        {"name": "Summary", "title": "Summary", "markdown": summary_md},
        {"name": "Profile and quote", "title": "Profile and quote", "markdown": prof_md},
    ]
    if obs_md:
        sections.append({"name": "Observations", "title": "Observations", "markdown": obs_md})
    sections.append({"name": "Operating metrics", "title": "Operating metrics", "markdown": op_md})
    if q_md:
        sections.append({"name": "Quarterly", "title": "Quarterly", "markdown": q_md})
    sections.extend([
        {"name": "Annual", "title": "Annual", "markdown": ann_md},
        {"name": "Balance sheet", "title": "Balance sheet", "markdown": bs_md},
        {"name": "Cash flow", "title": "Cash flow", "markdown": cf_md},
        {"name": "Ratios", "title": "Ratios", "markdown": rat_md},
        {"name": "Sources", "title": "Sources", "markdown": sources_md},
    ])

    return {
        "symbol": symbol,
        "name": name,
        "sector": sector,
        "subtype": subtype,
        "autoGenerated": True,
        "sections": sections,
    }


def _process_one(row: list, live_companies: dict, today_str: str) -> tuple[str, dict | None, list | None, str]:
    sym = row[0]
    if (RESEARCH_DIR / f"{sym}.json").exists():
        return sym, None, None, "exists"
    try:
        ann_ts = fetch_timeseries(sym, ANNUAL_TYPES, p1=1546300800, timeout=12)
        qtr_ts = fetch_timeseries(sym, QUARTERLY_TYPES, p1=1672531200, timeout=12)
        p_path = PRICES_DIR / f"{sym}.json"
        bars = json.loads(p_path.read_text(encoding="utf-8")) if p_path.exists() else []
        doc = build_company_doc(row, ann_ts, qtr_ts, bars, live_companies.get(sym) or {}, today_str)
        if not doc:
            return sym, None, None, "incomplete"
        hist_5y = fsh.fetch_yahoo_5y_monthly(sym)
        return sym, doc, hist_5y, "ok"
    except Exception as exc:
        return sym, None, None, f"err:{exc}"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=100, help="Target count of top uncovered companies to upgrade (default: 100).")
    parser.add_argument("--workers", type=int, default=8, help="Concurrent worker count (default: 8).")
    parser.add_argument("--dry-run", action="store_true", help="Report candidates without writing files.")
    args = parser.parse_args()

    RESEARCH_DIR.mkdir(parents=True, exist_ok=True)
    reg_path = DATA / "registry.json"
    registry: list[list] = json.loads(reg_path.read_text(encoding="utf-8"))
    reg_by_sym = {r[0]: r for r in registry}

    screener = json.loads((DATA / "screener.json").read_text(encoding="utf-8"))
    uncovered = sorted(
        [r for r in screener.get("rows", []) if not r.get("coverage") and r["symbol"] in reg_by_sym and not (RESEARCH_DIR / f"{r['symbol']}.json").exists()],
        key=lambda r: r.get("marketCapCr") or 0,
        reverse=True,
    )
    print(f"Uncovered candidates without existing research JSON: {len(uncovered)} (target={args.limit})", flush=True)
    if args.dry_run:
        print("Top 15:", [(r["symbol"], r.get("marketCapCr")) for r in uncovered[:15]])
        return 0

    live_companies = json.loads((DATA / "live_market.json").read_text(encoding="utf-8")).get("companies", {})
    val_hist_path = DATA / "valuation_history.json"
    val_hist = json.loads(val_hist_path.read_text(encoding="utf-8")) if val_hist_path.exists() else {}
    today_str = datetime.now(IST).date().isoformat()

    upgraded = []
    skipped = []
    # Fetch in chunks of 1.25x remaining quota until args.limit clean docs are built
    idx = 0
    while len(upgraded) < args.limit and idx < len(uncovered):
        need = args.limit - len(upgraded)
        batch_size = min(len(uncovered) - idx, max(need + 15, int(need * 1.25)))
        batch = uncovered[idx:idx + batch_size]
        idx += batch_size
        with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
            futs = [pool.submit(_process_one, reg_by_sym[c["symbol"]], live_companies, today_str) for c in batch]
            batch_results = [f.result() for f in as_completed(futs)]
        by_sym = {sym: (doc, hist_5y, status) for sym, doc, hist_5y, status in batch_results}
        for c in batch:
            sym = c["symbol"]
            doc, hist_5y, status = by_sym[sym]
            if status == "ok" and doc and len(upgraded) < args.limit:
                _atomic_json(RESEARCH_DIR / f"{sym}.json", doc, compact=True)
                reg_by_sym[sym][4] = True
                if hist_5y:
                    val_hist[sym] = hist_5y
                upgraded.append(sym)
            elif status != "ok":
                skipped.append((sym, status))
        print(f"Progress: upgraded={len(upgraded)}/{args.limit}, scanned={idx}/{len(uncovered)}, skipped={len(skipped)}", flush=True)

    _atomic_json(reg_path, registry, compact=True)
    _atomic_json(val_hist_path, dict(sorted(val_hist.items())), compact=True)
    print(f"Done: +{len(upgraded)} upgraded (total covered={sum(1 for r in registry if r[4])}), skipped={skipped[:10]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
