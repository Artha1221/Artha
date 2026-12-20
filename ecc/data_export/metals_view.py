"""Analysis sections for the Metals & Mining research views, built from NSE filings and the NSE daily price file.

Run from repo root: python3 ecc/data_export/metals_view.py
Writes ecc/content/metals/generated/{SYMBOL}.md (Profile and quote, Peer screen, statements, Ratios, Forecast,
Valuation, Scenarios, Reconciliation, Research). export_research.py merges them with the hand-written research.
Statements and headline ratios reuse test/capture_it_services_official.py, the code behind the IT services views.
"""

import functools
import json
import sys
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(HERE), str(ROOT / "test"), str(ROOT / "companies")]
import nse  # noqa: E402
import capture_it_services_official as cap  # noqa: E402
from taxonomy import resolve_valuation_type  # noqa: E402

OUT = HERE.parent / "content" / "metals" / "generated"
NEWS = HERE.parent / "web" / "data" / "news"
GROUPS = {
    "Integrated steel": {"TATASTEEL": "Tata Steel Ltd", "JSWSTEEL": "JSW Steel Ltd", "SAIL": "Steel Authority of India Ltd",
                         "JINDALSTEL": "Jindal Steel Ltd", "NSLNISP": "NMDC Steel Ltd", "VISL": "Vedanta Iron and Steel Ltd"},
    "Stainless steel": {"JSL": "Jindal Stainless Ltd"},
    "Aluminium": {"HINDALCO": "Hindalco Industries Ltd", "NATIONALUM": "National Aluminium Company Ltd",
                  "VAML": "Vedanta Aluminium Metal Ltd"},
    "Iron ore and minerals": {"NMDC": "NMDC Ltd", "GMDCLTD": "Gujarat Mineral Development Corporation Ltd",
                              "LLOYDSME": "Lloyds Metals and Energy Ltd", "SARDAEN": "Sarda Energy and Minerals Ltd"},
    "Zinc, copper and diversified": {"HINDZINC": "Hindustan Zinc Ltd", "HINDCOPPER": "Hindustan Copper Ltd", "VEDL": "Vedanta Ltd"},
    "Metal recycling": {"GRAVITA": "Gravita India Ltd", "JAINREC": "Jain Resource Recycling Ltd"},
    "Diversified infrastructure": {"ADANIENT": "Adani Enterprises Ltd"},
}
# Discount rate by valuation type: cyclical producers carry more risk than recyclers earning a hedged spread.
WACC = {"CYCLICAL_COMMODITY": 0.115, "RESOURCE_RESERVES": 0.115, "OPERATING": 0.11, "CONGLOMERATE": 0.12}  # IT services model uses 11.5%
TAX, TERMINAL_G, YEARS = 0.25, 0.05, 5  # five forecast years, as in the IT services model
WORDS = {5: "five", 10: "ten"}
SCENARIOS = [("Bear", -0.25, -0.04), ("Mild bear", -0.125, -0.02), ("Base", 0.0, 0.0), ("Mild bull", 0.125, 0.02), ("Bull", 0.25, 0.04)]
# Figures a company printed in its own deck or report, checked against its NSE XBRL filing.
COMPANY_FIGURES = {
    "TATASTEEL": ("Q1 FY27 revenue in results release", "Jun 2026", 60794),
    "JSWSTEEL": ("Q1 FY27 revenue in results presentation", "Jun 2026", 47364),
    "HINDALCO": ("Q1 FY27 revenue in results release", "Jun 2026", 84825),
    "JAINREC": ("Q1 FY27 revenue in presentation", "Jun 2026", 2724.5),
    "HINDZINC": ("H1 FY27 revenue in presentation (Q1 + Q2)", ("Jun 2026", "Sep 2026"), 28840),
}


def n(text):
    """'1,23,456' / '12%' / '' from the capture tables -> float or None."""
    t = (text or "").replace(",", "").replace("₹", "").strip()
    if not t:
        return None
    return float(t[:-1]) / 100 if t.endswith("%") else float(t)


def md(rows, unit=None):
    head = rows[0] if not unit else [unit] + rows[0][1:]
    return "\n".join([f"| {' | '.join(head)} |", "|---|" + "---|" * (len(head) - 1),
                      *[f"| {' | '.join(str(c) for c in r)} |" for r in rows[1:]]])


