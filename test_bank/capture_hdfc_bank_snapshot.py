"""Capture a dated Screener standalone snapshot and a regression beta for the HDFC Bank pilot.

Bank KPIs (CASA, NIM, NPAs, capital) are reported standalone, so this uses Screener's standalone page.
Run from the repo root: python test_bank/capture_hdfc_bank_snapshot.py
"""

import json
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import yfinance as yf

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "test"))
from capture_it_services_snapshot import capture  # noqa: E402
from valuation_models.cost_of_capital import estimate_beta, merge_assumptions  # noqa: E402

OUT = Path(__file__).with_name("hdfc_bank_snapshot.json")


def main():
    now = datetime.now(ZoneInfo("Asia/Kolkata"))
    beta, method = estimate_beta(yf.Ticker("HDFCBANK.NS"), yf, merge_assumptions(None))
    snapshot = {"captured_at_ist": now.isoformat(timespec="seconds"),
                "source": "Screener public standalone company page; values are source-reported and may be rounded",
                "beta": {"value": round(beta, 4), "method": method, "date": now.date().isoformat(),
                         "source": "Yahoo Finance prices via valuation_models.cost_of_capital.estimate_beta"},
                "company": capture("HDFCBANK", view="")}
    OUT.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Wrote {OUT}: beta {beta:.3f} ({method})")


if __name__ == "__main__":
    main()
