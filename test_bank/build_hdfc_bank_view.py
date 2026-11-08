"""Build the HDFC Bank pilot workbook (test_bank/hdfc_bank_view.xlsx) from the sourced fixture and NSE-filed figures.

Run from the repo root: python test_bank/build_hdfc_bank_view.py
Refresh after new results: python test_bank/capture_hdfc_bank_snapshot.py, add the quarter to hdfc_bank.json, rebuild.
"""

import io
import json
import sys
import unittest
from datetime import date
from pathlib import Path

from openpyxl import Workbook

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent / "test"))
sys.path.insert(0, str(HERE))
from bank_core import (apply_scenario, forecast, implied_terminal_roe, npa_roll_forward_gap,  # noqa: E402
                       ratios, roll_forward, value)
from bank_fields import METRICS, load  # noqa: E402
from build_it_services_research_view import markdown_table  # noqa: E402
from md_to_xlsx import write_sheet  # noqa: E402

DATA = load(HERE / "hdfc_bank.json")
OFFICIAL = json.loads((HERE / "hdfc_bank_official.json").read_text(encoding="utf-8"))  # capture_hdfc_bank_official.py
XBRL = "NSE-filed results (XBRL)"
OUT = HERE / "hdfc_bank_view.xlsx"
MATERIAL = 0.01  # a gap above 1% of the reference, beyond source rounding, is unexplained
THIRD_PARTY = {  # figures quoted in the public rating rationales on the Research sheet
    "CARE NIM on total assets": {"FY26": 3.12, "FY25": 3.27},
    "CARE credit cost on total assets": {"FY26": 0.57, "FY25": 0.31},
    "Crisil cost of funds": {"FY26": 5.2, "FY25": 5.6, "FY23": 3.9},
}
TOPICS = ("NPAs and asset quality", "Loan growth", "Deposit growth and CASA", "Margins and funding cost",
          "Profitability", "Capital", "Overall view")  # order research summaries are shown in


def research_lines(entries):
    """The Research tab: each third-party view's source card, its summary by topic and its thesis. Also used by every bank page."""
    research = []
    for e in entries:
        fields = [("Label", "label"), ("Scope", "scope"), ("Publisher", "publisher"), ("SEBI registration", "registration"),
                  ("Analyst", "analyst"), ("Title", "title"), ("Date", "date")]
        details = [("Thesis", "thesis"), ("Assumptions", "assumptions"), ("Catalysts", "catalysts"), ("Risks", "risks"),
                   ("What changed since prior report", "changed"), ("Last reviewed", "reviewed"), ("Stale after", "stale_after")]
        research += [f"### {e['label']}: {e['publisher']}", markdown_table(["Field", "Detail"], [
            *[[label,e[key]] for label,key in fields if e.get(key)],
            ["Original source", f"[Open original]({e['url']})"], ["Access", e["access"]]]),
            markdown_table(["Summary", "Detail"], [[t, e["summary"][t]] for t in [*TOPICS,*[t for t in e['summary'] if t not in TOPICS]] if t in e["summary"]]),
            markdown_table(["Field", "Detail"], [
                [label,e[key]] for label,key in details if e.get(key)])]
    research.append("Reports are linked, never hosted or reproduced. Summaries are paraphrased; ratings and target prices "
                    "are the publisher's. Descriptive research only, not investment advice.")
    return research


def cr(x):
    return "n/a" if x is None else f"{x:,.0f}"


def pct(x, places=2):
    return "n/a" if x is None else f"{x:.{places}%}"


def link(key):
    s = DATA["sources"][key]
    return f"[{key}]({s['url']})" if s["url"].startswith("http") else key


def official(table, row, end):
    """Exchange-filed figure for the period ending `end` (ISO date), or None where nothing was filed."""
    return OFFICIAL["tables"][table][row].get(end)


def filed(table, end):
    if table == "balance-sheet" and end in ("2022-03-31", "2023-03-31"):  # bank balance sheets entered XBRL in FY24
        return {"2022-03-31": "Annual report FY22 (original filing)", "2023-03-31": "Annual report FY24 (FY23 comparative)"}[end]
    return XBRL


