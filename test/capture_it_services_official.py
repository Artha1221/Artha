"""Capture the three IT companies' official figures: NSE-filed consolidated XBRL results, NSE bhavcopy closes,
NSE shareholding patterns, corporate actions and filings. Replaces the Screener snapshot.

Writes it_services_official.json in the same shape the research view already reads (tables of "Mon YYYY" columns).
Run from the repo root: python3 test/capture_it_services_official.py
"""

import json
import math
import re
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent / "ecc" / "data_export"))
import nse  # noqa: E402

OUT = HERE / "it_services_official.json"
PRICES = HERE.parent / "ecc" / "web" / "data" / "prices"  # NSE daily prices (fetch_prices.py, from the bhavcopy) for the 52-week range
NAMES = {"BSOFT": "Birlasoft Ltd", "ZENSARTECH": "Zensar Technologies Ltd", "ECLERX": "eClerx Services Ltd"}
YEARS = [date(y, 3, 31) for y in range(2021, 2027)]


def mon(d):
    return d.strftime("%b %Y")


def num(v, places=0):
    return "" if v is None else f"{v:,.{places}f}"


def pct(v):
    return "" if v is None else f"{v:.0%}"


def pct1(v):
    return "" if v is None else f"{v:.1%}"


def growth(end, start, n):
    return (end / start) ** (1 / n) - 1 if end > 0 and start > 0 else None


def safe(f):
    try:
        return f()
    except (TypeError, ZeroDivisionError, KeyError):  # a figure that wasn't filed stays blank
        return None


def total(*vals):
    return None if all(v is None for v in vals) else sum(v or 0 for v in vals)


def pnl(s, get, end):
    """Screener-style P&L lines from filed figures; `get` is nse.quarter or nse.year."""
    sales, exp = get(s, "RevenueFromOperations", end), get(s, "Expenses", end)
    fin, dep = get(s, "FinanceCosts", end), get(s, "DepreciationDepletionAndAmortisationExpense", end)
    pbt, tax, pat = get(s, "ProfitBeforeTax", end), get(s, "TaxExpense", end), get(s, "ProfitLossForPeriod", end)
    other = total(get(s, "OtherIncome", end), get(s, "ExceptionalItemsBeforeTax", end))
    opex = safe(lambda: exp - fin - dep)
    op = safe(lambda: sales - opex)
    eps = get(s, "BasicEarningsLossPerShareFromContinuingAndDiscontinuedOperations", end) or \
        get(s, "BasicEarningsLossPerShareFromContinuingOperations", end)
    return {"Sales": sales, "Expenses": opex, "Operating Profit": op, "OPM %": safe(lambda: op / sales),
            "Other Income incl. exceptional items": other, "Interest": fin, "Depreciation": dep,
            "Profit before tax": pbt, "Tax %": safe(lambda: tax / pbt), "Net Profit": pat, "EPS in Rs": eps}


def table(columns, rows, fmt):
    """[header, *rows] with "Mon YYYY" (or given) column labels; values formatted per row label."""
    if not columns:  # e.g. a newly listed company with no year-end filing yet
        return [[""]]
    labels = list(next(iter(columns.values())).keys())
    return [[""] + list(columns)] + [[label] + [fmt(label, columns[c].get(label)) for c in columns] for label in labels]


def fmt_pnl(label, v):
    return pct(v) if "%" in label else num(v, 2) if label.startswith("EPS") else num(v)


def documents(symbol):
    docs = [{"label": f"Annual Report {x['toYr']}", "url": x["fileName"]}
            for x in nse.api(f"annual-reports?index=equities&symbol={quote(symbol)}").get("data", [])
            if x.get("submission_type") != "Revised"]
    for a in nse.api(f"corporate-announcements?index=equities&symbol={quote(symbol)}"):
        when = datetime.strptime(a["an_dt"], "%d-%b-%Y %H:%M:%S").strftime("%d %b %Y")
        text = (a["desc"] + " " + a["attchmntText"]).lower()
        kind = ("Rating update" if "credit rating" in text else "Transcript" if "transcript" in text
                else "Presentation" if "investor presentation" in text else None)
        if kind and a["attchmntFile"]:
            docs.append({"label": f"{kind} {when}", "url": a["attchmntFile"]})
    return docs


