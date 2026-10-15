# Artha

**Financial analytics for the Indian market.** Artha is building a workstation for
analysing listed Indian companies: fundamentals, valuation and forecasting,
delivered through an API, spreadsheet functions and the web.

> Status: early development. The core platform is in a private repository.
> This public repository holds open, general-purpose pieces.

## What's here

### `artha_core.cost_of_capital`

A small, tested toolkit for the cost of capital of Indian companies, following
the CFA Level II curriculum:

- **Beta** from a regression of weekly stock returns on the Nifty 50 (the market model)
- **Cost of equity** with CAPM: `Ke = Rf + beta × ERP`
- **Cost of debt** for companies without traded bonds: a credit band inferred
  from interest coverage, plus that band's spread over the risk-free rate
- **WACC** with market-value weights and India's statutory marginal tax rate
  (25.168% under section 115BAA)

Every assumption (risk-free rate, equity risk premium, tax rate, beta window)
sits in `DEFAULT_ASSUMPTIONS` and can be overridden per call.

```python
from artha_core.cost_of_capital import (
    capm_cost_of_equity, synthetic_cost_of_debt, weighted_average_cost_of_capital,
)

ke = capm_cost_of_equity(risk_free_rate=0.0655, beta=1.1, equity_risk_premium=0.065)
kd, band, spread = synthetic_cost_of_debt(interest_coverage=6.2, risk_free_rate=0.0655)
wacc, we, wd = weighted_average_cost_of_capital(
    equity_value=50_000, debt_value=10_000,
    cost_of_equity=ke, pre_tax_cost_of_debt=kd, marginal_tax_rate=0.25168,
)
```

`estimate_beta(ticker_obj, yf_module)` runs the regression on price history from
any source with a yfinance-style interface.

**Caveats:** the credit-spread bands in `ICR_SPREAD_TABLE` are placeholders,
so replace them with current market spreads before relying on the cost of
debt. The default risk-free rate and equity risk premium should be updated
to current values.

## Setup

```bash
pip install -r requirements.txt
python -m pytest tests
```

## Disclaimer

This is analytical software, not investment advice. Nothing here is a
recommendation to buy or sell any security.

© Artha. All rights reserved.
