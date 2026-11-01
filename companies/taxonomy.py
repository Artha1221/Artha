"""
Company taxonomy: which kind of business a company is, and therefore which
valuation and forecasting approach fits it.

Two levels:

1. SUBTYPES      - what the business does (e.g. "Integrated steel", "Life insurer").
                   Each subtype has a default valuation type and a forecast driver.
2. VALUATION_TYPES - the archetype that decides the valuation method
                   (e.g. CYCLICAL_COMMODITY, LIFE_INSURER, RND_PIPELINE).

Why: the CFA Level II model-selection rule says the model must follow the
company's characteristics (dividend policy, cash-flow profile, life-cycle stage),
not its sector label (SchweserNotes 2026, Book 3, Reading 18 p22 and p50;
Reading 22 p185). Two companies in the same sector can need different models,
e.g. Sun Pharma (steady generics cash flows -> DCF) and SPARC (R&D pipeline -> rNPV).

Each valuation type records:
- ideal_methods   : what a professional would use (many are not built yet)
- current_model   : the model this code can run today ("DCF", "DDM", "NAV",
                    "LIQUIDATION", "RNPV"), or None when no built model fits. None means
                    the engine returns "not meaningful" instead of a misleading number.
- caution         : shown with the result whenever current_model is only an
                    approximation of the ideal method.
"""

# Models the engine can actually run today.
IMPLEMENTED_MODELS = {
    "DCF": "Two-stage FCFF DCF (fundamental_analyzer.run_fcff_dcf)",
    "DDM": "Dividend discount + residual income (valuation_models.ddm_model)",
    "NAV": "Adjusted net asset value for developers (valuation_models.nav_model)",
    "LIQUIDATION": "Orderly / forced liquidation value (valuation_models.distressed_model)",
    "RNPV": "Pipeline profile, plus risk-adjusted NPV when peak sales are supplied "
            "(valuation_models.rnd_pipeline_model)",
}

