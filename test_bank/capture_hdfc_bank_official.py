"""Capture HDFC Bank's exchange-filed figures for the pilot's reconciliation and valuation: NSE XBRL results
(standalone), the official NSE close (bhavcopy) and shares from the filed paid-up capital.

Replaces the Screener snapshot as the independent reference. Run from the repo root:
python3 test_bank/capture_hdfc_bank_official.py
"""

import json
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent / "ecc" / "data_export"))
import nse  # noqa: E402

SYMBOL = "HDFCBANK"
OUT = HERE / "hdfc_bank_official.json"
AR22 = "https://nsearchives.nseindia.com/annual_reports/AR_20085_HDFCBANK_2021_2022_21062022163130_06212022170003.zip"
AR24 = "https://www.hdfc.bank.in/content/dam/hdfcbankpws/in/en/pdf/annual-reports/2023-24/integrated-annual-report-2023-24.pdf"
# Balance sheets were not part of bank XBRL results before FY24, so FY22 and FY23 come from audited standalone balance
# sheets in the annual reports (₹ '000 converted to crore): FY22 from the FY22 report (PDF p.234), FY23 from the FY23
# comparative column of the FY24 report (PDF p.286). FY23 reserves include ₹1,067.02 cr of employee stock options
# outstanding, which the bank reports as part of net worth.
AR_BALANCE = {
    "2022-03-31": {"Deposits": 1559217.44, "Borrowings": 184817.21, "Total assets": 2068535.05,
                   "Capital": 554.55, "Reserves": 239538.38},
    "2023-03-31": {"Deposits": 1883394.65, "Borrowings": 206765.57, "Total assets": 2466081.47,
                   "Capital": 557.97, "Reserves": 278574.01 + 1067.02},
}
PNL = [("Interest earned", "InterestEarned"), ("Interest expended", "InterestExpended"), ("Net profit", "ProfitLossForThePeriod")]
BS = [("Deposits", "Deposits"), ("Borrowings", "Borrowings"), ("Total assets", "Assets"), ("Capital", "Capital"),
      ("Reserves", "ReservesAndSurplus")]


def beta(weeks=104, symbol=SYMBOL):
    """Regression beta of weekly returns against the NIFTY 50, both from NSE's own files. Needs the adjusted price
    history from ecc/data_export/fetch_prices.py (so bonus issues don't show up as crashes)."""
    bars = json.loads((HERE.parent / "ecc" / "web" / "data" / "prices" / f"{symbol}.json").read_text(encoding="utf-8"))
    week_end = {}
    for b in bars:  # last trading day of each ISO week
        d = datetime.fromtimestamp(b[0], timezone.utc).date()
        week_end[d.isocalendar()[:2]] = (d, b[4])
    ends = sorted(week_end.values())[-(weeks + 1):]
    stock = [c for _, c in ends]
    index = [nse.index_close("Nifty 50", d) for d, _ in ends]
    rs = [b / a - 1 for a, b in zip(stock, stock[1:])]
    rm = [b / a - 1 for a, b in zip(index, index[1:])]
    ms, mm = sum(rs) / len(rs), sum(rm) / len(rm)
    value = sum((s - ms) * (m - mm) for s, m in zip(rs, rm)) / sum((m - mm) ** 2 for m in rm)
    return {"value": round(value, 4), "method": f"regression vs NIFTY 50, {len(rs)} weekly returns", "date": ends[-1][0].isoformat(),
            "source": "NSE bhavcopy (bonus-adjusted) and NSE index closing values"}


def latest_close():
    for back in range(10):  # weekends and holidays have no bhavcopy
        on = date.today() - timedelta(days=back)
        try:
            return on, nse.close(SYMBOL, on)
        except Exception:
            continue
    raise RuntimeError("no NSE bhavcopy in the last 10 days")


def main():
    s, files = nse.series(SYMBOL, consolidated=False), nse.filings(SYMBOL, consolidated=False)
    years = [date(y, 3, 31) for y in range(2021, 2027)]
    quarters = [e for e in files if e >= date(2024, 12, 31)]
    halves = [e for e in files if e >= date(2024, 3, 31) and e.month in (3, 9)]
    iso = lambda d: d.isoformat()  # noqa: E731
    tables = {
        "profit-loss": {n: {iso(e): nse.year(s, t, e) for e in years} for n, t in PNL},
        "quarters": {n: {iso(e): nse.quarter(s, t, e) for e in quarters} for n, t in PNL}
        | {n: {iso(e): (v * 100 if (v := nse.quarter(s, t, e)) is not None else None) for e in quarters}
           for n, t in (("Gross NPA %", "PercentageOfGrossNpa"), ("Net NPA %", "PercentageOfNpa"))},
        "balance-sheet": {n: {iso(e): nse.instant(s, t, e) for e in halves} | {d: v[n] for d, v in AR_BALANCE.items()}
                          for n, t in BS},
    }
    last = max(files)
    face = nse.quarter(s, "FaceValueOfEquityShareCapital", last)
    on, close = latest_close()
    out = {
        "captured_at_ist": datetime.now(timezone(timedelta(hours=5, minutes=30))).isoformat(timespec="seconds"),
        "source": "NSE: exchange-filed XBRL financial results (standalone), NSE bhavcopy close; FY22 and FY24 annual reports",
        "price": {"close": close, "date": iso(on), "source": f"NSE bhavcopy, {on:%d %b %Y}"},
        "shares_crore": tables["balance-sheet"]["Capital"][iso(last)] / face,
        "shares_source": f"Paid-up capital ₹{tables['balance-sheet']['Capital'][iso(last)]:,.2f} cr / face value ₹{face:g}, "
                         f"NSE XBRL results {last:%d %b %Y}",
        "beta": beta(),
        "tables": tables,
        "filings": {iso(e): u for e, u in files.items() if e >= date(2021, 3, 31)} | {"AR22": AR22, "AR24": AR24},
    }
    assert out["price"]["close"] > 0 and all(v is not None for v in tables["profit-loss"]["Interest earned"].values())
    OUT.write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"Wrote {OUT}: close ₹{close:,.2f} on {on}; {len(files)} XBRL filings; shares {out['shares_crore']:,.2f} cr")


if __name__ == "__main__":
    main()
