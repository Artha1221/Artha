"""
Valuation for R&D pipeline companies (e.g. SPARC): businesses whose value lies
in products still in development, with zero or negative cash flows today.
A DCF, P/E or residual income model is not meaningful for them, because every
rupee of value depends on future approvals.

Two layers:

1. pipeline_profile()  - automatic, from filings and market data only.
   - Market-implied pipeline value = market cap - net cash: what the market is
     paying for the pipeline.
   - Reverse rNPV: what the lead asset would have to be worth if approved to
     justify that price.
   - Cash runway, share dilution, R&D intensity, revenue trend.
   No fair value is produced: that needs judgements (peak sales) the data
   cannot supply.

2. rnpv_valuation()    - risk-adjusted NPV with the user's inputs.
   For each asset: probability of approval x value if approved - remaining
   development cost. Then add net cash and subtract corporate overheads.

Default probabilities and timelines by phase are the all-indication figures from
BIO, Informa Pharma Intelligence and QLS, "Clinical Development Success Rates
2011-2020" (2021): Phase I->II 52.0%, II->III 28.9%, III->NDA/BLA 57.8%,
NDA/BLA->approval 90.6% (7.9% from Phase I); mean durations 2.3, 3.6, 3.3 and
1.3 years. They vary a lot by disease area (oncology is lower), so override them
per asset where you know better.

The discount rate defaults to the CAPM cost of equity. No extra "biotech
premium" is added: trial risk is already in the probabilities, and adding it
to the rate as well would count it twice.
"""

import math
import re

import numpy as np
import pandas as pd

try:
    from .cost_of_capital import CRORE, merge_assumptions, estimate_beta, capm_cost_of_equity
except ImportError:  # loaded as a top-level module
    from cost_of_capital import CRORE, merge_assumptions, estimate_beta, capm_cost_of_equity

PHASES = ("PRECLINICAL", "PHASE1", "PHASE2", "PHASE3", "FILED", "APPROVED")

# (probability of moving to the next stage, mean years in the stage)
PHASE_TRANSITIONS = {
    "PHASE1": (0.520, 2.3),
    "PHASE2": (0.289, 3.6),
    "PHASE3": (0.578, 3.3),
    "FILED": (0.906, 1.3),
}
PHASE_SOURCE = ("BIO, Informa Pharma Intelligence & QLS, Clinical Development Success Rates "
                "2011-2020, all indications")

PIPELINE_DEFAULTS = {
    # Share of product sales kept as operating profit (before tax) when the company
    # sells the product itself. Ignored when royalty_rate is set.
    "operating_margin": 0.30,
    # Set for out-licensed assets: the company receives royalty_rate x partner sales.
    "royalty_rate": None,
    # Years from launch to peak sales (straight-line ramp).
    "years_to_peak": 5,
    # Years of sales after launch before generics end them (sales stop afterwards).
    "exclusivity_years": 10,
    # None -> CAPM cost of equity for this company.
    "discount_rate": None,
    # Corporate costs not tied to any asset, per year in Rs crore. None -> not included (flagged).
    "annual_overhead_cr": None,
    "overhead_years": 10,
}

SENSITIVITY_PEAK_MULTIPLIERS = (0.5, 0.75, 1.0, 1.25, 1.5)
SENSITIVITY_RATE_SHIFTS = (-0.02, 0.0, 0.02)


# --------------------------------------------------------------------------
# Phase helpers
# --------------------------------------------------------------------------

def normalise_phase(text) -> str:
    """Map free text such as 'Phase 1b/2a', 'Phase II' or 'NDA filed' to a PHASES key.

    Combined trials take the earlier phase (conservative).
    """
    t = (text or "").strip().lower()
    if not t:
        raise ValueError("Phase is empty")
    if t.upper() in PHASES:
        return t.upper()
    if "preclin" in t or "discovery" in t:
        return "PRECLINICAL"
    if ("approved" in t or "marketed" in t or "launched" in t
            or re.search(r"phase\s*(4|iv)\b", t)):
        return "APPROVED"
    if any(w in t for w in ("nda", "bla", "filed", "filing", "registration", "submitted")):
        return "FILED"
    m = re.search(r"phase\s*([123]|iii|ii|i)(?![a-z]{2})", t)
    if m:
        g = m.group(1)
        n = {"i": 1, "ii": 2, "iii": 3}.get(g, None) or int(g)
        return f"PHASE{n}"
    raise ValueError(f"Cannot read the phase {text!r}; use one of {PHASES}")


