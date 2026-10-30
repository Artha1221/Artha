"""
Development pipelines for R&D companies, stored in pipelines.csv (editable in
Excel). One row per asset and indication. Columns:

    ticker      NSE symbol with .NS
    asset       code or name, e.g. "SPARC122"
    indication  disease or use
    modality    small molecule, ADC, biologic, formulation...
    phase       PRECLINICAL | PHASE1 | PHASE2 | PHASE3 | FILED | APPROVED
                (use the earlier phase for combined trials: "Phase 1b/2a" -> PHASE1)
    status      active | deprioritised | discontinued
    partner     licensee or co-developer, if any
    source      URL the row was taken from
    as_of       date the source was checked (YYYY-MM-DD)
    notes       anything a reviewer should know

Only facts go here. Judgements such as peak sales are supplied by the user at
valuation time (see valuation_models/rnd_pipeline_model.py).
"""

import csv
import os
from functools import lru_cache

PIPELINES_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "pipelines.csv")

PHASES = ("PRECLINICAL", "PHASE1", "PHASE2", "PHASE3", "FILED", "APPROVED")
STATUSES = ("active", "deprioritised", "discontinued")


@lru_cache(maxsize=1)
def load_pipelines(path: str = PIPELINES_PATH) -> dict:
    """Read pipelines.csv into {TICKER: [row, ...]}. Raises ValueError on bad rows."""
    out = {}
    if not os.path.exists(path):
        return out
    with open(path, newline="", encoding="utf-8") as fh:
        for i, row in enumerate(csv.DictReader(fh), start=2):
            row = {k: (v or "").strip() for k, v in row.items()}
            t = row.get("ticker", "").upper()
            if not t:
                continue
            if row.get("phase") not in PHASES:
                raise ValueError(f"pipelines.csv line {i}: phase {row.get('phase')!r} must be one of {PHASES}")
            if row.get("status") not in STATUSES:
                raise ValueError(f"pipelines.csv line {i}: status {row.get('status')!r} must be one of {STATUSES}")
            if not row.get("asset"):
                raise ValueError(f"pipelines.csv line {i}: asset is empty")
            row["ticker"] = t
            out.setdefault(t, []).append(row)
    return out


def pipeline_for(ticker_symbol: str) -> list:
    """Pipeline rows for one company (empty list when none are recorded)."""
    return [dict(r) for r in load_pipelines().get((ticker_symbol or "").strip().upper(), [])]
