import numpy as np

def evaluate_scorecard_method(
    baseline_valuation_cr: float = 15.0,
    team_grade: float = 1.20,          # 1.0 = avg, 1.25 = strong, 0.75 = weak
    opportunity_grade: float = 1.15,
    tech_moat_grade: float = 1.10,
    competition_grade: float = 1.00,
    sales_partner_grade: float = 1.05,
    funding_need_grade: float = 1.00,
    other_grade: float = 1.00
) -> dict:
    """
    Stage 1 (Pre-Revenue): Scorecard Valuation Method (Bill Payne Method).
    Compares the startup against average funded startups in the region across weighted criteria.
    """
    weights = {
        "team": (0.30, team_grade),
        "opportunity": (0.25, opportunity_grade),
        "tech_moat": (0.15, tech_moat_grade),
        "competition": (0.10, competition_grade),
        "sales_partners": (0.10, sales_partner_grade),
        "funding_need": (0.05, funding_need_grade),
        "others": (0.05, other_grade)
    }
    
    total_multiplier = sum(w * grade for w, grade in weights.values())
    pre_money_valuation = baseline_valuation_cr * total_multiplier
    
    return {
        "method": "Scorecard Valuation Method (Payne)",
        "baseline_valuation_cr": baseline_valuation_cr,
        "composite_multiplier": round(total_multiplier, 3),
        "pre_money_valuation_cr": round(pre_money_valuation, 2),
        "factor_breakdown": {k: {"weight": w, "grade": g} for k, (w, g) in weights.items()}
    }

def evaluate_risk_factor_method(
    baseline_valuation_cr: float = 15.0,
    step_adjustment_cr: float = 1.5,   # Adjustment per risk grade (+2 to -2)
    risk_grades: dict = None
) -> dict:
    """
    Stage 1 (Pre-Revenue): Risk Factor Summation Method.
    Evaluates 12 distinct venture risk buckets, adjusting baseline by +/- step per grade.
    """
    default_risks = {
        "management_risk": 1,           # +1 = low risk (+1 step)
        "stage_of_business": 0,          # 0 = neutral
        "legislation_political_risk": 0,
        "manufacturing_supply_risk": 0,
        "sales_marketing_risk": 1,
        "funding_capital_risk": -1,      # -1 = high risk (-1 step)
        "competition_risk": 0,
        "technology_risk": 1,
        "litigation_risk": 0,
        "international_risk": 0,
        "reputation_risk": 0,
        "exit_potential_risk": 1
    }
    
    grades = risk_grades or default_risks
    total_adjustment = sum(grade * step_adjustment_cr for grade in grades.values())
    pre_money_valuation = max(2.0, baseline_valuation_cr + total_adjustment)
    
    return {
        "method": "Risk Factor Summation Method",
        "baseline_valuation_cr": baseline_valuation_cr,
        "net_risk_adjustment_cr": round(total_adjustment, 2),
        "pre_money_valuation_cr": round(pre_money_valuation, 2),
        "risk_breakdown": grades
    }

def evaluate_vc_method(
    forecast_year5_revenue_cr: float,
    exit_revenue_multiple: float = 6.0,
    target_roi_multiple: float = 15.0,      # 15x return threshold (approx 45% IRR)
    investment_amount_cr: float = 5.0,
    anticipated_future_dilution_pct: float = 30.0
) -> dict:
    """
    Stage 2 (Seed / Early Traction): The Venture Capital (VC) Method.
    Solves backwards from the terminal exit event against the fund's target hurdle rate.
    """
    # 1. Exit / Terminal Value at Year 5
    terminal_exit_value = forecast_year5_revenue_cr * exit_revenue_multiple
    
    # 2. Post-Money Valuation Required for Target ROI
    unadjusted_post_money = terminal_exit_value / target_roi_multiple
    
    # 3. Adjust for subsequent funding rounds dilution
    dilution_factor = 1.0 - (anticipated_future_dilution_pct / 100.0)
    retention_adjusted_post_money = unadjusted_post_money * dilution_factor
    
    # 4. Pre-Money Valuation
    pre_money_valuation = max(1.0, retention_adjusted_post_money - investment_amount_cr)
    post_money_valuation = pre_money_valuation + investment_amount_cr
    investor_equity_share_pct = (investment_amount_cr / post_money_valuation) * 100.0
    
    return {
        "method": "Venture Capital (VC) Method",
        "stage": "Seed / Early Traction",
        "terminal_exit_value_cr": round(terminal_exit_value, 2),
        "target_roi_multiple": f"{target_roi_multiple}x",
        "pre_money_valuation_cr": round(pre_money_valuation, 2),
        "post_money_valuation_cr": round(post_money_valuation, 2),
        "investment_amount_cr": investment_amount_cr,
        "investor_equity_pct": round(investor_equity_share_pct, 2)
    }