def phase_defaults(phase: str):
    """(probability of approval, years to launch) from the start of a phase.

    PRECLINICAL returns (None, None): the BIO study does not cover it, so the
    user must supply both.
    """
    phase = normalise_phase(phase)
    if phase == "APPROVED":
        return 1.0, 0.0
    if phase == "PRECLINICAL":
        return None, None
    order = ["PHASE1", "PHASE2", "PHASE3", "FILED"]
    prob, years = 1.0, 0.0
    for stage in order[order.index(phase):]:
        p, y = PHASE_TRANSITIONS[stage]
        prob *= p
        years += y
    return prob, years


# --------------------------------------------------------------------------
# Statement helpers (values in Rs crore, oldest -> newest)
# --------------------------------------------------------------------------

def _series(stmt, keys):
    if stmt is None or getattr(stmt, "empty", True):
        return None
    for k in keys:
        if k in stmt.index:
            r = stmt.loc[k]
            if isinstance(r, pd.DataFrame):
                r = r.iloc[0]
            r = pd.to_numeric(r, errors="coerce")
            r = r[sorted(r.index)].dropna()
            if len(r):
                return r / CRORE
    return None


def _last(series):
    return float(series.iloc[-1]) if series is not None and len(series) else None


def _year(idx):
    return str(getattr(idx, "year", idx))


def _market_data(ticker):
    """Share price and share count. No made-up fallbacks: missing data is an error."""
    price, shares = None, None
    try:
        fi = ticker.fast_info
        price = fi.get("lastPrice") or fi.get("previousClose")
        shares = fi.get("shares")
    except Exception:
        pass
    if not shares or shares <= 0 or not price or price <= 0:
        info = ticker.info or {}
        price = price or info.get("currentPrice") or info.get("regularMarketPrice")
        shares = shares or info.get("sharesOutstanding")
    if not price or price <= 0:
        raise ValueError("Share price not available")
    if not shares or shares <= 0:
        raise ValueError("Shares outstanding not available")
    return float(price), float(shares)


# --------------------------------------------------------------------------
# Layer 1: pipeline profile (no judgement needed)
# --------------------------------------------------------------------------

def _active(rows):
    return [r for r in (rows or []) if r.get("status", "active") == "active"]


