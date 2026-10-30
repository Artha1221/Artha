import os
import sys
import warnings
import numpy as np
import pandas as pd
import yfinance as yf

# Suppress runtime math warnings (e.g. division by zero, NaN calculations)
warnings.filterwarnings("ignore", category=RuntimeWarning)
warnings.filterwarnings("ignore", category=FutureWarning)
pd.set_option('future.no_silent_downcasting', True)
np.seterr(divide='ignore', invalid='ignore')

# Add Fundamental directory to sys.path for valuation models import
current_dir = os.path.dirname(os.path.abspath(__file__))
if current_dir not in sys.path:
    sys.path.append(current_dir)

try:
    from valuation_models.ddm_model import evaluate_bank_or_nbfc
    from valuation_models.nav_model import evaluate_realty_nav
    from valuation_models.distressed_model import evaluate_liquidation_value
    from valuation_models.rnd_pipeline_model import evaluate_rnd_pipeline
    from valuation_models.startup_models import (
        evaluate_scorecard_method,
        evaluate_risk_factor_method,
        evaluate_vc_method,
        evaluate_scale_stage_dcf,
        evaluate_startup_auto
    )
    from valuation_models.cost_of_capital import (
        CRORE, merge_assumptions, estimate_beta, capm_cost_of_equity,
        synthetic_cost_of_debt, weighted_average_cost_of_capital
    )
    from companies import (
        get_profile, data_checks, pipeline_for, VALUATION_TYPES, FINANCIAL_TYPES,
        tickers_with_valuation_type
    )
except ImportError:
    from Fundamental.valuation_models.ddm_model import evaluate_bank_or_nbfc
    from Fundamental.valuation_models.nav_model import evaluate_realty_nav
    from Fundamental.valuation_models.distressed_model import evaluate_liquidation_value
    from Fundamental.valuation_models.rnd_pipeline_model import evaluate_rnd_pipeline
    from Fundamental.valuation_models.startup_models import (
        evaluate_scorecard_method,
        evaluate_risk_factor_method,
        evaluate_vc_method,
        evaluate_scale_stage_dcf,
        evaluate_startup_auto
    )
    from Fundamental.valuation_models.cost_of_capital import (
        CRORE, merge_assumptions, estimate_beta, capm_cost_of_equity,
        synthetic_cost_of_debt, weighted_average_cost_of_capital
    )
    from Fundamental.companies import (
        get_profile, data_checks, pipeline_for, VALUATION_TYPES, FINANCIAL_TYPES,
        tickers_with_valuation_type
    )

# Company classification lives in companies/registry.csv (one reviewed row per
# company). These two sets are kept for older code that imported them.
KNOWN_FINANCIALS = tickers_with_valuation_type(*FINANCIAL_TYPES)
KNOWN_REALTY = tickers_with_valuation_type("REALTY_DEVELOPER", "RENTAL_REAL_ESTATE")


def detect_company_model_type(ticker_symbol: str, ticker_obj=None) -> str:
    """
    Returns the engine model for a company: 'DCF' | 'DDM' | 'NAV' | 'LIQUIDATION' |
    'RNPV', or 'NONE' when no implemented model suits it (life insurers, REITs and
    malls, holding companies).

    The choice comes from the company's valuation type (companies/taxonomy.py),
    which follows the CFA Level II model-selection rule (SchweserNotes 2026,
    Book 3, Reading 18, PDF p22 and p50). The type is read from
    companies/registry.csv; companies not listed there are classified from the
    data vendor's sector and industry and flagged. Ticker substrings ("FIN",
    "BANK") are never used, so Finolex Cables (FINCABLES.NS) stays a DCF.

    This does not run the statement checks (negative equity, negative FCF);
    analyze_fundamentals() applies those.
    """
    profile = get_profile(ticker_symbol, ticker_obj)
    return VALUATION_TYPES[profile.valuation_type]["current_model"] or "NONE"


# --------------------------------------------------------------------------
# Statement helpers
# --------------------------------------------------------------------------

def _annual_row(stmt: pd.DataFrame, keys, columns):
    """First matching row as a float Series in INR crores, indexed by `columns` (ascending)."""
    if stmt is None or stmt.empty:
        return None
    for key in keys:
        if key in stmt.index:
            row = stmt.loc[key]
            if isinstance(row, pd.DataFrame):
                row = row.iloc[0]
            row = pd.to_numeric(row, errors='coerce').reindex(columns)
            if row.notna().any():
                return row / CRORE
    return None


def _latest(series, default=None):
    if series is None:
        return default
    s = series.dropna()
    return float(s.iloc[-1]) if len(s) else default


