"""Analysis sections for the bank research views, built from NSE filings, each bank's latest NSE-filed deck and the
NSE daily price file.

Run from repo root: python3 ecc/data_export/bank_view.py [SYMBOL ...]
Writes ecc/content/banks/generated/{SYMBOL}.md. export_research.py merges them with the hand-written research in
ecc/content/banks/{SYMBOL}.md. Deck figures are typed into ecc/content/banks/data/{SYMBOL}.json with page numbers, and
every one that overlaps an NSE XBRL figure is reconciled. Ratios, the forecast, the valuation and the stress cases reuse
test_bank/bank_core.py and the scenario definitions of the HDFC Bank view, so all bank pages use one model.
"""

import csv
import json
import re
import sys
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(HERE), str(ROOT / "test"), str(ROOT / "test_bank")]
import nse  # noqa: E402
import capture_it_services_official as cap  # noqa: E402
from bank_core import apply_scenario, forecast, implied_terminal_roe, ratios, roll_forward, value  # noqa: E402
from capture_hdfc_bank_official import beta  # noqa: E402
from build_hdfc_bank_view import research_lines  # noqa: E402

CONTENT = HERE.parent / "content" / "banks"
OUT = CONTENT / "generated"
HDFC = json.loads((ROOT / "test_bank" / "hdfc_bank.json").read_text(encoding="utf-8"))
VI = HDFC["valuation_inputs"]  # same risk-free rate, equity risk premium and terminal growth as the HDFC Bank view
SCENARIOS = HDFC["forecast"]["scenarios"]
YEARS = ["FY27", "FY28", "FY29"]
AT1_MAX = 0.05  # an XBRL "AT1" above 5% of risk-weighted assets is a mis-filed Tier 1 or CET1 figure, not AT1
# Peer groups follow NSE's basic industries (public sector bank, private sector bank, other bank) split by size and model.
GROUPS = {
    "Large private banks": ["HDFCBANK", "ICICIBANK", "KOTAKBANK", "AXISBANK"],
    "Mid-size private banks": ["INDUSINDBK", "IDFCFIRSTB", "YESBANK", "FEDERALBNK", "RBLBANK", "BANDHANBNK"],
    "Regional private banks": ["CUB", "KARURVYSYA", "J&KBANK"],
    "Large public sector banks": ["SBIN", "BANKBARODA", "PNB", "CANBK", "UNIONBANK"],
    "Mid-size public sector banks": ["BANKINDIA", "INDIANB", "CENTRALBK", "IOB", "UCOBANK", "MAHABANK", "IDBI"],
    "Small finance banks": ["AUBANK", "EQUITASBNK", "UJJIVANSFB", "JSFB"],
}
NAMES = {"EQUITASBNK": "Equitas Small Finance Bank", "UJJIVANSFB": "Ujjivan Small Finance Bank", "JSFB": "Jana Small Finance Bank"}
PEER_ONLY = set(NAMES)  # in a peer screen, but no page built here; HDFC Bank's page takes only the tabs its own view lacks
PNL = [("Interest earned", "InterestEarned"), ("Interest expended", "InterestExpended"), ("Other income", "OtherIncome"),
       ("Operating expenses", "OperatingExpenses"), ("Operating profit before provisions", "OperatingProfitBeforeProvisionAndContingencies"),
       ("Provisions and contingencies", "ProvisionsOtherThanTaxAndContingencies"), ("Exceptional items", "ExceptionalItems"),
       ("Profit before tax", "ProfitLossFromOrdinaryActivitiesBeforeTax"), ("Tax", "TaxExpense"), ("Net profit", "ProfitLossForThePeriod")]
BS = [("Deposits", "Deposits"), ("Borrowings", "Borrowings"), ("Advances (net)", "Advances"), ("Investments", "Investments"),
      ("Total assets", "Assets"), ("Capital", "Capital"), ("Reserves", "ReservesAndSurplus")]
RATIO_ROWS = [  # (label, key, what it means)
    ("Deposit growth", "deposit_growth", "How fast customer deposits grew. Deposits are what a bank lends out."),
    ("Loan growth", "loan_growth", "How fast the loan book grew. Fast growth lifts profit but can bring bad loans later."),
    ("Credit-deposit ratio", "credit_deposit_ratio", "Loans as a share of deposits. Near 100% means little room to lend more without new deposits."),
    ("Cost of funds (interest expended ÷ average deposits and borrowings)", "cost_of_funds", "Average interest the bank pays for its money. Lower is better."),
    ("NIM (net interest income ÷ average total assets)", "nim", "What the bank earns on loans minus what it pays on deposits, per ₹100 of assets."),
    ("Cost-to-income", "cost_to_income", "Operating costs as a share of income. Lower means a more efficient bank."),
    ("Credit cost (provisions ÷ average net advances)", "credit_cost", "Money set aside for bad loans and other risks as a share of loans."),
    ("Provision coverage (1 − net NPA ÷ gross NPA)", "pcr", "Share of bad loans already covered by provisions. Higher is a bigger cushion."),
    ("ROA", "roa", "Profit per ₹100 of assets. Above 1% is generally good for an Indian bank."),
    ("ROE", "roe", "Profit per ₹100 of shareholders' money."),
]


def n(x, places=0):
    return "–" if x is None else f"{x:,.{places}f}"


def pct(x, places=2):
    return "–" if x is None else f"{x:.{places}%}"


def md(rows):
    return "\n".join([f"| {' | '.join(map(str, rows[0]))} |", "|---" * len(rows[0]) + "|",
                      *[f"| {' | '.join(map(str, r))} |" for r in rows[1:]]])


def label(end):
    """2026-09-30 -> Q2 FY27; 2026-03-31 -> Q4 FY26."""
    fy = end.year + (end.month > 3)
    return f"Q{(end.month - 4) % 12 // 3 + 1} FY{fy % 100}"


def total(*xs):
    return None if any(x is None for x in xs) else sum(xs)


