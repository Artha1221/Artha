# Construction research

Research coverage for all 20 registry companies in NSE's Construction sector. Existing homepage, design, animations and financial model formulas are retained.

Each report has the established Summary, Profile, Observations, statements, Ratios, Forecast, Valuation, Scenarios, Reconciliation, Research, Prospects/risks and dated Sources. Construction-specific sections cover awarded work versus L1/later awards, readiness and execution, three-year cash conversion, debt and project funding. Seventeen reports have a mechanical collection-delay sensitivity. That revenue-based stress is withheld for L&T, IRB and NBCC because group/project/fee perimeters would make it misleading.

The 20 companies are AFCONS, ASHOKA, CEMPRO, DBL, ENGINERSIN, GRINFRA, HGINFRA, IRB, IRCON, KEC, KNRCON, KPIL, LT, NBCC, NCC, PNCINFRA, RITES, RVNL, SWSOLAR and TECHNOE.

`notes.json` contains the reviewed company-specific disclosures, dates, interpretations and physical PDF page references. `inputs/*.json` preserve official NSE captures and the unrounded facts needed for calculations. `generated/*.md` contain reproducible statements, shared-model calculations and sector cash measures. The exchange close and construction price charts are dated 2026-11-04. Operating presentations retain their individual, often earlier dates; they are not labelled as November backlog figures. Techno's source establishes the publication month, not a verified publication day.

Rebuild from repository root:

```powershell
python ecc/data_export/construction_view.py
python ecc/data_export/export_research.py
python -m unittest discover -s ecc/data_export -v
python -m unittest ecc.api.test_research -q
```

Seven reports use the existing illustrative operating FCFF model: KEC, KPIL, CEMPRO, ENGINERSIN, RITES, NCC and RVNL. The website Scenario lab reconstructs their rounded published assumptions and labels that limitation. It differs from the published base by at most 1.1% in this snapshot. No project-by-project valuation is implied. Conglomerates, concession platforms, material project-ownership portfolios, inadequate comparable histories and persistent negative operating cash flow have explicit numeric-valuation limitations.

The other 13 reports now have five-year operating forecasts, three numeric operating cases and editable execution/funding labs. `execution_inputs.json` preserves their FY26 revenue and CFO from the saved unrounded financial series plus EBITDA from the rounded operating-profit table. The shared `research_models/construction_execution.py` calculates both the reports and website results. Growth defaults to zero; the reference holds historical EBITDA margin and CFO / EBITDA conversion, including exceptional or negative cash conversion. These are illustrative group cash proxies, not normalised forecasts or equity values. Editable working-capital stress is an amount funded in Year 1 and held thereafter; it does not estimate collection days for conglomerates or client-funded projects. Capex, SPV equity, asset sales, debt service and dividends are excluded. The seven existing FCFF labs retain their published bases.

Comparisons use the same construction business model and common complete annual periods. Added measures are CFO / positive PAT, current trade receivables and year-end current receivable days. Different order-book dates, standalone/group scopes and gross managed-project values are not ranked against each other.

FY26 comparison ROE now reuses the existing filing-derived headline ratio. Historical ROE and L&T's uncaptured FY26 ROE/ROCE remain unavailable. Top navigation uses Search as the single company-directory entry; footer and breadcrumb directory links remain.

Verification includes complete sector/schema checks, source-page presence, the separate KNR later-award bridge, DBL sector allocation checked visually, negative-PAT/missing-data handling, collection-stress units, model withholding and comparison restrictions. Annual revenue/profit quarter sums and balance-sheet identity checks show no OPEN reconciliation rows. This is not a full audit of every annual-report note. Uncaptured fields are labelled; the original XBRL export has historical gaps such as L&T FY25 PAT. Guarantees, retention ageing and disputed claims are discussed but not comprehensively quantified for all companies. No unsupported zero values or numerical guarantee/claim scores are invented.

Final checks: 26 export/data tests and four API/model tests pass. Chrome checks exercised all 20 company views and all 20 editable labs at 1440px and 390px, including calculation/reset and comparison rejection across different business models. Fourteen representative rendered views reported zero axe WCAG A/AA violations, no page errors and no non-loopback requests. Closing prices match the official reference close on all 20 charts; seven reconstructed scenario bases are within 1.1% of the rounded report value. Review screenshots and JSON evidence are under `.codex-work/construction-preview/evidence/`.

Review locally: http://127.0.0.1:8767/search. From `.codex-work/construction-preview`, start/stop using `..\artha-prototype\.venv\Scripts\python.exe preview.py start` or `stop`. This review server binds only to loopback and disables account/contact submissions and analytics.