def fetch_and_map_financials(ticker_symbol):
    """
    Maps yfinance statements into the Ind-AS style rows used by the Excel model
    in PLforcast.py. Kept for compatibility; the DCF below no longer depends on it.

    Fixes versus the earlier version:
    - Employee cost is no longer invented as 40% of SG&A. When the data has no
      employee-cost line, the whole SG&A amount stays in 'Other expenses'.
    - The non-current and current 'Provisions' rows (duplicate labels) are now
      written separately instead of the current figure overwriting both.
    """
    ticker = yf.Ticker(ticker_symbol)
    pl_stmt = ticker.income_stmt
    bs_stmt = ticker.balance_sheet

    if pl_stmt.empty or bs_stmt.empty:
        raise ValueError(f"Could not retrieve financial statements for {ticker_symbol} from yfinance.")

    yf_cols = sorted(list(pl_stmt.columns))[-3:]
    years = [col.year for col in yf_cols]
    actual_years = [f"{yr} (A)" for yr in years]
    forecast_years = [f"{years[-1] + idx} (F)" for idx in range(1, 5)]
    all_years = actual_years + forecast_years

    pl_rows = [
        'I INCOME', 'Revenue from operations', 'Other income', 'Total Income',
        'II EXPENSES', 'Cost of raw materials and components consumed', 'Purchase of traded goods',
        'Changes in inventories of finished goods traded goods and work in progress', 'Employee benefits expense',
        'Finance costs', 'Depreciation and amortization expenses', 'Other expenses',
        'Net impairment losses on financial and contract assets', 'Total expenses',
        'III Profit before tax', 'IV Income tax expense', 'Current tax',
        'Deferred tax (refer note 17d)', 'Total tax expense', 'V Profit for the year'
    ]

    bs_rows = [
        'ASSETS', '1 Non-current assets', 'Property plant and equipment', 'Capital work in progress',
        'Goodwill', 'Other intangible assets', 'Intangible assets under development', 'Financial assets',
        '(i) Investment in subsidiaries', '(ii) Other Investments', '(iii) Trade receivables',
        '(iv) Other financial assets', 'Contract assets', 'Other non-current assets',
        'Non Current tax assets (net)', 'Total non current assets', '2 Current assets',
        'Inventories', 'Financial assets', '(i) Trade receivables', '(ii) Cash and cash equivalents',
        '(iii) Bank balances other than (ii) above', '(iv) Other financial assets', 'Contract assets',
        'Other current assets', 'Total current assets', 'Assets classified as held for sale',
        'Total current assets including assets held for sale', 'Total assets', 'EQUITY AND LIABILITIES',
        '1 Equity', 'Equity share capital', 'Other equity', 'Total equity', '2 Liabilities',
        'Non-current liabilities', 'Financial liabilities', '(i) Lease liabilities',
        '(ii) Other financial liabilities', 'Contract liabilities', 'Provisions',
        'Deferred tax liabilities (net)', 'Other non-current liabilities', 'Total non current liabilities',
        'Current liabilities', 'Financial liabilities', '(i) Lease liabilities', '(ii) Trade payables',
        'a) Total outstanding dues of micro enterprises and small enterprises',
        'b) Total outstanding dues of creditors other than micro enterprises and small enterprises',
        '(iii) Other financial liabilities', 'Contract liabilities', 'Provisions',
        'Current tax liabilities (net)', 'Other current liabilities', 'Total current liabilities',
        'Total liabilities', 'Total equity and liabilities'
    ]
    # Positions of the duplicated 'Provisions' label: first is non-current, second is current.
    provisions_rows = [i for i, r in enumerate(bs_rows) if r == 'Provisions']

    df_pl = pd.DataFrame(0.0, index=pl_rows, columns=actual_years)
    df_bs = pd.DataFrame(0.0, index=bs_rows, columns=actual_years)

    def get_yf_row(stmt, possible_keys, col_name):
        for key in possible_keys:
            if key in stmt.index:
                row_data = stmt.loc[key]
                if isinstance(row_data, pd.DataFrame):
                    row_data = row_data.iloc[0]
                if isinstance(row_data, pd.Series):
                    if col_name in row_data.index:
                        val = row_data[col_name]
                        if pd.notnull(val):
                            return float(val) / CRORE
                else:
                    if pd.notnull(row_data):
                        return float(row_data) / CRORE
        return 0.0

    for idx, col in enumerate(yf_cols):
        yr_str = actual_years[idx]
        rev = get_yf_row(pl_stmt, ['Total Revenue', 'Operating Revenue'], col)
        other_inc = get_yf_row(pl_stmt, ['Other Non Operating Income Expenses', 'Interest Income'], col)
        cogs = get_yf_row(pl_stmt, ['Cost Of Revenue'], col)
        emp = get_yf_row(pl_stmt, ['Employee Benefits'], col)
        sga = get_yf_row(pl_stmt, ['Selling General And Administration'], col)
        interest = get_yf_row(pl_stmt, ['Interest Expense'], col)
        da = get_yf_row(pl_stmt, ['Depreciation And Amortization In Income Statement', 'Depreciation Income Statement', 'Depreciation And Amortization'], col)
        tax = get_yf_row(pl_stmt, ['Tax Provision', 'Income Tax Expense'], col)
        net_profit = get_yf_row(pl_stmt, ['Net Income', 'Net Income Common Stockholders'], col)
        # If employee cost is reported separately, SG&A minus it is 'other'; otherwise all of SG&A is 'other'.
        other_expenses = max(0.0, sga - emp) if emp > 0 else sga

        df_pl.loc['Revenue from operations', yr_str] = rev
        df_pl.loc['Other income', yr_str] = other_inc
        df_pl.loc['Total Income', yr_str] = rev + other_inc
        df_pl.loc['Cost of raw materials and components consumed', yr_str] = cogs
        df_pl.loc['Employee benefits expense', yr_str] = emp
        df_pl.loc['Finance costs', yr_str] = interest
        df_pl.loc['Depreciation and amortization expenses', yr_str] = da
        df_pl.loc['Other expenses', yr_str] = other_expenses
        df_pl.loc['Total expenses', yr_str] = cogs + emp + interest + da + other_expenses
        df_pl.loc['III Profit before tax', yr_str] = rev + other_inc - (cogs + emp + interest + da + other_expenses)
        df_pl.loc['Total tax expense', yr_str] = tax
        df_pl.loc['Current tax', yr_str] = tax
        df_pl.loc['V Profit for the year', yr_str] = net_profit

    for idx, col in enumerate(yf_cols):
        yr_str = actual_years[idx]
        c = df_bs.columns.get_loc(yr_str)
        total_assets = get_yf_row(bs_stmt, ['Total Assets'], col)
        ppe = get_yf_row(bs_stmt, ['Net PPE', 'Gross PPE'], col)
        goodwill = get_yf_row(bs_stmt, ['Goodwill'], col)
        intangible = get_yf_row(bs_stmt, ['Other Intangible Assets'], col)
        cwip = get_yf_row(bs_stmt, ['Construction In Progress'], col)
        other_nc = get_yf_row(bs_stmt, ['Other Non Current Assets'], col)
        total_nc_assets = get_yf_row(bs_stmt, ['Total Non Current Assets'], col)
        inventories = get_yf_row(bs_stmt, ['Inventory'], col)
        receivables = get_yf_row(bs_stmt, ['Accounts Receivable'], col)
        cash = get_yf_row(bs_stmt, ['Cash And Cash Equivalents', 'Cash Cash Equivalents And Short Term Investments'], col)
        bank_other = get_yf_row(bs_stmt, ['Other Short Term Investments'], col)
        other_curr = get_yf_row(bs_stmt, ['Other Current Assets'], col)
        total_curr_assets = get_yf_row(bs_stmt, ['Current Assets'], col)
        equity = get_yf_row(bs_stmt, ['Stockholders Equity', 'Common Stock Equity'], col)
        share_cap = get_yf_row(bs_stmt, ['Common Stock', 'Capital Stock'], col)
        other_equity = get_yf_row(bs_stmt, ['Retained Earnings'], col)
        total_liab = get_yf_row(bs_stmt, ['Total Liabilities Net Minority Interest', 'Total Liabilities'], col)
        total_nc_liab = get_yf_row(bs_stmt, ['Total Non Current Liabilities Net Minority Interest', 'Total Non Current Liabilities'], col)
        lease_liab = get_yf_row(bs_stmt, ['Capital Lease Obligations'], col)
        provisions = get_yf_row(bs_stmt, ['Long Term Provisions'], col)
        deferred_tax = get_yf_row(bs_stmt, ['Non Current Deferred Taxes Liabilities'], col)
        total_curr_liab = get_yf_row(bs_stmt, ['Current Liabilities'], col)
        payables = get_yf_row(bs_stmt, ['Accounts Payable'], col)
        curr_provisions = get_yf_row(bs_stmt, ['Current Provisions'], col)
        tax_payable = get_yf_row(bs_stmt, ['Total Tax Payable'], col)
        other_curr_liab = get_yf_row(bs_stmt, ['Other Current Liabilities'], col)

        df_bs.loc['Property plant and equipment', yr_str] = ppe
        df_bs.loc['Capital work in progress', yr_str] = cwip
        df_bs.loc['Goodwill', yr_str] = goodwill
        df_bs.loc['Other intangible assets', yr_str] = intangible
        df_bs.loc['Other non-current assets', yr_str] = other_nc
        df_bs.loc['Total non current assets', yr_str] = total_nc_assets if total_nc_assets > 0 else (ppe + cwip + goodwill + intangible + other_nc)
        df_bs.loc['Inventories', yr_str] = inventories
        df_bs.loc['(i) Trade receivables', yr_str] = receivables
        df_bs.loc['(ii) Cash and cash equivalents', yr_str] = cash
        df_bs.loc['(iii) Bank balances other than (ii) above', yr_str] = bank_other
        df_bs.loc['Other current assets', yr_str] = other_curr
        df_bs.loc['Total current assets', yr_str] = total_curr_assets if total_curr_assets > 0 else (inventories + receivables + cash + bank_other + other_curr)
        df_bs.loc['Total current assets including assets held for sale', yr_str] = df_bs.loc['Total current assets', yr_str]
        df_bs.loc['Total assets', yr_str] = total_assets if total_assets > 0 else (df_bs.loc['Total non current assets', yr_str] + df_bs.loc['Total current assets', yr_str])
        df_bs.loc['Equity share capital', yr_str] = share_cap
        df_bs.loc['Other equity', yr_str] = other_equity if other_equity > 0 else (equity - share_cap)
        df_bs.loc['Total equity', yr_str] = equity if equity > 0 else (share_cap + other_equity)
        df_bs.loc['(i) Lease liabilities', yr_str] = lease_liab
        df_bs.iloc[provisions_rows[0], c] = provisions          # non-current provisions
        df_bs.loc['Deferred tax liabilities (net)', yr_str] = deferred_tax
        df_bs.loc['Total non current liabilities', yr_str] = total_nc_liab if total_nc_liab > 0 else (lease_liab + provisions + deferred_tax)
        df_bs.loc['b) Total outstanding dues of creditors other than micro enterprises and small enterprises', yr_str] = payables
        df_bs.iloc[provisions_rows[1], c] = curr_provisions     # current provisions
        df_bs.loc['Current tax liabilities (net)', yr_str] = tax_payable
        df_bs.loc['Other current liabilities', yr_str] = other_curr_liab
        df_bs.loc['Total current liabilities', yr_str] = total_curr_liab if total_curr_liab > 0 else (payables + curr_provisions + tax_payable + other_curr_liab)
        df_bs.loc['Total liabilities', yr_str] = total_liab if total_liab > 0 else (df_bs.loc['Total non current liabilities', yr_str] + df_bs.loc['Total current liabilities', yr_str])
        df_bs.loc['Total equity and liabilities', yr_str] = df_bs.loc['Total equity', yr_str] + df_bs.loc['Total liabilities', yr_str]

    return df_pl, df_bs, actual_years, forecast_years, all_years, ticker