def decimals(x):
    """Places a deck figure was printed to (1.2 -> 1), so a reconciliation allows for its rounding."""
    s = repr(float(x))
    return 0 if s.endswith(".0") else len(s.split(".")[1])


def status(a, b, tol):
    return "PASS" if abs(a - b) <= tol else "OPEN"


def per_share(subject):
    m = re.search(r"(?:Rs\.?|Re\.?|₹)\s*([\d.]+)", subject)
    return float(m.group(1).rstrip(".")) if m else 0.0


def basis(d, key):
    """' (gross slippages, % of advances)' when the deck states a basis for `key`, else ''."""
    b = d.get(key.replace("_pct", "_basis"))
    return f" ({b})" if b else ""


class Bank:
    """One bank's NSE filings, price and deck figures."""

    def __init__(self, symbol, registry, day):
        self.symbol, self.day = symbol, day
        self.name = registry[symbol]["name"] if symbol in registry else NAMES[symbol]
        self.psu = registry.get(symbol, {}).get("subtype") == "PSU_BANK"
        path = CONTENT / "data" / f"{symbol}.json"
        self.deck = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        # FY22 annual onwards. Some 2022–23 NSE XBRL files never finish downloading; those periods show as "–" and are named on the page.
        s, self.missing = {}, []
        for end, url in nse.filings(symbol, False).items():
            if end < date(2022, 3, 31) or (end < date(2024, 9, 30) and end.month != 3):  # year ends, then the quarters shown
                continue
            try:
                for tag, vals in nse.facts(url, end).items():
                    s.setdefault(tag, {}).update(vals)
            except OSError:
                self.missing.append(end)
        self.s = s
        for iso in self.deck.get("xbrl_quarter_is_half_year", []):
            # The bank filed half-year figures in the quarter column; the quarter is the half-year less the previous quarter.
            e = date.fromisoformat(iso)
            for _, tag in PNL:
                key, prev = (date(e.year, e.month - 2, 1), e), nse.quarter(s, tag, date(e.year, e.month - 3, 30))
                if key in s.get(tag, {}) and prev is not None:
                    s[tag][key] -= prev
        ends = sorted({b for (a, b) in s.get("InterestEarned", {}) if a and 80 < (b - a).days < 100})
        self.quarters, self.last = ends[-8:], ends[-1]
        self.years = [date(y, 3, 31) for y in range(2022, 2027)]
        self.q = {e: self.pnl(lambda t, x: nse.quarter(s, t, x), e) for e in self.quarters}
        self.y = {e: self.pnl(lambda t, x: nse.year(s, t, x), e) for e in self.years}
        self.bs_ends = sorted(e for (a, e) in s.get("Assets", {}) if a is None and e >= date(2024, 3, 31))
        self.close = nse.close(symbol, day)
        # Latest face value; skip mis-filed ones (Kotak's Sep 2026 filing puts paid-up capital, ₹994.79 crore, in this field).
        self.face = next(v for e in reversed(ends) if (v := nse.quarter(s, "FaceValueOfEquityShareCapital", e)) and v <= 100)
        self.shares = nse.quarter(s, "PaidUpValueOfEquityShareCapital", self.last) / self.face
        self.ttm_pat = sum(self.q[e]["Net profit"] for e in self.quarters[-4:])
        self.equity_last = self.equity(self.bs_ends[-1])

    def pnl(self, get, e):
        row = {name: get(tag, e) for name, tag in PNL}
        row["Net interest income"] = total(row["Interest earned"], -row["Interest expended"]) if row["Interest expended"] is not None else None
        for name, tag in [("Gross NPA", "GrossNonPerformingAssets"), ("Net NPA", "NonPerformingAssets"), ("Gross NPA %", "PercentageOfGrossNpa"),
                          ("Net NPA %", "PercentageOfNpa"), ("CET1 ratio", "CET1Ratio"), ("AT1 ratio", "AdditionalTier1Ratio"),
                          ("ROA (reported, not annualised)", "ReturnOnAssets"), ("Government holding", "PercentageOfShareHeldByGovernmentOfIndia")]:
            row[name] = get(tag, e)
        return row

    def instant(self, tag, e):
        return nse.instant(self.s, tag, e)

    def equity(self, e):
        return total(self.instant("Capital", e), self.instant("ReservesAndSurplus", e))

    def model_row(self, period, e, flows):
        """A bank_core period row: balances at `e` and flows (a year, or a half-year)."""
        return {"period": period, "end": e.isoformat(), "deposits": self.instant("Deposits", e), "borrowings": self.instant("Borrowings", e),
                "net_advances": self.instant("Advances", e), "total_assets": self.instant("Assets", e), "equity": self.equity(e),
                "interest_expense": flows["Interest expended"], "nii": flows["Net interest income"], "other_income": flows["Other income"],
                "opex": flows["Operating expenses"], "provisions": flows["Provisions and contingencies"], "pat": flows["Net profit"],
                "gnpa_cr": flows["Gross NPA"], "nnpa_cr": flows["Net NPA"]}


def half_year(bank):
    """H1 FY27 flows (Q1 + Q2) and September NPAs, when NSE has the September 2026 filing."""
    qs = [date(2026, 6, 30), date(2026, 9, 30)]
    if not all(e in bank.q for e in qs) or qs[1] not in bank.bs_ends:
        return None
    flows = {k: total(*(bank.q[e][k] for e in qs)) for k in ("Interest expended", "Net interest income", "Other income", "Operating expenses",
                                                             "Provisions and contingencies", "Net profit")}
    return flows | {"Gross NPA": bank.q[qs[1]]["Gross NPA"], "Net NPA": bank.q[qs[1]]["Net NPA"]}


def annual_rows(bank):
    """bank_core rows and ratios for the years with an XBRL balance sheet (bank balance sheets entered XBRL in FY24)."""
    rows = [bank.model_row(f"FY{e.year % 100}", e, bank.y[e]) for e in bank.years if e in bank.bs_ends]
    return rows, ratios(rows, None, 1)


