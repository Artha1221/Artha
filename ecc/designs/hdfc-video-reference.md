# HDFC Bank page — recording adaptation

Reference: `Screen Recording 2026-11-10 143101.mp4` (128 seconds). This is a refinement of Artha's existing company workspace in Operate/Read mode, with the supplied recording as composition authority. Other company pages retain their existing layout.

## Recording coverage

- 0–16s: interactive historical chart, local reading levels, related companies. Added price/annual-financial overlays, an inspection cursor and saved local safety levels beside the existing intrinsic valuation and related-company links. Historical intrinsic-value estimates are not reconstructed from a single saved model.
- 16–24s: business overview and competitive position. Added sourced loan/AUM mix, funding research and subsidiary information. No proprietary economic-moat label is copied.
- 24–48s: price and financial metric switching, quality/estimates/returns/ownership overview, bear/bull theses. Added the financial selector, four compact overview panels and sourced thesis details.
- 48–60s: annual/quarterly financial charts and balance-sheet decomposition. Added four income-history charts, reporting-frequency controls and year-selectable funding decomposition that reconciles assets = liabilities + net worth.
- 60–76s: efficiency, dividends, competitive landscape and ownership. Added NIM/ROE/ROA history, declared DPS and dated dividend yield, bank peer tables, and explicit ownership/insider-data limitations.
- 80–92s: statements with values/growth/common-size controls. Added these presentations to HDFC's existing annual/quarterly statement tables. Missing/nonpositive comparison bases stay unavailable. Income common size uses NII plus other income; balance common size uses total assets; EPS and ratios are excluded.
- 92–104s: bear/base/bull model cases and analyst target projection. Retained Artha's bank-appropriate residual-income/DDM methods and editable assumptions, and added an interactive source-target chart. A single captured publisher has identical low/average/high values.
- 104–128s: profitability and solvency charts and comparisons. Added separate reported-NIM, net-banking-margin, ROE/ROA panels and advances/deposits, liabilities/assets and capital histories. Peer NIM uses NII / average total assets for a consistent definition.

## Implementation scope

- `bank-research.js` reads existing company sections and public explorer data. No new data provider, backend formula or website dependency is introduced.
- `bank-research.css` is loaded only for HDFCBANK and supplies light/dark palette, compact sticky company navigation, responsive grids, chart strokes and short state-change animations. Existing self-hosted Inter is reused. Reduced motion and the existing Pause motion control are respected.
- `research-explorer.js` connects the HDFC summary, source-target graphic, statement presentations and navigation, reusing existing charts and controls. Its horizontal-menu handler now repositions an open menu during automatic horizontal scroll, preventing narrow-screen clicks from dismissing it.
- `workspace.js` identifies HDFC and loads its stylesheet; other routes keep the original styling.
- Existing watchlist, valuation-method editor, sources, keyboard controls and financial source notes are retained.

## Data boundaries

All figures retain Artha's stored source dates. The recording's INR 798.15 quote, 43-analyst consensus, economic-moat label, proprietary profitability/solvency ratings and insider transactions are not copied. No live prices, alerts or community polls are claimed. The reading level is saved locally and does not send notifications. Historical P/E remains the explicitly labelled annual-EPS proxy. The target wedge is a visual connection to dated source targets, not a simulated future price path or probability distribution.

## Validation

18 JavaScript checks pass, including bank fiscal/quarterly histories, balance-sheet reconciliation, ratio definitions, missing denominators, statement presentations and the single-publisher target range. Existing Python checks: 39 passed on the first full run; one Windows loopback connection-abort test passed in isolation on retry. No backend code was changed for this adaptation.

Browser checks cover seven companies and both website themes. Additional HDFC checks exercise financial-overlay changes, annual/quarterly charts, fiscal-year balance decomposition, local reading-level persistence, statement presentations, target highlighting, return navigation, and 1440/768/390/320px layouts. A small-screen dropdown-dismissal issue found during testing was fixed in the shared menu handler. Impeccable's mechanical detector returned no findings.

Local inspection frames and QA screenshots are in ignored `.codex-work/video-reference/`; the user's original recording is unchanged. Nothing is committed, pushed or deployed.

## Motion refinement

The recording's rolling financial readouts and chart/filter continuity are implemented in shared `research-motion.js`, using native Web Animations and one requestAnimationFrame scheduler. Price and financial-overlay readouts tween during pointer or keyboard inspection. Range changes interpolate chart geometry before restoring the exact target path. Financial bars grow with a bounded stagger; annual/quarterly and model changes animate figures, with a short text transition when display units differ. Analyst target paths reveal on entry. Headings have short masked transitions, selected filters slide between buttons, and dropdown exits use inert visual copies with identifiers removed.

Repeated inputs interrupt earlier motion. Semantic values and selected states update immediately; visual numbers are hidden from assistive technology. Pause motion settles figures and chart paths on their final values, and reduced-motion preferences disable spatial animation unless the visitor explicitly enables motion. Both themes reuse the same palette tokens. No financial formulas, stored figures, backend endpoints or dependencies changed in this refinement.

Validation: 20 JavaScript tests pass, including numerical formatting and interrupted counter frames. `python ecc/api/check_research_motion_ui.py` verifies changes over time, exact settlement, rapid input, dropdown and selection behavior, financial periods, pause/reduced motion, light/dark themes and 1440/390/320px widths, across HDFC and representative companies including limited-data pages. The full seven-company browser regression and HDFC 1440/768/390/320px visual checks also pass. All 40 Python tests pass. Impeccable's detector returned no findings. These checks use installed Chrome on Windows; other browser engines and physical mobile devices were not tested.

The motion controller and its CSS now mount on every company page, including listings with partial research. Chart readouts and peer bars use the same transitions across sectors, while HDFC's financial overlays and annual/quarterly panels retain their bank-specific data. Animation styles live in shared `explorer.css`; no company-specific stylesheet is required for motion.