# --------------------------------------------------------------------------
# FCFF DCF (CFA Level II, Book 3 Reading 19 and Book 2 Reading 15)
# --------------------------------------------------------------------------

DCF_DEFAULTS = {
    # Explicit forecast years before the terminal value.
    "forecast_years": 5,
    # Long-run growth for the terminal value (single-stage FCFF, B3 p204).
    # Must be sustainable; override as needed. Must stay below WACC.
    "terminal_growth": 0.04,
    # Bounds on the starting growth rate taken from historical revenue CAGR.
    # Growth then fades linearly to terminal_growth (multistage model, B3 R19).
    "growth_floor": 0.0,
    "growth_cap": 0.25,
    # Optional fixed starting growth instead of historical CAGR.
    "revenue_growth": None,
    # Upper bound on net fixed-capital investment per rupee of extra sales.
    "max_net_fcinv_rate": 1.5,
}


def _dcf_inputs(ticker, flags):
    """Pull and validate the historical inputs the FCFF model needs."""
    inc = ticker.income_stmt
    bal = ticker.balance_sheet
    cf = ticker.cashflow
    if inc is None or inc.empty or bal is None or bal.empty:
        raise ValueError("Income statement or balance sheet not available")

    cols = sorted(set(inc.columns) & set(bal.columns))
    if not cols:
        raise ValueError("Income statement and balance sheet have no common years")

    revenue = _annual_row(inc, ['Total Revenue', 'Operating Revenue'], cols)
    if revenue is None:
        raise ValueError("Revenue not available")
    cols = [c for c in cols if pd.notna(revenue.get(c)) and revenue.get(c) > 0]
    if len(cols) < 2:
        raise ValueError("Need at least two years of revenue")
    revenue = revenue.reindex(cols)

    # EBIT excluding other income: other income is non-operating (B3 p62).
    ebit = _annual_row(inc, ['Operating Income'], cols)
    if ebit is None or ebit.isna().all():
        ebit = _annual_row(inc, ['EBIT'], cols)
        flags.append("Operating income not reported; used EBIT, which may include other income")
    if ebit is None or ebit.isna().all():
        raise ValueError("Operating profit not available")

    cf_cols = cols if cf is not None and not cf.empty else []
    dep = _annual_row(cf, ['Depreciation And Amortization', 'Depreciation Amortization Depletion'], cf_cols) if cf_cols else None
    if dep is None or dep.isna().all():
        dep = _annual_row(inc, ['Reconciled Depreciation', 'Depreciation And Amortization In Income Statement'], cols)
    if dep is None or dep.isna().all():
        raise ValueError("Depreciation not available")

    capex = _annual_row(cf, ['Capital Expenditure'], cf_cols) if cf_cols else None
    if capex is not None:
        capex = capex.abs()

    interest = _annual_row(inc, ['Interest Expense', 'Interest Expense Non Operating'], cols)
    net_income = _annual_row(inc, ['Net Income Common Stockholders', 'Net Income'], cols)

    # Operating working capital excludes cash, short-term investments and
    # short-term debt (B3 p67).
    cur_assets = _annual_row(bal, ['Current Assets'], cols)
    cur_liab = _annual_row(bal, ['Current Liabilities'], cols)
    cash = _annual_row(bal, ['Cash And Cash Equivalents'], cols)
    sti = _annual_row(bal, ['Other Short Term Investments'], cols)
    cash_and_sti = _annual_row(bal, ['Cash Cash Equivalents And Short Term Investments'], cols)
    if cash_and_sti is None:
        zeros = pd.Series(0.0, index=cols)
        cash_and_sti = (cash.fillna(0) if cash is not None else zeros) + (sti.fillna(0) if sti is not None else zeros)
    st_debt = _annual_row(bal, ['Current Debt And Capital Lease Obligation', 'Current Debt'], cols)
    if cur_assets is None or cur_liab is None:
        raise ValueError("Current assets or current liabilities not available")
    owc = (cur_assets - cash_and_sti.fillna(0)) - (cur_liab - (st_debt.fillna(0) if st_debt is not None else 0))

    total_debt = _annual_row(bal, ['Total Debt'], cols)
    if total_debt is None:
        parts = [_annual_row(bal, [k], cols) for k in ('Long Term Debt And Capital Lease Obligation', 'Long Term Debt', 'Current Debt And Capital Lease Obligation', 'Current Debt')]
        ltd = parts[0] if parts[0] is not None else parts[1]
        std = parts[2] if parts[2] is not None else parts[3]
        zeros = pd.Series(0.0, index=cols)
        total_debt = (ltd.fillna(0) if ltd is not None else zeros) + (std.fillna(0) if std is not None else zeros)
        flags.append("Total debt not reported; summed long-term and current debt")
    minority = _annual_row(bal, ['Minority Interest'], cols)
    book_equity = _annual_row(bal, ['Stockholders Equity', 'Common Stock Equity'], cols)

    return {
        "years": [str(getattr(c, 'year', c)) for c in cols],
        "revenue": revenue, "ebit": ebit, "dep": dep, "capex": capex,
        "interest": interest, "net_income": net_income, "owc": owc,
        "cash_and_sti": cash_and_sti, "total_debt": total_debt,
        "minority": minority, "book_equity": book_equity,
    }