def money(v):
    return "–" if v is None else f"{v:,.0f}"


def equity_bridge(series, end):
    tags = ("BorrowingsCurrent", "BorrowingsNoncurrent", "CashAndCashEquivalents",
            "BankBalanceOtherThanCashAndCashEquivalents", "CurrentInvestments")
    amounts = [nse.instant(series, tag, end) for tag in tags]
    missing = [tag for tag, amount in zip(tags, amounts) if amount is None]
    net_debt = None if missing else sum(amounts[:2]) - sum(amounts[2:])
    minority = nse.instant(series, "NonControllingInterest", end)
    derived = False
    if minority is None:
        equity = nse.instant(series, "Equity", end)
        parent = nse.instant(series, "EquityAttributableToOwnersOfParent", end)
        if equity is None or parent is None:
            missing.append("NonControllingInterest or both total and parent-attributable equity")
        else:
            minority = equity - parent
            derived = True
    return net_debt, minority, derived, missing


def after_cash_tax(ebit):
    """No immediate refund or loss-carryforward asset without a separately supported tax model."""
    return ebit - max(ebit, 0) * TAX


def value(revenue, margin_now, margin_mid, growth, da_ratio, sales_to_capital, roic, wacc, net_debt, minority, shares_cr,
          margin_shift=0.0, growth_shift=0.0, terminal_g=TERMINAL_G, years=YEARS):
    """Five-year FCFF forecast with the EBITDA margin fading from today's level to its mid-cycle average.
    Reinvestment = revenue growth ÷ sales-to-capital; terminal value grows at TERMINAL_G with new capital earning
    `roic`. Returns (value per share, rows)."""
    if not 0 <= terminal_g < roic or not terminal_g < wacc:
        raise ValueError('Terminal growth must be nonnegative and below the assumed after-tax return and discount rate.')
    mid = margin_mid * (1 + margin_shift)
    g0 = growth + growth_shift
    rows, pv, rev = [], 0.0, revenue
    for t in range(1, years + 1):
        g = g0 + (terminal_g - g0) * (t - 1) / (years - 1)
        prev, rev = rev, rev * (1 + g)
        m = margin_now + (mid - margin_now) * t / years
        ebitda = rev * m
        fcff = after_cash_tax(ebitda - rev * da_ratio) - (rev - prev) / sales_to_capital
        pv += fcff / (1 + wacc) ** t
        rows.append((t, rev, g, m, ebitda, fcff))
    nopat_next = after_cash_tax(rows[-1][1] * (1 + terminal_g) * (mid - da_ratio))
    if nopat_next <= 0:
        raise ValueError('A positive-return stable terminal requires positive operating earnings. A loss or zero-profit terminal needs a separately supported recovery or distress model.')
    terminal = nopat_next * (1 - terminal_g / roic) / (wacc - terminal_g) / (1 + wacc) ** years
    equity = pv + terminal - net_debt - minority
    return equity / shares_cr, rows


def grid(rows, cols, row_name, col_name, f):
    head = [f"{row_name} \\ {col_name}", *[f"{c:.1%}" for c in cols]]
    return md([head, *[[f"{r:.1%}", *[sensitivity_cell(f,r,c) for c in cols]] for r in rows]])


def sensitivity_cell(function,*args):
    try:
        return f"₹{function(*args):,.0f}"
    except ValueError:
        return 'Unavailable'


def implied_margin(price, args, years=YEARS):
    """Mid-cycle EBITDA margin at which the model's value equals the price (bisection; value rises with the margin)."""
    if args[2] <= 0:
        return None
    lo, hi = max(-.9,args[4]/args[2]-1+1e-8), 3.0
    if lo >= hi or not value(*args,margin_shift=lo,years=years)[0] <= price <= value(*args,margin_shift=hi,years=years)[0]:
        return None
    for _ in range(60):
        mid_shift = (lo + hi) / 2
        lo, hi = (mid_shift, hi) if value(*args, margin_shift=mid_shift, years=years)[0] < price else (lo, mid_shift)
    return args[2] * (1 + (lo + hi) / 2)