VALUATION_TYPES = {
    "OPERATING": {
        "label": "Operating company with steady cash flows",
        "ideal_methods": ["FCFF DCF", "P/E", "EV/EBITDA"],
        "current_model": "DCF",
        "caution": None,
    },
    "CYCLICAL_COMMODITY": {
        "label": "Cyclical commodity producer",
        "ideal_methods": ["Mid-cycle EV/EBITDA", "EV per tonne of capacity", "Replacement cost",
                          "Existing capacity and expansion projects valued separately"],
        "current_model": "DCF",
        "caution": "Cyclical business: the DCF uses 3-year average margins, not a full-cycle "
                   "normalisation, and does not value expansion projects separately. Treat as indicative.",
    },
    "RESOURCE_RESERVES": {
        "label": "Resource owner valued on its reserves",
        "ideal_methods": ["Reserve-based NAV", "EV per reserve unit", "DDM for high payout"],
        "current_model": "DCF",
        "caution": "Value depends on reserves and commodity prices; reserve data is not in the "
                   "dataset yet, so the DCF is only indicative.",
    },
    "REGULATED_UTILITY": {
        "label": "Regulated utility (returns set on regulated equity)",
        "ideal_methods": ["DCF on regulated equity", "DDM", "P/B vs allowed return"],
        "current_model": "DCF",
        "caution": "Regulated returns are not modelled explicitly; the DCF extrapolates history.",
    },
    "INFRA_ASSETS": {
        "label": "Owner of concession or project assets",
        "ideal_methods": ["Project-by-project FCFE DCF", "EV per MW / per km", "Concession-life DCF"],
        "current_model": "DCF",
        "caution": "Concession and project assets have finite lives; a perpetual-growth DCF can "
                   "overstate value.",
    },
    "PLATFORM_GROWTH": {
        "label": "Internet or platform business still scaling",
        "ideal_methods": ["EV/Sales", "DCF with a fade to steady-state margins", "Unit economics"],
        "current_model": "DCF",
        "caution": "Early-stage economics: the DCF is meaningful only once free cash flow is positive.",
    },
    "CONGLOMERATE": {
        "label": "Multi-business group",
        "ideal_methods": ["Sum-of-the-parts", "Holding-company discount"],
        "current_model": "DCF",
        "caution": "Several businesses (and sometimes listed stakes) are valued as one; a "
                   "sum-of-the-parts valuation is needed for a reliable answer.",
    },
    "HOLDING_COMPANY": {
        "label": "Holding company whose value sits in listed or unlisted stakes",
        "ideal_methods": ["NAV of stakes with a holding-company discount", "Sum-of-the-parts"],
        "current_model": None,
        "caution": "Value sits mainly in stakes in other companies; a consolidated DCF would double "
                   "count or mix financial and operating businesses.",
    },
    "BANK": {
        "label": "Bank",
        "ideal_methods": ["Residual income", "P/adjusted book vs ROE", "DDM"],
        "current_model": "DDM",
        "caution": None,
    },
    "NBFC": {
        "label": "Non-bank lender or housing finance company",
        "ideal_methods": ["Residual income", "P/adjusted book vs ROE", "DDM"],
        "current_model": "DDM",
        "caution": None,
    },
    "LIFE_INSURER": {
        "label": "Life insurer",
        "ideal_methods": ["Embedded value", "P/EV", "Appraisal value"],
        "current_model": None,
        "caution": "Life insurers' reported profits understate value; an embedded-value model "
                   "is needed and is not built yet.",
    },
    "GENERAL_INSURER": {
        "label": "General insurer or reinsurer",
        "ideal_methods": ["P/B vs ROE", "Residual income", "Combined ratio analysis"],
        "current_model": "DDM",
        "caution": "Uses the bank-style residual income model; underwriting cycles are not modelled.",
    },
    "ASSET_MANAGER": {
        "label": "Asset manager, exchange or capital-markets firm",
        "ideal_methods": ["P/E", "Market cap as % of AUM", "DDM"],
        "current_model": "DDM",
        "caution": "Uses the dividend and residual income model; AUM-based checks are not built yet.",
    },
    "REALTY_DEVELOPER": {
        "label": "Real estate developer",
        "ideal_methods": ["NAV of land bank and projects", "P/B"],
        "current_model": "NAV",
        "caution": "NAV uses fixed markups on book values, not project-level cash flows.",
    },
    "RENTAL_REAL_ESTATE": {
        "label": "Rental real estate (REITs, malls, offices)",
        "ideal_methods": ["Cap rate on net operating income", "P/FFO and P/AFFO", "Distribution DDM"],
        "current_model": None,
        "caution": "Rental assets need cap-rate or FFO-based valuation; the developer NAV model "
                   "does not fit.",
    },
    "RND_PIPELINE": {
        "label": "R&D pipeline company (mostly pre-profit)",
        "ideal_methods": ["Risk-adjusted NPV (rNPV) of the pipeline", "Real options", "Cash runway"],
        "current_model": "RNPV",
        "caution": "Value lies in the pipeline. Without your peak-sales estimates no fair value is "
                   "given: the result shows what the market pays for the pipeline, cash runway and "
                   "dilution. Supply peak sales per asset to run the risk-adjusted NPV.",
    },
    "DISTRESSED": {
        "label": "Financially distressed company",
        "ideal_methods": ["Orderly and forced liquidation value", "Recovery analysis"],
        "current_model": "LIQUIDATION",
        "caution": "Going-concern value is doubtful; liquidation value is shown instead.",
    },
}

# Valuation types for financial firms (debt is an operating input, so FCFF/WACC
# does not apply and the distress rule based on leverage is skipped).
FINANCIAL_TYPES = {"BANK", "NBFC", "LIFE_INSURER", "GENERAL_INSURER", "ASSET_MANAGER"}