def reconcile(annual, quarters, annual_ratios):
    rows = []

    def check(name, period, artha, ref, source, rounding):
        if ref is None:  # no exchange filing for this period (bank balance sheets entered XBRL in FY24)
            return
        gap = artha - ref
        ok = abs(gap) <= max(MATERIAL * abs(ref), rounding)
        rows.append({"check": name, "period": period, "artha": artha, "reference": ref, "gap": gap,
                     "gap_pct": gap / ref if ref else 0, "source": source, "ok": ok})

    for a in annual:
        p, end = a["period"], a["end"]
        for name, key, table, row in (("Interest earned", "interest_income", "profit-loss", "Interest earned"),
                                      ("Interest expended", "interest_expense", "profit-loss", "Interest expended"),
                                      ("Profit after tax", "pat", "profit-loss", "Net profit"),
                                      ("Deposits", "deposits", "balance-sheet", "Deposits"),
                                      ("Borrowings", "borrowings", "balance-sheet", "Borrowings"),
                                      ("Total assets", "total_assets", "balance-sheet", "Total assets")):
            check(name, p, a[key], official(table, row, end), filed(table, end), 1)
        capital, reserves = official("balance-sheet", "Capital", end), official("balance-sheet", "Reserves", end)
        check("Net worth", p, a["equity"], capital + reserves if capital is not None else None,
              filed("balance-sheet", end), 2)
        check("NII = interest earned - expended", p, a["nii"], a["interest_income"] - a["interest_expense"],
              "Annual report identity", 0.02)
        check("PBT = NII + other income - opex - provisions", p,
              a["nii"] + a["other_income"] - a["opex"] - a["provisions"], a["pbt"], "Annual report identity", 0.05)
        check("GNPA roll-forward closes", p, a["gnpa_cr"] + npa_roll_forward_gap(a), a["gnpa_cr"],
              "Schedule 18 NPA movement", 0.05)
        casa = (a["ca"] + a["sa"]) / a["deposits"] * 100
        check("CASA % (Schedule 3 vs reported)", p, casa, a["casa_reported"], "Reported CASA ratio",
              0.5 if a["casa_reported"] == round(a["casa_reported"]) else 0.05)
    by_period = {r["period"]: r for r in annual_ratios}
    measures = {"CARE NIM on total assets": lambda p: by_period[p]["nim"] * 100,
                "CARE credit cost on total assets": lambda p: next(
                    a["provisions"] / ((a["total_assets"] + prev["total_assets"]) / 2) * 100
                    for prev, a in zip([DATA["opening"]] + annual, annual) if a["period"] == p),
                "Crisil cost of funds": lambda p: by_period[p]["cost_of_funds"] * 100}
    for name, values in THIRD_PARTY.items():
        for p, ref in values.items():
            check(name + " (%)", p, measures[name](p), ref, "Rating rationale (Research sheet)",
                  0.005 if name.startswith("CARE") else 0.05)
    for q in quarters:
        p, end = q["period"], q["end"]
        check("Net interest income", p, q["nii"], official("quarters", "Interest earned", end)
              - official("quarters", "Interest expended", end), XBRL, 50)
        check("Profit after tax", p, q["pat"], official("quarters", "Net profit", end), XBRL, 50)
        check("Gross NPA %", p, q["gnpa_pct"], official("quarters", "Gross NPA %", end), XBRL, 0.005)
        check("PBT = NII + other income - opex - provisions", p,
              q["nii"] + q["other_income"] - q["opex"] - q["provisions"], q["pbt"], "Deck identity (rounded)", 30)
        if q["slippages"] is not None:
            check("GNPA roll-forward closes", p, q["gnpa_cr"] + npa_roll_forward_gap(q), q["gnpa_cr"],
                  "Deck NPA movement (rounded)", 150)
    sep26, mar26, fy26 = quarters[-1], quarters[5], annual[-1]
    for field, row in (("deposits", "Deposits"), ("borrowings", "Borrowings"), ("total_assets", "Total assets")):
        check(f"{field.replace('_', ' ').capitalize()} (half-year balance sheet)", sep26["period"], sep26[field],
              official("balance-sheet", row, sep26["end"]), XBRL, 50)
    for field in ("deposits", "borrowings", "total_assets", "equity", "net_advances"):
        check(f"{field.replace('_', ' ').capitalize()} (deck vs annual report)", mar26["period"], mar26[field],
              fy26[field], "Annual report FY26", 50)
    return rows