def pipeline_profile(ticker_symbol: str, ticker, pipeline_rows=None) -> dict:
    """Facts about a pipeline company from filings, market data and pipelines.csv."""
    flags = []
    price, shares = _market_data(ticker)
    market_cap_cr = price * shares / CRORE

    bal, cf, inc = ticker.balance_sheet, ticker.cashflow, ticker.income_stmt

    cash = _series(bal, ["Cash Cash Equivalents And Short Term Investments", "Cash And Cash Equivalents"])
    debt = _series(bal, ["Total Debt"])
    cash_cr = _last(cash)
    if cash_cr is None:
        raise ValueError("Cash balance not available")
    debt_cr = _last(debt)
    if debt_cr is None:
        debt_cr = 0.0
        flags.append("No debt figure in the data; treated as zero")
    net_cash_cr = cash_cr - debt_cr
    implied_pipeline_cr = market_cap_cr - net_cash_cr

    # Cash burn = -(operating cash flow - capex), latest year and 3-year average.
    fcf = _series(cf, ["Free Cash Flow"])
    if fcf is None:
        ocf = _series(cf, ["Operating Cash Flow", "Cash Flow From Continuing Operating Activities"])
        capex = _series(cf, ["Capital Expenditure"])
        if ocf is not None:
            fcf = ocf - (capex.abs().reindex(ocf.index).fillna(0.0) if capex is not None else 0.0)
    latest_burn_cr = avg_burn_cr = runway_years = None
    if fcf is not None and len(fcf):
        latest_burn_cr = -float(fcf.iloc[-1])
        avg_burn_cr = -float(fcf.iloc[-3:].mean())
        if latest_burn_cr > 0:
            runway_years = cash_cr / latest_burn_cr
            if runway_years < 2:
                flags.append(f"Cash covers about {runway_years:.1f} years of the latest burn; "
                             "expect fresh borrowing or a share issue")
        else:
            flags.append("Cash flow positive in the latest year: no burn")
    else:
        flags.append("Cash flow data not available: runway not computed")
    if debt_cr > 0:
        flags.append("Runway counts cash only, not undrawn credit lines or promoter funding")

    share_count = _series(bal, ["Ordinary Shares Number", "Share Issued"])
    dilution_cagr = None
    if share_count is not None and len(share_count) >= 2 and share_count.iloc[0] > 0:
        n_years = len(share_count) - 1
        dilution_cagr = (share_count.iloc[-1] / share_count.iloc[0]) ** (1 / n_years) - 1

    revenue = _series(inc, ["Total Revenue", "Operating Revenue"])
    rnd = _series(inc, ["Research And Development"])
    net_income = _series(inc, ["Net Income", "Net Income Common Stockholders"])
    equity = _series(bal, ["Stockholders Equity", "Common Stock Equity"])
    revenue_cr, rnd_cr = _last(revenue), _last(rnd)
    rnd_to_revenue = rnd_cr / revenue_cr if rnd_cr is not None and revenue_cr and revenue_cr > 0 else None
    if _last(equity) is not None and _last(equity) < 0:
        flags.append("Negative book equity: common after years of R&D losses; judge solvency by runway")

    # Pipeline breadth and reverse rNPV
    rows = pipeline_rows or []
    active = _active(rows)
    counts = {p: sum(1 for r in active if r["phase"] == p) for p in PHASES}
    reverse = None
    development = [r for r in active if r["phase"] not in ("APPROVED", "PRECLINICAL")]
    if not rows:
        flags.append("No pipeline recorded in companies/pipelines.csv: reverse rNPV not computed")
    elif not development:
        flags.append("No active clinical-stage asset recorded: reverse rNPV not computed")
    else:
        lead = max(development, key=lambda r: PHASES.index(r["phase"]))
        p_lead, years_lead = phase_defaults(lead["phase"])
        sum_p = sum(phase_defaults(r["phase"])[0] for r in development)
        if implied_pipeline_cr <= 0:
            reverse = {"lead_asset": lead["asset"], "lead_indication": lead["indication"],
                       "lead_phase": lead["phase"], "note": "The market cap is below net cash: "
                       "the market gives the pipeline no value"}
        else:
            reverse = {
                "lead_asset": lead["asset"],
                "lead_indication": lead["indication"],
                "lead_phase": lead["phase"],
                "lead_probability_of_approval": p_lead,
                "lead_years_to_launch": years_lead,
                # If all of the pipeline value sat in the lead asset:
                "lead_value_if_approved_cr": implied_pipeline_cr / p_lead,
                # If every clinical-stage asset were worth the same once approved:
                "avg_value_if_approved_cr": implied_pipeline_cr / sum_p,
                "clinical_assets": len(development),
                "note": "Lower bounds: remaining trial costs and overheads are ignored, so the "
                        "value actually needed is higher. Approved and preclinical assets are excluded.",
            }

    approved = [r for r in active if r["phase"] == "APPROVED"]
    if approved:
        flags.append("Approved products are listed; their value is part of the market cap, so the "
                     "reverse rNPV overstates what the market pays for the development assets")

    return {
        "market_price": price,
        "shares_outstanding": shares,
        "market_cap_cr": market_cap_cr,
        "cash_cr": cash_cr,
        "debt_cr": debt_cr,
        "net_cash_cr": net_cash_cr,
        "implied_pipeline_value_cr": implied_pipeline_cr,
        "latest_cash_burn_cr": latest_burn_cr,
        "avg_cash_burn_3y_cr": avg_burn_cr,
        "cash_runway_years": runway_years,
        "share_count_cagr": dilution_cagr,
        "revenue_cr": revenue_cr,
        "revenue_by_year_cr": {_year(k): float(v) for k, v in revenue.items()} if revenue is not None else {},
        "rnd_expense_cr": rnd_cr,
        "rnd_to_revenue": rnd_to_revenue,
        "net_income_cr": _last(net_income),
        "pipeline_counts": counts,
        "pipeline": rows,
        "reverse_rnpv": reverse,
        "probability_source": PHASE_SOURCE,
        "flags": flags,
    }


