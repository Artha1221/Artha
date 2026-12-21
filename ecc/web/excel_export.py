"""Read-only company workbooks built from the public research snapshots."""

from datetime import datetime, timedelta
from io import BytesIO
import math
from pathlib import Path
import re

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

import live_market
import research_data
import research_scenarios
import valuation_bands
from research_data import DATA, read


_HEADER = PatternFill("solid", fgColor="0F172A")
_WHITE = Font(color="FFFFFF", bold=True)
_STRIPE = PatternFill("solid", fgColor="F8FAFC")
_EDGE = Side(style="thin", color="CBD5E1")
_BORDER = Border(left=_EDGE, right=_EDGE, top=_EDGE, bottom=_EDGE)
_WRAP = Alignment(vertical="center", wrap_text=True)
_NUMBER = re.compile(r"(?:₹ *)?[+−-]?(?:(?:\d+|\d{1,3}(?:,\d{2,3})*,\d{3})(?:\.\d+)?|\.\d+)%?")
_MISSING = "Not available in this snapshot."


def _write(cell, value):
    if isinstance(value, str):
        if _NUMBER.fullmatch(value):
            number = research_data.number(value.replace("−", "-"))
            if value.endswith("%"):
                cell.number_format = "0.00%"
                value = number / 100
            else:
                if value.startswith("₹"):
                    cell.number_format = '"₹"#,##0.00'
                value = number
        elif value.startswith(("=", "+", "-", "@", "\t", "\r")):
            value = "'" + value
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError("Non-finite number in company snapshot.")
    cell.value = value
    if isinstance(value, float) and cell.number_format == "General":
        cell.number_format = "#,##0.00"
    cell.border = _BORDER
    cell.alignment = _WRAP
    column = cell.parent.column_dimensions[cell.column_letter]
    width = len(f"{value:,.2f}") if isinstance(value, float) else len(str(value))
    column.width = min(48, max(column.width, width + 3))


def _table(ws, headers, rows, empty=_MISSING):
    start = ws.max_row + 2 if ws.freeze_panes else 1
    if start == 1:
        ws.freeze_panes = "A2"
    for i, row in enumerate([headers, *(rows or [(empty,)])]):
        for j, value in enumerate(row, 1):
            cell = ws.cell(start + i, j)
            _write(cell, value)
            if not i:
                cell.fill, cell.font = _HEADER, _WHITE
            elif i % 2 == 0:
                cell.fill = _STRIPE


def _snapshot(root, symbol, subtype):
    if root == DATA:
        return research_data.company(symbol, live=False), research_scenarios.public_config(symbol), research_data.screener()["rows"]

    def entry(filename):
        snapshot = read(root / filename, {})
        return snapshot.get("companies", snapshot).get(symbol, {})

    company = read(root / "research" / f"{symbol}.json", {})
    market = entry("live_market.json")
    valuation = entry("valuation.json")
    screener = read(root / "screener.json", [])
    if isinstance(screener, dict):
        screener = screener.get("rows", [])
    bars = read(root / "prices" / f"{symbol}.json", company.get("bars", []))
    papers = live_market.merge_papers(company.get("researchPapers", company.get("reports")),
                                      market.get("reports"), ref_price=bars[-1][4] if bars else None)
    consensus = market.get("consensus", company.get("analystConsensus", company.get("consensus")))
    _, ratios = research_data.statement_values(company, subtype)
    return {
        **company, **valuation, "bars": bars, "ratios": company.get("ratios", ratios),
        "researchPapers": papers, "analystConsensus": live_market.compute_consensus(consensus, papers),
        "shareholding": valuation_bands.normalize_shareholding(entry("shareholding.json") or company.get("shareholding")),
    }, valuation.get("model") or company.get("model") or {}, screener


