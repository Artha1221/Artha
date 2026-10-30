"""Capture a dated, source-linked Screener snapshot for the IT-services pilot.

Run from the repo root: python test/capture_it_services_snapshot.py
"""

import json
import re
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import requests
from bs4 import BeautifulSoup


OUT = Path(__file__).with_name("it_services_research_snapshot.json")
SYMBOLS = ("BSOFT", "ZENSARTECH", "ECLERX")
SECTIONS = ("quarters", "profit-loss", "balance-sheet", "cash-flow", "ratios", "shareholding")


def table_rows(table):
    return [[cell.get_text(" ", strip=True) for cell in row.find_all(("th", "td"))]
            for row in table.find_all("tr")]


def capture(symbol, view="consolidated/"):
    url = f"https://www.screener.in/company/{symbol}/{view}"
    response = requests.get(url, timeout=25, headers={"User-Agent": "Mozilla/5.0"})
    response.raise_for_status()
    soup = BeautifulSoup(response.text, "html.parser")
    ratios = soup.select_one("#top-ratios")
    if not ratios or not soup.select_one("#quarters table.data-table"):
        raise ValueError(f"Missing expected public financial tables for {symbol}")
    quote_match = re.search(r"₹\s*[\d,]+\s+([+-]?\d+(?:\.\d+)?)%", soup.select_one("#top").get_text(" ", strip=True))
    if not quote_match:
        raise ValueError(f"Missing dated quote change for {symbol}")
    tables = {}
    for section in SECTIONS:
        tables[section] = [table_rows(table) for table in soup.select(f"#{section} table.data-table")]
    quarter_table = soup.select_one("#quarters table.data-table")
    quarter_headers = quarter_table.find_all("tr")[0].find_all(("th", "td"))
    raw_row = next(row for row in quarter_table.find_all("tr")
                   if row.get_text(" ", strip=True).startswith("Raw PDF"))
    raw_cells = raw_row.find_all(("th", "td"))
    quarter_sources = {header.get_text(" ", strip=True): requests.compat.urljoin(url, anchor["href"])
                       for header, cell in zip(quarter_headers, raw_cells)
                       if (anchor := cell.find("a", href=True))}
    links = []
    for anchor in soup.select("#documents a[href]"):
        label = anchor.get_text(" ", strip=True)
        if label and ("Annual Report" in label or "Transcript" in label or
                      "Presentation" in label or "Rating" in label or "Result" in label):
            links.append({"label": label, "url": anchor["href"]})
    return {
        "source_url": url,
        "company_name": soup.find("h1").get_text(" ", strip=True),
        "quote_timestamp_text": soup.select_one(".ink-600.font-size-11.font-weight-500").get_text(" ", strip=True),
        "quote_change_pct": quote_match.group(1) + "%",
        "headline_ratios": {li.select_one(".name").get_text(" ", strip=True):
                            li.select_one(".value").get_text(" ", strip=True)
                            for li in ratios.select("li")},
        "summary_cards": [table_rows(table) for table in soup.select("#profit-loss table.ranges-table")],
        "quarter_sources": quarter_sources,
        "tables": tables,
        "documents": links,
    }


def main():
    snapshot = {"captured_at_ist": datetime.now(ZoneInfo("Asia/Kolkata")).isoformat(timespec="seconds"),
                "source": "Screener public consolidated company pages; values are source-reported and may be rounded",
                "companies": {symbol: capture(symbol) for symbol in SYMBOLS}}
    OUT.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Wrote {OUT}: {', '.join(snapshot['companies'])}")


if __name__ == "__main__":
    main()