def _market_data(ticker):
    """Share price and share count. No made-up fallbacks: missing data is an error."""
    price, shares = None, None
    try:
        fi = ticker.fast_info
        price = fi.get('lastPrice') or fi.get('previousClose')
        shares = fi.get('shares')
    except Exception:
        pass
    if not shares or shares <= 0 or not price or price <= 0:
        info = ticker.info or {}
        price = price or info.get('currentPrice') or info.get('regularMarketPrice')
        shares = shares or info.get('sharesOutstanding')
    if not price or price <= 0:
        raise ValueError("Share price not available")
    if not shares or shares <= 0:
        raise ValueError("Shares outstanding not available")
    return float(price), float(shares)


def run_fcff_dcf(ticker_symbol: str, ticker=None, assumptions: dict = None) -> dict:
    """
    Two-stage FCFF valuation, discounting at WACC (CFA L2, B3 Reading 19):

        FCFF = EBIT x (1 - t) + Dep - FCInv - WCInv            (B3 p203)
        FCInv = Dep + net investment rate x change in sales    (B3 p76)
        WCInv = working-capital intensity x change in sales     (B3 p67, p76)
        Firm value = PV(FCFF) + PV(terminal value at WACC - g)  (B3 p62, p204)
        Equity value = firm value + non-operating cash - total debt - minority interest

    WACC uses market-value weights, the marginal tax rate, a regression beta
    and a synthetic-rating cost of debt (B2 Reading 15). The same total-debt
    figure is used in the WACC weights and in the equity bridge.
    """
    flags = []
    a = merge_assumptions(dict(DCF_DEFAULTS, **{k: v for k, v in (assumptions or {}).items() if v is not None}))
    t = a["marginal_tax_rate"]
    n_years = int(a["forecast_years"])
    g_term = a["terminal_growth"]

    ticker = ticker or yf.Ticker(ticker_symbol)
    d = _dcf_inputs(ticker, flags)
    price, shares = _market_data(ticker)

    rev = d["revenue"]
    last_rev = float(rev.iloc[-1])
    k = min(3, len(rev))

    # Operating ratios: average of the last up-to-3 years.
    ebit_margin = float((d["ebit"] / rev).iloc[-k:].mean())
    dep_pct = float((d["dep"] / rev).iloc[-k:].mean())

    # Working-capital intensity: operating working capital per rupee of sales.
    wc_rate = float((d["owc"] / rev).iloc[-k:].mean())

    # Net fixed-capital investment (capex beyond depreciation) per rupee of extra sales.
    d_sales = rev.diff().iloc[1:]
    if d["capex"] is not None and d["capex"].notna().sum() >= 2:
        net_inv = (d["capex"] - d["dep"]).iloc[1:]
        denom = float(d_sales[net_inv.notna()].sum())
        net_fcinv_rate = float(net_inv.dropna().sum()) / denom if denom > 0 else 0.0
        net_fcinv_rate = max(0.0, min(a["max_net_fcinv_rate"], net_fcinv_rate))
    else:
        net_fcinv_rate = 0.0
        flags.append("Capex not reported; assumed capex equals depreciation (maintenance only)")

    # Starting growth: historical revenue CAGR, bounded, then a linear fade to g_term.
    years_span = len(rev) - 1
    hist_cagr = (last_rev / float(rev.iloc[0])) ** (1 / years_span) - 1 if years_span > 0 else 0.0
    g_start = a["revenue_growth"] if a["revenue_growth"] is not None else max(a["growth_floor"], min(a["growth_cap"], hist_cagr))

    # Cost of capital (B2 Reading 15).
    beta, beta_method = estimate_beta(ticker, yf, a)
    ke = capm_cost_of_equity(a["risk_free_rate"], beta, a["equity_risk_premium"])
    last_ebit = _latest(d["ebit"], 0.0)
    last_interest = abs(_latest(d["interest"], 0.0) or 0.0)
    icr = (last_ebit / last_interest) if last_interest > 0 else None
    kd_pre, credit_band, spread = synthetic_cost_of_debt(icr, a["risk_free_rate"])
    debt = max(0.0, _latest(d["total_debt"], 0.0) or 0.0)
    market_cap_cr = price * shares / CRORE
    wacc, we, wd = weighted_average_cost_of_capital(market_cap_cr, debt, ke, kd_pre, t)
    if wacc <= g_term + 0.01:
        raise ValueError(f"WACC {wacc:.2%} is too close to terminal growth {g_term:.2%}")

    # Forecast FCFF.
    forecast = []
    prev_rev = last_rev
    pv_sum = 0.0
    for i in range(1, n_years + 2):          # last iteration = year N+1 for the terminal value
        if i <= n_years:
            g = g_start + (g_term - g_start) * (i - 1) / max(1, n_years - 1)
        else:
            g = g_term
        r = prev_rev * (1 + g)
        ds = r - prev_rev
        ebit = ebit_margin * r
        dep = dep_pct * r
        fcinv = dep + net_fcinv_rate * ds
        wcinv = wc_rate * ds
        fcff = ebit * (1 - t) + dep - fcinv - wcinv
        if i <= n_years:
            df = 1 / (1 + wacc) ** i
            pv_sum += fcff * df
            forecast.append({"year": i, "growth": g, "revenue_cr": r, "ebit_cr": ebit, "fcinv_cr": fcinv,
                             "wcinv_cr": wcinv, "fcff_cr": fcff, "pv_cr": fcff * df})
        else:
            fcff_terminal_next = fcff
        prev_rev = r

    terminal_value = fcff_terminal_next / (wacc - g_term)
    pv_terminal = terminal_value / (1 + wacc) ** n_years
    enterprise_value = pv_sum + pv_terminal

    nonop_cash = max(0.0, _latest(d["cash_and_sti"], 0.0) or 0.0)
    minority = max(0.0, _latest(d["minority"], 0.0) or 0.0)
    equity_value = enterprise_value + nonop_cash - debt - minority
    implied_price = equity_value * CRORE / shares
    flags.append("All cash and short-term investments treated as non-operating (excess) cash")

    net_income = _latest(d["net_income"])
    book_equity = _latest(d["book_equity"])
    eps = net_income * CRORE / shares if net_income is not None else None

    return {
        "implied_price": implied_price,
        "market_price": price,
        "enterprise_value_cr": enterprise_value,
        "equity_value_cr": equity_value,
        "pv_forecast_cr": pv_sum,
        "pv_terminal_cr": pv_terminal,
        "terminal_share_pct": 100 * pv_terminal / enterprise_value if enterprise_value else None,
        "revenue_growth_start": g_start,
        "historical_revenue_cagr": hist_cagr,
        "ebit_margin": ebit_margin,
        "net_fcinv_rate": net_fcinv_rate,
        "wc_rate": wc_rate,
        "eps": eps,
        "net_income_cr": net_income,
        "book_equity_cr": book_equity,
        "revenue_cr": last_rev,
        "total_debt_cr": debt,
        "nonoperating_cash_cr": nonop_cash,
        "minority_interest_cr": minority,
        "fcff_forecast": forecast,
        "wacc": wacc,
        "wacc_breakdown": {
            "risk_free_rate": a["risk_free_rate"],
            "equity_risk_premium": a["equity_risk_premium"],
            "beta": beta,
            "beta_method": beta_method,
            "cost_of_equity": ke,
            "interest_coverage": icr,
            "credit_band": credit_band,
            "credit_spread": spread,
            "pre_tax_cost_of_debt": kd_pre,
            "after_tax_cost_of_debt": kd_pre * (1 - t),
            "marginal_tax_rate": t,
            "equity_weight": we,
            "debt_weight": wd,
            "market_cap_cr": market_cap_cr,
            "debt_cr": debt,
            "wacc": wacc,
        },
        "assumptions": {k_: a[k_] for k_ in ("risk_free_rate", "equity_risk_premium", "marginal_tax_rate",
                                             "terminal_growth", "forecast_years", "growth_floor", "growth_cap")},
        "data_years": d["years"],
        "flags": flags,
    }


