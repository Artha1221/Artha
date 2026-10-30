import warnings
import numpy as np
import pandas as pd
import yfinance as yf

warnings.filterwarnings("ignore", category=RuntimeWarning)

def evaluate_realty_nav(ticker_symbol: str, ticker_obj=None) -> dict:
    """
    Evaluates Real Estate & Asset-Heavy Holding Companies (DLF, Godrej Properties, Lodha, etc.)
    using an Adjusted Net Asset Value (NAV) model.
    
    Why NAV over DCF for Real Estate:
    - Real estate companies own valuable land banks recorded at historical book cost, not market value.
    - Cash flows are lumpy and depend on launch cycles rather than steady-state margins.
    - True intrinsic value = Value of Land Bank + Ongoing Project Pipeline NPV + Cash - Net Debt.
    """
    try:
        if ticker_obj is None:
            ticker = yf.Ticker(ticker_symbol)
        else:
            ticker = ticker_obj

        balance_sheet = ticker.balance_sheet
        income_stmt = ticker.income_stmt
        
        if balance_sheet.empty:
            raise ValueError(f"Insufficient balance sheet data for {ticker_symbol}")

        # Extract Share Price and Shares Outstanding
        fast_info = ticker.fast_info
        share_price = fast_info.get('lastPrice') or fast_info.get('previousClose')
        shares_out_raw = fast_info.get('shares')
        
        if not shares_out_raw or shares_out_raw <= 0 or not share_price:
            # Fallback to info; no invented price or share count
            info = ticker.info or {}
            share_price = share_price or info.get('currentPrice') or info.get('regularMarketPrice')
            shares_out_raw = shares_out_raw or info.get('sharesOutstanding')
        if not share_price or share_price <= 0:
            raise ValueError(f"Share price not available for {ticker_symbol}")
        if not shares_out_raw or shares_out_raw <= 0:
            raise ValueError(f"Shares outstanding not available for {ticker_symbol}")
            
        shares_outstanding = float(shares_out_raw) / 10000000.0  # Crores
        
        # Helper to extract latest balance sheet line item
        def get_bs_item(keys, default=0.0):
            for k in keys:
                if k in balance_sheet.index:
                    row = balance_sheet.loc[k]
                    if isinstance(row, pd.DataFrame):
                        row = row.iloc[0]
                    if len(row) > 0 and pd.notnull(row.iloc[0]):
                        return float(row.iloc[0]) / 10000000.0
            return default

        # 1. Real Estate Asset Components (in INR Crores)
        inventories = get_bs_item(['Inventory', 'Inventories', 'Work In Progress'])
        net_ppe = get_bs_item(['Net PPE', 'Gross PPE', 'Property Plant And Equipment Net'])
        cwip = get_bs_item(['Construction In Progress', 'Capital Work In Progress'])
        other_non_curr = get_bs_item(['Other Non Current Assets', 'Investment Properties', 'Non Current Financial Assets'])
        
        cash_and_equiv = get_bs_item(['Cash And Cash Equivalents', 'Cash Cash Equivalents And Short Term Investments'])
        short_term_inv = get_bs_item(['Other Short Term Investments', 'Available For Sale Securities'])
        total_liquid_cash = cash_and_equiv + short_term_inv
        
        # Receivables & Contract Assets
        receivables = get_bs_item(['Accounts Receivable', 'Receivables'])
        
        # 2. Debt & Liabilities
        total_debt = get_bs_item(['Total Debt', 'Long Term Debt', 'Current Debt'])
        total_liab = get_bs_item(['Total Liabilities Net Minority Interest', 'Total Liabilities'])
        current_liab = get_bs_item(['Current Liabilities', 'Payables And Accrued Expenses'])
        
        # Total Equity (Book Value)
        book_equity = get_bs_item(['Stockholders Equity', 'Common Stock Equity'])
        
        # 3. NAV Revaluation Multipliers
        # In Indian Real Estate, historical inventory/land bank is carried at cost.
        # Average market realization / pipeline markup is typically 1.35x - 1.65x of book cost for Tier-1 developers.
        inventory_markup = 1.40  # 40% markup on historical land cost & WIP
        ppe_commercial_markup = 1.25  # Annuity/commercial yield markup
        receivable_haircut = 0.90  # 10% collection risk
        
        # Gross Asset Value (GAV)
        gav_pipeline = (inventories * inventory_markup) + cwip + (net_ppe * ppe_commercial_markup)
        gav_other = (other_non_curr * 1.10) + (receivables * receivable_haircut)
        gross_asset_value = gav_pipeline + gav_other + total_liquid_cash
        
        # Effective Net Asset Value (NAV)
        effective_liabilities = total_debt if total_debt > 0 else (current_liab * 0.70)
        net_asset_value = gross_asset_value - effective_liabilities
        
        # Fallback to book equity if NAV estimate is negative/erroneous
        if net_asset_value <= 0:
            net_asset_value = max(book_equity, 100.0)
            
        nav_per_share = (net_asset_value * 10000000.0) / (shares_outstanding * 10000000.0) if shares_outstanding > 0 else 1.0
        
        # Valuation Gap vs NAV
        valuation_gap = (share_price - nav_per_share) / nav_per_share if nav_per_share > 0 else 0.0
        
        if valuation_gap > 0.10:
            conclusion = "Overvalued (Trading at Premium to NAV)"
        elif valuation_gap < -0.10:
            conclusion = "Undervalued (Trading at Discount to NAV)"
        else:
            conclusion = "Fairly Valued (In line with NAV)"
            
        fundamental_score = -min(1.0, max(-1.0, valuation_gap))
        
        # Calculate P/NAV and P/B
        price_to_nav = share_price / nav_per_share if nav_per_share > 0 else 1.0
        bvps = (book_equity * 10000000.0) / (shares_outstanding * 10000000.0) if shares_outstanding > 0 else 1.0
        pb_ratio = share_price / bvps if bvps > 0 else 1.0
        
        return {
            "success": True,
            "ticker": ticker_symbol,
            "model_type": "NAV (Net Asset Value - Real Estate)",
            "fundamental_score": fundamental_score,
            "implied_value": nav_per_share,
            "market_price": share_price,
            "valuation_gap_pct": valuation_gap * 100.0,
            "conclusion": conclusion,
            "nav_per_share": nav_per_share,
            "price_to_nav": price_to_nav,
            "pb_ratio": pb_ratio,
            "gross_asset_value_cr": gross_asset_value,
            "net_debt_cr": max(0.0, total_debt - total_liquid_cash),
            "book_equity_cr": book_equity,
            "error": None
        }
        
    except Exception as e:
        import traceback
        return {
            "success": False,
            "ticker": ticker_symbol,
            "model_type": "NAV (Net Asset Value - Real Estate)",
            "fundamental_score": 0.0,
            "implied_value": 0.0,
            "market_price": 0.0,
            "valuation_gap_pct": 0.0,
            "conclusion": "Error / Unknown",
            "nav_per_share": 0.0,
            "price_to_nav": 0.0,
            "pb_ratio": 0.0,
            "gross_asset_value_cr": 0.0,
            "net_debt_cr": 0.0,
            "book_equity_cr": 0.0,
            "error": f"NAV Engine Error: {str(e)}\n{traceback.format_exc()}"
        }