# --------------------------------------------------------------------------
# Layer 2: risk-adjusted NPV with user inputs
# --------------------------------------------------------------------------

def asset_rnpv(asset: dict, discount_rate: float, tax_rate: float, defaults: dict = None) -> dict:
    """
    rNPV of one asset, in Rs crore.

    asset keys: name, phase, peak_sales_cr (required); optional probability,
    years_to_launch, years_to_peak, exclusivity_years, operating_margin,
    royalty_rate, remaining_cost_cr.

    Sales ramp in a straight line from launch to peak over years_to_peak, hold at
    peak, and stop when exclusivity ends. Year-k sales after launch are discounted
    at (1 + r)^(years_to_launch + k). Remaining development cost is spread evenly
    over the years before launch and treated as certain (conservative: standard
    rNPV weights later-phase costs by the chance of reaching that phase).
    """
    d = dict(PIPELINE_DEFAULTS)
    d.update({k: v for k, v in (defaults or {}).items() if v is not None})
    phase = normalise_phase(asset.get("phase"))
    p_default, years_default = phase_defaults(phase)
    prob = asset.get("probability", p_default)
    years_to_launch = asset.get("years_to_launch", years_default)
    if prob is None or years_to_launch is None:
        raise ValueError(f"{asset.get('name', 'asset')}: {phase} has no default probability or "
                         f"timeline; supply 'probability' and 'years_to_launch'")
    peak = asset.get("peak_sales_cr")
    if peak is None or peak < 0:
        raise ValueError(f"{asset.get('name', 'asset')}: peak_sales_cr is required")
    if not 0 <= prob <= 1:
        raise ValueError(f"{asset.get('name', 'asset')}: probability must be between 0 and 1")

    years_to_peak = max(1, int(asset.get("years_to_peak", d["years_to_peak"])))
    exclusivity = int(asset.get("exclusivity_years", d["exclusivity_years"]))
    royalty = asset.get("royalty_rate", d["royalty_rate"])
    margin = royalty if royalty is not None else asset.get("operating_margin", d["operating_margin"])
    cost = float(asset.get("remaining_cost_cr", 0.0) or 0.0)

    pv_profit, cash_flows = 0.0, []
    for k in range(1, exclusivity + 1):
        sales = peak * min(k / years_to_peak, 1.0)
        profit = sales * margin * (1 - tax_rate)
        t = years_to_launch + k
        pv_profit += profit / (1 + discount_rate) ** t
        cash_flows.append({"year_from_now": t, "sales_cr": sales, "after_tax_profit_cr": profit})

    cost_years = max(1, math.ceil(years_to_launch)) if years_to_launch > 0 else 0
    if cost_years == 0:
        pv_cost = cost
    else:
        pv_cost = sum((cost / cost_years) / (1 + discount_rate) ** j for j in range(1, cost_years + 1))

    return {
        "name": asset.get("name", ""),
        "indication": asset.get("indication", ""),
        "phase": phase,
        "probability_of_approval": prob,
        "probability_source": "user" if "probability" in asset else PHASE_SOURCE,
        "years_to_launch": years_to_launch,
        "peak_sales_cr": peak,
        "margin_used": margin,
        "margin_basis": "royalty" if royalty is not None else "operating margin",
        "value_if_approved_cr": pv_profit,
        "pv_remaining_cost_cr": pv_cost,
        "rnpv_cr": prob * pv_profit - pv_cost,
        "cash_flows_if_approved": cash_flows,
    }