def _empty_result(ticker_symbol: str, model_type: str, conclusion: str, error: str) -> dict:
    """Result with every key the comparators read, set to zero."""
    return {
        "success": False,
        "ticker": ticker_symbol,
        "model_type": model_type,
        "fundamental_score": 0.0,
        "implied_value": 0.0,
        "market_price": 0.0,
        "valuation_gap_pct": 0.0,
        "conclusion": conclusion,
        "pe_ratio": 0.0,
        "de_ratio": 0.0,
        "roe_pct": 0.0,
        "net_margin_pct": 0.0,
        "wacc_pct": 0.0,
        "revenue_growth_pct": 0.0,
        "flags": [],
        "error": error,
    }


def _not_meaningful(ticker_symbol: str, reason: str) -> dict:
    """
    Returned instead of a number when no implemented model suits the company.
    success is False so screeners and comparators skip it rather than rank a
    figure from the wrong model.
    """
    res = _empty_result(ticker_symbol, "Not meaningful", f"Not meaningful: {reason}", f"Not meaningful: {reason}")
    res["not_meaningful"] = True
    return res


def _dcf_result(ticker_symbol: str, ticker, assumptions: dict) -> dict:
    dcf = run_fcff_dcf(ticker_symbol, ticker, assumptions)
    share_price = dcf["market_price"]
    implied_price = dcf["implied_price"]

    if implied_price > 0:
        valuation_gap = (share_price - implied_price) / implied_price
    else:
        valuation_gap = 1.0
        dcf["flags"].append("Implied equity value is zero or negative: debt exceeds the value of operations")

    if valuation_gap > 0.10:
        conclusion = "Overvalued"
    elif valuation_gap < -0.10:
        conclusion = "Undervalued"
    else:
        conclusion = "Fairly Valued"

    eps = dcf["eps"]
    pe_ratio = share_price / eps if eps and eps > 0 else 0.0
    book_equity = dcf["book_equity_cr"]
    de_ratio = dcf["total_debt_cr"] / book_equity if book_equity and book_equity > 0 else 0.0
    roe = dcf["net_income_cr"] / book_equity if book_equity and book_equity > 0 and dcf["net_income_cr"] is not None else 0.0
    net_margin = dcf["net_income_cr"] / dcf["revenue_cr"] if dcf["net_income_cr"] is not None and dcf["revenue_cr"] > 0 else 0.0

    # Continuous score: -valuation_gap capped between -1.0 and +1.0
    fundamental_score = -min(1.0, max(-1.0, valuation_gap))

    return {
        "success": True,
        "ticker": ticker_symbol,
        "model_type": "DCF (FCFF, two-stage)",
        "fundamental_score": fundamental_score,
        "implied_value": implied_price,
        "market_price": share_price,
        "valuation_gap_pct": valuation_gap * 100,
        "conclusion": conclusion,
        "pe_ratio": pe_ratio,
        "de_ratio": de_ratio,
        "roe_pct": roe * 100,
        "net_margin_pct": net_margin * 100,
        "wacc_pct": dcf["wacc"] * 100,
        "revenue_growth_pct": dcf["revenue_growth_start"] * 100,
        "wacc_breakdown": dcf["wacc_breakdown"],
        "dcf_detail": {k: dcf[k] for k in ("enterprise_value_cr", "equity_value_cr", "pv_forecast_cr",
                                            "pv_terminal_cr", "terminal_share_pct", "historical_revenue_cagr",
                                            "ebit_margin", "net_fcinv_rate", "wc_rate", "total_debt_cr",
                                            "nonoperating_cash_cr", "minority_interest_cr", "fcff_forecast",
                                            "data_years")},
        "assumptions": dcf["assumptions"],
        "flags": dcf["flags"],
        "error": None
    }