def trailing_year(q, quarter_ends):
    last4 = sorted(quarter_ends)[-4:]
    serials = [e.year * 4 + e.month // 3 for e in last4]
    finite = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)
    complete = (len(last4) == 4 and all((e.month, e.day) in ((3, 31), (6, 30), (9, 30), (12, 31)) for e in last4)
                and all(b == a + 1 for a, b in zip(serials, serials[1:]))
                and all(finite(q[mon(e)].get(k)) for e in last4 for k in ('Sales', 'Operating Profit')))
    result = {}
    for key in ('Sales', 'Expenses', 'Operating Profit', 'Other Income incl. exceptional items',
                'Interest', 'Depreciation', 'Profit before tax', 'Net Profit', 'EPS in Rs'):
        values = [q[mon(e)].get(key) for e in last4]
        result[key] = sum(values) if complete and all(map(finite, values)) else None
    return result, 4 if complete else 0


def capture(symbol, valuation_day, consolidated=True):
    s, files = nse.series(symbol, consolidated=consolidated, since=YEARS[0]), nse.filings(symbol, consolidated=consolidated)
    latest_q = max(files)
    quarters = [e for e in files if e >= date(2024, 12, 31)]
    q = {mon(e): pnl(s, nse.quarter, e) for e in quarters}
    years = {mon(e): pnl(s, nse.year, e) for e in YEARS}
    ttm, ttm_periods = trailing_year(q, quarters)
    ttm["OPM %"] = safe(lambda: ttm["Operating Profit"] / ttm["Sales"])
    ttm["Tax %"] = None
    for e in YEARS:
        y = years[mon(e)]
        y["Dividend Payout % (dividends paid ÷ profit)"] = safe(lambda: nse.year(s, "DividendsPaidClassifiedAsFinancingActivities", e) / y["Net Profit"])
    ttm["Dividend Payout % (dividends paid ÷ profit)"] = None
    years["TTM" if ttm_periods == 4 else "TTM unavailable"] = {k: ttm.get(k) for k in years[mon(YEARS[-1])]}

    bs = {}
    for e in [d for d in files if d.month in (3, 9) and d >= date(2023, 3, 31)]:
        g = lambda t: nse.instant(s, t, e)  # noqa: E731
        borrow = total(g("BorrowingsCurrent"), g("BorrowingsNoncurrent"))
        fixed = total(g("PropertyPlantAndEquipment"), g("Goodwill"), g("OtherIntangibleAssets"))
        inv = total(g("NoncurrentInvestments"), g("CurrentInvestments"))
        equity_liab, assets = g("EquityAndLiabilities"), g("Assets")
        bs[mon(e)] = {"Equity Capital": g("EquityShareCapital"), "Reserves": g("OtherEquity"),
                      "Borrowings (excl. lease liabilities)": borrow,
                      "Other Liabilities": safe(lambda: equity_liab - g("EquityShareCapital") - g("OtherEquity") - (borrow or 0)),
                      "Total Liabilities": equity_liab, "Fixed Assets incl. goodwill": fixed,
                      "CWIP": g("CapitalWorkInProgress"), "Investments": inv,
                      "Other Assets": safe(lambda: assets - (fixed or 0) - (g("CapitalWorkInProgress") or 0) - (inv or 0)),
                      "Total Assets": assets}

    cf, ratios = {}, {}
    for e in YEARS[1:]:
        g = lambda t: nse.year(s, t, e)  # noqa: E731
        cfo, op = g("CashFlowsFromUsedInOperatingActivities"), years[mon(e)]["Operating Profit"]
        capex = total(g("PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities"),
                      g("PurchaseOfIntangibleAssetsClassifiedAsInvestingActivities"))
        cf[mon(e)] = {"Cash from Operating Activity": cfo, "Cash from Investing Activity": g("CashFlowsFromUsedInInvestingActivities"),
                      "Cash from Financing Activity": g("CashFlowsFromUsedInFinancingActivities"),
                      "Net Cash Flow": g("IncreaseDecreaseInCashAndCashEquivalents"),
                      "Free Cash Flow (CFO − capex)": safe(lambda: cfo - (capex or 0)),
                      "CFO / Operating Profit": safe(lambda: cfo / op)}
        sales, b = years[mon(e)]["Sales"], bs.get(mon(e), {})
        rec, pay = nse.instant(s, "TradeReceivablesCurrent", e), nse.instant(s, "TradePayablesCurrent", e)
        prev = bs.get(mon(date(e.year - 1, 3, 31)), {})
        cap = lambda d: safe(lambda: d["Equity Capital"] + d["Reserves"] + (d["Borrowings (excl. lease liabilities)"] or 0))  # noqa: E731
        ebit = safe(lambda: years[mon(e)]["Profit before tax"] + years[mon(e)]["Interest"])
        avg_cap = safe(lambda: (cap(b) + cap(prev)) / 2) if prev else cap(b)
        debtor = safe(lambda: rec / sales * 365)
        payable = safe(lambda: pay / years[mon(e)]["Expenses"] * 365)
        ratios[mon(e)] = {"Debtor Days": debtor, "Days Payable": payable, "Cash Conversion Cycle": safe(lambda: debtor - payable),
                          "ROCE %": safe(lambda: ebit / avg_cap)}

    # quarter-end patterns only; NSE also lists ad-hoc filings (e.g. after an allotment) on other dates
    holding = {d: v for d, v in nse.shareholding(symbol).items() if d.month % 3 == 0 and d.day >= 30}
    sh = lambda ends: table({mon(e): {"Promoters": holding[e][0] / 100, "Public (incl. FIIs and DIIs)": holding[e][1] / 100}  # noqa: E731
                             for e in ends if e in holding}, None, lambda label, v: f"{v:.2%}")
    sh_quarters = sorted(holding)[-5:]
    sh_years = [e for e in sorted(holding) if e.month == 3][-5:]

    on = max(d for d in (date.today() - timedelta(days=b) for b in range(10)) if _has_bhav(symbol, d))
    close, prev_close = nse.bhav(symbol, on)
    face = nse.quarter(s, 'FaceValueOfEquityShareCapital', latest_q) or nse.year(s, 'FaceValueOfEquityShareCapital', latest_q)
    face = face or next((v for (start, end), v in s.get('FaceValueOfEquityShareCapital', {}).items()
                         if end == latest_q and v > 0), None)  # some filings report face value in a half-year context only
    last_bs = bs[max(bs, key=lambda m: datetime.strptime(m, "%b %Y"))]
    shares_cr = last_bs["Equity Capital"] / face
    year_ago = on - timedelta(days=365)
    divs = [float(m.group(1)) for d, subj in nse.dividends(symbol) if year_ago < d <= on
            for m in [re.search(r"(?:Rs\.?|Re\.?|₹)\s*([\d.]+)", subj)] if m]
    fy26, fy25 = years["Mar 2026"], years["Mar 2025"]
    eq = lambda m: safe(lambda: bs[m]["Equity Capital"] + bs[m]["Reserves"])  # noqa: E731
    roe = safe(lambda: fy26["Net Profit"] / ((eq("Mar 2026") + eq("Mar 2025")) / 2))
    bars = json.loads((PRICES / f"{symbol}.json").read_text(encoding="utf-8"))
    year_bars = [b for b in bars if b[0] >= bars[-1][0] - 365 * 86400]
    # No compound rate across a loss: a negative ratio has no real n-th root.
    cagr = lambda key, n: safe(lambda: growth(years["Mar 2026"][key], years[mon(date(2026 - n, 3, 31))][key], n))  # noqa: E731
    val_close, _ = nse.bhav(symbol, valuation_day)
    return {
        "source_url": f"https://www.nseindia.com/get-quotes/equity?symbol={quote(symbol)}",
        "company_name": NAMES[symbol],
        "quote_timestamp_text": f"{on:%d %b %Y} close",
        "quote_change_pct": f"{(close / prev_close - 1) * 100:+.2f}%",
        "valuation_close": {"date": valuation_day.isoformat(), "close": val_close, "url": nse.BHAV.format(valuation_day)},
        "ttm_periods": ttm_periods,
        "shares_crore": shares_cr,
        "shares_crore_by_period": {m: b["Equity Capital"] / face for m, b in bs.items() if b["Equity Capital"]},
        "headline_ratios": {
            "Market Cap": f"₹ {close * shares_cr:,.0f} Cr.", "Current Price": f"₹ {close:,.2f}",
            "High / Low": f"₹ {max(b[2] for b in year_bars):,.0f} / {min(b[3] for b in year_bars):,.0f}",
            # market cap ÷ TTM profit: summing quarterly EPS mixes share counts across a bonus issue (eClerx, 2026)
            "Stock P/E": f"{close * shares_cr / ttm['Net Profit']:.1f}" if ttm_periods == 4 and ttm["Net Profit"] and ttm["Net Profit"] > 0 else "-",
            "Book Value": f"₹ {(eq(max(bs, key=lambda m: datetime.strptime(m, '%b %Y')))) / shares_cr:,.0f}",
            "Dividend Yield": f"{sum(divs) / close:.2%}", "ROCE": pct1(ratios["Mar 2026"]["ROCE %"]),
            "ROE": pct1(roe), "Face Value": f"₹ {face:.2f}"},
        "summary_cards": [
            [["Compounded Sales Growth"], ["5 Years:", pct(cagr("Sales", 5))], ["3 Years:", pct(cagr("Sales", 3))],
             ["Last year:", pct(safe(lambda: fy26["Sales"] / fy25["Sales"] - 1))]],
            [["Compounded Profit Growth"], ["5 Years:", pct(cagr("Net Profit", 5))], ["3 Years:", pct(cagr("Net Profit", 3))],
             ["Last year:", pct(safe(lambda: fy26["Net Profit"] / fy25["Net Profit"] - 1))]],
            [["Return on Equity"], ["Last year:", pct(roe)]]],
        "quarter_sources": {mon(e): u for e, u in files.items()},
        "tables": {
            "quarters": [table(q, None, fmt_pnl)],
            "profit-loss": [table(years, None, fmt_pnl)],
            "balance-sheet": [table(bs, None, lambda label, v: num(v))],
            "cash-flow": [table(cf, None, lambda label, v: pct(v) if label.startswith("CFO /") else num(v))],
            "ratios": [table(ratios, None, lambda label, v: pct(v) if label.endswith("%") else num(v))],
            "shareholding": [sh(sh_quarters), sh(sh_years)],
        },
        "documents": documents(symbol),
    }


def _has_bhav(symbol, on):
    try:
        nse.bhav(symbol, on)
        return True
    except Exception:
        return False


def main():
    fixture = json.loads((HERE / "it_services_fy26.json").read_text(encoding="utf-8"))
    valuation_day = date.fromisoformat(fixture["price_date"])
    out = {"captured_at_ist": datetime.now(timezone(timedelta(hours=5, minutes=30))).isoformat(timespec="seconds"),
           "source": "NSE: exchange-filed consolidated XBRL results, bhavcopy closes, shareholding patterns, "
                     "corporate actions and filings; 52-week range from NSE bhavcopy daily prices",
           "companies": {s: capture(s, valuation_day) for s in NAMES}}
    OUT.write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"Wrote {OUT}: " + "; ".join(f"{s} {c['headline_ratios']['Current Price']} P/E {c['headline_ratios']['Stock P/E']}"
                                       for s, c in out["companies"].items()))


if __name__ == "__main__":
    main()