def _match_rows(asset: dict, rows: list):
    """Fill phase/indication from pipelines.csv when the user names an asset only."""
    name = (asset.get("name") or "").strip().lower()
    matches = [r for r in rows if r["asset"].strip().lower() == name]
    if asset.get("indication"):
        ind = asset["indication"].strip().lower()
        narrowed = [r for r in matches if r["indication"].strip().lower() == ind]
        matches = narrowed or matches
    return matches


def _company_value(assets, rows, discount_rate, tax_rate, defaults, net_cash_cr, flags):
    results = []
    for a in assets:
        a = dict(a)
        if not a.get("phase"):
            matches = _match_rows(a, rows)
            if not matches:
                raise ValueError(f"{a.get('name')!r}: no phase given and no match in pipelines.csv")
            best = max(matches, key=lambda r: PHASES.index(r["phase"]))
            if len(matches) > 1:
                flags.append(f"{a.get('name')}: several indications in pipelines.csv; used the most "
                             f"advanced ({best['indication']}, {best['phase']})")
            a["phase"] = best["phase"]
            a.setdefault("indication", best["indication"])
            if best.get("status") != "active":
                flags.append(f"{a.get('name')}: recorded as {best['status']} in pipelines.csv")
        results.append(asset_rnpv(a, discount_rate, tax_rate, defaults))

    overhead = defaults.get("annual_overhead_cr")
    years = int(defaults.get("overhead_years") or PIPELINE_DEFAULTS["overhead_years"])
    pv_overhead = 0.0
    if overhead:
        pv_overhead = sum(overhead / (1 + discount_rate) ** j for j in range(1, years + 1))
    pipeline_total = sum(r["rnpv_cr"] for r in results)
    return results, pipeline_total, pv_overhead, pipeline_total + net_cash_cr - pv_overhead


def rnpv_valuation(ticker_symbol: str, ticker, assets: list, pipeline_rows=None,
                   assumptions: dict = None, yf_module=None) -> dict:
    """Risk-adjusted NPV per share from the user's asset inputs."""
    if not assets:
        raise ValueError("No assets supplied for the rNPV")
    a = merge_assumptions(assumptions)
    defaults = {k: a.get(k, v) for k, v in PIPELINE_DEFAULTS.items()}
    defaults.update((assumptions or {}).get("pipeline_defaults") or {})
    for k, v in PIPELINE_DEFAULTS.items():
        if defaults.get(k) is None:
            defaults[k] = v
    flags = []

    profile = pipeline_profile(ticker_symbol, ticker, pipeline_rows)
    tax = a["marginal_tax_rate"]

    if defaults["discount_rate"] is not None:
        rate, beta, beta_method = float(defaults["discount_rate"]), None, "user discount rate"
    else:
        if yf_module is None:
            import yfinance as yf_module  # noqa: F811
        beta, beta_method = estimate_beta(ticker, yf_module, a)
        rate = capm_cost_of_equity(a["risk_free_rate"], beta, a["equity_risk_premium"])
    if not defaults.get("annual_overhead_cr"):
        flags.append("Corporate overheads not included: pass annual_overhead_cr, or the value is overstated")

    results, total, pv_overhead, equity_cr = _company_value(
        assets, profile["pipeline"], rate, tax, defaults, profile["net_cash_cr"], flags)
    shares = profile["shares_outstanding"]
    per_share = equity_cr * CRORE / shares

    # Sensitivity: peak sales x discount rate
    grid = []
    for shift in SENSITIVITY_RATE_SHIFTS:
        row = {"discount_rate": rate + shift}
        for m in SENSITIVITY_PEAK_MULTIPLIERS:
            scaled = [dict(x, peak_sales_cr=(x.get("peak_sales_cr") or 0) * m) for x in assets]
            _, _, _, eq = _company_value(scaled, profile["pipeline"], rate + shift, tax, defaults,
                                         profile["net_cash_cr"], [])
            row[f"peak_x{m:g}"] = eq * CRORE / shares
        grid.append(row)

    return {
        "per_share_value": per_share,
        "equity_value_cr": equity_cr,
        "pipeline_rnpv_cr": total,
        "net_cash_cr": profile["net_cash_cr"],
        "pv_overhead_cr": pv_overhead,
        "discount_rate": rate,
        "beta": beta,
        "beta_method": beta_method,
        "assets": results,
        "sensitivity_per_share": grid,
        "defaults_used": defaults,
        "profile": profile,
        "flags": flags + profile["flags"],
    }


