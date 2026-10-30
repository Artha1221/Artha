"""
Classification for companies that are not in registry.csv, plus data checks
that can change how any company should be valued.

1. infer_from_vendor(info): maps the data vendor's sector/industry strings to a
   valuation type. Used only when a ticker is not in the registry, and always
   flagged so the result is not mistaken for a reviewed classification.

2. data_checks(ticker_obj, valuation_type): rules from the financial statements.
   - Negative book equity -> treat as distressed (liquidation value), unless the
     company is a financial firm or an R&D pipeline company (years of R&D losses
     often leave book equity negative; the pipeline model judges them by cash
     runway instead).
   - Free cash flow negative in each of the last three years -> a DCF is not
     meaningful (checked only for types valued with a DCF) (CFA L2, B3 p22: FCF models suit firms whose free cash flow
     tracks profitability; residual income is preferred for persistently
     negative FCF).
   - Interest coverage below 1 -> flag only.
"""

import pandas as pd

try:
    from .taxonomy import FINANCIAL_TYPES, VALUATION_TYPES
except ImportError:  # loaded as a top-level module
    from taxonomy import FINANCIAL_TYPES, VALUATION_TYPES

# Types where negative book equity does not mean distress.
NO_DISTRESS_OVERRIDE = set(FINANCIAL_TYPES) | {"RND_PIPELINE"}


def _contains(text, *words):
    text = (text or "").lower()
    return any(w.lower() in text for w in words)


def infer_from_vendor(info: dict):
    """Return (valuation_type, sector, reason) from the vendor's sector and industry."""
    info = info or {}
    sector = info.get("sector") or ""
    industry = info.get("industry") or ""

    if sector == "Financial Services" or _contains(industry, "bank", "insurance", "credit", "asset management",
                                                   "capital markets", "mortgage"):
        if _contains(industry, "bank"):
            vt = "BANK"
        elif _contains(industry, "insurance - life"):
            vt = "LIFE_INSURER"
        elif _contains(industry, "insurance"):
            vt = "GENERAL_INSURER"
        elif _contains(industry, "asset management", "capital markets"):
            vt = "ASSET_MANAGER"
        else:
            vt = "NBFC"
        return vt, sector or "Financial Services", f"vendor industry '{industry or sector}'"

    if sector == "Real Estate" or _contains(industry, "real estate", "reit"):
        vt = "RENTAL_REAL_ESTATE" if _contains(industry, "reit") else "REALTY_DEVELOPER"
        return vt, sector or "Real Estate", f"vendor industry '{industry or sector}'"

    if _contains(industry, "oil & gas e&p", "coking coal", "thermal coal", "other industrial metals & mining",
                 "gold", "silver", "other precious metals"):
        return "RESOURCE_RESERVES", sector, f"vendor industry '{industry}'"
    if _contains(industry, "steel", "aluminum", "aluminium", "building materials", "copper",
                 "oil & gas refining & marketing"):
        return "CYCLICAL_COMMODITY", sector, f"vendor industry '{industry}'"
    if _contains(industry, "oil & gas integrated", "conglomerates"):
        return "CONGLOMERATE", sector, f"vendor industry '{industry}'"
    if sector == "Utilities":
        if _contains(industry, "regulated"):
            return "REGULATED_UTILITY", sector, f"vendor industry '{industry}'"
        if _contains(industry, "renewable"):
            return "INFRA_ASSETS", sector, f"vendor industry '{industry}'"
        return "OPERATING", sector, f"vendor industry '{industry}'"
    if _contains(industry, "internet content", "internet retail"):
        return "PLATFORM_GROWTH", sector, f"vendor industry '{industry}'"

    if sector or industry:
        return "OPERATING", sector, f"vendor industry '{industry or sector}'"
    return "OPERATING", "", "no sector data; assumed an operating company"


def _row(stmt, keys):
    if stmt is None or getattr(stmt, "empty", True):
        return None
    for k in keys:
        if k in stmt.index:
            r = stmt.loc[k]
            if isinstance(r, pd.DataFrame):
                r = r.iloc[0]
            r = pd.to_numeric(r, errors="coerce")
            r = r[sorted(r.index)]  # oldest -> newest
            if r.notna().any():
                return r
    return None


def data_checks(ticker_obj, valuation_type: str) -> dict:
    """
    Run statement-based checks. Returns:
      {"force_type": str | None, "dcf_not_meaningful": bool, "flags": [str]}
    Checks that cannot run (missing data) are skipped silently.
    """
    out = {"force_type": None, "dcf_not_meaningful": False, "flags": []}
    is_financial = valuation_type in FINANCIAL_TYPES
    uses_dcf = VALUATION_TYPES.get(valuation_type, {}).get("current_model") == "DCF"

    try:
        bal = ticker_obj.balance_sheet
    except Exception:
        bal = None
    try:
        cf = ticker_obj.cashflow
    except Exception:
        cf = None
    try:
        inc = ticker_obj.income_stmt
    except Exception:
        inc = None

    equity = _row(bal, ["Stockholders Equity", "Common Stock Equity"])
    if (equity is not None and equity.dropna().size and float(equity.dropna().iloc[-1]) < 0
            and valuation_type not in NO_DISTRESS_OVERRIDE):
        out["force_type"] = "DISTRESSED"
        out["flags"].append("Negative book equity in the latest year: valued as distressed (liquidation value)")

    if not is_financial:
        ocf = _row(cf, ["Operating Cash Flow", "Cash Flow From Continuing Operating Activities"])
        capex = _row(cf, ["Capital Expenditure"])
        fcf = _row(cf, ["Free Cash Flow"])
        if fcf is None and ocf is not None and capex is not None:
            fcf = ocf - capex.abs()
        if fcf is not None and uses_dcf:
            last3 = fcf.dropna().iloc[-3:]
            if len(last3) == 3 and (last3 < 0).all():
                out["dcf_not_meaningful"] = True
                out["flags"].append("Free cash flow negative in each of the last 3 years: a DCF is not meaningful")

        ebit = _row(inc, ["Operating Income", "EBIT"])
        interest = _row(inc, ["Interest Expense", "Interest Expense Non Operating"])
        if ebit is not None and interest is not None:
            e, i = ebit.dropna(), interest.dropna().abs()
            if len(e) and len(i) and float(i.iloc[-1]) > 0 and float(e.iloc[-1]) / float(i.iloc[-1]) < 1:
                out["flags"].append("Operating profit does not cover interest (interest coverage below 1)")

    return out