def build(symbol, name, group, valuation_day, peers, cfg):
    c, s = peers[symbol]["capture"], peers[symbol]["series"]
    t = c["tables"]
    pl = t["profit-loss"][0]
    col = {h: i for i, h in enumerate(pl[0])}
    row = {r[0]: r for r in pl}
    period = "TTM" if "TTM" in col else pl[0][-1]
    sales_ttm, op_ttm = n(row["Sales"][col[period]]), n(row["Operating Profit"][col[period]])
    fy = [h for h in pl[0][1:] if h.startswith("Mar")]
    opm_hist = [n(row["OPM %"][col[h]]) for h in fy if n(row["OPM %"][col[h]]) is not None]
    short = len(opm_hist) < 3 or c["ttm_periods"] < 4 or symbol in cfg["no_model"]
    N = cfg["normal"]
    Y, cap_g = cfg.get("years", YEARS), cfg.get("growth_cap", 0.12)  # forecast years and the most starting growth allowed
    V = functools.partial(value, years=Y)
    mid = sum(opm_hist) / len(opm_hist) if opm_hist else None
    cagr3 = n(c["summary_cards"][0][2][1])
    growth = min(max(cagr3 if cagr3 is not None else 0.06, 0.02), cap_g)
    last = date(2026, 3, 31)
    net_debt, minority, derived_minority, missing = equity_bridge(s, last)
    dep = n(row["Depreciation"][col["Mar 2026"]]) or 0
    sales_fy = n(row["Sales"][col["Mar 2026"]]) or sales_ttm
    capex = (nse.year(s, "PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities", last) or 0)
    da_ratio, capex_ratio = dep / sales_fy, capex / sales_fy
    capital_inputs = [nse.instant(s, "EquityShareCapital", last), nse.instant(s, "OtherEquity", last),
                      minority, net_debt]
    capital = sum(capital_inputs) if None not in capital_inputs else None
    sales_to_capital = max(sales_fy / capital, 0.5) if capital and capital > 0 else 2.0
    roce_hist = [n(x) for x in next(r for r in t["ratios"][0] if r[0] == "ROCE %")[1:] if n(x) is not None]
    reg = peers[symbol]["registry"]
    vtype, _ = resolve_valuation_type(reg["sector"], reg["subtype"], reg["valuation_type_override"])
    wacc = WACC.get(vtype, 0.125)
    # Analyst scenario seed, not a measured after-tax incremental return:
    # the captured historical accounting ROCE is pre-tax and may include other income.
    roic = min(max(sum(roce_hist) / len(roce_hist) if roce_hist else wacc, wacc), 0.25)
    price = n(c["headline_ratios"]["Current Price"])
    shares = c["shares_crore"]
    mcap = price * shares
    ev = None if missing else mcap + net_debt + minority
    peers[symbol]["screen"] = [name.replace(" Ltd", ""), f"{price:,.2f}", money(mcap), c["headline_ratios"]["Stock P/E"],
                               "-" if short or ev is None or not op_ttm else f"{ev / op_ttm:.1f}",
                               "–" if short or not sales_ttm else f"{op_ttm / sales_ttm:.1%}", "–" if short else f"{mid:.1%}",
                               c["headline_ratios"]["ROCE"] or "–", c["headline_ratios"]["ROE"] or "–",
                               "-" if short or net_debt is None or not op_ttm else f"{net_debt / op_ttm:.1f}x", c["summary_cards"][0][3][1] or "-"]

    out = [f"# {name}: analysis"]
    h = c["headline_ratios"]
    out += ["## Profile and quote",
            f"Price is the official NSE close on {c['quote_timestamp_text'].replace(' close', '')}. Figures are "
            f"{'standalone' if symbol in cfg['standalone'] else 'consolidated'}, from the company's NSE filings.", "",
            md([["Measure", "Value"], *[[k, v] for k, v in h.items()]]), "",
            md([["Growth", "5 years", "3 years", "Last year"],
                ["Sales (compounded)", *[x[1] for x in c["summary_cards"][0][1:]]],
                ["Net profit (compounded)", *[x[1] for x in c["summary_cards"][1][1:]]]])]
    for title, key in [("Quarterly", "quarters"), ("Annual", "profit-loss"), ("Balance sheet", "balance-sheet"), ("Cash flow", "cash-flow")]:
        note = {"Quarterly": "Operating profit is sales minus operating expenses (EBITDA). Other income includes exceptional items, so a one-off gain or charge shows up there.",
                "Annual": ("TTM is the last four reported quarters. " if c["ttm_periods"] == 4 else
                           "A complete consecutive trailing year is unavailable; no TTM calculation is shown. ") +
                          "EPS is as filed in each year, not adjusted for later share splits or bonus issues.",
                "Balance sheet": "Half-yearly, from the results filings; balance sheets entered the XBRL results in FY23.",
                "Cash flow": "Free cash flow is cash from operations minus spending on property, plant and equipment."}[title]
        out += [f"## {title}", md(t[key][0], "₹ crore"), "", note]
    if short or missing:
        out += ["## Ratios", md(t["ratios"][0]), ""]
        if symbol in cfg["custom"]:
            out += cfg["custom"][symbol]
        elif missing:
            reason = ("The March 2026 enterprise-to-equity bridge lacks verified filing inputs: "
                      + ", ".join(missing) + ". The available inputs cannot establish a value per share.")
            out += ["## Forecast", reason, "## Valuation", reason, "## Scenarios", reason]
        else:
            reason = (f"The available filings do not establish a comparable {N} margin. "
                      "A numeric value per share would turn a short or disrupted history into a false normal year.")
            out += ["## Forecast", reason, "## Valuation", reason, "## Scenarios", "No numeric bear or bull cases are shown until a comparable operating history supports the base case."]
        return finish(out, symbol, s, c, cfg)
    try:
        per_share, rows = V(sales_ttm, op_ttm / sales_ttm, mid, growth, da_ratio, sales_to_capital, roic, wacc, net_debt, minority, shares)
    except ValueError as error:
        reason='This saved operating scenario is unavailable: '+str(error)
        out += ['## Forecast',reason,'## Valuation',reason,'## Scenarios',
                'No numeric scenarios are supplied without a supported terminal operating state.']
        return finish(out,symbol,s,c,cfg)
    ratios = t["ratios"][0]
    extra = [["Operating margin (EBITDA / sales)", *[row["OPM %"][col[m]] if m in col else "" for m in ratios[0][1:]]],
             ["Net debt / EBITDA", *[""] * (len(ratios[0]) - 2), f"{net_debt / n(row['Operating Profit'][col['Mar 2026']]):.1f}x"]]
    out += ["## Ratios", md([["Ratio"] + ratios[0][1:], *ratios[1:], *extra]), "",
            f"{N.capitalize()} operating margin (average of FY{fy[0][-2:]}–FY26): **{mid:.1%}**, against {op_ttm / sales_ttm:.1%} over the last four quarters. "
            + cfg["ratio_note"]]
    out += ["## Forecast",
            "Illustrative analyst model, **not management guidance**. Revenue grows at the company's three-year sales growth "
            f"(kept between 2% and {cap_g:.0%}; here {growth:.1%}) fading to {TERMINAL_G:.0%}; the EBITDA margin moves from the last four quarters "
            f"({op_ttm / sales_ttm:.1%}) to its {N} average ({mid:.1%}) over {WORDS[Y]} years; depreciation keeps its FY26 share of sales ({da_ratio:.1%}); "
            f"each extra ₹1 of revenue is assumed to need ₹{1 / sales_to_capital:.2f} of new capital (assumed sales-to-capital = {sales_to_capital:.2f}; seeded from FY26 book capital with a 0.5 floor or 2.0 default, not a verified incremental investment forecast); cash tax {TAX:.0%} on positive EBIT only, without modeled loss refunds or loss-carryforward tax savings. "
            f"After year {Y}, growth is {TERMINAL_G:.0%} a year and the assumed after-tax return on new capital is {roic:.1%}. "
            "Its saved seed is clamped historical pre-tax accounting ROCE, which may include non-operating income; this is not a verified after-tax incremental return. "
            "The positive-return terminal requires positive operating earnings; unsupported terminal cases are unavailable.", "",
            md([["₹ crore", *[f"Year {r[0]}" for r in rows]],
                ["Revenue", *[money(r[1]) for r in rows]], ["Growth", *[f"{r[2]:.1%}" for r in rows]],
                ["EBITDA margin", *[f"{r[3]:.1%}" for r in rows]], ["EBITDA", *[money(r[4]) for r in rows]],
                ["Free cash flow to the firm", *[money(r[5]) for r in rows]]])]
    upside = per_share / price - 1
    args = (sales_ttm, mid, mid, growth, da_ratio, sales_to_capital, roic, wacc, net_debt, minority, shares)
    implied = implied_margin(price, (sales_ttm, op_ttm / sales_ttm) + args[2:], Y)
    margin_text = ('Unavailable within the supported profitable-terminal range' if implied is None else
                   f"{implied:.1%}" if implied <= 0.6 else "above 60%: margins alone cannot explain the price")
    out += ["## Valuation",
            md([["Item", "Value", "What it means"],
                ["Discount rate", f"{wacc:.1%}", f"Return investors need for a {vtype.replace('_', ' ').lower()} business"],
                ["Net debt (Mar 2026)", money(net_debt), "Borrowings minus cash and current investments (₹ crore)"],
                ["Minority interest (Mar 2026)", f"{minority:,}" if 0 < abs(minority) < 1 else money(minority),
                 "Derived as reported total equity less equity attributable to owners of the parent (₹ crore, book value)"
                 if derived_minority else "Share of subsidiaries owned by others (₹ crore, book value)"],
                [f"Return on new capital after year {Y}", f"{roic:.1%}", "Assumed after-tax incremental return; seed is clamped pre-tax accounting ROCE, not a verified tax/operating return bridge"],
                ["Value per share (base case)", f"₹{per_share:,.0f}", "Present value of the forecast cash flows and the terminal value, less net debt and minority interest"],
                ["Price", f"₹{price:,.2f}", f"NSE close, {c['quote_timestamp_text'].replace(' close', '')}"],
                ["Value vs price", f"{upside:+.1%}", "Positive means the model values the shares above the price"],
                [f"{N.capitalize()} margin the price implies", margin_text, f"Normal-year EBITDA margin needed for the model to reach today's price, vs {mid:.1%} on average since FY{fy[0][-2:]}"],
                ["EV / EBITDA (last four quarters)", f"{ev / op_ttm:.1f}x", "Enterprise value ÷ EBITDA"],
                [f"EV / {N} EBITDA", f"{ev / (sales_ttm * mid):.1f}x", "The same at a normal-year margin" + cfg["ev_note"]]]), "",
            "Model outputs, not price targets. A price-implied margin above the company's history means the market expects " + cfg["upside_reason"] + ". When the return on capital is close to the discount rate, "
            "growth adds little value, and the model can value shares well below their price.", "",
            "### Value per share, ₹: discount rate × terminal growth",
            grid([wacc - 0.01, wacc, wacc + 0.01], [TERMINAL_G - 0.01, TERMINAL_G, TERMINAL_G + 0.01], "Discount rate", "Terminal growth",
                 lambda w, tg: V(args[0], op_ttm / sales_ttm, *args[2:7], w, *args[8:], terminal_g=tg)[0]), "",
            f"### Value per share, ₹: {N} margin × return on new capital",
            grid([mid * 0.8, mid, mid * 1.2], ([roic - 0.05, roic, roic + 0.05] if roic - 0.05 >= wacc else [roic, roic + 0.05, roic + 0.10]), f"{N.capitalize()} margin", "Return on new capital",
                 lambda m, r: V(args[0], op_ttm / sales_ttm, m, *args[3:6], r, *args[7:])[0])]
    sc = [[label, f"{mid * (1 + ms):.1%}", f"{growth + gs:.1%}",
           sensitivity_cell(lambda:V(sales_ttm, op_ttm / sales_ttm, mid, growth, da_ratio, sales_to_capital, roic, wacc, net_debt, minority, shares, ms, gs)[0])]
          for label, ms, gs in SCENARIOS]
    sc = [r + [f"{n(r[3]) / price - 1:+.1%}" if r[3] != 'Unavailable' else 'Unavailable'] for r in sc]
    out += ["## Scenarios", md([["Case", f"{N.capitalize()} margin", "Starting growth", "Value per share", "vs price"], *sc]), "",
            f"Bear and bull cases move the {N} margin by 25% either way and starting growth by 4 percentage points; "
            "the mild cases move them half as much. Unavailable cells require a separately supported terminal recovery or distress model; no zero floor is inferred. " + cfg["scenario_note"]]
    return finish(out, symbol, s, c, cfg)