# --------------------------------------------------------------------------
# Engine entry point
# --------------------------------------------------------------------------

def _fmt_cr(x):
    return f"Rs {x:,.0f} Cr"


def evaluate_rnd_pipeline(ticker_symbol: str, ticker, pipeline_rows=None, assumptions: dict = None,
                          yf_module=None) -> dict:
    """
    Without assumptions["pipeline_assets"]: returns the pipeline profile and no fair
    value (success False, not_meaningful True, so screeners do not rank it).

    With assumptions["pipeline_assets"] = [{"name": "SPARC122", "peak_sales_cr": 2500}, ...]:
    returns the rNPV per share (success True). Phases are read from pipelines.csv
    when not given. Optional assumptions["pipeline_defaults"] overrides
    PIPELINE_DEFAULTS (e.g. {"annual_overhead_cr": 60, "discount_rate": 0.12}).
    """
    base = {
        "ticker": ticker_symbol,
        "fundamental_score": 0.0,
        "implied_value": 0.0,
        "market_price": 0.0,
        "valuation_gap_pct": 0.0,
        "pe_ratio": 0.0,
        "de_ratio": 0.0,
        "roe_pct": 0.0,
        "net_margin_pct": 0.0,
        "wacc_pct": 0.0,
        "revenue_growth_pct": 0.0,
    }
    assets = (assumptions or {}).get("pipeline_assets")
    try:
        if not assets:
            prof = pipeline_profile(ticker_symbol, ticker, pipeline_rows)
            runway = prof["cash_runway_years"]
            runway_txt = f"{runway:.1f} years of cash" if runway is not None else "runway unknown"
            if prof["implied_pipeline_value_cr"] > 0:
                head = f"the market pays {_fmt_cr(prof['implied_pipeline_value_cr'])} for the pipeline"
            else:
                head = "the market cap is below net cash"
            return dict(base,
                        success=False,
                        not_meaningful=True,
                        model_type="R&D pipeline profile (no fair value)",
                        market_price=prof["market_price"],
                        conclusion=f"No fair value without peak-sales inputs: {head}; {runway_txt}",
                        pipeline_profile=prof,
                        flags=prof["flags"],
                        error=None)

        val = rnpv_valuation(ticker_symbol, ticker, assets, pipeline_rows, assumptions, yf_module)
        price = val["profile"]["market_price"]
        implied = val["per_share_value"]
        if implied > 0:
            gap = (price - implied) / implied
        else:
            gap = 1.0
            val["flags"].append("rNPV is zero or negative under these inputs")
        conclusion = "Overvalued" if gap > 0.10 else ("Undervalued" if gap < -0.10 else "Fairly Valued")
        return dict(base,
                    success=True,
                    model_type="rNPV (risk-adjusted pipeline NPV, your inputs)",
                    fundamental_score=-min(1.0, max(-1.0, gap)),
                    implied_value=implied,
                    market_price=price,
                    valuation_gap_pct=gap * 100,
                    conclusion=f"{conclusion} under your inputs",
                    wacc_pct=val["discount_rate"] * 100,
                    rnpv_detail={k: v for k, v in val.items() if k not in ("profile", "flags")},
                    pipeline_profile=val["profile"],
                    flags=val["flags"],
                    error=None)
    except Exception as e:
        import traceback
        return dict(base,
                    success=False,
                    model_type="R&D pipeline (rNPV)",
                    conclusion="Error / Unknown",
                    flags=[],
                    error=f"R&D pipeline model error: {e}\n{traceback.format_exc()}")