def evaluate_scale_stage_dcf(
    current_revenue_cr: float,
    growth_rates: list = None,          # e.g., [0.50, 0.40, 0.30, 0.20, 0.15] for 5 years
    operating_margins: list = None,     # e.g., [0.05, 0.10, 0.15, 0.18, 0.20] expanding
    tax_rate: float = 0.25,
    discount_rate: float = 0.15,        # 15% discount rate for scale stage venture
    terminal_growth_rate: float = 0.05
) -> dict:
    """
    Stage 3 (Scale / Growth / Series B+): Multi-Stage Fade DCF.
    Models hyper-growth fading to industry steady state with operating margin expansion.
    """
    if growth_rates is None:
        growth_rates = [0.50, 0.40, 0.30, 0.20, 0.15]
    if operating_margins is None:
        operating_margins = [0.05, 0.10, 0.14, 0.18, 0.20]
        
    forecast_revs = []
    forecast_ebit = []
    forecast_fcfs = []
    pv_fcfs = []
    
    rev = current_revenue_cr
    for year, (g, m) in enumerate(zip(growth_rates, operating_margins), 1):
        rev *= (1 + g)
        ebit = rev * m
        nopat = ebit * (1 - tax_rate)
        # Reinvestment rate assumption (40% of NOPAT in growth stage)
        fcf = nopat * 0.60
        df = 1.0 / ((1 + discount_rate) ** year)
        pv = fcf * df
        
        forecast_revs.append(round(rev, 2))
        forecast_ebit.append(round(ebit, 2))
        forecast_fcfs.append(round(fcf, 2))
        pv_fcfs.append(round(pv, 2))
        
    sum_pv_fcfs = sum(pv_fcfs)
    terminal_fcf = forecast_fcfs[-1] * (1 + terminal_growth_rate)
    terminal_value = terminal_fcf / (discount_rate - terminal_growth_rate)
    pv_terminal_value = terminal_value / ((1 + discount_rate) ** len(growth_rates))
    
    enterprise_valuation = sum_pv_fcfs + pv_terminal_value
    
    return {
        "method": "Multi-Stage Scale-Up DCF",
        "stage": "Scale / Growth (Series B+ to Pre-IPO)",
        "enterprise_valuation_cr": round(enterprise_valuation, 2),
        "5yr_revenue_projection_cr": forecast_revs,
        "5yr_ebit_projection_cr": forecast_ebit,
        "pv_explicit_fcfs_cr": round(sum_pv_fcfs, 2),
        "pv_terminal_value_cr": round(pv_terminal_value, 2)
    }

def evaluate_startup_auto(profile: dict) -> dict:
    """
    Automated router for the 3-Stage Startup Valuation Framework.
    
    Profile keys:
    - stage: 'pre_revenue' | 'seed' | 'scale' (or inferred)
    - revenue_cr: current annual revenue in Cr
    - investment_cr: capital ask
    """
    stage = profile.get("stage")
    rev = profile.get("revenue_cr", 0.0)
    
    if not stage:
        if rev <= 0:
            stage = "pre_revenue"
        elif rev < 25.0:
            stage = "seed"
        else:
            stage = "scale"
            
    if stage == "pre_revenue":
        scorecard = evaluate_scorecard_method(
            baseline_valuation_cr=profile.get("baseline_cr", 15.0),
            team_grade=profile.get("team_grade", 1.20),
            opportunity_grade=profile.get("opportunity_grade", 1.15),
            tech_moat_grade=profile.get("tech_moat_grade", 1.10)
        )
        risk_factor = evaluate_risk_factor_method(
            baseline_valuation_cr=profile.get("baseline_cr", 15.0)
        )
        blended_pre_money = (scorecard["pre_money_valuation_cr"] + risk_factor["pre_money_valuation_cr"]) / 2.0
        return {
            "stage": "Pre-Revenue / Idea Stage",
            "recommended_framework": "Scorecard & Risk Factor Summation",
            "blended_pre_money_cr": round(blended_pre_money, 2),
            "scorecard_details": scorecard,
            "risk_factor_details": risk_factor
        }
    elif stage == "seed":
        f5_rev = profile.get("forecast_year5_revenue_cr", max(50.0, rev * 8.0))
        return evaluate_vc_method(
            forecast_year5_revenue_cr=f5_rev,
            exit_revenue_multiple=profile.get("exit_multiple", 6.0),
            target_roi_multiple=profile.get("target_roi", 15.0),
            investment_amount_cr=profile.get("investment_cr", 5.0)
        )
    else:  # scale
        return evaluate_scale_stage_dcf(
            current_revenue_cr=rev,
            discount_rate=profile.get("discount_rate", 0.15)
        )
