"""
Tests for artha_core.cost_of_capital. Run with:  python -m pytest tests
"""
import math
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from artha_core import cost_of_capital as coc  # noqa: E402


def test_capm():
    assert math.isclose(coc.capm_cost_of_equity(0.065, 1.2, 0.065), 0.065 + 1.2 * 0.065)


def test_regression_beta_recovers_known_slope():
    rng = np.random.default_rng(1)
    market = pd.Series(rng.normal(0.002, 0.02, 104))
    stock = 1.3 * market
    beta, n = coc.regression_beta(stock, market, min_obs=52)
    assert n == 104 and math.isclose(beta, 1.3, rel_tol=1e-9)


def test_regression_beta_needs_enough_data():
    s = pd.Series([0.01, 0.02, -0.01])
    assert coc.regression_beta(s, s, min_obs=52)[0] is None


def test_synthetic_cost_of_debt_weaker_coverage_costs_more():
    kd_strong, band_strong, _ = coc.synthetic_cost_of_debt(10.0, 0.065)
    kd_weak, band_weak, _ = coc.synthetic_cost_of_debt(0.5, 0.065)
    assert band_strong == 1 and band_weak > band_strong and kd_weak > kd_strong


def test_wacc_uses_market_weights_and_marginal_tax():
    wacc, we, wd = coc.weighted_average_cost_of_capital(800.0, 200.0, 0.13, 0.08, 0.25168)
    assert math.isclose(we, 0.8) and math.isclose(wd, 0.2)
    assert math.isclose(wacc, 0.8 * 0.13 + 0.2 * 0.08 * (1 - 0.25168))


def test_assumptions_can_be_overridden():
    a = coc.merge_assumptions({"risk_free_rate": 0.07})
    assert a["risk_free_rate"] == 0.07
    assert a["equity_risk_premium"] == coc.DEFAULT_ASSUMPTIONS["equity_risk_premium"]
