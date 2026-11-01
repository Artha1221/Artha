"""
Company registry: one reviewed profile per company, stored in registry.csv
(editable in Excel). Columns:

    ticker                   NSE symbol with .NS
    name                     company name
    sector                   NSE's official sector, e.g. "Healthcare"
    subtype                  a key from taxonomy.SUBTYPES, e.g. "API_BULK"
    valuation_type_override  optional key from taxonomy.VALUATION_TYPES; leave blank
                             to use taxonomy.SECTOR_RULES or the subtype's default
    notes                    why the company is classified this way

get_profile() returns the profile for any ticker: from the registry when
listed, otherwise inferred from the data vendor's industry (and flagged).
"""

import csv
import os
from dataclasses import dataclass, field
from functools import lru_cache

try:
    from .taxonomy import SUBTYPES, VALUATION_TYPES, resolve_valuation_type
    from .classifier import infer_from_vendor
except ImportError:  # loaded as a top-level module
    from taxonomy import SUBTYPES, VALUATION_TYPES, resolve_valuation_type
    from classifier import infer_from_vendor

REGISTRY_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "registry.csv")


@dataclass
class CompanyProfile:
    ticker: str
    name: str
    sector: str
    subtype: str            # "" when inferred
    valuation_type: str
    source: str             # "registry" | "registry override" | "registry sector rule" | "inferred"
    notes: str = ""
    flags: list = field(default_factory=list)

    @property
    def valuation_info(self) -> dict:
        return VALUATION_TYPES[self.valuation_type]

    @property
    def forecast_driver(self) -> str:
        return SUBTYPES[self.subtype]["forecast_driver"] if self.subtype else ""

    def as_dict(self) -> dict:
        info = self.valuation_info
        return {
            "ticker": self.ticker,
            "name": self.name,
            "sector": self.sector,
            "subtype": self.subtype,
            "subtype_label": SUBTYPES[self.subtype]["label"] if self.subtype else "",
            "valuation_type": self.valuation_type,
            "valuation_type_label": info["label"],
            "ideal_methods": list(info["ideal_methods"]),
            "current_model": info["current_model"],
            "forecast_driver": self.forecast_driver,
            "classification_source": self.source,
            "notes": self.notes,
            "flags": list(self.flags),
        }


def _normalise(ticker: str) -> str:
    return (ticker or "").strip().upper()


@lru_cache(maxsize=1)
def load_registry(path: str = REGISTRY_PATH) -> dict:
    """Read registry.csv into {TICKER: row dict}. Raises ValueError on bad rows."""
    rows = {}
    with open(path, newline="", encoding="utf-8") as fh:
        for i, row in enumerate(csv.DictReader(fh), start=2):
            t = _normalise(row.get("ticker"))
            if not t:
                continue
            if t in rows:
                raise ValueError(f"registry.csv line {i}: duplicate ticker {t}")
            if row.get("subtype") not in SUBTYPES:
                raise ValueError(f"registry.csv line {i}: unknown subtype {row.get('subtype')!r} for {t}")
            override = (row.get("valuation_type_override") or "").strip()
            if override and override not in VALUATION_TYPES:
                raise ValueError(f"registry.csv line {i}: unknown valuation type {override!r} for {t}")
            rows[t] = {k: (v or "").strip() for k, v in row.items()}
    return rows


def registered_tickers() -> set:
    return set(load_registry())


def tickers_with_valuation_type(*valuation_types) -> set:
    """All registry tickers whose resolved valuation type is one of the given types."""
    out = set()
    for t, row in load_registry().items():
        vt, _ = resolve_valuation_type(row["sector"], row["subtype"], row["valuation_type_override"])
        if vt in valuation_types:
            out.add(t)
    return out


def get_profile(ticker_symbol: str, ticker_obj=None) -> CompanyProfile:
    """Profile from the registry, or inferred from the vendor's industry when not listed."""
    t = _normalise(ticker_symbol)
    row = load_registry().get(t)
    if row:
        vt, source = resolve_valuation_type(row["sector"], row["subtype"], row["valuation_type_override"])
        return CompanyProfile(
            ticker=t, name=row["name"], sector=row["sector"], subtype=row["subtype"],
            valuation_type=vt, source=source,
            notes=row["notes"],
        )

    info = {}
    if ticker_obj is not None:
        try:
            info = ticker_obj.info or {}
        except Exception:
            info = {}
    vt, sector, reason = infer_from_vendor(info)
    return CompanyProfile(
        ticker=t, name=info.get("longName") or info.get("shortName") or t, sector=sector or "",
        subtype="", valuation_type=vt, source="inferred",
        flags=[f"Not in the company registry; type inferred from {reason}. Add it to companies/registry.csv to review."],
    )
