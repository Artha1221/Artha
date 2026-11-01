# companies/: who each company is, and how it should be valued

Companies in the same sector often need different models. Sun Pharma is an
operating business (DCF), Sun Pharma Advanced Research (SPARC) is a drug
pipeline (rNPV), HDFC Life is a life insurer (embedded value), and Tata Steel
is a cyclical company (mid-cycle margins). This folder records that per company
so the analyzer picks the right model.

## Coverage

`registry.csv` covers all 500 distinct companies in the NSE Nifty 500
constituent snapshot saved as `nifty500_constituents.csv` on 25 October 2026,
plus 27 companies outside that snapshot. The source is the
[NSE constituent download](https://archives.nseindia.com/content/indices/ind_nifty500list.csv).
The NSE file contains 501 rows; `DUMMYHEG` has a placeholder ISIN and is not a
distinct listed company, so it has no registry row. The old `ICICIPRULI.NS`
symbol was updated to `ICICILIFE.NS` to match the current NSE file.

Index membership changes. For the wider NSE and BSE coverage goal, compare
new exchange lists with the registry and add only companies not already mapped.

## Three levels

| Level | Example | Where |
|---|---|---|
| Sector | Healthcare (NSE's official sector names, 22 in all) | `registry.csv`, column `sector` |
| Subtype | `API_BULK`, `CDMO_CRAMS`, `PHARMA_RND` | `taxonomy.py`, `SUBTYPES` |
| Valuation type | `OPERATING`, `CYCLICAL_COMMODITY`, `RND_PIPELINE` | `taxonomy.py`, `VALUATION_TYPES` |

Each subtype has a default valuation type and a forecast driver (what really
moves revenue, e.g. for integrated steel "volume x (steel price - iron ore and coking coal cost)"). Each valuation
type lists the ideal methods, the model this code can run today, and a caution
shown with the result.

## How a company is routed

1. `get_profile(ticker)` reads `registry.csv`. A company that is not listed is
   classified from the data vendor's sector and industry, and the result carries
   the flag "Not in the company registry".
2. `data_checks()` reads the statements:
   - negative book equity -> valued as distressed (liquidation value); not applied to
     financial firms or R&D pipeline companies
   - free cash flow negative in each of the last 3 years -> a DCF is "not meaningful"
     (checked only for types valued with a DCF)
   - interest coverage below 1 -> flag only
   The valuation type comes from the company's override in `registry.csv`, else a sector + archetype rule
   (`taxonomy.SECTOR_RULES`, e.g. a Financial Services conglomerate is valued as a holding company), else the
   archetype's default.
3. The valuation type picks the model:

| Valuation type | Model today | Ideal methods (from `taxonomy.py`) |
|---|---|---|
| OPERATING | FCFF DCF | FCFF DCF, P/E, EV/EBITDA |
| CYCLICAL_COMMODITY | FCFF DCF + caution | Mid-cycle EV/EBITDA, EV per tonne, replacement cost; existing capacity and expansions valued separately |
| RESOURCE_RESERVES | FCFF DCF + caution | Reserve-based NAV, EV per reserve unit, DDM for high payout |
| REGULATED_UTILITY | FCFF DCF + caution | DCF on regulated equity, DDM, P/B vs allowed return |
| INFRA_ASSETS | FCFF DCF + caution | Project-by-project FCFE DCF, EV per MW or km, concession-life DCF |
| PLATFORM_GROWTH | FCFF DCF + caution | EV/Sales, DCF fading to steady-state margins, unit economics |
| CONGLOMERATE | FCFF DCF + caution | Sum of the parts, holding-company discount |
| HOLDING_COMPANY | not meaningful | NAV of stakes with a holding-company discount |
| BANK, NBFC | DDM & residual income | Residual income, P/adjusted book vs ROE, DDM |
| GENERAL_INSURER | DDM & residual income + caution | P/B vs ROE, residual income, combined ratio |
| ASSET_MANAGER | DDM & residual income + caution | P/E, market cap as % of AUM, DDM |
| LIFE_INSURER | not meaningful | Embedded value, P/EV, appraisal value |
| REALTY_DEVELOPER | NAV + caution | NAV of land bank and projects, P/B |
| RENTAL_REAL_ESTATE | not meaningful | Cap rate on NOI, P/FFO and P/AFFO |
| RND_PIPELINE | Pipeline profile; rNPV with your peak sales | rNPV of the pipeline, real options, cash runway |
| DISTRESSED | Liquidation value | Orderly and forced liquidation value, recovery analysis |

"Not meaningful" results have `success: False` and `not_meaningful: True`, so
the screeners skip them instead of ranking a number from the wrong model. R&D
pipeline companies without your inputs come back the same way, with the
pipeline profile attached.

## Adding or changing a company

Open `registry.csv` in Excel or any editor and add a row:

```
ticker,name,sector,subtype,valuation_type_override,notes
NEWCO.NS,New Co Ltd,Metals & Mining,STEEL_INTEGRATED,,Greenfield plant commissioning in FY28
```

- `subtype` must be a key from `SUBTYPES` in `taxonomy.py`.
- Leave `valuation_type_override` blank unless the company does not fit its
  subtype's default (e.g. L&T is an EPC contractor but is valued as a
  `CONGLOMERATE` because of its listed subsidiaries).
- Use `notes` to record why: reviewers and API users see it.

Run `python -c "from companies import load_registry; print(len(load_registry()))"`.
The loader rejects duplicate tickers and unknown subtypes or overrides.

## R&D pipeline companies (e.g. SPARC)

Their value lies in products still in trials, so cash flows are zero or
negative and a DCF says nothing. The model (`valuation_models/rnd_pipeline_model.py`)
works in two layers.

**1. Pipeline profile: automatic, no guesses.** Returned whenever you value the company:

| Field | Meaning |
|---|---|
| `implied_pipeline_value_cr` | Market cap minus net cash: what the market pays for the pipeline |
| `reverse_rnpv.lead_value_if_approved_cr` | What the most advanced clinical asset must be worth if approved to justify that (a lower bound) |
| `cash_runway_years` | Cash / latest yearly cash burn (excludes undrawn credit lines) |
| `share_count_cagr` | Yearly growth in shares: past dilution |
| `rnd_to_revenue`, `revenue_by_year_cr` | R&D intensity and the licensing/revenue trend |
| `pipeline_counts` | Active assets by phase, from `pipelines.csv` |

**2. rNPV: your peak-sales estimates.** For each asset: probability of approval
x value if approved - remaining development cost; then add net cash and subtract
overheads. Default probabilities and timelines by phase come from BIO, Informa
and QLS, *Clinical Development Success Rates 2011-2020* (all indications):

| Phase | Chance of approval | Years to launch |
|---|---|---|
| Phase 1 | 7.9% | 10.5 |
| Phase 2 | 15.1% | 8.2 |
| Phase 3 | 52.4% | 4.6 |
| Filed | 90.6% | 1.3 |
| Preclinical | you must supply | you must supply |

```python
analyze_fundamentals("SPARC.NS", assumptions={
    "pipeline_assets": [
        {"name": "PDP-716", "peak_sales_cr": 800, "royalty_rate": 0.12},   # phase read from pipelines.csv
        {"name": "SPARC122", "peak_sales_cr": 3000, "remaining_cost_cr": 400},
    ],
    "pipeline_defaults": {"annual_overhead_cr": 60},   # see PIPELINE_DEFAULTS for every key
})
```

The figures above are placeholders to show the format, not estimates. Any asset
can override `probability`, `years_to_launch`, `years_to_peak`,
`exclusivity_years`, `operating_margin` or `royalty_rate`. The result includes
each asset's cash flows and a sensitivity table (peak sales x discount rate).
The discount rate defaults to the CAPM cost of equity with no extra biotech
premium, because trial risk is already in the probabilities.

### pipelines.csv

One row per asset and indication. Facts only (phase, status, partner, source,
date checked); peak sales stay with the user. Phases: `PRECLINICAL`, `PHASE1`,
`PHASE2`, `PHASE3`, `FILED`, `APPROVED` (use the earlier phase for combined
trials). Status: `active`, `deprioritised`, `discontinued`. Re-check the rows
whenever the company reports results; pipelines change often. `load_pipelines()`
checks phases, statuses, and asset names.

## In code

```python
from companies import get_profile
p = get_profile("SPARC.NS")
p.valuation_type              # "RND_PIPELINE"
p.as_dict()["ideal_methods"]  # ["Risk-adjusted NPV (rNPV) of the pipeline", ...]

from fundamental_analyzer import analyze_fundamentals
res = analyze_fundamentals("HDFCLIFE.NS")
res["not_meaningful"]         # True
res["company_profile"], res["valuation_type"], res["model_notes"], res["flags"]
```

`analyze_fundamentals(ticker, model_override="DCF")` still forces a model and
skips the routing; the result notes that it was set manually.