def finish(out, symbol, s, c, cfg):
    out += ["## Reconciliation", md([["Check", "Source", "Company / filing value", "Recomputed", "Status"], *checks(symbol, s, c, cfg)]), "",
            "Each figure is recomputed from the NSE XBRL filings every time this view is built. OPEN marks a figure that does not agree within 1%."]
    rating = [x for x in json.loads((NEWS / f"{symbol}.json").read_text(encoding="utf-8")) if x["group"] == "Ratings"][:6]
    docs = c["documents"][:8]
    out += ["## Research", "### Credit rating actions filed with NSE"]
    if rating:
        for x in rating:
            out += [f"#### NSE filing · {x['date'][:10]}", md([["Field", "Detail"], ["Date", x["date"][:10]],
                        ["Original source", f"[Open filing]({x['pdf']})"]]),
                    "", md([["Summary", "Detail"], ["Credit rating action", x.get("summary") or x["text"]]]), ""]
    else:
        out += ["No rating action filed in the last 12 months."]
    out += ["### Company documents", md([["Document", "Original source"],
                                          *[[d["label"], f"[Open original]({d['url']})"] for d in docs]])]
    return "\n".join(out) + "\n"


def checks(symbol, s, c, cfg):
    out = []
    for metric, tag in [("Sales", "RevenueFromOperations"), ("Net profit", "ProfitLossForPeriod")]:
        qs = [nse.quarter(s, tag, e) for e in (date(2025, 6, 30), date(2025, 9, 30), date(2025, 12, 31), date(2026, 3, 31))]
        year = nse.year(s, tag, date(2026, 3, 31))
        if None in qs or year is None:
            continue
        note = cfg["explained"].get((symbol, f"FY26 {metric.lower()}"))
        st = status(year, sum(qs))
        out.append([f"FY26 {metric.lower()}: four quarters add up to the year" + (f". {note}" if note and st == "OPEN" else ""),
                    "NSE XBRL", money(year), money(sum(qs)), "EXPLAINED" if note and st == "OPEN" else st])
    last = date(2026, 3, 31)
    a, l = nse.instant(s, "Assets", last), nse.instant(s, "EquityAndLiabilities", last)
    if a and l:
        out.append(["Balance sheet balances (Mar 2026)", "NSE XBRL", money(a), money(l), status(a, l)])
    if symbol in cfg["figures"]:
        label, cols, figure = cfg["figures"][symbol]
        q = {h: n(v) for h, v in zip(c["tables"]["quarters"][0][0][1:], c["tables"]["quarters"][0][1][1:])}
        got = sum(q[x] for x in ((cols,) if isinstance(cols, str) else cols))
        out.append([label, "Company filing", money(figure), money(got), status(figure, got)])
    return out


