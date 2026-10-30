"""Render the dated three-company research view from the captured source snapshot."""

import json
import sys
from pathlib import Path


HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent))
from forecasts.operating import forecast_it_services  # noqa: E402


PROFILE = {
    "BSOFT": ("532400", "https://www.birlasoft.com/", "CK Birla Group; enterprise IT, ERP, cloud and digital transformation", "Information Technology / IT services", "BSE IT, BSE 500, Nifty MidSmallcap 400, Nifty India Digital, BSE 250 SmallCap"),
    "ZENSARTECH": ("504067", "https://www.zensar.com/", "RPG Group; application, cloud, infrastructure and experience services", "Information Technology / IT services", "BSE IT, BSE 500, Nifty Smallcap 250, Nifty India Digital, Nifty Total Market"),
    "ECLERX": ("532927", "https://eclerx.com/", "Knowledge and business process operations for financial services, communications, retail and media", "Services / BPO and KPO", "BSE 500, Nifty 500, Nifty Smallcap 250, Nifty MidSmallcap 400"),
}
BASIS = {"BSOFT": "IT services", "ZENSARTECH": "IT services", "ECLERX": "BPO/KPO, not like-for-like"}
DRIVER = {"BSOFT": "AI and ERP deal conversion", "ZENSARTECH": "Cloud and large-account conversion", "ECLERX": "Cross-sell and AI-enabled operations"}
CASES = {"BSOFT": ("FY26 USD revenue fell 6%; FY26 CFO fell to ₹481 crore", "AI/ERP wins and Q4 margin improvement"),
         "ZENSARTECH": ("FY26 constant-currency growth was only 1.7%; orders include renewals", "Cloud growth and larger FY26 order book"),
         "ECLERX": ("FY26 trade receivables rose ₹237 crore and leases are material", "FY26 sales, CFO and FCF expanded strongly")}
PRICE_MOVE = {"BSOFT": "+0.94%", "ZENSARTECH": "+2.35%", "ECLERX": "−0.80%"}
INVESTOR_HUB = {"BSOFT": "https://www.birlasoft.com/company/investors/policies-reports-filings",
                "ZENSARTECH": "https://www.zensar.com/investors/investor-corner",
                "ECLERX": "https://eclerx.com/investor-relations/"}


def cell(value):
    return str(value).replace("|", "\\|").replace("\n", " ").strip()


def markdown_table(headers, rows):
    return "\n".join(["| " + " | ".join(map(cell, headers)) + " |",
                      "|" + "|".join("---" for _ in headers) + "|"] +
                     ["| " + " | ".join(map(cell, row)) + " |" for row in rows])


def selected(table, labels, unit="₹ crore unless noted"):
    header = table[0]
    indices = [i for i, label in enumerate(header) if label in labels]
    if len(indices) != len(labels):
        raise ValueError(f"Missing expected periods: {set(labels) - set(header)}")
    return markdown_table([unit] + [header[i] for i in indices],
                          [[row[0]] + [row[i] for i in indices] for row in table[1:] if row[0] != "Raw PDF"])


def numeric(value):
    return float(str(value).replace(",", "").replace("%", "").replace("₹", "")
                 .replace("Cr.", "").replace("−", "-").strip())


def value(table, row_start, period):
    index = table[0].index(period)
    return numeric(next(row[index] for row in table[1:] if row[0].startswith(row_start)))


def pct(new, old):
    return f"{100 * (new / old - 1):+.1f}%"


MATERIAL = 0.01  # a gap above 1% (or ₹1 crore for crore amounts) is a material mismatch