def model(bank):
    """Ratios, forecast, DDM and residual-income valuation, the five cases and the market-implied ROE."""
    mar = date(2026, 3, 31)
    rows, annual = annual_rows(bank)
    h1 = half_year(bank)
    h1r = ratios([bank.model_row("H1 FY27", date(2026, 9, 30), h1)], rows[-1], 2)[0] if h1 else None
    fy26, r26, f26 = rows[-1], annual[-1], bank.y[mar]
    final_ps = sum(per_share(subj) for d, subj in nse.dividends(bank.symbol) if date(2026, 4, 1) <= d <= date(2026, 9, 30))
    paid = nse.year(bank.s, "DividendsPaidClassifiedAsFinancingActivities", mar) or 0
    payout = min(max(paid / bank.y[date(2025, 3, 31)]["Net profit"], 0.10), 0.40)
    tax = min(max(f26["Tax"] / f26["Profit before tax"], 0.20), 0.30)
    g1 = min(max(r26["loan_growth"], 0.08), 0.20)
    # Credit cost: the FY24–FY26 average, but never below 0.5%; those were benign years for Indian bank credit.
    cc = max(sum(r["credit_cost"] for r in annual) / len(annual), 0.005)
    base = {"loan_growth": [g1 + (0.12 - g1) * t / 2 for t in range(3)], "nim": [r26["nim"]] * 3,
            "other_income_to_assets": [fy26["other_income"] / ((rows[-2]["total_assets"] + fy26["total_assets"]) / 2)] * 3,
            "cost_to_income": [r26["cost_to_income"]] * 3, "credit_cost": [cc] * 3, "tax_rate": [tax] * 3, "payout": [payout] * 3}
    at1 = bank.q[mar]["AT1 ratio"] or 0
    tier1 = bank.q[mar]["CET1 ratio"] + (at1 if at1 < AT1_MAX else 0)
    b = beta(symbol=bank.symbol)
    ke = VI["risk_free_rate"] + b["value"] * VI["equity_risk_premium"]
    # Analyst terminal-return assumption seeded from FY24–FY26 accounting ROE; the clamp is not a calibrated forecast.
    avg_roe = sum(r["roe"] for r in annual) / len(annual)
    roe_t = min(max(avg_roe, 0.10), 0.16)
    book0 = fy26["equity"] - final_ps * bank.shares
    start = {"net_advances": fy26["net_advances"], "total_assets": fy26["total_assets"], "equity": book0, "tier1": tier1}
    cases = {}
    for name, spec in [("Base", {})] + list(SCENARIOS.items()):
        a = apply_scenario(base, spec)
        k, rt = ke + spec.get("ke_add", 0), roe_t + spec.get("terminal_roe_add", 0)
        f = forecast(start, a, YEARS)
        v = value(f, book0, bank.shares, k, VI["terminal_growth"], rt)
        cases[name] = {"spec": spec, "rows": f, "v": v, "today": roll_forward(v["residual_income"], k, mar.isoformat(), bank.day.isoformat())}
    price0 = bank.close / (1 + ke) ** ((bank.day - mar).days / 365)
    implied = implied_terminal_roe(cases["Base"]["rows"], book0, bank.shares, ke, VI["terminal_growth"], price0)
    return {"annual": annual, "h1": h1r, "base": base, "beta": b, "ke": ke, "avg_roe": avg_roe, "roe_t": roe_t,
            "final_ps": final_ps, "book0": book0, "cases": cases, "implied": implied}


