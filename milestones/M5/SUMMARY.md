# M5 — Reproducible Sector-Enforced Valuation

- **Status:** **PASS** (Neon Independent Audit)
- **Local Commit:** `db20b58e` on `worktree/bank-research-views` (unpushed, local only)
- **Owner:** Codex Account B (`M5-VALUATION-REPRO`, `gpt-6.3-astra`) + Neon audit fixes (`construction_execution` provenance unit & `test_bank_stress.py` uncalibrated-bank check)

## Scope & Changes

1. **Application-level sector model enforcement (`ecc/web/research_scenarios.py`):**
   - Added `model_policy(symbol)` and `validate_model_family(symbol, requested_family)` resolving allowed valuation families strictly from `registry.json` (`sector`, `subtype`) + `LENDERS` / `EXECUTION` / `IT` before parsing report text.
   - Across all `2,449` registry companies: `0` Financial Services, Realty, or `PHARMA_RND` companies route to `operating_fcff` (`bank_residual_income`: 42, `lender_equity`: 91, `nav`: 102, `rnpv`: 5, `construction_execution`: 95, `it_fcff`: 128, `operating_fcff`: 1,849, `not_meaningful`: 137).
   - Wrong-sector overrides (`model` / `requestedModel`, e.g., `operating_fcff` for `HDFCBANK`, `PSB`, `BAJFINANCE`, `GODIGIT`, `DLF`, `SPARC`) raise `ValueError` (HTTP `400` on `/api/research/scenario/<symbol>`); zero silent fallback or fabricated defaults.
2. **Reproducible valuation provenance envelope (`MODEL_VERSION = "m5.1"`):**
   - Every `calculate()` result includes `reproducibility` (`modelVersion`, `modelFamily`, `symbol`, `currency: "INR"`, `unit: "₹ crore"` for `construction_execution` / `"₹/share"` otherwise, `precisionDecimals: 2`, `inputs`, `baselineInputs`, `formulas`, `dataSnapshot`, and non-advisory `framing`).
   - Added neutral `modelVsPricePct` alongside existing `upside` for backwards compatibility with existing callers/tests.
3. **Operating FCFF reverse DCF (`_implied_growth`):**
   - Bounded 60-step bisection with 16-point monotonicity verification over `[-20%, +40%]` growth; returns `None` cleanly if price is outside the monotonic domain (never guesses).
4. **Deterministic user-supplied `NAV` and `rNPV` calculators (`calculate_nav`, `calculate_rnpv`):**
   - Strict finite-number, positive-share, discount (`0..60%`), probability `(0, 1]`, and positive-integer-year validation; `public_config()` returns `output: "not_meaningful"` with explicit input instructions when user inputs are not supplied.
5. **Regression tests & audit fixes:**
   - Added `ecc/web/test_m5_valuation_repro.py` (14 tests across all 9 valuation/sensitivity families + Excel workbook parity within `0.01` INR + zero SEBI advisory language).
   - Updated `ecc/api/test_bank_stress.py` so the 16 newly-classified regional/small-finance banks from `SECTOR-01` without calibrated RI models are verified as `output == "not_meaningful"` (no fabricated `baseResult`), while enforcing `>= 26` calibrated bank panels.

## Verification Evidence

- **Python M5 + Core API/Valuation Suite:** `69/69` PASS (`test_m5_valuation_repro.py` 14/14, `test_bank_stress.py`, `test_lender_equity.py`, `test_model_dates.py`, `test_excel_export.py`, `test_public_research.py`, `test_server.py`).
- **Python M1–M3 Web + Data Export Suite:** `75/75` PASS.
- **JS Suite (`ecc/web/*.test.mjs`):** `68/68` PASS.
- **Total Verified:** `212/212` PASS.
- **Independent Neon Recalculations:** All 2,449 registry rows checked (`0` bad routes); `DLF` NAV diff `0.00e+00`, `SPARC` rNPV diff `0.00e+00`, `HINDZINC` reverse DCF diff `1.47e-09`.

## Known Risks / Deferred

- Pre-existing `ecc/api/test_fcff_cash_taxes.py` cannot import external `taxonomy` module referenced by `ecc/data_export/metals_view.py` (`taxonomy.py` is absent from repo baseline `7f348199`).
- `FEDFINA` is currently tagged `PRIVATE_BANK` in `registry.csv` (it is an NBFC; minor taxonomy follow-up).
- Interactive UI controls for NAV / rNPV input entry and saved-scenario display remain held behind the Section 5.4 Founder UI gate.

## Artifacts in this Folder

- `m5_stat_db20b58e.txt` — file change summary
- `m5_db20b58e.patch` — full commit patch
