"""
Cost of capital helpers shared by the DCF (fundamental_analyzer.py) and the
bank DDM / residual income model (ddm_model.py).

Methods follow CFA Level II (SchweserNotes 2026, Book 2, Reading 15
"Cost of Capital: Advanced Topics", PDF pages 204-216):

- WACC uses target weights; when unknown, current market-value weights, and
  the *marginal* tax rate for the debt tax shield (B2 p204).
- Beta is the slope of a regression of the stock's returns on a broad market
  index (the market model, B2 p213).
- Cost of equity via CAPM: Ke = Rf + beta x ERP (B2 p213).
- Cost of debt for companies without traded bonds: infer a credit band from the
  interest coverage ratio, then add that band's spread to the benchmark rate
  (B2 p206-207).

Every number that is an assumption rather than data lives in
DEFAULT_ASSUMPTIONS so it is visible, reported back in results, and can be
overridden by the caller.
"""

import math
import warnings

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore", category=RuntimeWarning)

CRORE = 10_000_000.0

DEFAULT_ASSUMPTIONS = {
    # Long-term government bond yield as the risk-free rate (B2 p209).
    # Not fetched automatically: override with the current 10-year G-sec yield.
    "risk_free_rate": 0.0655,
    # Equity risk premium for India. Override with your own historical or
    # forward-looking (Gordon / Grinold-Kroner) estimate (B2 p209-211).
    "equity_risk_premium": 0.0650,
    # Statutory marginal rate for Indian companies under section 115BAA:
    # 22% + 10% surcharge + 4% cess = 25.168% (B3 p67: use the marginal rate).
    "marginal_tax_rate": 0.25168,
    # Beta regression settings (B2 p213).
    "market_index": "^NSEI",
    "beta_period": "2y",
    "beta_interval": "1wk",
    "beta_min_observations": 52,
}

# Interest coverage bands -> credit spread over the risk-free rate.
# APPROXIMATE PLACEHOLDERS for the synthetic-rating approach in B2 p206-207.
# Replace them with a current table (e.g. Damodaran's synthetic rating table,
# or spreads observed on Indian corporate bonds by rating) before relying on
# the cost of debt. Bands are numbered 1 (strongest) to 15 (weakest); they are
# deliberately not labelled with rating-agency letters.
ICR_SPREAD_TABLE = [
    # (minimum interest coverage, spread)
    (8.50, 0.0075),
    (6.50, 0.0100),
    (5.50, 0.0125),
    (4.25, 0.0150),
    (3.00, 0.0200),
    (2.50, 0.0250),
    (2.25, 0.0300),
    (2.00, 0.0350),
    (1.75, 0.0450),
    (1.50, 0.0550),
    (1.25, 0.0700),
    (0.80, 0.0900),
    (0.65, 0.1200),
    (0.20, 0.1600),
    (-math.inf, 0.2000),
]


def merge_assumptions(overrides=None):
    """Return DEFAULT_ASSUMPTIONS updated with any caller overrides."""
    merged = dict(DEFAULT_ASSUMPTIONS)
    for k, v in (overrides or {}).items():
        # None means "use the default" for known keys; unknown keys are kept as given.
        if v is not None or k not in merged:
            merged[k] = v
    return merged


def _weekly_returns(history: pd.DataFrame) -> pd.Series:
    if history is None or history.empty or "Close" not in history:
        return pd.Series(dtype=float)
    close = history["Close"].dropna()
    if getattr(close.index, "tz", None) is not None:
        close.index = close.index.tz_localize(None)
    close.index = pd.to_datetime(close.index).normalize()
    return close.pct_change().dropna()


def regression_beta(stock_returns: pd.Series, market_returns: pd.Series, min_obs: int = 52):
    """Slope of stock returns on market returns (the market model, B2 p213).

    Returns (beta, n_observations) or (None, n) when there is too little data.
    """
    joined = pd.concat([stock_returns, market_returns], axis=1, join="inner").dropna()
    n = len(joined)
    if n < min_obs:
        return None, n
    x = joined.iloc[:, 1].to_numpy(dtype=float)
    y = joined.iloc[:, 0].to_numpy(dtype=float)
    var_x = np.var(x, ddof=1)
    if var_x <= 0:
        return None, n
    beta = np.cov(y, x, ddof=1)[0, 1] / var_x
    return float(beta), n


_INDEX_RETURNS_CACHE = {}


def _index_returns(yf_module, index_symbol, period, interval):
    """Market index returns, downloaded once per run and reused for every stock."""
    key = (id(yf_module), index_symbol, period, interval)
    if key in _INDEX_RETURNS_CACHE:
        return _INDEX_RETURNS_CACHE[key]
    history = yf_module.Ticker(index_symbol).history(period=period, interval=interval)
    returns = _weekly_returns(history)
    if len(returns):  # don't cache a failed download
        _INDEX_RETURNS_CACHE[key] = returns
    return returns


def estimate_beta(ticker_obj, yf_module, assumptions=None):
    """Estimate beta by regression against the market index.

    Falls back to the data vendor's beta, then to 1.0, and always says which
    method was used so the caller can report it.
    """
    a = merge_assumptions(assumptions)
    if a.get("beta") is not None:
        return float(a["beta"]), "user override"

    try:
        stock_hist = ticker_obj.history(period=a["beta_period"], interval=a["beta_interval"])
        index_returns = _index_returns(yf_module, a["market_index"], a["beta_period"], a["beta_interval"])
        beta, n = regression_beta(
            _weekly_returns(stock_hist), index_returns, a["beta_min_observations"]
        )
        if beta is not None:
            return beta, f"regression vs {a['market_index']}, {n} {a['beta_interval']} returns"
    except Exception:
        pass

    try:
        info_beta = (ticker_obj.info or {}).get("beta")
        if info_beta is not None and not np.isnan(info_beta) and info_beta > 0:
            return float(info_beta), "data vendor beta (regression unavailable)"
    except Exception:
        pass

    return 1.0, "default 1.0 (no price history or vendor beta)"


def capm_cost_of_equity(risk_free_rate: float, beta: float, equity_risk_premium: float) -> float:
    """Ke = Rf + beta x ERP (B2 p213)."""
    return risk_free_rate + beta * equity_risk_premium


def synthetic_cost_of_debt(interest_coverage, risk_free_rate: float):
    """Pre-tax cost of debt from an interest-coverage credit band (B2 p206-207).

    Returns (pre_tax_kd, band_number, spread). Band 1 is the strongest.
    A company with no interest expense gets band 1.
    """
    icr = math.inf if interest_coverage is None else interest_coverage
    for band, (min_icr, spread) in enumerate(ICR_SPREAD_TABLE, start=1):
        if icr >= min_icr:
            return risk_free_rate + spread, band, spread
    min_icr, spread = ICR_SPREAD_TABLE[-1]
    return risk_free_rate + spread, len(ICR_SPREAD_TABLE), spread


def weighted_average_cost_of_capital(equity_value, debt_value, cost_of_equity, pre_tax_cost_of_debt,
                                     marginal_tax_rate):
    """WACC = we x Ke + wd x Kd x (1 - marginal tax rate) (B2 p204; B3 p204).

    Weights are market values; the same debt figure must be used in the
    equity bridge after discounting.
    """
    total = equity_value + debt_value
    if total <= 0:
        raise ValueError("Total capital must be positive to compute WACC")
    we = equity_value / total
    wd = debt_value / total
    wacc = we * cost_of_equity + wd * pre_tax_cost_of_debt * (1 - marginal_tax_rate)
    return wacc, we, wd
