"""FCFF calculation kept in sync with ecc/data_export/metals_view.py."""
TAX, TERMINAL_G, YEARS = 0.25, 0.05, 5
def after_cash_tax(ebit):
    """No immediate refund or loss-carryforward asset without a separately supported tax model."""
    return ebit - max(ebit, 0) * TAX


def value(revenue, margin_now, margin_mid, growth, da_ratio, sales_to_capital, roic, wacc, net_debt, minority, shares_cr,
          margin_shift=0.0, growth_shift=0.0, terminal_g=TERMINAL_G, years=YEARS):
    """Five-year FCFF forecast with the EBITDA margin fading from today's level to its mid-cycle average.
    Reinvestment = revenue growth ÷ sales-to-capital; terminal value grows at TERMINAL_G with new capital earning
    `roic`. Returns (value per share, rows)."""
    if not 0 <= terminal_g < roic or not terminal_g < wacc:
        raise ValueError('Terminal growth must be nonnegative and below the assumed after-tax return and discount rate.')
    mid = margin_mid * (1 + margin_shift)
    g0 = growth + growth_shift
    rows, pv, rev = [], 0.0, revenue
    for t in range(1, years + 1):
        g = g0 + (terminal_g - g0) * (t - 1) / (years - 1)
        prev, rev = rev, rev * (1 + g)
        m = margin_now + (mid - margin_now) * t / years
        ebitda = rev * m
        fcff = after_cash_tax(ebitda - rev * da_ratio) - (rev - prev) / sales_to_capital
        pv += fcff / (1 + wacc) ** t
        rows.append((t, rev, g, m, ebitda, fcff))
    nopat_next = after_cash_tax(rows[-1][1] * (1 + terminal_g) * (mid - da_ratio))
    if nopat_next <= 0:
        raise ValueError('A positive-return stable terminal requires positive operating earnings. A loss or zero-profit terminal needs a separately supported recovery or distress model.')
    terminal = nopat_next * (1 - terminal_g / roic) / (wacc - terminal_g) / (1 + wacc) ** years
    equity = pv + terminal - net_debt - minority
    return equity / shares_cr, rows