def checks(bank):
    """Deck figures against NSE XBRL, the deck's own arithmetic, and XBRL identities. EXPLAINED rows carry the reason."""
    d, out = bank.deck, []
    end = date.fromisoformat(d["end"]) if d.get("end") else None
    xq = bank.q.get(end) if end else None
    rnd = d.get("rounding", 2)  # ₹ crore a deck figure may be off by through its own rounding

    def add(name, src, a, b, tol, unit=n):
        st = status(a, b, tol)
        if st == "OPEN" and name in d.get("explained", {}):
            name, st = f"{name}. {d['explained'][name]}", "EXPLAINED"
        out.append([name, src, unit(a), unit(b), st])

    def ratio_tol(x):
        return 0.5 * 10 ** -(decimals(x) + 2) + 1e-9

    if xq:
        for key, col in [("gnpa", "Gross NPA"), ("nnpa", "Net NPA"), ("pat", "Net profit")]:
            if key in d and xq[col] is not None:
                add(f"{col}, {d['period']} (₹ crore)", "Deck vs NSE XBRL", d[key], xq[col], max(abs(xq[col]) * 0.01, rnd))
        for key, col in [("gnpa_pct", "Gross NPA %"), ("nnpa_pct", "Net NPA %"), ("cet1_pct", "CET1 ratio")]:
            if key in d and xq[col] is not None:
                add(f"{col}, {d['period']}", "Deck vs NSE XBRL", d[key] / 100, xq[col], ratio_tol(d[key]), lambda v: f"{v:.2%}")
        if "tier1_pct" in d and xq["CET1 ratio"] is not None:
            if (xq["AT1 ratio"] or 0) >= AT1_MAX:  # a Tier 1 ratio filed in the AT1 field
                add(f"Tier 1 ratio, {d['period']}, vs the XBRL AT1 field (the bank files its Tier 1 ratio there)", "Deck vs NSE XBRL",
                    d["tier1_pct"] / 100, xq["AT1 ratio"], ratio_tol(d["tier1_pct"]), lambda v: f"{v:.2%}")
            else:
                add(f"Tier 1 ratio, {d['period']} (CET1 + AT1 in XBRL)", "Deck vs NSE XBRL", d["tier1_pct"] / 100,
                    xq["CET1 ratio"] + (xq["AT1 ratio"] or 0), ratio_tol(d["tier1_pct"]), lambda v: f"{v:.2%}")
    if end and "deposits" in d and bank.instant("Deposits", end) is not None:
        x = bank.instant("Deposits", end)
        add(f"Deposits, {d['period']} (₹ crore)", "Deck vs NSE XBRL", d["deposits"], x, max(x * 0.01, rnd))
    m = d.get("npa_movement")
    flows = lambda mv: mv["slippages"] - mv["recoveries_upgrades"] - mv["writeoffs"] - mv.get("sold", 0)  # noqa: E731
    if m and "opening" in m:
        add(f"NPA roll-forward adds up, {d['period']} (₹ crore)", "Deck arithmetic", m["opening"] + flows(m), m["closing"], max(m["closing"] * 0.005, rnd))
    if m and xq and xq["Gross NPA"] is not None:
        prev = [e for e in bank.quarters if e < end]
        if "closing" in m:
            add(f"Roll-forward closing vs XBRL gross NPA, {d['period']} (₹ crore)", "Deck vs NSE XBRL", m["closing"], xq["Gross NPA"], max(xq["Gross NPA"] * 0.01, rnd))
        elif prev and bank.q[prev[-1]]["Gross NPA"] is not None:
            add(f"Deck NPA flows close the XBRL gross NPA, {d['period']} (₹ crore)", "Deck flows vs NSE XBRL",
                bank.q[prev[-1]]["Gross NPA"] + flows(m), xq["Gross NPA"], max(xq["Gross NPA"] * 0.01, rnd))
    mix = d.get("loan_mix")
    if mix and "total" in mix:
        add("Loan mix segments add up to the total (₹ crore)", "Deck arithmetic", sum(v for _, v in mix["segments"]), mix["total"], max(mix["total"] * 0.001, rnd))
    casa = d.get("casa") or total(d.get("ca"), d.get("sa"))
    if casa and "deposits" in d and "casa_pct" in d and not d.get("casa_basis"):
        add("CASA ÷ deposits matches the reported CASA ratio", "Deck arithmetic", casa / d["deposits"], d["casa_pct"] / 100,
            ratio_tol(d["casa_pct"]) + 0.0005, lambda v: f"{v:.2%}")
    fy = bank.y[date(2026, 3, 31)]
    add("FY26: net interest income + other income − opex = operating profit", "NSE XBRL identity",
        fy["Net interest income"] + fy["Other income"] - fy["Operating expenses"], fy["Operating profit before provisions"], 2)
    exc = fy["Exceptional items"] or 0
    pre = fy["Operating profit before provisions"] - fy["Provisions and contingencies"]
    # Banks file a one-off gain either as a negative exceptional item (deducted) or a positive one (added); the label says which.
    gain = exc and abs(pre - exc - fy["Profit before tax"]) > 2 and abs(pre + exc - fy["Profit before tax"]) <= 2
    add("FY26: operating profit − provisions " + (f"+ exceptional gain of ₹{exc:,.0f} crore" if gain else "− exceptional items") + " = profit before tax",
        "NSE XBRL identity", pre + exc if gain else pre - exc, fy["Profit before tax"], 2)
    add("FY26: profit before tax − tax = net profit", "NSE XBRL identity", fy["Profit before tax"] - fy["Tax"], fy["Net profit"], 2)
    fq = [e for e in bank.quarters if date(2025, 6, 30) <= e <= date(2026, 3, 31)]
    if len(fq) == 4:
        for k in ("Interest earned", "Net profit"):
            add(f"FY26: four quarters of {k.lower()} add up to the year", "NSE XBRL", sum(bank.q[e][k] for e in fq), fy[k], max(abs(fy[k]) * 0.01, 2))
    e = bank.bs_ends[-1]
    add(f"Balance sheet balances, {e:%b %Y}", "NSE XBRL", bank.instant("Assets", e), bank.instant("CapitalAndLiabilities", e), 2)
    return out


def cet1(bank):
    """Latest CET1: the deck's figure for the same quarter, else the XBRL field (banks' XBRL capital fields are sometimes mis-filed)."""
    x, d = bank.q[bank.last], bank.deck
    if d.get("end") == bank.last.isoformat() and ("cet1_pct" in d or "tier1_pct" in d):
        return f"{d['cet1_pct']:g}%" if "cet1_pct" in d else f"{d['tier1_pct']:g}% (Tier 1)"
    return pct(x["CET1 ratio"])


def peer_row(bank, m):
    a, x = (m["annual"][-1] if m else None), bank.q[bank.last]
    book = bank.equity_last / bank.shares
    return [bank.name, f"{bank.close:,.2f}", n(bank.close * bank.shares), f"{bank.close * bank.shares / bank.ttm_pat:.1f}", f"{bank.close / book:.2f}",
            pct(a["roa"]) if a else "–", pct(a["roe"], 1) if a else "–", pct(x["Gross NPA %"]), pct(x["Net NPA %"]), cet1(bank),
            f"{bank.deck['casa_pct']:g}%" if "casa_pct" in bank.deck else "–", pct(a["nim"]) if a else "–", label(bank.last)]


