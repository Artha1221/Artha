"""Bank analytical core: ratios, a three-year forecast, DDM and residual-income valuation, stress cases.

All amounts are INR crore; rates are fractions. Inputs come from a sourced fixture such as hdfc_bank.json.
"""

from datetime import date


def _avg(prev, row, key):
    return (prev[key] + row[key]) / 2


def ratios(rows, opening, per_year):
    """Funding, growth, margin, asset-quality and return ratios for consecutive periods.

    per_year annualises flows (1 for years, 4 for quarters). Without an opening record the first
    period's averages use its closing balance.
    """
    out, prev = [], opening
    for row in rows:
        p = prev or row
        r = {"period": row["period"],
             "deposit_growth": row["deposits"] / prev["deposits"] - 1 if prev else None,
             "loan_growth": row["net_advances"] / prev["net_advances"] - 1 if prev else None,
             "casa_ratio": (row["ca"] + row["sa"]) / row["deposits"] if "ca" in row else None,
             "credit_deposit_ratio": row["net_advances"] / row["deposits"],
             "cost_of_funds": (row["interest_expense"] * per_year
                               / ((p["deposits"] + p["borrowings"] + row["deposits"] + row["borrowings"]) / 2)
                               if "interest_expense" in row else None),
             "nim": row["nii"] * per_year / _avg(p, row, "total_assets"),
             "cost_to_income": row["opex"] / (row["nii"] + row["other_income"]),
             "credit_cost": row["provisions"] * per_year / _avg(p, row, "net_advances"),
             "slippage_ratio": (row["slippages"] * per_year / p["net_advances"]
                                if row.get("slippages") is not None else None),
             "pcr": (1 - row["nnpa_cr"] / row["gnpa_cr"]
                     if row.get("nnpa_cr") is not None and (row.get("gnpa_cr") or 0) > 0 else None),
             "roa": row["pat"] * per_year / _avg(p, row, "total_assets"),
             "roe": row["pat"] * per_year / _avg(p, row, "equity")}
        out.append(r)
        prev = row
    return out


def npa_roll_forward_gap(row):
    """Opening GNPA + slippages (+ merger additions) - upgrades - recoveries - write-offs - closing."""
    reductions = row.get("upgrades_recoveries", row.get("upgrades", 0) + row.get("recoveries", 0))
    return (row["gnpa_open"] + row.get("npa_amalgamation", 0) + row["slippages"] - reductions
            - row["writeoffs"] - row["gnpa_cr"])


def apply_scenario(base, spec):
    """Return per-year assumptions with a scenario's 'set' replacements and 'add' shifts applied."""
    out = {k: list(v) for k, v in base.items()}
    for key, values in spec.get("set", {}).items():
        out[key] = list(values)
    for key, shift in spec.get("add", {}).items():
        shifts = shift if isinstance(shift, list) else [shift] * len(out[key])
        out[key] = [v + s for v, s in zip(out[key], shifts)]
    return out


def forecast(start, a, years):
    """Project the balance sheet and P&L; assets and risk-weighted assets grow with loans.

    start: net_advances, total_assets, equity (after the declared final dividend) and tier1 (fraction).
    """
    adv, assets, equity = start["net_advances"], start["total_assets"], start["equity"]
    # shortcut: net worth stands in for Tier-1 capital, so RWA = equity / Tier-1 ratio; use reported RWA once captured
    rwa = equity / start["tier1"]
    rows = []
    for t, year in enumerate(years):
        g = a["loan_growth"][t]
        new_adv, new_assets, rwa = adv * (1 + g), assets * (1 + g), rwa * (1 + g)
        avg_assets, avg_adv = (assets + new_assets) / 2, (adv + new_adv) / 2
        nii = a["nim"][t] * avg_assets
        other = a["other_income_to_assets"][t] * avg_assets
        opex = a["cost_to_income"][t] * (nii + other)
        provisions = a["credit_cost"][t] * avg_adv
        pbt = nii + other - opex - provisions
        # No loss refund/deferred-tax asset or fresh equity issuance is modeled.
        # A negative dividend would silently create an unsupported capital call.
        pat = pbt - max(pbt, 0) * a["tax_rate"][t]
        dividends = max(pat, 0) * a["payout"][t]
        new_equity = equity + pat - dividends
        if new_equity <= 0:
            raise ValueError("Scenario exhausts book equity; recapitalisation and resolution are not modeled")
        rows.append({"year": year, "net_advances": new_adv, "total_assets": new_assets, "nii": nii,
                     "other_income": other, "opex": opex, "ppop": nii + other - opex, "provisions": provisions,
                     "pbt": pbt, "pat": pat, "dividends": dividends, "equity": new_equity,
                     "roa": pat / avg_assets, "roe": pat / ((equity + new_equity) / 2), "tier1": new_equity / rwa})
        adv, assets, equity = new_adv, new_assets, new_equity
    return rows


def value(rows, book0, shares, ke, g, terminal_roe):
    """Per-share DDM and residual-income values at the forecast start.

    After the explicit years ROE stays at terminal_roe and payout is 1 - g/ROE, so both methods
    share one set of assumptions and must agree (clean-surplus check).
    """
    if ke <= g or terminal_roe <= g:
        raise ValueError("Need cost of equity and terminal ROE above terminal growth")
    bvps = [book0 / shares] + [r["equity"] / shares for r in rows]
    steps = []
    for t, r in enumerate(rows):
        eps, dps = r["pat"] / shares, r["dividends"] / shares
        factor = (1 + ke) ** -(t + 1)
        ri = eps - ke * bvps[t]
        steps.append({"year": r["year"], "bvps_open": bvps[t], "eps": eps, "dps": dps, "residual_income": ri,
                      "discount_factor": factor, "pv_dividend": dps * factor, "pv_residual_income": ri * factor})
    last = steps[-1]["discount_factor"]
    terminal_ddm = terminal_roe * bvps[-1] * (1 - g / terminal_roe) / (ke - g)
    terminal_ri = (terminal_roe - ke) * bvps[-1] / (ke - g)
    ddm = sum(s["pv_dividend"] for s in steps) + terminal_ddm * last
    rim = bvps[0] + sum(s["pv_residual_income"] for s in steps) + terminal_ri * last
    return {"ddm": ddm, "residual_income": rim, "steps": steps, "bvps_end": bvps[-1],
            "terminal_ddm": terminal_ddm, "terminal_ri": terminal_ri,
            "pv_terminal_ddm": terminal_ddm * last, "pv_terminal_ri": terminal_ri * last}


def roll_forward(value0, ke, start, on):
    """Carry a value from the forecast start date to the price date at the cost of equity."""
    return value0 * (1 + ke) ** ((date.fromisoformat(on) - date.fromisoformat(start)).days / 365)


def implied_terminal_roe(rows, book0, shares, ke, g, price0):
    """Terminal ROE at which the residual-income value equals price0 (value is linear in terminal ROE)."""
    lo, hi = g + 0.01, g + 0.11
    v_lo = value(rows, book0, shares, ke, g, lo)["residual_income"]
    v_hi = value(rows, book0, shares, ke, g, hi)["residual_income"]
    return lo + (price0 - v_lo) * (hi - lo) / (v_hi - v_lo)