# A check that cannot agree for a known reason is shown as EXPLAINED with the reason.
EXPLAINED = {("VEDL", "FY26 sales"): "Q1–Q2 FY26 were filed before the demerger and include aluminium and steel; the annual "
             "figure restates those businesses as discontinued, so the quarters cannot add up to it."}


def status(a, b):
    return "PASS" if abs(a - b) <= max(abs(a) * 0.01, 1) else "OPEN"


def run(cfg):
    import csv
    reg = {r["ticker"].removesuffix(".NS"): r for r in csv.DictReader((ROOT / "companies" / "registry.csv").open(encoding="utf-8"))}
    day = max(d for d in (date.today() - timedelta(days=b) for b in range(10)) if cap._has_bhav(cfg["anchor"], d))
    cfg["out"].mkdir(parents=True, exist_ok=True)
    peers = {}
    for group, cos in cfg["groups"].items():
        for symbol, name in cos.items():
            cap.NAMES[symbol] = name
            consolidated = symbol not in cfg["standalone"]
            peers[symbol] = {"capture": cap.capture(symbol, day, consolidated),
                             "series": nse.series(symbol, consolidated, since=cap.YEARS[0]), "registry": reg[symbol]}
    texts = {sym: build(sym, name, group, day, peers, cfg) for group, cos in cfg["groups"].items() for sym, name in cos.items()}
    head = ["Company", "Price (₹)", "Market cap (₹ crore)", "P/E", "EV / EBITDA", "Operating margin (last 4 quarters)",
            f"{cfg['normal'].capitalize()} margin", "ROCE", "ROE", "Net debt / EBITDA", "Sales growth last year"]
    for group, cos in cfg["groups"].items():
        screen = "\n".join(["## Peer screen", f"{group} companies covered by Artha, from NSE filings and the NSE close.", "",
                            md([head, *[peers[x]["screen"] for x in cos]])]) + "\n"
        for sym in cos:
            (cfg["out"] / f"{sym}.md").write_text(texts[sym] + screen, encoding="utf-8")
            print("wrote", sym, flush=True)


