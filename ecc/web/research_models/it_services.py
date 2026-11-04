"""Five-year, driver-led FCFF forecast for Indian IT services companies.

Inputs are dated, reviewed consolidated figures supplied by the caller; no
live vendor fields are silently substituted for audited statements.
"""

from math import isfinite


def forecast_it_services(*, revenue_cr, shares_m, price, net_cash_cr,
                         usd_growth, inr_per_usd_change, ebit_margin,
                         reinvestment_per_incremental_revenue, tax_rate=0.25,
                         discount_rate=0.115, terminal_growth=0.04,
                         terminal_roic=0.20, years=5):
    """Return annual FCFF, equity value per share, year-end valuations, and price-implied USD growth.

    ``net_cash_cr`` includes liquid cash/investments less borrowings and leases.
    ``reinvestment_per_incremental_revenue`` is net capex plus working capital.
    """
    values = (revenue_cr, shares_m, price, net_cash_cr, usd_growth,
              inr_per_usd_change, ebit_margin,
              reinvestment_per_incremental_revenue, tax_rate, discount_rate,
              terminal_growth, terminal_roic)
    if not all(isfinite(v) for v in values):
        raise ValueError("all forecast inputs must be finite")
    if not isinstance(years, int) or years < 1 or revenue_cr <= 0 or shares_m <= 0 or price <= 0:
        raise ValueError("revenue, shares, price, and years must be positive")
    if not (-1 < usd_growth < 1 and -1 < inr_per_usd_change < 1 and
            0 < ebit_margin < 1 and 0 <= reinvestment_per_incremental_revenue <= 1 and
            0 <= tax_rate < 1 and 0 <= terminal_growth < discount_rate and
            discount_rate > 0 and terminal_roic > terminal_growth):
        raise ValueError("invalid growth, margin, reinvestment, tax, or discount assumption")

    def value(growth, detail=False):
        revenue = revenue_cr
        pv = 0.0
        rows = []
        first_growth = (1 + growth) * (1 + inr_per_usd_change) - 1
        for year in range(1, years + 1):
            # Annual INR growth fades linearly to the sustainable terminal rate.
            g = first_growth + (terminal_growth - first_growth) * (year - 1) / max(years - 1, 1)
            next_revenue = revenue * (1 + g)
            ebit = next_revenue * ebit_margin
            reinvestment = (next_revenue - revenue) * reinvestment_per_incremental_revenue
            fcff = ebit * (1 - tax_rate) - reinvestment
            pv += fcff / (1 + discount_rate) ** year
            rows.append({"year": year, "revenue_cr": next_revenue, "growth": g,
                         "ebit_cr": ebit, "reinvestment_cr": reinvestment, "fcff_cr": fcff})
            revenue = next_revenue
        terminal_nopat = revenue * (1 + terminal_growth) * ebit_margin * (1 - tax_rate)
        terminal_fcff = terminal_nopat * (1 - terminal_growth / terminal_roic)
        terminal_value = terminal_fcff / (discount_rate - terminal_growth)
        terminal_pv = terminal_value / (1 + discount_rate) ** years
        equity_cr = pv + terminal_pv + net_cash_cr
        if not detail:
            return equity_cr * 10 / shares_m
        # Separate valuation at each year end: remaining FCFF and terminal value discounted to that date.
        # shortcut: interim FCFF is held as cash earning nothing, with no dividends or buybacks;
        # add a payout and cash-yield schedule when forward values are used as targets.
        by_year = []
        for t in range(1, years + 1):
            operating = (sum(r["fcff_cr"] / (1 + discount_rate) ** (r["year"] - t) for r in rows[t:])
                         + terminal_value / (1 + discount_rate) ** (years - t))
            retained = sum(r["fcff_cr"] for r in rows[:t])
            by_year.append({"year": t, "operating_value_cr": operating, "retained_fcff_cr": retained,
                            "price": (operating + net_cash_cr + retained) * 10 / shares_m})
        # shortcut: future ESOP issuance is excluded; add a share-issuance schedule when material.
        return {"price": equity_cr * 10 / shares_m, "enterprise_value_cr": pv + terminal_pv,
                "equity_value_cr": equity_cr, "terminal_value_share": terminal_pv / (pv + terminal_pv),
                "forecast": rows, "value_by_year": by_year}

    result = value(usd_growth, True)
    low, high = -0.5, 0.8
    if value(low) <= price <= value(high):
        for _ in range(60):
            mid = (low + high) / 2
            if value(mid) < price:
                low = mid
            else:
                high = mid
        result["price_implied_usd_growth"] = (low + high) / 2
    else:
        result["price_implied_usd_growth"] = None
    result["first_year_inr_growth"] = (1 + usd_growth) * (1 + inr_per_usd_change) - 1
    return result