def screener_value(check, company, source):
    h = source["headline_ratios"]
    if check.get("derive") == "shares_m":
        result = numeric(h["Market Cap"]) / numeric(h["Current Price"]) * 10
    elif check.get("derive") == "prior_close":
        result = numeric(h["Current Price"]) / (1 + numeric(source["quote_change_pct"]) / 100)
    else:
        table = source["tables"][check["table"]][0]
        result = value(table, check["row"], check["period"]) - sum(
            value(table, row, check["period"]) for row in check.get("minus_rows", []))
    return (result - sum(company[field] for field in check.get("minus_fields", []))
            - sum(check.get("minus_values", [])))


def short_name(company):
    return company["name"].split()[0]  # "Zensar Technologies" -> "Zensar"; keeps sheet names under 31 characters


def reconcile(company, source):
    """Compare each model input with its recorded issuer source and the Screener snapshot."""
    rows, mismatches = [], 0
    for item in company.get("reconciliation", []):
        model, unit = company[item["field"]], item["unit"]
        issuer = sum(item["components"]) * item.get("scale", 1)
        check = item.get("screener")
        screener = screener_value(check, company, source) if check else None
        tolerance = max(MATERIAL * abs(issuer), 1.0 if unit == "INR crore" else 0)
        gaps = {"source": model - issuer} | ({"Screener": model - screener} if check else {})
        bad = [f"{name} {gap / issuer:+.1%}" for name, gap in gaps.items() if abs(gap) > tolerance]
        mismatches += bool(bad)
        places = 3 if "shares" in unit else 2 if "INR per" in unit else 1
        fmt = lambda v: f"{v:,.{places}f}"  # noqa: E731
        rows.append((item["label"], item["field"], fmt(model), unit, fmt(issuer), f"{gaps['source']:+,.{places}f}",
                     f"[{item['source']}]({item['url']})", item["date"], item["adjustment"],
                     fmt(screener) if check else "n/a", f"{gaps['Screener']:+,.{places}f}" if check else "n/a",
                     check["note"] if check else "Not separately reported by Screener",
                     "MISMATCH: " + "; ".join(bad) if bad else "OK"))
    return rows, mismatches


def links(items, words):
    chosen = []
    for word in words:
        match = next((doc for doc in items if word.lower() in doc["label"].lower()), None)
        if match:
            chosen.append(f"[{cell(match['label'][:60])}]({match['url']})")
    return "; ".join(chosen) or "See source company page"


