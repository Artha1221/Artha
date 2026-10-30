import warnings
import numpy as np
import pandas as pd
import yfinance as yf

warnings.filterwarnings("ignore", category=RuntimeWarning)

def evaluate_liquidation_value(ticker_symbol: str, ticker_obj=None) -> dict:
    """
    Evaluates Distressed / Near-Bankruptcy Companies using an Asset-Based Liquidation Model.
    
    Why Asset-Based Liquidation for Distressed Firms:
    - When a company is in severe financial distress or bankruptcy, DCF and multiple models break.
    - Value is determined by Orderly Liquidation Value (OLV) and Forced Liquidation Value (FLV)
      of assets after satisfying senior debt and creditor obligations.
    """
    try:
        if ticker_obj is None:
            ticker = yf.Ticker(ticker_symbol)
        else:
            ticker = ticker_obj

        balance_sheet = ticker.balance_sheet
        if balance_sheet.empty:
            raise ValueError(f"Insufficient balance sheet data for {ticker_symbol}")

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
        
        def get_bs_item(keys, default=0.0):
            for k in keys:
                if k in balance_sheet.index:
                    row = balance_sheet.loc[k]
                    if isinstance(row, pd.DataFrame):
                        row = row.iloc[0]
                    if len(row) > 0 and pd.notnull(row.iloc[0]):
                        return float(row.iloc[0]) / 10000000.0
            return default

        # Balance Sheet Line Items (in INR Crores)
        cash = get_bs_item(['Cash And Cash Equivalents', 'Cash Cash Equivalents And Short Term Investments'])
        short_term_inv = get_bs_item(['Other Short Term Investments', 'Available For Sale Securities'])
        receivables = get_bs_item(['Accounts Receivable', 'Receivables'])
        inventories = get_bs_item(['Inventory', 'Inventories'])
        other_current = get_bs_item(['Other Current Assets'])
        
        net_ppe = get_bs_item(['Net PPE', 'Gross PPE', 'Property Plant And Equipment Net'])
        cwip = get_bs_item(['Construction In Progress', 'Capital Work In Progress'])
        intangibles = get_bs_item(['Goodwill', 'Other Intangible Assets'])
        other_non_current = get_bs_item(['Other Non Current Assets'])
        
        total_debt = get_bs_item(['Total Debt', 'Long Term Debt', 'Current Debt'])
        total_liabilities = get_bs_item(['Total Liabilities Net Minority Interest', 'Total Liabilities'])
        
        # 1. ORDERLY LIQUIDATION VALUE (OLV) - 6 to 12 months asset sale
        olv_cash = (cash + short_term_inv) * 1.00
        olv_receivables = receivables * 0.75
        olv_inventory = inventories * 0.50
        olv_other_current = other_current * 0.30
        olv_ppe = net_ppe * 0.45
        olv_cwip = cwip * 0.20
        olv_intangibles = 0.0  # Intangibles & goodwill typically evaporate in distress
        olv_other_nc = other_non_current * 0.20
        
        total_olv_assets = (olv_cash + olv_receivables + olv_inventory + olv_other_current +
                            olv_ppe + olv_cwip + olv_intangibles + olv_other_nc)
                            
        # Net recovery to equity holders after clearing total liabilities
        olv_equity_value = max(0.0, total_olv_assets - total_liabilities)
        olv_per_share = (olv_equity_value * 10000000.0) / (shares_outstanding * 10000000.0) if shares_outstanding > 0 else 0.0
        
        # 2. FORCED LIQUIDATION VALUE (FLV) - Rapid 30-60 day fire-sale
        flv_cash = (cash + short_term_inv) * 1.00
        flv_receivables = receivables * 0.50
        flv_inventory = inventories * 0.30
        flv_ppe = net_ppe * 0.25
        total_flv_assets = flv_cash + flv_receivables + flv_inventory + flv_ppe
        flv_equity_value = max(0.0, total_flv_assets - total_liabilities)
        flv_per_share = (flv_equity_value * 10000000.0) / (shares_outstanding * 10000000.0) if shares_outstanding > 0 else 0.0
        
        # Composite Liquidation Implied Value (weighted 70% OLV + 30% FLV)
        implied_price = (0.70 * olv_per_share) + (0.30 * flv_per_share)
        
        valuation_gap = (share_price - implied_price) / implied_price if implied_price > 0 else 1.0
        
        if implied_price <= 0.01:
            conclusion = "Distressed / High Bankruptcy Risk (Zero Equity Residual)"
            fundamental_score = -1.0
        elif valuation_gap > 0.10:
            conclusion = "Overvalued (Trading above liquidation residual)"
            fundamental_score = -min(1.0, valuation_gap)
        else:
            conclusion = "Trading near or below Liquidation Asset Value"
            fundamental_score = 0.50
            
        return {
            "success": True,
            "ticker": ticker_symbol,
            "model_type": "Asset-Based Liquidation (Distressed)",
            "fundamental_score": fundamental_score,
            "implied_value": implied_price,
            "market_price": share_price,
            "valuation_gap_pct": valuation_gap * 100.0,
            "conclusion": conclusion,
            "olv_per_share": olv_per_share,
            "flv_per_share": flv_per_share,
            "total_liquidation_assets_cr": total_olv_assets,
            "total_liabilities_cr": total_liabilities,
            "error": None
        }
        
    except Exception as e:
        import traceback
        return {
            "success": False,
            "ticker": ticker_symbol,
            "model_type": "Asset-Based Liquidation (Distressed)",
            "fundamental_score": -1.0,
            "implied_value": 0.0,
            "market_price": 0.0,
            "valuation_gap_pct": 0.0,
            "conclusion": "Error / Unknown",
            "olv_per_share": 0.0,
            "flv_per_share": 0.0,
            "total_liquidation_assets_cr": 0.0,
            "total_liabilities_cr": 0.0,
            "error": f"Liquidation Model Error: {str(e)}\n{traceback.format_exc()}"
        }