def run():
    """Every number the workbook and tests use."""
    annual, quarters, fc = DATA["annual"], DATA["quarters"], DATA["forecast"]
    price, price_date = OFFICIAL["price"]["close"], OFFICIAL["price"]["date"]
    shares = OFFICIAL["shares_crore"]
    vi = DATA["valuation_inputs"]
    beta = OFFICIAL["beta"]["value"]
    ke = vi["risk_free_rate"] + beta * vi["equity_risk_premium"]
    fy26 = annual[-1]
    book0 = fy26["equity"] - fy26["final_dividend_per_share"] * shares
    start = {"net_advances": fy26["net_advances"], "total_assets": fy26["total_assets"], "equity": book0,
             "tier1": fy26["tier1"] / 100}
    cases = {}
    for name, spec in [("Base", {})] + list(fc["scenarios"].items()):
        a = apply_scenario(fc["base"], spec)
        k, roe_t = ke + spec.get("ke_add", 0), vi["terminal_roe"] + spec.get("terminal_roe_add", 0)
        rows = forecast(start, a, fc["years"])
        v = value(rows, book0, shares, k, vi["terminal_growth"], roe_t)
        cases[name] = {"spec": spec, "assumptions": a, "ke": k, "terminal_roe": roe_t, "rows": rows, "value": v,
                       "today": roll_forward(v["residual_income"], k, fy26["end"], price_date)}
    base = cases["Base"]
    price0 = price / (1 + ke) ** ((date.fromisoformat(price_date) - date.fromisoformat(fy26["end"])).days / 365)
    annual_ratios = ratios(annual, DATA["opening"], 1)
    return {"price": price, "shares": shares, "price_date": price_date, "beta": beta, "ke": ke, "book0": book0,
            "annual_ratios": annual_ratios, "quarter_ratios": ratios(quarters, None, 4), "cases": cases,
            "implied_roe": implied_terminal_roe(base["rows"], book0, shares, ke, vi["terminal_growth"], price0),
            "recon": reconcile(annual, quarters, annual_ratios)}


def run_tests():
    import test_hdfc_bank
    result = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0).run(
        unittest.TestLoader().loadTestsFromModule(test_hdfc_bank))
    return result.testsRun, len(result.failures) + len(result.errors)