def _summary(ws, row, company, model, screen):
    bars = company.get("bars")
    price = bars[-1][4] if bars else screen.get("price")
    date = company.get("priceDate") or research_data._bar_date(bars) or screen.get("priceDate")
    _table(ws, ("Company", "Value"), [
        ("Symbol", row[0]), ("Name", row[1]), ("Sector", row[2]), ("Subtype", row[3]),
        ("Basis", company.get("basis", "See filing")), ("EOD close (₹)", price), ("EOD date", date)])

    metrics = (("Market cap (₹ crore)", "marketCapCr"), ("P/E (x)", "pe"), ("P/B (x)", "pb"),
               ("ROE (%)", "roe"), ("ROCE (%)", "roce"), ("Operating margin (%)", "opm"),
               ("Debt / equity (x)", "de"), ("Free cash flow (₹ crore)", "fcfCr"))
    _table(ws, ("Key metrics", "Screener"), [(label, screen[k]) for label, k in metrics if screen.get(k) is not None])
    ratios = company.get("ratios")
    if ratios:
        period = max(ratios)
        _table(ws, ("Filed ratios", period), list(ratios[period].items()))

    _table(ws, ("Scenario Model Output", "Illustrative Value (₹/share)", "Output vs. CMP (%)", "Method / Inputs"),
           [("Screener base", screen["arthaFv"], screen.get("arthaUpside"), screen.get("modelMethod"))]
           if screen.get("arthaFv") is not None else [])
    cases = {item["label"]: item["value"] for item in model.get("scenarioCases", [])}
    cases.setdefault("Base", model.get("baseResult", {}).get("value"))
    scenarios = []
    for label in ("Bear", "Base", "Bull"):
        value = cases.get(label)
        upside = None
        if value is not None and price and model.get("currentComparisonAvailable", True):
            upside = (value / price - 1) * 100
        scenarios.append((label, value if value is not None else "Unavailable", upside))
    _table(ws, ("Public model scenarios", "Illustrative Value (₹/share)", "Output vs. EOD (%)"), scenarios)
    guards = {**model, **(company.get("guardrails") or {})}
    notes = [("Scenario use", "Illustrative only. No investment advice or target prices."),
             ("Method", model.get("kind") or "Unavailable")]
    for label, key in (("Reference", "period"), ("Reason", "reason"), ("Guardrails", "note"),
                       ("Comparison limit", "currentComparisonBlockedReason")):
        if guards.get(key):
            notes.append((label, guards[key]))
    notes.extend((k.replace("_", " ").title(), v) for k, v in guards.get("assumptionPolicy", {}).items())
    notes.extend((item["label"], item["reason"]) for item in model.get("scenarioCaseErrors", []))
    _table(ws, ("Model guardrails", "Details"), notes)

    bands = company.get("valuationBands") or company.get("valuation_bands") or {}
    _table(ws, ("5Y valuation bands (x)", "Current", "Median", "Mean − 1σ", "Mean + 1σ", "Percentile"),
           [(m.get("label", key), m.get("current"), m.get("median"), m.get("minus1sd"),
             m.get("plus1sd"), m.get("percentile")) for key, m in bands.get("metrics", {}).items()])
    consensus = company.get("analystConsensus")
    _table(ws, ("Analyst Consensus (₹)", "Low", "Mean", "Median", "High", "Analyst count"),
           [("Target price", *(consensus.get(k) for k in ("low", "mean", "median", "high", "analysts")))]
           if consensus else [])


def _ownership(ws, ownership):
    rows = []
    for q in ownership.get("quarters", []):
        pledge = q["pledge"]
        flag = "Unknown" if pledge is None else "Yes" if pledge > 0 else "No"
        rows.append((q["label"], q["promoters"], q["fiis"], q["diis"], q["public"], q["govt"], pledge, flag))
    _table(ws, ("Quarter", "Promoter (%)", "FII (%)", "DII (%)", "Public (%)", "Govt (%)",
                "Promoter pledge (%)", "Pledged?"), rows)
    _table(ws, ("Named Major Holders", "Group", "Holding (%)", "Pledge (%)", "As of"),
           [(h["name"], h["group"], h["pct"], h.get("pledge"), ownership.get("holdersDate"))
            for h in ownership.get("holders", [])])


def build_workbook_bytes(symbol: str, data_root: Path | None = None) -> bytes:
    symbol = symbol.upper()
    root = DATA if data_root is None else Path(data_root)
    registry = research_data.REGISTRY if root == DATA else read(root / "registry.json")
    if not isinstance(registry, list):
        raise ValueError("Missing or invalid company registry.")
    row = next((r for r in registry if r[0] == symbol), None)
    if not row or not re.fullmatch(r"[A-Z0-9][A-Z0-9&._-]*", symbol):
        raise KeyError(symbol)

    try:
        company, model, screener = _snapshot(root, symbol, row[3])
        screen = next((r for r in screener if r["symbol"] == symbol), {})
    except (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError) as exc:
        raise ValueError(f"Cannot read the company snapshot for {symbol}.") from exc

    wb = Workbook()
    wb.active.title = "Summary & Valuation"
    _summary(wb.active, row, company, model, screen)
    sections = {s["name"]: s["markdown"] for s in company.get("sections", [])}
    for name, title in (("Annual", "Annual P&L"), ("Quarterly", "Quarterly"),
                        ("Balance sheet", "Balance Sheet"), ("Cash flow", "Cash Flow")):
        ws = wb.create_sheet(title)
        tables = research_data.tables(sections.get(name, ""))
        for table in tables:
            _table(ws, table[0], table[1:])
        if not tables:
            _table(ws, (title,), [])

    _ownership(wb.create_sheet("XBRL Shareholding"), company.get("shareholding") or {})
    today = datetime.now(live_market.IST).date()
    cutoff = today - timedelta(days=live_market.REPORT_WINDOW_DAYS)
    fields = ("date", "publisher", "stance", "target", "horizon", "title", "url")
    reports = [[paper.get(k) for k in fields] for paper in company.get("researchPapers", [])
               if cutoff.isoformat() <= paper.get("date", "") <= today.isoformat()]
    _table(wb.create_sheet("Broker Reports"), ("Date", "Publisher", "Stance", "Target Price", "Horizon", "Title", "URL"),
           reports, f"No broker reports in the last {live_market.REPORT_WINDOW_DAYS} days.")
    output = BytesIO()
    wb.save(output)
    return output.getvalue()