def main():
    snap = json.loads((HERE / "it_services_research_snapshot.json").read_text(encoding="utf-8"))
    fixture = json.loads((HERE / "it_services_fy26.json").read_text(encoding="utf-8"))
    companies = snap["companies"]
    assert set(companies) == set(PROFILE) and len(fixture["companies"]) == 3
    by_symbol = {company["ticker"].removesuffix(".NS"): company for company in fixture["companies"]}
    models, inputs = {}, {}
    for symbol, company in by_symbol.items():
        net_cash = (company["cash_and_current_investments_fy26_cr"] - company["borrowing_fy26_cr"] -
                    company["lease_fy26_cr"] - company.get("minority_interest_fy26_cr", 0))
        inputs[symbol] = dict(revenue_cr=company["revenue_fy26_cr"], shares_m=company["shares_fy26_m"],
                              price=company["price"], net_cash_cr=net_cash, **company["forecast"])
        models[symbol] = forecast_it_services(**inputs[symbol])
    checks = {s: reconcile(by_symbol[s], companies[s]) for s in companies if by_symbol[s].get("reconciliation")}
    banner = []
    for symbol, (rows, mismatches) in checks.items():
        name = short_name(by_symbol[symbol])
        if mismatches:
            print(f"WARNING: {name} has {mismatches} material input mismatch(es); see '{name} input reconciliation'")
            banner.append(f"**INPUT MISMATCH — {name}: {mismatches} of {len(rows)} model inputs differ from their recorded source or the Screener snapshot by more than 1% (₹1 crore for crore amounts). See the {name} input reconciliation sheet before using the forecast.**")
        else:
            banner.append(f"**Input reconciliation — {name}:** all {len(rows)} model inputs agree with the audited FY26 annual report or issuer release, the dated close and, where reported, the Screener snapshot (tolerance 1%, or ₹1 crore for crore amounts).")
    lines = ["# Three-company IT services research view — 27 October 2026", "",
             f"**Captured:** {snap['captured_at_ist']} (IST). **Statements:** consolidated; ₹ crore unless noted. **Comparable valuation date:** NSE close, 26 October 2026. Source pages can update after this capture. The full captured tables, including earlier years, are in [the source snapshot](it_services_research_snapshot.json).",
             "", *[x for line in banner for x in (line, "")], "## Profile and quote", ""]
    rows = []
    for symbol, source in companies.items():
        bse, website, description, sector, indices = PROFILE[symbol]
        h = source["headline_ratios"]
        rows.append((f"[{source['company_name']}]({source['source_url']})", symbol, bse,
                     f"[{website.split('//')[1].strip('/')}]({website})", description, sector, indices))
    lines += [markdown_table(["Company", "NSE", "BSE", "Website", "Business / group", "Sector / industry", "Index memberships"], rows), "",
              "Index lists are sourced from the linked company profiles and can change.", ""]
    quote_rows = []
    for symbol, source in companies.items():
        h = source["headline_ratios"]
        quote_rows.append((symbol, h["Current Price"], source["quote_change_pct"], " ".join(source["quote_timestamp_text"].split()),
                           h["Market Cap"], h["High / Low"], h["Stock P/E"], h["Book Value"],
                           h["Dividend Yield"], h["ROCE"], h["ROE"], h["Face Value"]))
    lines += [markdown_table(["NSE", "Price", "Move", "Quote timestamp, IST", "Market cap", "52-week H/L", "P/E", "BV/share", "Yield", "ROCE", "ROE", "Face"], quote_rows), "",
              "The quote row is an intraday Screener snapshot. The percentage move below belongs to the prior common close.", "",
              markdown_table(["NSE", "26 Oct close", "26 Oct move", "Price source"],
                             [(s, f"₹{by_symbol[s]['price']:,.2f}", PRICE_MOVE[s], f"[Close]({by_symbol[s]['sources'][-1]})") for s in companies]), "",
              "## Charts", "", "![One-year adjusted price, volume, moving averages; five-year sales and margin](it_services_charts.png)", "",
              "Chart: adjusted NSE price/volume through 26 October from Yahoo Finance; consolidated sales and OPM from the captured Screener annual tables. Adjusted historical prices can differ from the unadjusted quote, especially after eClerx's bonus issue.", "",
              "For **1M, 6M, 1Y, 3Y, 5Y, 10Y and full-history** views of price with volume and 50/200-day averages, P/E, sales and margin, EV/EBITDA, P/B and market-cap/sales, use the interactive chart on each [Birlasoft](https://www.screener.in/company/BSOFT/consolidated/), [Zensar](https://www.screener.in/company/ZENSARTECH/consolidated/) and [eClerx](https://www.screener.in/company/ECLERX/consolidated/) page. Those valuation-history series are linked rather than archived in this static snapshot.", "",
              "## Automated observations and research checks", "",
              "Screener labels its pros and cons as machine generated; confirm each against the statements. The last two columns below are our research checks.", "",
              markdown_table(["Company", "Screener-style pro", "Screener-style con", "Strongest supporting evidence", "Fact that weakens the case"], [
                  ("[Birlasoft](https://www.screener.in/company/BSOFT/consolidated/)", "Nearly debt free; dividend payer", "Weak five-year sales growth", CASES["BSOFT"][1], CASES["BSOFT"][0]),
                  ("[Zensar](https://www.screener.in/company/ZENSARTECH/consolidated/)", "Low borrowings and dividend payout", "Modest five-year sales growth", CASES["ZENSARTECH"][1], CASES["ZENSARTECH"][0]),
                  ("[eClerx](https://www.screener.in/company/ECLERX/consolidated/)", "High ROE and cash conversion", "High price/book", CASES["ECLERX"][1], CASES["ECLERX"][0])]), "",
              "The supporting and weakening facts are detailed with issuer sources in [the historical comparison](it_services_comparison.md).", "",
              "## Three-company peer screen", ""]
    peer_rows = []
    for symbol, source in companies.items():
        q = source["tables"]["quarters"][0]
        sales, old_sales = value(q, "Sales", "Jun 2026"), value(q, "Sales", "Jun 2025")
        profit, old_profit = value(q, "Net Profit", "Jun 2026"), value(q, "Net Profit", "Jun 2025")
        h = source["headline_ratios"]
        peer_rows.append((symbol, h["Current Price"], h["Stock P/E"], h["Market Cap"], h["Dividend Yield"],
                          f"{sales:,.0f}", pct(sales, old_sales), f"{profit:,.0f}", pct(profit, old_profit), h["ROCE"], BASIS[symbol]))
    import statistics
    med = [statistics.median(numeric(row[i]) for row in peer_rows) for i in (1, 2, 3, 4, 5, 6, 7, 8, 9)]
    peer_rows.append(("Three-company median", f"₹{med[0]:,.0f}", f"{med[1]:.1f}", f"₹{med[2]:,.0f} Cr", f"{med[3]:.2f}%",
                      f"{med[4]:,.0f}", f"{med[5]:+.1f}%", f"{med[6]:,.0f}", f"{med[7]:+.1f}%", f"{med[8]:.1f}%", "Mixed: 2 IT + 1 BPO/KPO"))
    stamp = " / ".join(sorted({" ".join(s["quote_timestamp_text"].split()) for s in companies.values()}))
    fy_rows = []
    for label, row_start in (("FY26 sales", "Sales"), ("FY26 net profit", "Net Profit")):
        now = [value(s["tables"]["profit-loss"][0], row_start, "Mar 2026") for s in companies.values()]
        old = [value(s["tables"]["profit-loss"][0], row_start, "Mar 2025") for s in companies.values()]
        growth = [pct(n, o) for n, o in zip(now, old)]
        fy_rows.append([label] + [x for n, g in zip(now, growth) for x in (f"{n:,.0f}", g)] +
                       [f"{statistics.median(now):,.0f}", f"{statistics.median(numeric(g) for g in growth):+.1f}%"])
    for symbol, source in companies.items():  # Screener FY26 sales must agree with the audited fixture input
        assert abs(value(source["tables"]["profit-loss"][0], "Sales", "Mar 2026") - by_symbol[symbol]["revenue_fy26_cr"]) < 1
    lines += [f"**Dates.** Price, P/E, cap and yield: Screener intraday quote, {stamp} 2026 IST (the forecast uses the 26 October close instead). "
              "P/E is on trailing-twelve-month earnings. Quarter columns: Jun 2026 quarter vs Jun 2025. ROCE and the FY26 rows: year ended 31 March 2026 vs FY25. All figures consolidated.", "",
              markdown_table(["NSE", f"Price, {stamp}", "P/E (TTM)", "Cap", "Yield", "Jun 26 qtr sales", "YoY vs Jun 25", "Jun 26 qtr profit", "YoY vs Jun 25", "ROCE (FY26)", "Comparability"], peer_rows), "",
              markdown_table(["Year ended 31 Mar 2026, ₹ crore"] + [x for s in companies for x in (s, "YoY vs FY25")] + ["Median", "Median YoY"], fy_rows), "",
              "**Comparability.** This is a **sample median**, not an industry median: eClerx is BPO/KPO while the other two are IT services, so its growth and returns are not a like-for-like benchmark. Each linked Screener peer panel supplies its own sector median, editable columns and a company-search comparison.", ""]
    for symbol, source in companies.items():
        tables = source["tables"]
        lines += [f"## {source['company_name']}: statements and ownership", "",
                  f"[Consolidated company source]({source['source_url']}) · [Jun 2026 result source]({source['quarter_sources']['Jun 2026']})", "",
                  "### Quarterly profit and loss: Jun 2025–Jun 2026", "",
                  selected(tables["quarters"][0], ["Jun 2025", "Sep 2025", "Dec 2025", "Mar 2026", "Jun 2026"]), "",
                  "The `Raw PDF` links for every quarter are in the [source page]({}).".format(source["source_url"]), "",
                  "### Annual profit and loss: FY22–FY26 and TTM", "",
                  selected(tables["profit-loss"][0], ["Mar 2022", "Mar 2023", "Mar 2024", "Mar 2025", "Mar 2026", "TTM"]), "",
                  "### Growth and return summary cards", ""]
        for card in source["summary_cards"]:
            lines.append("**{}:** {}".format(card[0][0], "; ".join(" ".join(row) for row in card[1:])))
            lines.append("")
        lines += ["### Balance sheet: FY24–FY26", "",
                  selected(tables["balance-sheet"][0], ["Mar 2024", "Mar 2025", "Mar 2026"]), "",
                  f"[Corporate actions and filings]({source['source_url']}#documents) include bonus issues, buybacks and share capital notes.", "",
                  "### Cash flow and conversion: FY22–FY26", "",
                  selected(tables["cash-flow"][0], ["Mar 2022", "Mar 2023", "Mar 2024", "Mar 2025", "Mar 2026"]), "",
                  "`CFO/EBITDA` is Screener's before-tax CFO / operating-profit measure; it differs from audited after-tax CFO / PAT and from forecast FCFF. Free cash flow is the source's reported/derived row and should be reconciled with capex before use.", "",
                  "### Operating ratios: FY22–FY26", "",
                  selected(tables["ratios"][0], ["Mar 2022", "Mar 2023", "Mar 2024", "Mar 2025", "Mar 2026"]), "",
                  "Blank operating-ratio cells mean the source did not report a meaningful value; no zero is imputed.", "",
                  "### Ownership: recent quarters", "",
                  selected(tables["shareholding"][0], ["Sep 2025", "Dec 2025", "Mar 2026", "Jun 2026", "Sep 2026"], "Percent except shareholder count"), "",
                  "### Ownership: annual filings", "",
                  selected(tables["shareholding"][1], ["Mar 2022", "Mar 2023", "Mar 2024", "Mar 2025", "Mar 2026"], "Percent except shareholder count"), "",
                  f"[Named institutional and promoter holders]({source['source_url']}#shareholding) can be expanded in the source page.", "",
                  "### Source documents", "",
                  links(source["documents"], ["Annual Report 2026", "Rating update", "Transcript", "Presentation"]), "",
                  f"[Exchange announcements and full document list]({source['source_url']}#documents) · "
                  f"[Issuer presentation and recording archive]({INVESTOR_HUB[symbol]}).", ""]
    lines += ["## Forecast and price requirements", "",
              "Illustrative analyst scenario, **not management guidance**. Forecast uses FY26 audited consolidated operating revenue, FY26 balance-sheet cash/borrowings/leases and shares, plus the 26 October close. Assumptions: 25% tax, 11.5% discount rate, 4% terminal growth, 20% terminal ROIC, and 2% first-year INR/USD depreciation. Growth fades linearly to 4% INR by FY31. [Model and tests](../forecasts/operating/it_services.py) · [Exact inputs](it_services_fy26.json) · [Historical comparability review](it_services_comparison.md).", ""]
    forecast_rows = []
    for symbol, source in companies.items():
        company, model = by_symbol[symbol], models[symbol]
        p = source["tables"]["profit-loss"][0]
        fy24, fy25, fy26 = [value(p, "Sales", year) for year in ("Mar 2024", "Mar 2025", "Mar 2026")]
        one, five = model["forecast"][0], model["forecast"][-1]
        q = source["tables"]["quarters"][0]
        q1 = value(q, "Sales", "Jun 2026")
        rest_prior = company["revenue_fy26_cr"] - value(q, "Sales", "Jun 2025")
        needed = 100 * ((one["revenue_cr"] - q1) / rest_prior - 1)
        f = company["forecast"]
        forecast_rows.append((symbol, DRIVER[symbol], pct(fy25, fy24), pct(fy26, fy25),
                              pct(one["revenue_cr"], company["revenue_fy26_cr"]),
                              pct(model["forecast"][1]["revenue_cr"], one["revenue_cr"]),
                              f"{one['revenue_cr']:,.0f} / {one['fcff_cr']:,.0f}",
                              f"{five['revenue_cr']:,.0f} / {five['fcff_cr']:,.0f}",
                              f"{f['usd_growth']:.0%}", f"{f['ebit_margin']:.1%}",
                              f"{f['reinvestment_per_incremental_revenue']:.0%}",
                              f"₹{company['price']:,.2f}", f"₹{model['price']:,.0f}",
                              pct(model["price"], company["price"]),
                              f"{model['price_implied_usd_growth']:.1%}", f"{needed:+.1f}%"))
    lines += [markdown_table(["NSE", "Driver", "FY25 growth", "FY26 growth", "FY27 growth", "FY28 growth", "FY27 revenue / FCFF", "FY31 revenue / FCFF", "Starting USD growth", "EBIT margin", "Reinvest / Δsales", "26 Oct price", "Model value", "Value vs price", "Price-implied USD growth", "Q2–Q4 FY27 needed YoY"], forecast_rows), "",
              "The FY27 sales path is **checked against** the known June 2026 quarter by showing what the remaining three quarters must deliver; the model itself does not separately forecast quarters. Price-implied USD growth varies only the initial growth assumption and holds margins, discount rate, terminal assumptions and cash fixed. It is a stress indicator. About two-thirds of operating value comes from the terminal estimate; each company's valuation sensitivity sheet shows how far that moves the value. FY26 cash is not rolled to the October price date, and future share issuance or acquisitions are omitted.", "",
              "**Research priority:** Birlasoft's 28 October 2026 Q2 result should test whether deal wins reverse the USD revenue decline and whether CFO/receivables improve. Zensar's Q2 call is scheduled for 29 October. eClerx has the strongest FY26 expansion but the largest gap between price and this scenario. See the linked source document panels for result-date updates.", ""]
    for symbol, (rows, mismatches) in checks.items():
        company = by_symbol[symbol]
        lines += [f"## {short_name(company)} input reconciliation", "",
                  "Model value is the figure in [the forecast inputs](it_services_fy26.json). Source value is recomputed from the recorded filing components every time this view is built, so an edited input, or a re-captured Screener snapshot that disagrees, is flagged in red in the Status column and in a banner on the first sheet. "
                  "Material means a gap above 1%, or above ₹1 crore for crore amounts (Screener rounds to ₹1 crore). Annual-report source dates are the board approval dates of the audited consolidated statements, which report amounts in ₹ million. Screener cross-checks use the 27 October 14:35 IST capture.", "",
                  markdown_table(["Input", "Model field", "Model value", "Unit", "Source value", "Model − source", "Source", "Source date",
                                  "Adjustment", "Screener cross-check", "Model − Screener", "Screener basis", "Status"], rows), "",
                  f"{mismatches} material mismatch(es) in {len(rows)} inputs.", ""]
    rate = forecast_it_services.__kwdefaults__["discount_rate"]
    for symbol in checks:
        company, model, base = by_symbol[symbol], models[symbol], inputs[symbol]

        def grid(row_key, row_values, column_key, column_values):
            return [[f"{r:.1%}"] + [f"{forecast_it_services(**base | {row_key: r, column_key: c})['price']:,.0f}"
                                    for c in column_values] for r in row_values]

        rate_rows = grid("discount_rate", (0.105, 0.115, 0.125, 0.135), "terminal_growth", (0.03, 0.04, 0.05))
        margin = company["forecast"]["ebit_margin"]
        margin_rows = grid("ebit_margin", (margin - 0.02, margin, margin + 0.02), "terminal_roic", (0.12, 0.20, 0.30))
        cells = [numeric(c) for row in rate_rows + margin_rows for c in row[1:]]
        terminal = model["enterprise_value_cr"] * model["terminal_value_share"]
        forward = [(f"31 Mar 20{26 + y['year']}", f"{y['operating_value_cr']:,.0f}", f"{base['net_cash_cr']:,.0f}",
                    f"{y['retained_fcff_cr']:,.0f}", f"{y['price']:,.0f}", f"{model['price'] * (1 + rate) ** y['year']:,.0f}")
                   for y in model["value_by_year"] if y["year"] in (1, 5)]
        payout = value(companies[symbol]["tables"]["profit-loss"][0], "Dividend Payout", "Mar 2026")
        lines += [f"## {short_name(company)} valuation sensitivity", "",
                  f"Base scenario value is ₹{model['price']:,.0f} per share, against the 26 October close of ₹{company['price']:,.2f}. Of the ₹{model['equity_value_cr']:,.0f} crore equity value, "
                  f"₹{model['enterprise_value_cr'] - terminal:,.0f} crore is explicit FY27–FY31 FCFF, ₹{terminal:,.0f} crore is the terminal estimate ({model['terminal_value_share']:.0%} of operating value) and ₹{base['net_cash_cr']:,.0f} crore is net cash. "
                  "Reconciled inputs fix the starting point only. The terminal assumptions below move the value far more than any input difference in the reconciliation.", "",
                  "### Value per share, ₹: discount rate × terminal growth", "",
                  markdown_table(["Discount rate ↓ / terminal growth →", "3.0%", "4.0%", "5.0%"], rate_rows), "",
                  "### Value per share, ₹: EBIT margin × terminal ROIC", "",
                  markdown_table(["EBIT margin ↓ / terminal ROIC →", "12%", "20%", "30%"], margin_rows), "",
                  f"Each grid changes two assumptions and holds the rest at the base scenario (11.5% discount rate, 4% terminal growth, {company['forecast']['ebit_margin']:.1%} EBIT margin, 20% terminal ROIC). "
                  f"Values range from ₹{min(cells):,.0f} to ₹{max(cells):,.0f}; {sum(c > company['price'] for c in cells)} of {len(cells)} cells exceed the close.", "",
                  "### Forward values: separate valuation at each date vs the old roll-forward", "",
                  markdown_table(["Valuation date", "Operating value at date, ₹ cr", "FY26 net cash, ₹ cr", "FCFF retained to date, ₹ cr",
                                  "Separate valuation, ₹/share", "Old roll-forward, ₹/share"], forward), "",
                  f"The earlier one- and five-year \"fair values\" were today's ₹{model['price']:,.0f} compounded at the {rate:.1%} discount rate. That is a required-return path, not a valuation: it grows at {rate:.1%} a year by construction and silently assumes all FCFF is retained and earns {rate:.1%}. "
                  "The separate valuation discounts the remaining FCFF and terminal value to each date and adds interim FCFF as cash earning nothing, before dividends or buybacks. "
                  f"Dividends and buybacks ({short_name(company)}'s FY26 dividend payout was {payout:.0f}% of profit) would lower the per-share value at the date further, with holders receiving the cash instead. Neither figure is a price target.", ""]
    output = HERE / "it_services_research_view.md"
    output.write_text("\n".join(lines), encoding="utf-8")
    assert "Three-company median" in output.read_text(encoding="utf-8")
    print(f"Wrote {output} ({len(lines)} lines; {len(companies)} companies)")


if __name__ == "__main__":
    main()