# Adani Enterprises' businesses need a sum of the parts, not one metals model.
ADANI = ["## Forecast", "Model airports, roads, new energy, primary industries and mining services separately. "
         "The filed presentation reports bucket EBITDA but not a reconciled forecast for each asset; no consolidated metals-margin forecast is shown.",
         "## Valuation", "A sum of the parts needs each business's sustainable cash flow, ownership share, asset-level net debt and holding-company claims. "
         "The H1 FY27 EBITDA buckets in Segment mix are a starting point, not enterprise values. A single steel multiple or group DCF would be misleading.",
         "## Scenarios", md([["Driver", "Bear case", "Bull case"],
                             ["Core infrastructure", "Slower airport and new-energy ramp", "Faster utilisation and cash conversion"],
                             ["Primary industry", "Copper ramp stalls or commodity prices fall", "Copper volume and processing spread rise"],
                             ["Mining services", "Contract volumes weaken", "Contract volumes recover"]])]
# What differs between sectors: the word for a normal year's margin, companies without a comparable history, and checks.
METALS = {"out": OUT, "groups": GROUPS, "anchor": "TATASTEEL", "normal": "mid-cycle",
          "ratio_note": "For a metals company the gap between the two says how far today's profit sits above or below a normal year.",
          "ev_note": "; high at a cycle peak", "upside_reason": "a stronger cycle, or is paying for expansion plans the model only partly captures",
          "scenario_note": "Commodity prices drive the margin, so these cases are mainly price cases.",
          "no_model": {"NSLNISP", "VISL", "ADANIENT"},  # commissioning, demerger and conglomerate mixes are not a comparable metals cycle
          "standalone": {"NSLNISP"},  # NMDC Steel files standalone results only
          "custom": {"ADANIENT": ADANI}, "figures": COMPANY_FIGURES, "explained": EXPLAINED}