def sheets(m, tests):
    annual, quarters, fc, vi = DATA["annual"], DATA["quarters"], DATA["forecast"], DATA["valuation_inputs"]
    base, last = m["cases"]["Base"], quarters[-1]
    qr, ar = m["quarter_ratios"], m["annual_ratios"]
    bad = [r for r in m["recon"] if not r["ok"]]
    missing = [q["period"] for q in quarters if q["slippages"] is None]
    upside = base["today"] / m["price"] - 1
    out = []

    gate = [
        ("Five reconciled annual periods and eight quarters", "OPEN" if len(annual) != 5 or len(quarters) != 8 or bad
         else "PARTIAL" if missing else "PASS",
         f"{len(annual)} years ({annual[0]['period']}-{annual[-1]['period']}), {len(quarters)} quarters "
         f"({quarters[0]['period']}-{last['period']}). Data gap: slippage roll-forward missing for {', '.join(missing)}"
         if missing else "Complete"),
        ("Three forecast years", "PASS" if len(fc["years"]) == 3 else "OPEN", ", ".join(fc["years"])),
        ("Every material input dated and sourced", "PASS" if all(
            DATA["sources"][k]["date"] and DATA["sources"][k]["url"]
            for r in annual + quarters for k in r["sources"]) else "OPEN",
         f"{len(DATA['sources'])} dated sources; each period lists its sources (Sources sheet)"),
        ("Less than 1% unexplained reconciliation difference", "PASS" if not bad else "OPEN",
         f"{len(m['recon'])} checks, {len(bad)} unexplained; largest gap {max(abs(r['gap_pct']) for r in m['recon']):.2%}"),
        ("Bank-specific automated tests", "PASS" if tests[0] and not tests[1] else "OPEN",
         f"{tests[0]} tests in test_bank/test_hdfc_bank.py, {tests[1]} failing"),
        ("Base, bull, bear, rate-stress and credit-stress cases", "PASS" if len(m["cases"]) == 5 else "OPEN",
         ", ".join(m["cases"])),
        ("Independently reproducible valuation calculations",
         "PASS" if abs(base["value"]["ddm"] - base["value"]["residual_income"]) < 0.01 else "OPEN",
         f"DDM Rs {base['value']['ddm']:,.2f} = residual income Rs {base['value']['residual_income']:,.2f} "
         "at 31 Mar 2026; every step is on the Valuation sheet"),
        ("No unresolved critical errors", "PASS" if not bad and not tests[1] else "OPEN",
         "No reconciliation mismatches or failing tests" if not bad and not tests[1] else "See Reconciliation / tests"),
        ("One new-results refresh without redesigning the workbook", "PENDING",
         "Run at Q3 FY27 results (expected Jan 2027): recapture snapshot, add one quarter to hdfc_bank.json, rebuild"),
        ("At least 80% comprehension in a small first-time-user test", "PENDING",
         "Needs 3-5 first-time readers to answer the five questions below without help"),
    ]
    complete = all(s == "PASS" for _, s, _ in gate) and not missing
    out.append(("Summary", f"{DATA['bank']} pilot: bank analytical core ({DATA['basis']})", [
        f"Data as of {DATA['as_of']}; price Rs {m['price']:,.2f} is the official NSE close on {m['price_date']} "
        f"([bhavcopy]({DATA['sources']['NSE_CLOSE']['url']})). Amounts in Rs crore unless noted. "
        "Descriptive research only, not investment advice.",
        markdown_table(["Headline", "Value", "Read it as"], [
            ["Pilot status", "COMPLETE" if complete else "NOT COMPLETE",
             "Do not start ICICI, SBI, Federal or AU until every gate item passes (Gate sheet)"],
            ["Latest quarter", last["period"], f"Quarter ended {last['end']}"],
            ["Deposits", cr(last["deposits"]), f"CASA {pct(qr[-1]['casa_ratio'], 1)} of deposits"],
            ["Net advances", cr(last["net_advances"]), f"Credit-deposit ratio {pct(qr[-1]['credit_deposit_ratio'], 1)}"],
            ["NIM (reported)", f"{last['nim_reported']:.2f}%", "Net interest income / average total assets, annualised"],
            ["Gross / net NPA", f"{last['gnpa_pct']:.2f}% / {last['nnpa_pct']:.2f}%", "Share of loans not being repaid"],
            ["Tier-1 / total capital", f"{last['tier1']:.1f}% / {last['car']:.1f}%", "Loss-absorbing capital vs risk-weighted assets"],
            ["ROA / ROE (quarter, annualised)", f"{pct(qr[-1]['roa'])} / {pct(qr[-1]['roe'], 1)}", "Profit on assets / on shareholders' equity"],
            ["Base value per share today", f"{base['today']:,.2f}", f"{upside:+.1%} vs price Rs {m['price']:,.2f}"],
            ["Market-implied long-run ROE", pct(m["implied_roe"], 1),
             f"ROE after FY29 the price needs, vs {pct(vi['terminal_roe'], 1)} assumed"],
        ]),
        "### Sheet guide",
        markdown_table(["Sheet", "What it shows"], [
            ["Annual / Quarterly", "Sourced inputs: five years FY22-FY26 and eight quarters"],
            ["Ratios", "Deposits, CASA and funding cost; loan growth; NIM; NPAs, slippages and recoveries; credit cost; capital; ROA and ROE"],
            ["Loan mix / Asset quality", "Portfolio mix by segment; NPA roll-forward"],
            ["Forecast / Valuation / Scenarios", "Three-year forecast, DDM and residual income, five cases"],
            ["Reconciliation", "Every input checked against an independent figure"],
            ["Research", "Research & Perspectives: rating agency and SEBI-registered research analyst views, summarised by topic"],
            ["Gate / Sources", "Pilot completion gate; dated source list"],
        ]),
    ]))

    def period_table(rows, fields):
        return markdown_table(["Rs crore unless noted"] + [r["period"] for r in rows],
                              [[label] + [fmt(r.get(key)) for r in rows] for label, key, fmt in fields])

    num = (lambda x: cr(x))
    p2 = (lambda x: "n/a" if x is None else f"{x:.2f}%")
    flow = [("Net interest income", "nii", num), ("Other income", "other_income", num), ("Operating expenses", "opex", num),
            ("Provisions and contingencies", "provisions", num), ("Profit before tax", "pbt", num), ("Profit after tax", "pat", num)]
    stock = [("Deposits", "deposits", num), ("Current accounts", "ca", num), ("Savings accounts", "sa", num),
             ("Borrowings", "borrowings", num), ("Net advances", "net_advances", num), ("Total assets", "total_assets", num),
             ("Net worth", "equity", num), ("Gross NPA %", "gnpa_pct", p2), ("Net NPA %", "nnpa_pct", p2),
             ("Total capital ratio %", "car", p2), ("Tier-1 ratio %", "tier1", p2)]
    out.append(("Annual", "Annual inputs FY22-FY26 (standalone, audited)", [
        period_table(annual, [("Interest earned", "interest_income", num), ("Interest expended", "interest_expense", num)]
                     + flow[:4] + [("of which loan-loss provisions", "loan_loss_provisions", num)] + flow[4:] + stock
                     + [("EPS (Rs, bonus-adjusted)", "eps", lambda x: f"{x:.2f}"),
                        ("DPS (Rs)", "dps", lambda x: f"{x:.2f}"), ("Book value per share (Rs)", "bvps", lambda x: f"{x:.2f}"),
                        ("NIM as reported % (basis on Fields sheet)", "nim_reported", p2)]),
        markdown_table(["Period", "Sources", "Note"], [[a["period"], "; ".join(link(k) for k in a["sources"]),
                                                        a.get("note", "")] for a in annual]),
    ]))
    out.append(("Quarterly", f"Quarterly inputs {quarters[0]['period']}-{last['period']} (standalone, limited review)", [
        "Deck figures are in Rs billion and shown here x100 as Rs crore, so they carry Rs 50 crore rounding.",
        period_table(quarters, flow + stock + [
            ("NIM reported %", "nim_reported", p2), ("Cost of funds reported %", "cost_of_funds_reported", p2),
            ("Credit cost reported (bps)", "credit_cost_bps_reported", lambda x: f"{x:.0f}")]),
        markdown_table(["Period", "Sources", "Note"], [[q["period"], "; ".join(link(k) for k in q["sources"]),
                                                        q.get("note", "")] for q in quarters]),
    ]))

    ratio_fields = [("Deposit growth", "deposit_growth"), ("CASA ratio", "casa_ratio"),
                    ("Cost of funds (interest expended / avg deposits+borrowings)", "cost_of_funds"),
                    ("Loan growth", "loan_growth"), ("Credit-deposit ratio", "credit_deposit_ratio"),
                    ("NIM (NII / avg total assets)", "nim"), ("Cost-to-income", "cost_to_income"),
                    ("Credit cost (provisions / avg net advances)", "credit_cost"),
                    ("Slippage ratio (slippages / opening advances)", "slippage_ratio"),
                    ("Provision coverage (1 - NNPA / GNPA)", "pcr"), ("ROA", "roa"), ("ROE", "roe")]
    out.append(("Ratios", "Bank ratios computed from the inputs", [
        "### Annual",
        markdown_table(["Ratio"] + [r["period"] for r in ar], [[label] + [pct(r[k]) for r in ar] for label, k in ratio_fields]
                       + [["Gross NPA % (reported)"] + [p2(a["gnpa_pct"]) for a in annual],
                          ["Net NPA % (reported)"] + [p2(a["nnpa_pct"]) for a in annual],
                          ["Tier-1 ratio % (reported)"] + [p2(a["tier1"]) for a in annual],
                          ["ROE % (reported)"] + [p2(a["roe_reported"]) for a in annual]]),
        "FY24 growth, averages and NPA additions include the 1 Jul 2023 merger with HDFC Ltd. FY26 credit cost includes a "
        "Rs 9,000 cr floating provision. Bank-reported NIM uses daily averages, so it runs above this simple two-point average.",
        "### Quarterly (flows annualised x4; growth is quarter-on-quarter)",
        markdown_table(["Ratio"] + [r["period"] for r in qr],
                       [[label] + [pct(r[k]) for r in qr] for label, k in ratio_fields if k not in ("cost_of_funds", "pcr")]
                       + [["Cost of funds % (reported)"] + [p2(q["cost_of_funds_reported"]) for q in quarters],
                          ["Gross NPA % (reported)"] + [p2(q["gnpa_pct"]) for q in quarters],
                          ["Net NPA % (reported)"] + [p2(q["nnpa_pct"]) for q in quarters]]),
        f"{quarters[0]['period']} has no opening balance captured, so its averages use the closing balance.",
    ]))

    mixq = [q for q in quarters if q["mix"]]
    segs = [("Mortgages", "mortgage"), ("Other retail", "retail_other"), ("Business banking", "business_banking"),
            ("Commercial transport", "commercial_transport"), ("Corporate and other wholesale", "corporate")]
    out.append(("Loan mix", "Loan portfolio mix (advances under management)", [
        markdown_table(["Rs crore"] + [q["period"] for q in mixq],
                       [[label] + [cr(q["mix"][k]) for q in mixq] for label, k in segs]
                       + [["Total AUM"] + [cr(sum(q["mix"].values())) for q in mixq]]),
        markdown_table(["Share of AUM"] + [q["period"] for q in mixq],
                       [[label] + [pct(q["mix"][k] / sum(q["mix"].values()), 1) for q in mixq] for label, k in segs]),
        "AUM includes loans sold down through IBPC, BRDS and securitisation, so it exceeds net advances. "
        "Mix for Q3 FY25 and Q1 FY26 not captured.",
    ]))

    out.append(("Asset quality", "Gross NPA roll-forward: slippages, recoveries and write-offs", [
        markdown_table(["Rs crore", "Opening GNPA", "Merger addition", "Slippages", "Upgrades", "Recoveries", "Write-offs",
                        "Closing GNPA", "Net NPA", "Slippage ratio", "Provision coverage"],
                       [[a["period"], cr(a["gnpa_open"]), cr(a["npa_amalgamation"]), cr(a["slippages"]), cr(a["upgrades"]),
                         cr(a["recoveries"]), cr(a["writeoffs"]), cr(a["gnpa_cr"]), cr(a["nnpa_cr"]),
                         pct(r["slippage_ratio"]), pct(r["pcr"], 1)] for a, r in zip(annual, ar)]),
        markdown_table(["Rs crore", "Opening GNPA", "Slippages", "Upgrades and recoveries", "Write-offs", "Closing GNPA",
                        "Annualised slippage ratio", "Basis"],
                       [[q["period"], cr(q["gnpa_open"]), cr(q["slippages"]), cr(q["upgrades_recoveries"]),
                         cr(q["writeoffs"]), cr(q["gnpa_cr"]), pct(r["slippage_ratio"]),
                         "Not captured" if q["slippages"] is None else
                         "Derived from FY26 annual less Q2-Q4" if q["status"]["slippages"] == "calculated" else "Deck"]
                        for q, r in zip(quarters, qr)]),
    ]))

    a = base["assumptions"]
    out.append(("Forecast", f"Base forecast {fc['years'][0]}-{fc['years'][-1]}", [
        f"Starts from audited FY26 balances; opening net worth is reduced by the declared final dividend of "
        f"Rs {annual[-1]['final_dividend_per_share']:.2f} per share. Assets and risk-weighted assets grow with loans.",
        markdown_table(["Assumption"] + fc["years"] + ["Why"],
                       [[k.replace("_", " ").capitalize()] + [pct(v) for v in a[k]] + [fc["rationale"][k]] for k in a]),
        markdown_table(["Rs crore unless noted"] + fc["years"], [
            ["Net advances"] + [cr(r["net_advances"]) for r in base["rows"]],
            ["Total assets"] + [cr(r["total_assets"]) for r in base["rows"]],
            ["Net interest income"] + [cr(r["nii"]) for r in base["rows"]],
            ["Other income"] + [cr(r["other_income"]) for r in base["rows"]],
            ["Operating expenses"] + [cr(r["opex"]) for r in base["rows"]],
            ["Pre-provision operating profit"] + [cr(r["ppop"]) for r in base["rows"]],
            ["Provisions"] + [cr(r["provisions"]) for r in base["rows"]],
            ["Profit before tax"] + [cr(r["pbt"]) for r in base["rows"]],
            ["Profit after tax"] + [cr(r["pat"]) for r in base["rows"]],
            ["Dividends"] + [cr(r["dividends"]) for r in base["rows"]],
            ["Net worth (year end)"] + [cr(r["equity"]) for r in base["rows"]],
            ["ROA"] + [pct(r["roa"]) for r in base["rows"]],
            ["ROE"] + [pct(r["roe"]) for r in base["rows"]],
            ["Tier-1 ratio (net-worth proxy)"] + [pct(r["tier1"], 1) for r in base["rows"]],
            ["EPS (Rs)"] + [f"{r['pat'] / m['shares']:.2f}" for r in base["rows"]],
        ]),
        f"FY27 check: H1 FY27 actual PAT was Rs {quarters[-2]['pat'] + last['pat']:,.0f} cr.",
    ]))

    v = base["value"]
    out.append(("Valuation", "DDM and residual-income valuation (base case)", [
        markdown_table(["Input", "Value", "Source"], [
            ["Risk-free rate", pct(vi["risk_free_rate"]), link("REPO_DEFAULTS")],
            ["Equity risk premium", pct(vi["equity_risk_premium"]), link("REPO_DEFAULTS")],
            ["Beta", f"{m['beta']:.3f}", f"{OFFICIAL['beta']['method']}, {OFFICIAL['beta']['date']}"],
            ["Cost of equity (Rf + beta x ERP)", pct(m["ke"]), "CAPM"],
            ["Terminal growth", pct(vi["terminal_growth"]), vi["rationale"]],
            ["Terminal ROE", pct(vi["terminal_roe"]), "Artha assumption; see rationale above"],
            ["Opening book value per share (Rs, after FY26 final dividend)", f"{m['book0'] / m['shares']:.2f}", link("AR26")],
            ["Shares (crore)", f"{m['shares']:,.2f}", OFFICIAL["shares_source"]],
            ["Price (Rs)", f"{m['price']:,.2f}", OFFICIAL["price"]["source"]],
        ]),
        "### Residual income: value = book value + PV(EPS - Ke x opening book)",
        markdown_table(["Rs per share", "Opening BVPS", "EPS", "Ke x opening BVPS", "Residual income", "Discount factor",
                        "PV residual income"],
                       [[s["year"], f"{s['bvps_open']:.2f}", f"{s['eps']:.2f}", f"{m['ke'] * s['bvps_open']:.2f}",
                         f"{s['residual_income']:.2f}", f"{s['discount_factor']:.4f}", f"{s['pv_residual_income']:.2f}"]
                        for s in v["steps"]]
                       + [["Terminal: (ROE - Ke) x BVPS FY29 / (Ke - g)", f"{v['bvps_end']:.2f}", "", "",
                           f"{v['terminal_ri']:.2f}", f"{v['steps'][-1]['discount_factor']:.4f}", f"{v['pv_terminal_ri']:.2f}"],
                          ["Value at 31 Mar 2026", "", "", "", "", "", f"{v['residual_income']:.2f}"]]),
        "### Dividend discount: value = PV(dividends) + PV(terminal dividend / (Ke - g))",
        markdown_table(["Rs per share", "DPS", "Discount factor", "PV dividend"],
                       [[s["year"], f"{s['dps']:.2f}", f"{s['discount_factor']:.4f}", f"{s['pv_dividend']:.2f}"]
                        for s in v["steps"]]
                       + [["Terminal: ROE x BVPS x (1 - g/ROE) / (Ke - g)", f"{v['terminal_ddm']:.2f}",
                           f"{v['steps'][-1]['discount_factor']:.4f}", f"{v['pv_terminal_ddm']:.2f}"],
                          ["Value at 31 Mar 2026", "", "", f"{v['ddm']:.2f}"]]),
        markdown_table(["Result", "Rs per share"], [
            ["DDM value at 31 Mar 2026", f"{v['ddm']:.2f}"],
            ["Residual-income value at 31 Mar 2026", f"{v['residual_income']:.2f}"],
            ["Difference (must be zero: same assumptions, clean surplus)", f"{v['ddm'] - v['residual_income']:.6f}"],
            [f"Value rolled forward to {m['price_date']} at Ke", f"{base['today']:.2f}"],
            ["Market price", f"{m['price']:.2f}"],
            ["Implied terminal ROE that equates value to price", pct(m["implied_roe"], 2)],
        ]),
    ]))

    out.append(("Scenarios", "Base, bull, bear, rate-stress and credit-stress cases", [
        markdown_table(["Case", "What changes", "FY27 PAT", "FY29 PAT", "FY27 ROE", "FY29 ROE", "Min Tier-1 proxy",
                        "Ke", "Terminal ROE", "Value today (Rs)", "vs price"],
                       [[name, c["spec"].get("description", "Assumptions on Forecast sheet"), cr(c["rows"][0]["pat"]),
                         cr(c["rows"][-1]["pat"]), pct(c["rows"][0]["roe"], 1), pct(c["rows"][-1]["roe"], 1),
                         pct(min(r["tier1"] for r in c["rows"]), 1), pct(c["ke"]), pct(c["terminal_roe"], 1),
                         f"{c['today']:,.2f}", f"{c['today'] / m['price'] - 1:+.1%}"] for name, c in m["cases"].items()]),
        markdown_table(["Case", "Assumption"] + fc["years"],
                       [[name, k.replace("_", " ")] + [pct(x) for x in c["assumptions"][k]]
                        for name, c in m["cases"].items() if name != "Base"
                        for k in c["assumptions"] if c["assumptions"][k] != base["assumptions"][k]]),
    ]))

    out.append(("Reconciliation", "Reconciliation of every material input", [
        f"OK means the gap is within 1% of the reference or within the source's rounding. {len(bad)} of "
        f"{len(m['recon'])} checks unexplained. References are the bank's exchange-filed XBRL results on NSE; "
        "bank balance sheets entered XBRL in FY24, so FY22 is checked against the original FY22 annual report "
        "and FY23 against the FY23 comparative column of the FY24 annual report.",
        markdown_table(["Check", "Period", "Artha", "Reference", "Gap", "Gap %", "Reference source", "Status"],
                       [[r["check"], r["period"], f"{r['artha']:,.2f}", f"{r['reference']:,.2f}", f"{r['gap']:+,.2f}",
                         f"{r['gap_pct']:+.2%}", r["source"], "OK" if r["ok"] else "MISMATCH"] for r in m["recon"]]),
    ]))

    out.append(("Research", "Research & Perspectives", research_lines(DATA["research"])))

    quiz = [("What share of HDFC Bank's deposits is CASA in the latest quarter?", pct(qr[-1]["casa_ratio"], 1)),
            ("What is the latest gross NPA ratio?", f"{last['gnpa_pct']:.2f}%"),
            ("Which case gives the lowest value today?", min(m["cases"], key=lambda n: m["cases"][n]["today"])),
            ("Do the DDM and residual-income values agree?", "Yes, by construction (Valuation sheet)"),
            ("Which research view on the Research sheet is the most recent?",
             max(DATA["research"], key=lambda e: e["date"])["publisher"])]
    out.append(("Gate", "Bank pilot completion gate", [
        markdown_table(["Requirement", "Status", "Evidence"], gate),
        "### First-time-user comprehension check (target 4 of 5 correct)",
        markdown_table(["#", "Question"], [[str(i), q] for i, (q, _) in enumerate(quiz, 1)]),
        "### Answer key",
        markdown_table(["#", "Answer"], [[str(i), ans] for i, (_, ans) in enumerate(quiz, 1)]),
    ]))
    def fmt_source(s):
        return f"{link(s['key'])} {s['page']}" if s["page"] != "n/a" else "n/a"

    out.append(("Fields", f"Field records (schema {DATA['schema_version']}, data version {DATA['data_version']})", [
        "One row per reported value. Status: reported as published, calculated from published figures, or not_captured. "
        "An override replaces the value in every calculation; the original value stays here.",
        markdown_table(["Metric", "Definition", "Period", "Scope", "Value", "Unit", "Status", "Source", "Table / row",
                        "Note", "Restated from", "Override"],
                       [[r["metric"], METRICS[r["metric"]][0], r["period"], r["scope"],
                         "n/a" if r["value"] is None else f"{r['value']:,.2f}", r["unit"], r["status"],
                         fmt_source(r["source"]), r["source"]["table"], r.get("note", ""),
                         f"{r['restatement']['original_value']:,.2f} ({fmt_source(r['restatement']['original_source'])}): "
                         f"{r['restatement']['reason']}" if r.get("restatement") else "",
                         f"{r['override']['value']} (v{r['override']['version']}): {r['override']['reason']}"
                         if r.get("override") else ""] for r in DATA["records"]]),
    ]))
    out.append(("Sources", "Dated sources", [markdown_table(
        ["Key", "Title", "Date", "Link"],
        [[k, s["title"], s["date"], f"[Open]({s['url']})" if s["url"].startswith("http") else s["url"]]
         for k, s in DATA["sources"].items()])]))
    return out


def main():
    tests = run_tests()
    m = run()
    wb = Workbook()
    wb.remove(wb.active)
    for name, title, lines in sheets(m, tests):
        write_sheet(wb.create_sheet(name), title, "\n\n".join(lines).splitlines())
    wb.save(OUT)
    print(f"Wrote {OUT}: {', '.join(wb.sheetnames)}; tests {tests[0]} run, {tests[1]} failing")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