def profile(bank):
    x = bank.q[bank.last]
    book = bank.equity_last / bank.shares
    divs = [per_share(subj) for dd, subj in nse.dividends(bank.symbol) if bank.day - timedelta(days=365) < dd <= bank.day]
    bars = json.loads((HERE.parent / "web" / "data" / "prices" / f"{bank.symbol}.json").read_text(encoding="utf-8"))
    year = [b for b in bars if b[0] >= bars[-1][0] - 365 * 86400]
    holding = nse.shareholding(bank.symbol)
    # Private banks also fill the XBRL "Government of India" field (ICICI 0.22%), so it is shown only for public sector banks.
    owner = (["Government of India holding", pct(x["Government holding"]), "Share of the bank owned by the central government (latest NSE results filing)"]
             if bank.psu else
             [bank.deck.get("promoter_label", "Promoter holding"), pct(holding[max(holding)][0] / 100),
              f"Share held by the promoter group (NSE shareholding filing, {max(holding):%b %Y})"]
             if holding and holding[max(holding)][0] else ["Promoter holding", "none", "The bank has no promoter group in its NSE shareholding filing"])
    return ["## Profile and quote",
            f"Price is the official NSE close on {bank.day:%d %b %Y}. Figures are standalone (the bank alone, without its subsidiaries), from its NSE "
            f"filings; the latest quarter in NSE's XBRL results is {label(bank.last)}.", "",
            md([["Measure", "Value", "What it means"],
                ["Price", f"₹{bank.close:,.2f}", f"NSE close, {bank.day:%d %b %Y}"],
                ["Market cap", f"₹{bank.close * bank.shares:,.0f} crore", "Price × shares outstanding"],
                ["52-week high / low", f"₹{max(b[2] for b in year):,.2f} / ₹{min(b[3] for b in year):,.2f}", "Highest and lowest prices in the last year"],
                ["P/E", f"{bank.close * bank.shares / bank.ttm_pat:.1f}", "Market cap ÷ net profit of the last four quarters"],
                ["Book value per share", f"₹{book:,.2f}", f"Capital plus reserves ÷ shares, {bank.bs_ends[-1]:%b %Y}"],
                ["P/B", f"{bank.close / book:.2f}", "Price ÷ book value per share: the usual yardstick for banks"],
                ["Dividend yield", pct(sum(divs) / bank.close), "Dividends with an ex-date in the last 12 months ÷ price"],
                owner,
                ["Shares outstanding", f"{bank.shares:,.2f} crore", f"Paid-up capital ÷ face value of ₹{bank.face:g}"]])]


def deck_sections(bank):
    """Deposits and funding, Loan mix, Asset quality, Capital and Subsidiaries: deck figures plus the XBRL history."""
    d, out, q8 = bank.deck, [], bank.quarters
    src = lambda key: f"deck page {d['pages'][key]}" if key in d.get("pages", {}) else "company filing"  # noqa: E731
    rows = [["Measure", "Value", "What it means"]]
    casa = d.get("casa") or total(d.get("ca"), d.get("sa"))
    if "deposits" in d:
        rows.append(["Deposits", f"₹{d['deposits']:,.0f} crore", "Money customers keep with the bank: its main source of funds"])
    if casa:
        rows.append(["CASA deposits", f"₹{casa:,.0f} crore", "Current and savings account balances, which pay little or no interest"])
    if "casa_pct" in d:
        rows.append(["CASA ratio", f"{d['casa_pct']:g}%", "CASA as a share of deposits" + basis(d, "casa_pct") + ". Higher means cheaper funding"])
    for key, name, why in [("cost_of_funds_pct", "Cost of funds", "Average interest paid on deposits and borrowings"),
                           ("cost_of_deposits_pct", "Cost of deposits", "Average interest paid on deposits"),
                           ("cd_ratio_pct", "Credit-deposit ratio (reported)", "Loans as a share of deposits"),
                           ("lcr_pct", "Liquidity coverage ratio", "Liquid assets ÷ cash that could leave in 30 days of stress; RBI's minimum is 100%")]:
        if key in d:
            rows.append([name, f"{d[key]:g}%", why])
    out += ["## Deposits and funding"]
    if len(rows) > 1:
        out += [f"{d['period']}, from {src('deposits')} of the filing listed under Sources.", "", md(rows), ""]
    e = bank.bs_ends
    out += ["### Deposits, borrowings and loans over time (NSE XBRL, ₹ crore)",
            md([["₹ crore", *[f"{x:%b %Y}" for x in e]], ["Deposits", *[n(bank.instant("Deposits", x)) for x in e]],
                ["Borrowings", *[n(bank.instant("Borrowings", x)) for x in e]], ["Advances (net)", *[n(bank.instant("Advances", x)) for x in e]],
                ["Credit-deposit ratio", *[pct(bank.instant("Advances", x) / bank.instant("Deposits", x), 1) for x in e]]])]
    mix = d.get("loan_mix")
    if mix:
        tot = mix.get("total") or sum(v for _, v in mix["segments"])
        out += ["## Loan mix", f"{mix['basis']}, {d['period']} ({src('loan_mix')}). A bank's risk sits in whom it lends to: home and gold loans rarely "
                "default; unsecured and microfinance loans default more often but pay higher interest.", "",
                md([["Segment", "₹ crore", "Share"], *[[s, n(v), pct(v / tot, 1)] for s, v in mix["segments"]], ["Total", n(tot), "100.0%"]])]
    aq = ["## Asset quality", "### Bad loans, last eight quarters (NSE XBRL)",
          md([["Quarter", "Gross NPA (₹ crore)", "Gross NPA %", "Net NPA (₹ crore)", "Net NPA %", "Provision coverage"],
              *[[label(x), n(bank.q[x]["Gross NPA"]), pct(bank.q[x]["Gross NPA %"]), n(bank.q[x]["Net NPA"]), pct(bank.q[x]["Net NPA %"]),
                 pct(1 - bank.q[x]["Net NPA"] / bank.q[x]["Gross NPA"], 1) if bank.q[x]["Gross NPA"] and bank.q[x]["Net NPA"] is not None else "–"]
                for x in q8]]), "",
          "Provision coverage here is 1 − net NPA ÷ gross NPA, without technical write-offs; banks' headline coverage usually includes them and is higher."]
    mv = d.get("npa_movement")
    if mv:
        items = [("Opening gross NPA", mv.get("opening")), ("Slippages (new bad loans)", mv["slippages"]), ("Recoveries and upgrades", mv["recoveries_upgrades"]),
                 ("Write-offs", mv["writeoffs"]), ("Sold to asset reconstruction companies", mv.get("sold")), ("Closing gross NPA", mv.get("closing"))]
        aq += ["", f"### How bad loans moved in {d['period']} (₹ crore, {src('asset_quality')})", md([["Item", "₹ crore"], *[[k, n(v)] for k, v in items if v is not None]])]
        aq += ["", mv["note"]] if mv.get("note") else []
    hist = d.get("npa_history")
    if hist:
        aq += ["", f"### Bad-loan roll-forward by year (₹ crore, {src('asset_quality')})",
               md([["₹ crore", *hist["columns"]], ["Opening gross NPA", *map(n, hist["opening"])], ["Slippages", *map(n, hist["slippages"])],
                   ["Recoveries and upgrades", *map(n, hist["recoveries_upgrades"])], ["Write-offs", *map(n, hist["writeoffs"])],
                   ["Closing gross NPA", *map(n, hist["closing"])], ["Gross NPA %", *[f"{v:.2f}%" for v in hist["gnpa_pct"]]],
                   ["Net NPA %", *[f"{v:.2f}%" for v in hist["nnpa_pct"]]]])]
    rep = [[name, f"{d[k]:g}%" + basis(d, k), why] for k, name, why in [
        ("slippage_ratio_pct", "Slippage ratio", "Share of good loans that turned bad, annualised unless noted"),
        ("credit_cost_pct", "Credit cost", "Provisions for bad loans as a share of loans, annualised unless noted"),
        ("pcr_pct", "Provision coverage (excluding technical write-offs)", "Provisions held against bad loans still on the books"),
        ("pcr_incl_two_pct", "Provision coverage (including technical write-offs)", "Also counts loans written off but still being pursued")] if k in d]
    if d.get("recovery_written_off"):
        rep.append(["Recovered from loans written off earlier", f"₹{d['recovery_written_off']:,} crore",
                    "Cash collected on old bad loans; it is booked as other income, not in the NPA roll-forward"])
    if rep:
        aq += ["", f"### As reported by the bank, {d['period']}", md([["Measure", "Value", "What it means"], *rep])]
    out += aq
    caps = [[name, f"{d[k]:g}%", why] for k, name, why in [
        ("cet1_pct", "CET1 ratio", "Common equity ÷ risk-weighted assets. RBI minimum 8% including the conservation buffer"),
        ("tier1_pct", "Tier 1 ratio", "CET1 plus perpetual (AT1) bonds. RBI minimum 9.5% including the buffer"),
        ("car_pct", "Total capital ratio (CRAR)", "Tier 1 plus Tier 2 bonds. RBI minimum 11.5% including the buffer")] if k in d]
    out += ["## Capital", "Capital is the bank's own money, which absorbs losses before depositors are hurt. The minimums are RBI's Basel III "
            "requirements including the 2.5% capital conservation buffer; banks RBI names as systemically important must hold a little more.", ""]
    out += [f"### As reported, {d['period']} ({src('capital')})", md([["Measure", "Value", "What it means"], *caps]), ""] if caps else [
        f"### As filed with NSE, {label(bank.last)}", md([["Measure", "Value", "What it means"], ["CET1 ratio", pct(bank.q[bank.last]["CET1 ratio"]),
                                                          "Common equity ÷ risk-weighted assets. RBI minimum 8% including the conservation buffer"]]), ""]
    sub = d.get("subsidiaries")
    if sub:
        out += ["## Subsidiaries", f"From the bank's deck ({src('subsidiaries')}), {sub['unit']}. The standalone figures on this page exclude these "
                "companies; their value comes on top of the bank's own.", "",
                md([["Company", *sub["columns"]], *[[r[0], *[f"{v:,.2f}" if isinstance(v, float) else f"{v:,}" if isinstance(v, int) else v for v in r[1:]]] for r in sub["rows"]]])]
    return out