def main():
    run(METALS)

if __name__ == "__main__":
    # Margins at mid-cycle, sales-to-capital 2, new capital earning 15%, no debt: check by hand.
    v, rows = value(100.0, 0.2, 0.2, 0.05, 0.05, 2.0, 0.15, 0.12, 0.0, 0.0, 1.0)
    assert [round(r[2], 4) for r in rows] == [0.05] * YEARS and abs(rows[0][5] - (105 * 0.15 * 0.75 - 5 / 2)) < 1e-9
    tv = rows[-1][1] * 1.05 * 0.15 * 0.75 * (1 - 0.05 / 0.15) / (0.12 - 0.05) / 1.12 ** YEARS
    assert abs(v - (sum(r[5] / 1.12 ** r[0] for r in rows) + tv)) < 1e-9
    assert abs(value(*(100.0, 0.2, implied_margin(10.0, (100.0, 0.2, 0.2, 0.05, 0.05, 2.0, 0.15, 0.12, 0.0, 0.0, 1.0)), 0.05, 0.05, 2.0, 0.15, 0.12, 0.0, 0.0, 1.0))[0] - 10.0) < 1e-6
    assert n("1,234") == 1234 and n("12%") == 0.12 and n("") is None and status(100, 100.5) == "PASS" and status(100, 102) == "OPEN"
    main()