def analyze_fundamentals(ticker_symbol: str, model_override: str = None, assumptions: dict = None) -> dict:
    """
    Main programmatic interface: values a listed company with the model that
    suits its business.

    Routing:
    1. The company's profile comes from companies/registry.csv (sector, subtype,
       valuation type). Companies not in the registry are classified from the
       vendor's sector and industry, and the result is flagged.
    2. Statement checks can change the route: negative book equity -> distressed
       (liquidation value); free cash flow negative for 3 years -> a DCF is not
       meaningful (CFA L2, Book 3 p22).
    3. The valuation type picks the engine model:
         operating, cyclical, utility, infra, platform, conglomerate -> FCFF DCF at WACC
         banks, NBFCs, general insurers, asset managers -> DDM & residual income
         real-estate developers                       -> NAV
         distressed                                   -> liquidation value
         R&D pipeline companies                       -> pipeline profile (no fair value), or
                                                         rNPV when assumptions["pipeline_assets"]
                                                         gives peak sales per asset
         life insurers, REITs and malls,
         holding companies                            -> "not meaningful" (no number)
       There is no silent fallback to a DCF when another model fails.

    Every result carries "company_profile", "valuation_type" and "model_notes"
    (the caution for that type, e.g. "cyclical: use mid-cycle margins").

    Parameters:
    - ticker_symbol: e.g. "TCS.NS", "HDFCBANK.NS", "DLF.NS"
    - model_override: optional 'DCF' | 'DDM' | 'NAV' | 'LIQUIDATION' | 'RNPV'; skips the routing and checks
    - assumptions: optional overrides, e.g. {"risk_free_rate": 0.064, "terminal_growth": 0.05}
      (keys: see valuation_models.cost_of_capital.DEFAULT_ASSUMPTIONS and DCF_DEFAULTS).
      For R&D pipeline companies:
        {"pipeline_assets": [{"name": "SPARC122", "peak_sales_cr": 2500}, ...],
         "pipeline_defaults": {"annual_overhead_cr": 60}}
      (keys: see valuation_models.rnd_pipeline_model.PIPELINE_DEFAULTS)
    """
    profile = None
    valuation_type = None
    notes = []
    try:
        ticker = yf.Ticker(ticker_symbol)
        profile = get_profile(ticker_symbol, ticker)
        valuation_type = profile.valuation_type

        if model_override:
            selected_model = model_override.upper()
            notes.append(f"Model set manually to {selected_model}; the {VALUATION_TYPES[valuation_type]['label']} "
                         f"routing and statement checks were skipped")
            res = None
        else:
            checks = data_checks(ticker, valuation_type)
            profile.flags.extend(checks["flags"])
            if checks["force_type"]:
                valuation_type = checks["force_type"]
            info = VALUATION_TYPES[valuation_type]
            if info.get("caution"):
                notes.append(info["caution"])
            selected_model = info["current_model"]

            res = None
            if selected_model is None:
                res = _not_meaningful(ticker_symbol, info["caution"] or f"no implemented model for {info['label']}")
            elif selected_model == "DCF" and checks["dcf_not_meaningful"]:
                res = _not_meaningful(
                    ticker_symbol,
                    "free cash flow has been negative for 3 years, so a DCF would rest on the terminal value alone; "
                    "a residual income model suits this case better (CFA L2, Book 3 p22)",
                )

        if res is None:
            if selected_model == "DDM":
                res = evaluate_bank_or_nbfc(ticker_symbol, ticker, assumptions=assumptions)
            elif selected_model == "NAV":
                res = evaluate_realty_nav(ticker_symbol, ticker)
            elif selected_model == "LIQUIDATION":
                res = evaluate_liquidation_value(ticker_symbol, ticker)
            elif selected_model == "RNPV":
                res = evaluate_rnd_pipeline(ticker_symbol, ticker, pipeline_for(ticker_symbol),
                                            assumptions=assumptions, yf_module=yf)
            elif selected_model == "DCF":
                res = _dcf_result(ticker_symbol, ticker, assumptions)
            else:
                raise ValueError(f"Unknown model {selected_model!r}; use DCF, DDM, NAV, LIQUIDATION or RNPV")

    except Exception as e:
        import traceback
        res = _empty_result(ticker_symbol, "Error", "Error / Unknown", f"{str(e)}\n{traceback.format_exc()}")
        if valuation_type is None and profile is not None:
            valuation_type = profile.valuation_type

    if profile is not None:
        res["company_profile"] = profile.as_dict()
        res["flags"] = list(profile.flags) + list(res.get("flags") or [])
    res["valuation_type"] = valuation_type
    res["model_notes"] = notes
    return res