def statements(bank, h):
    q8, ys = bank.quarters, bank.years
    fields = ["Interest earned", "Interest expended", "Net interest income", "Other income", "Operating expenses", "Operating profit before provisions",
              "Provisions and contingencies", "Exceptional items", "Profit before tax", "Tax", "Net profit"]
    an = h["annual"] + ([h["h1"]] if h["h1"] else [])
    return ["## Quarterly", md([["₹ crore", *[label(e) for e in q8]], *[[f, *[n(bank.q[e][f]) for e in q8]] for f in fields],
                                ["Gross NPA %", *[pct(bank.q[e]["Gross NPA %"]) for e in q8]], ["Net NPA %", *[pct(bank.q[e]["Net NPA %"]) for e in q8]],
                                ["ROA for the quarter (as filed, not annualised)", *[pct(bank.q[e]["ROA (reported, not annualised)"]) for e in q8]]]), "",
            "Standalone, from the bank's NSE XBRL results. Operating profit is income minus operating expenses, before provisions for bad loans."
            + "".join(f" The bank's XBRL filing for {label(date.fromisoformat(i))} carries half-year figures in the quarter column, so Artha "
                      "shows the half-year less the previous quarter; this matches the bank's own deck." for i in bank.deck.get("xbrl_quarter_is_half_year", [])),
            "## Annual", md([["₹ crore", *[f"FY{e.year % 100}" for e in ys]], *[[f, *[n(bank.y[e][f]) for e in ys]] for f in fields]]), "",
            "### Balance sheet (NSE XBRL)",
            md([["₹ crore", *[f"{e:%b %Y}" for e in bank.bs_ends]], *[[name, *[n(bank.instant(tag, e)) for e in bank.bs_ends]] for name, tag in BS],
                ["Net worth (capital + reserves)", *[n(bank.equity(e)) for e in bank.bs_ends]]]), "",
            "Bank balance sheets entered NSE's XBRL results in FY24, so balances start in March 2024; September figures come from the half-year results."
            + (f" NSE's XBRL results give no figures for {', '.join(f'FY{e.year % 100}' for e in ys if bank.y[e]['Net profit'] is None)}, so those years show –"
               + (f"; the files NSE lists for {', '.join(f'{e:%b %Y}' for e in bank.missing)} could not be retrieved from its archive." if bank.missing else ".")
               if any(bank.y[e]["Net profit"] is None for e in ys) else ""),
            "## Ratios", md([["Ratio", "What it means", *[r["period"] for r in an]], *[[lbl, why, *[pct(r[k]) for r in an]] for lbl, k, why in RATIO_ROWS]]), "",
            "Artha's calculations from the NSE XBRL statements on simple averages of opening and closing balances; FY24 uses closing balances because "
            "March 2023 balances are not in XBRL." + (" In H1 FY27, profit and cost ratios are annualised (×2); deposit and loan growth are for the six months." if h["h1"] else "")
            + " Bank-reported NIM uses daily averages of interest-earning assets, so it usually runs above this figure."]