# Subtypes: what the business does. `valuation_type` is the default archetype;
# a company can override it in registry.csv.
SUBTYPES = {
    # FMCG
    "FMCG_STAPLES": {"sector": "FMCG", "label": "Packaged food, personal care and household goods",
                     "valuation_type": "OPERATING", "forecast_driver": "Volume growth x price and mix"},
    "ALCOBEV": {"sector": "FMCG", "label": "Alcoholic beverages",
                "valuation_type": "OPERATING", "forecast_driver": "Volume x realisation, state excise changes"},
    "AGRI_PROCESSING": {"sector": "FMCG", "label": "Agri-commodity processing",
                        "valuation_type": "OPERATING", "forecast_driver": "Volume x processing margin"},
    "CONSUMER_PRODUCTS": {"sector": "Consumer", "label": "Consumer durables, paints and branded products",
                          "valuation_type": "OPERATING", "forecast_driver": "Volume x price and product mix"},
    "RETAIL": {"sector": "Consumer", "label": "Retail stores and branded jewellery",
               "valuation_type": "OPERATING", "forecast_driver": "Store count x sales per store and margin"},
    "HOTELS": {"sector": "Consumer", "label": "Hotels and hospitality",
               "valuation_type": "OPERATING", "forecast_driver": "Rooms x occupancy x average room rate"},
    "RESTAURANTS": {"sector": "Consumer", "label": "Restaurants and food service",
                    "valuation_type": "OPERATING", "forecast_driver": "Store count x same-store sales and margin"},
    "CONSUMER_SERVICES": {"sector": "Consumer", "label": "Travel, education and other consumer services",
                          "valuation_type": "OPERATING", "forecast_driver": "Customers x fee per transaction"},
    "MEDIA": {"sector": "Consumer", "label": "Media and entertainment",
              "valuation_type": "OPERATING", "forecast_driver": "Advertising, subscriptions and ticket sales"},
    "TEXTILES": {"sector": "Consumer", "label": "Textiles and apparel manufacturing",
                 "valuation_type": "OPERATING", "forecast_driver": "Volume x realisation and raw-material spread"},
    "SPECIALTY_CHEMICALS": {"sector": "Chemicals", "label": "Specialty and industrial chemicals",
                            "valuation_type": "OPERATING", "forecast_driver": "Volume x price and input-cost spread"},
    "COMMODITY_TRADING": {"sector": "Diversified", "label": "Commodity trading",
                          "valuation_type": "CYCLICAL_COMMODITY", "forecast_driver": "Trade volume x spread"},
    "FERTILISERS_AGROCHEMICALS": {"sector": "Chemicals", "label": "Fertilisers and crop protection",
                                  "valuation_type": "CYCLICAL_COMMODITY", "forecast_driver": "Seasonal volumes x realisation and input cost"},
    # IT
    "IT_SERVICES": {"sector": "Information Technology", "label": "IT and engineering services",
                    "valuation_type": "OPERATING", "forecast_driver": "USD revenue growth x INR rate, deal wins, margin"},
    "INTERNET_PLATFORM": {"sector": "Information Technology", "label": "Internet and platform businesses",
                          "valuation_type": "PLATFORM_GROWTH", "forecast_driver": "Users x revenue per user, take rate"},
    "IT_HARDWARE": {"sector": "Information Technology", "label": "IT hardware, telecom equipment and distribution",
                    "valuation_type": "OPERATING", "forecast_driver": "Order book and volume x margin"},
    "TELECOM_OPERATOR": {"sector": "Telecommunication", "label": "Telecom network operator",
                         "valuation_type": "OPERATING", "forecast_driver": "Subscribers x revenue per user and network cost"},
    "TELECOM_INFRA": {"sector": "Telecommunication", "label": "Telecom towers and network infrastructure",
                      "valuation_type": "INFRA_ASSETS", "forecast_driver": "Tenancies x lease rate and network utilisation"},
    # Infrastructure and capital goods
    "EPC_CONTRACTOR": {"sector": "Infrastructure", "label": "EPC and construction contractor",
                       "valuation_type": "OPERATING", "forecast_driver": "Order book x execution rate"},
    "ROLLING_STOCK_CAPGOODS": {"sector": "Infrastructure", "label": "Rail rolling stock and capital goods",
                               "valuation_type": "OPERATING", "forecast_driver": "Order book x execution rate"},
    "LOGISTICS": {"sector": "Infrastructure", "label": "Ports, logistics and container transport",
                  "valuation_type": "OPERATING", "forecast_driver": "Volumes handled x realisation"},
    "AVIATION": {"sector": "Infrastructure", "label": "Airline",
                 "valuation_type": "OPERATING", "forecast_driver": "Passengers x fare less fuel and lease costs"},
    "CONCESSION_ASSETS": {"sector": "Infrastructure", "label": "Toll roads, airports and other concessions",
                          "valuation_type": "INFRA_ASSETS", "forecast_driver": "Traffic x tariff over concession life"},
    "ENGINEERING_SERVICES": {"sector": "Infrastructure", "label": "Water, engineering and consultancy services",
                             "valuation_type": "OPERATING", "forecast_driver": "Order book x execution rate"},
    "POWER_EQUIPMENT": {"sector": "Energy & Power", "label": "Power and electrical equipment",
                        "valuation_type": "OPERATING", "forecast_driver": "Order book x execution rate"},
    # Automobile
    "AUTO_OEM": {"sector": "Automobile", "label": "Passenger vehicle and two-wheeler makers",
                 "valuation_type": "OPERATING", "forecast_driver": "Monthly unit sales x realisation per vehicle"},
    "CV_TRACTOR_OEM": {"sector": "Automobile", "label": "Commercial vehicle and tractor makers",
                       "valuation_type": "OPERATING", "forecast_driver": "Unit sales (cyclical) x realisation"},
    "AUTO_ANCILLARY": {"sector": "Automobile", "label": "Auto components",
                       "valuation_type": "OPERATING", "forecast_driver": "OEM production volumes x content per vehicle"},
    "TYRES": {"sector": "Automobile", "label": "Tyres",
              "valuation_type": "OPERATING", "forecast_driver": "Replacement and OEM volumes x price, rubber cost"},
    # Financials
    "PSU_BANK": {"sector": "Banking & Finance", "label": "Public sector bank",
                 "valuation_type": "BANK", "forecast_driver": "Loan growth x NIM - credit cost"},
    "PRIVATE_BANK": {"sector": "Banking & Finance", "label": "Private sector bank",
                     "valuation_type": "BANK", "forecast_driver": "Loan growth x NIM - credit cost"},
    "NBFC_HFC": {"sector": "Banking & Finance", "label": "NBFC, housing finance or government lender",
                 "valuation_type": "NBFC", "forecast_driver": "AUM growth x spread - credit cost"},
    "LIFE_INSURANCE": {"sector": "Banking & Finance", "label": "Life insurer",
                       "valuation_type": "LIFE_INSURER", "forecast_driver": "Premium growth x new-business margin"},
    "GENERAL_INSURANCE": {"sector": "Banking & Finance", "label": "General insurer or reinsurer",
                          "valuation_type": "GENERAL_INSURER", "forecast_driver": "Premium growth, combined ratio, investment yield"},
    "ASSET_MANAGEMENT": {"sector": "Banking & Finance", "label": "Asset manager",
                         "valuation_type": "ASSET_MANAGER", "forecast_driver": "AUM x fee yield"},
    "FINANCIAL_SERVICES": {"sector": "Banking & Finance", "label": "Exchange, broker and fee-based financial service",
                           "valuation_type": "ASSET_MANAGER", "forecast_driver": "Trading, custody or client volumes x fee yield"},
    # Energy
    "POWER_REGULATED": {"sector": "Energy & Power", "label": "Regulated power generation, transmission or distribution",
                        "valuation_type": "REGULATED_UTILITY", "forecast_driver": "Regulated equity x allowed return"},
    "POWER_MERCHANT": {"sector": "Energy & Power", "label": "Power generation with merchant or mixed contracts",
                       "valuation_type": "OPERATING", "forecast_driver": "Units sold x tariff - fuel cost"},
    "RENEWABLE_IPP": {"sector": "Energy & Power", "label": "Renewable power producer",
                      "valuation_type": "INFRA_ASSETS", "forecast_driver": "MW commissioned x load factor x tariff"},
    "RENEWABLE_EQUIPMENT": {"sector": "Energy & Power", "label": "Renewable equipment, EPC and metering",
                            "valuation_type": "OPERATING", "forecast_driver": "Order book x execution rate"},
    "UPSTREAM_OIL_GAS": {"sector": "Energy & Power", "label": "Oil and gas exploration and production",
                         "valuation_type": "RESOURCE_RESERVES", "forecast_driver": "Production x realised oil and gas price"},
    "REFINING_MARKETING": {"sector": "Energy & Power", "label": "Refining and fuel marketing",
                           "valuation_type": "CYCLICAL_COMMODITY", "forecast_driver": "Throughput x refining margin + marketing margin"},
    "GAS_TRANSMISSION_LNG": {"sector": "Energy & Power", "label": "Gas transmission and LNG terminals",
                             "valuation_type": "OPERATING", "forecast_driver": "Volumes x tariff"},
    "CITY_GAS": {"sector": "Energy & Power", "label": "City gas distribution",
                 "valuation_type": "OPERATING", "forecast_driver": "Gas volumes x spread"},
    "OIL_SERVICES_LUBES": {"sector": "Energy & Power", "label": "Oil logistics and lubricants",
                           "valuation_type": "OPERATING", "forecast_driver": "Volumes x margin"},
    # Pharma and healthcare
    "GENERICS_FORMULATIONS": {"sector": "Pharma & Healthcare", "label": "Generic and branded formulations",
                              "valuation_type": "OPERATING", "forecast_driver": "US launches, domestic growth, price erosion"},
    "API_BULK": {"sector": "Pharma & Healthcare", "label": "Active pharmaceutical ingredients (bulk drugs)",
                 "valuation_type": "CYCLICAL_COMMODITY", "forecast_driver": "Capacity x utilisation x API prices"},
    "CDMO_CRAMS": {"sector": "Pharma & Healthcare", "label": "Contract research and manufacturing",
                   "valuation_type": "OPERATING", "forecast_driver": "Client programmes and order book"},
    "HOSPITALS": {"sector": "Pharma & Healthcare", "label": "Hospitals",
                  "valuation_type": "OPERATING", "forecast_driver": "Beds x occupancy x revenue per occupied bed"},
    "DIAGNOSTICS": {"sector": "Pharma & Healthcare", "label": "Diagnostics and pathology",
                    "valuation_type": "OPERATING", "forecast_driver": "Test volumes x revenue per test"},
    "MEDICAL_DEVICES": {"sector": "Pharma & Healthcare", "label": "Medical devices and consumables",
                        "valuation_type": "OPERATING", "forecast_driver": "Procedure volumes x product realisation"},
    "PHARMA_RND": {"sector": "Pharma & Healthcare", "label": "Drug discovery and R&D pipeline",
                   "valuation_type": "RND_PIPELINE", "forecast_driver": "Trial milestones and licensing income"},
    # Real estate
    "RESIDENTIAL_DEVELOPER": {"sector": "Realty", "label": "Residential developer",
                              "valuation_type": "REALTY_DEVELOPER", "forecast_driver": "Pre-sales x collections"},
    "DIVERSIFIED_DEVELOPER": {"sector": "Realty", "label": "Developer with a large rental portfolio",
                              "valuation_type": "REALTY_DEVELOPER", "forecast_driver": "Pre-sales plus rental income"},
    "RETAIL_MALLS": {"sector": "Realty", "label": "Malls and retail real estate",
                     "valuation_type": "RENTAL_REAL_ESTATE", "forecast_driver": "Occupancy x rent, tenant sales"},
    "REIT": {"sector": "Realty", "label": "Real estate investment trust",
             "valuation_type": "RENTAL_REAL_ESTATE", "forecast_driver": "Occupancy x rent, distributions"},
    # Metals and mining
    "STEEL_INTEGRATED": {"sector": "Metals & Mining", "label": "Integrated steel",
                         "valuation_type": "CYCLICAL_COMMODITY", "forecast_driver": "Volume x (steel price - iron ore and coking coal cost)"},
    "METAL_PRODUCTS": {"sector": "Metals & Mining", "label": "Metal processing and engineered products",
                       "valuation_type": "CYCLICAL_COMMODITY", "forecast_driver": "Volume x processing spread"},
    "ALUMINIUM": {"sector": "Metals & Mining", "label": "Aluminium",
                  "valuation_type": "CYCLICAL_COMMODITY", "forecast_driver": "Volume x (LME price - alumina and power cost)"},
    "ZINC_SILVER_MINING": {"sector": "Metals & Mining", "label": "Zinc, lead and silver mining",
                           "valuation_type": "RESOURCE_RESERVES", "forecast_driver": "Mined metal x LME zinc and silver prices"},
    "COPPER_MINING": {"sector": "Metals & Mining", "label": "Copper mining",
                      "valuation_type": "RESOURCE_RESERVES", "forecast_driver": "Ore mined x grade x copper price"},
    "COAL_ORE_MINING": {"sector": "Metals & Mining", "label": "Coal and iron ore mining",
                        "valuation_type": "RESOURCE_RESERVES", "forecast_driver": "Production x realised price"},
    "DIVERSIFIED_RESOURCES": {"sector": "Metals & Mining", "label": "Diversified metals and mining group",
                              "valuation_type": "RESOURCE_RESERVES", "forecast_driver": "Each metal's volume x price"},
    # Cement
    "CEMENT": {"sector": "Cement & Building Materials", "label": "Cement",
               "valuation_type": "CYCLICAL_COMMODITY", "forecast_driver": "Capacity x utilisation x price per tonne - cost per tonne"},
    # Groups
    "CONGLOMERATE": {"sector": "Diversified", "label": "Multi-business group",
                     "valuation_type": "CONGLOMERATE", "forecast_driver": "Each segment's own driver"},
    "HOLDING_COMPANY": {"sector": "Diversified", "label": "Holding company",
                        "valuation_type": "HOLDING_COMPANY", "forecast_driver": "Value of underlying stakes"},
}


# Sector + archetype rules: where a company's NSE sector changes how its archetype should be valued.
# Checked after the company's own override in registry.csv and before the archetype's default.
SECTOR_RULES = {
    # Bajaj Finserv, Aditya Birla Capital, Max Financial, Cholamandalam Financial Holdings: groups of lenders
    # and insurers held through stakes, where a consolidated FCFF DCF does not apply.
    ("Financial Services", "CONGLOMERATE"): "HOLDING_COMPANY",
}


def resolve_valuation_type(sector: str, subtype: str, override: str = "") -> tuple:
    """(valuation_type, source): the company's override, else a sector rule, else the archetype's default."""
    if override:
        return override, "registry override"
    if (sector, subtype) in SECTOR_RULES:
        return SECTOR_RULES[(sector, subtype)], "registry sector rule"
    return SUBTYPES[subtype]["valuation_type"], "registry"


def valuation_type_info(valuation_type: str) -> dict:
    """The definition of a valuation type, or KeyError for an unknown one."""
    return VALUATION_TYPES[valuation_type]