def analyze_startup(profile: dict) -> dict:
    """
    Dedicated valuation interface for early-stage and venture-backed startups across 3 stages:
    1. Pre-Revenue / Idea: Scorecard & Risk Factor Summation
    2. Seed / Early Traction: Venture Capital (VC) Method
    3. Scale / Growth: Multi-Stage Fade DCF
    """
    return evaluate_startup_auto(profile)

if __name__ == "__main__":
    # Test multi-model dispatcher across diverse sectors
    test_tickers = ["HDFCBANK.NS", "DLF.NS", "TCS.NS"]
    print("Testing Multi-Model Fundamental Analyzer...")
    for t in test_tickers:
        res = analyze_fundamentals(t)
        print(f"\n[{res['ticker']}] Model: {res.get('model_type')} | Price: INR {res.get('market_price', 0):.2f} | Implied: INR {res.get('implied_value', 0):.2f} | Score: {res.get('fundamental_score', 0):+.2f} ({res.get('conclusion')})")
        
    print("\nTesting Startup Valuation Suite (Seed Stage VC Method)...")
    startup_profile = {
        "stage": "seed",
        "revenue_cr": 8.0,
        "forecast_year5_revenue_cr": 80.0,
        "exit_multiple": 7.0,
        "target_roi": 15.0,
        "investment_cr": 6.0
    }
    startup_res = analyze_startup(startup_profile)
    print(startup_res)