def valuation(bank, h):
    c, a, v = h["cases"]["Base"], h["base"], h["cases"]["Base"]["v"]
    why = {"loan_growth": "FY26 loan growth (kept between 8% and 20%), fading to 12% by FY29", "nim": "FY26 NIM held flat",
           "other_income_to_assets": "FY26 level held flat", "cost_to_income": "FY26 level held flat",
           "credit_cost": "FY24–FY26 average, but not below 0.5%: those years were unusually benign",
           "tax_rate": "FY26 tax ÷ profit before tax (kept between 20% and 30%)", "payout": "Dividends paid in FY26 ÷ FY25 profit (kept between 10% and 40%)"}
    fc = [("Net advances", "net_advances", n), ("Total assets", "total_assets", n), ("Net interest income", "nii", n), ("Other income", "other_income", n),
          ("Operating expenses", "opex", n), ("Pre-provision operating profit", "ppop", n), ("Provisions", "provisions", n), ("Profit after tax", "pat", n),
          ("Dividends", "dividends", n), ("Net worth (year end)", "equity", n), ("ROA", "roa", pct), ("ROE", "roe", pct),
          ("Tier-1 ratio (net-worth proxy)", "tier1", lambda x: pct(x, 1))]
    return ["## Forecast", "Illustrative analyst model, **not management guidance**, built with the same bank model as Artha's HDFC Bank view. It starts from "
            "the March 2026 balances; opening net worth is reduced by the FY26 final dividend paid after March"
            + (f" (₹{h['final_ps']:g} a share)." if h["final_ps"] else " (none was paid).") + " Assets and risk-weighted assets grow with loans. "
            "Scenario tax is charged only on positive pre-tax profit; no immediate loss refund or deferred-tax asset is modeled. "
            "Dividends stop during losses. No fresh-equity capital call is inferred; exhausted book equity requires a separate recapitalisation model.", "",
            md([["Assumption", *YEARS, "Why"], *[[k.replace("_", " ").capitalize(), *[pct(x) for x in a[k]], why[k]] for k in a]]), "",
            md([["₹ crore unless noted", *YEARS], *[[lbl, *[f(r[k]) for r in c["rows"]]] for lbl, k, f in fc],
                ["EPS (₹)", *[f"{r['pat'] / bank.shares:.2f}" for r in c["rows"]]]]),
            "## Valuation",
            md([["Input", "Value", "What it means"],
                ["Risk-free rate", pct(VI["risk_free_rate"]), "Artha's cost-of-capital default, as in the HDFC Bank view"],
                ["Equity risk premium", pct(VI["equity_risk_premium"]), "Extra return investors want for owning shares"],
                ["Beta", f"{h['beta']['value']:.2f}", f"How much the share moves with the market ({h['beta']['method']}, to {h['beta']['date']})"],
                ["Cost of equity", pct(h["ke"]), "Risk-free rate + beta × equity risk premium"],
                ["Terminal growth", pct(VI["terminal_growth"]), "Growth after FY29, below India's long-run nominal GDP growth"],
                ["Terminal ROE", pct(h["roe_t"], 1), f"Analyst assumption seeded from FY24-FY26 average ROE ({pct(h['avg_roe'], 1)}), clamped to 10–16%; sustainable return and capital feasibility remain unverified"],
                ["Book value per share after the FY26 final dividend", f"₹{h['book0'] / bank.shares:,.2f}", "Starting point of the residual-income method"]]), "",
            "### Residual income: value = book value + present value of (EPS − cost of equity × opening book)",
            md([["₹ per share", "Opening book", "EPS", "Residual income", "Discount factor", "Present value"],
                *[[s["year"], f"{s['bvps_open']:.2f}", f"{s['eps']:.2f}", f"{s['residual_income']:.2f}", f"{s['discount_factor']:.4f}", f"{s['pv_residual_income']:.2f}"]
                  for s in v["steps"]],
                ["After FY29: (ROE − cost of equity) × book ÷ (cost of equity − growth)", f"{v['bvps_end']:.2f}", "", f"{v['terminal_ri']:.2f}",
                 f"{v['steps'][-1]['discount_factor']:.4f}", f"{v['pv_terminal_ri']:.2f}"]]), "",
            md([["Result", "Value", "What it means"],
                ["Residual-income value, 31 Mar 2026", f"₹{v['residual_income']:,.2f}", "Book value plus the present value of profit above the cost of equity"],
                ["Dividend-discount value, 31 Mar 2026", f"₹{v['ddm']:,.2f}", "The same assumptions valued as dividends; the two must agree"],
                [f"Value rolled forward to {bank.day:%d %b %Y}", f"₹{c['today']:,.2f}", "Grown at the cost of equity to the price date"],
                ["Price", f"₹{bank.close:,.2f}", f"NSE close, {bank.day:%d %b %Y}"],
                ["Value vs price", f"{c['today'] / bank.close - 1:+.1%}", "Positive means the model values the shares above the price"],
                ["Long-run ROE the price implies", pct(h["implied"], 1), f"Terminal ROE at which the model equals today's price, vs {pct(h['roe_t'], 1)} assumed"]]), "",
            "Model outputs, not price targets or advice. When the implied ROE is far above what the bank has earned, the market expects a lasting improvement.",
            "## Scenarios", md([["Case", "What changes", "FY27 profit (₹ crore)", "FY29 ROE", "Lowest Tier 1 (proxy)", "Value today (₹)", "vs price"],
                                *[[name, cs["spec"].get("description", "Forecast tab assumptions"), n(cs["rows"][0]["pat"]), pct(cs["rows"][-1]["roe"], 1),
                                   pct(min(r["tier1"] for r in cs["rows"]), 1), f"{cs['today']:,.2f}", f"{cs['today'] / bank.close - 1:+.1%}"]
                                  for name, cs in h["cases"].items()]]), "",
            "The four stress cases are the ones used for HDFC Bank, applied to this bank's own starting point."]


def summary(bank, h):
    """Headline table; the hand-written Summary text goes above it on the page."""
    d, x, c = bank.deck, bank.q[bank.last], h["cases"]["Base"]
    a = h["h1"] or h["annual"][-1]
    rows = [["Headline", "Value", "Read it as"],
            ["Latest quarter in NSE results", label(bank.last), "Standalone figures" + (f"; the deck figures below are for {d['period']}" if d.get("pages") else "")]]
    if "deposits" in d:
        rows.append(["Deposits", f"₹{d['deposits']:,.0f} crore", f"CASA {d['casa_pct']:g}% of deposits{basis(d, 'casa_pct')}" if "casa_pct" in d
                     else "CASA split not disclosed"])
    rows += [["Gross / net NPA", f"{pct(x['Gross NPA %'])} / {pct(x['Net NPA %'])}", f"Share of loans not being repaid, {label(bank.last)}"],
             ["CET1 ratio", cet1(bank), "Core capital ÷ risk-weighted assets; RBI minimum 8%"],
             [f"ROA / ROE ({a['period']}{', annualised' if h['h1'] else ''})", f"{pct(a['roa'])} / {pct(a['roe'], 1)}", "Profit per ₹100 of assets / of shareholders' money"],
             ["P/B and P/E", f"{bank.close / (bank.equity_last / bank.shares):.2f} / {bank.close * bank.shares / bank.ttm_pat:.1f}", f"At the NSE close of ₹{bank.close:,.2f}"],
             ["Base-case value today", f"₹{c['today']:,.2f}", f"{c['today'] / bank.close - 1:+.1%} vs the price; a model output, not a target"],
             ["Long-run ROE the price implies", pct(h["implied"], 1), f"vs {pct(h['roe_t'], 1)} assumed and {pct(h['avg_roe'], 1)} earned on average in FY24–FY26"]]
    return ["## Summary", md(rows)] + [f"- **Gap:** {g}" for g in d.get("gaps", [])] + [f"- {t}" for t in d.get("notes", [])]


def build(bank, h, peers, group, docs):
    d = bank.deck
    head = ["Bank", "Price (₹)", "Market cap (₹ crore)", "P/E", "P/B", "ROA FY26", "ROE FY26", "Gross NPA", "Net NPA", "CET1", "CASA (deck)", "NIM FY26", "Latest quarter"]
    research = CONTENT / "research" / f"{bank.symbol}.json"  # summarize_research.py
    files = nse.filings(bank.symbol, False)
    out = [f"# {bank.name}: analysis", *summary(bank, h), *profile(bank),
           "## Peer screen", f"{group} covered by Artha, from NSE filings and the NSE close. Ratios are standalone. NIM, ROA and ROE are Artha's calculations "
           "on average balances; NPA ratios are as filed for the latest quarter shown. CET1 and CASA are from each bank's deck where Artha has one; "
           "otherwise CET1 is as filed in XBRL, a field some banks fill with another capital ratio.", "", md([head, *peers]),
           *deck_sections(bank), *statements(bank, h), *valuation(bank, h),
           "## Reconciliation", md([["Check", "Source", "Company / filing value", "Recomputed or NSE XBRL", "Status"], *checks(bank)]), "",
           "Each figure is rechecked every time this view is built. PASS means agreement within 1% or the source's rounding; EXPLAINED carries the reason.",
           "## Research", *research_lines(json.loads(research.read_text(encoding="utf-8")) if research.exists() else []),
           "## Sources", *([f"- [{d['deck']['title']}, filed {d['deck']['date']}]({d['deck']['url']})"] if d.get("deck") else []),
           "- NSE XBRL financial results (standalone): " + ", ".join(f"[{label(e)}]({u})" for e, u in files.items() if e in bank.quarters[-4:]),
           f"- [NSE bhavcopy, {bank.day:%d %b %Y}]({nse.BHAV.format(bank.day)})",
           "", "### Company documents", *[f"- [{doc['label']}]({doc['url']})" for doc in docs[:8]]]
    return "\n".join(out) + "\n"


def main(only):
    registry = {r["ticker"].removesuffix(".NS"): r for r in csv.DictReader((ROOT / "companies" / "registry.csv").open(encoding="utf-8"))}
    day = max(e for e in (date.today() - timedelta(days=b) for b in range(10)) if cap._has_bhav("SBIN", e))
    OUT.mkdir(parents=True, exist_ok=True)
    for group, syms in GROUPS.items():
        if only and not set(syms) & only:
            continue
        banks = {s: Bank(s, registry, day) for s in syms}
        models = {s: model(b) for s, b in banks.items() if s not in NAMES}
        peers = [peer_row(banks[s], models.get(s) or {"annual": annual_rows(banks[s])[1]}) for s in syms]
        for s in syms:
            if s in PEER_ONLY or (only and s not in only):
                continue
            (OUT / f"{s}.md").write_text(build(banks[s], models[s], peers, group, cap.documents(s)), encoding="utf-8")
            print("wrote", s, flush=True)


if __name__ == "__main__":
    assert label(date(2026, 9, 30)) == "Q2 FY27" and label(date(2026, 3, 31)) == "Q4 FY26" and label(date(2025, 12, 31)) == "Q3 FY26"
    assert decimals(1.2) == 1 and decimals(16.01) == 2 and decimals(80) == 0 and status(100, 100.5, 1) == "PASS" and status(100, 102, 1) == "OPEN"
    assert per_share("Final Dividend - Rs 19.50 Per Share") == 19.5 and per_share("Dividend - Re. 1/- per share") == 1.0
    if "--cached" in sys.argv:  # rebuild from NSE listings already fetched today instead of asking NSE again (about 20 s a call)
        sys.argv.remove("--cached")
        nse.api = lambda path, refresh=False, _api=nse.api: _api(path, refresh)
    main(set(sys.argv[1:]))
