# Plan: YC Demo Website

**Source PRD**: `/home/ubuntu/Artha/ecc/prds/artha-public-api-and-website.prd.md`
**Selected Milestone**: 0. YC demo website (deadline 2026-11-02)
**Complexity**: Large (squeezed into ~2.5 days by cutting scope)

> **Revised 2026-10-30 (ponytail rule):** the site is plain static HTML, CSS and one ES-module script in `ecc/web/`, with no Next.js, Tailwind, Vitest or build step. Charts use `lightweight-charts` 5.0.9 and markdown uses `marked` 16.4.1, both from a CDN. Pages are `index.html` (landing + search) and `company.html?s=SYMBOL`. Data is in `ecc/web/data/`. Indicator tests run with `node --test ecc/web/`. The Files table below is superseded where it says Next.js.

> **Added 2026-10-30, founder request: replace every Screener-sourced figure with official sources** (decision: replace everything; anything not converted by the evening of 1 Nov is hidden from the public site).
> - Official NSE endpoints that work from this server, with headers `User-Agent` + `Referer: https://www.nseindia.com/`:
>   - `api/integrated-filing-results?symbol=X&type=Integrated%20Filing-%20Financials` → XBRL for quarters from Mar 2025 on, standalone and consolidated
>   - `api/corporates-financial-results?index=equities&symbol=X&period=Quarterly|Annual` → XBRL for earlier periods (legacy listing ends Dec 2024)
>   - `api/corporate-share-holdings-master?index=equities&symbol=X` → promoter and public %
>   - `api/corporates-corporateActions?index=equities&symbol=X` → dividends
>   - `api/corporate-announcements` → News tab (done: `ecc/data_export/fetch_news.py`)
>   - Bhavcopy zip `nsearchives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_YYYYMMDD_F_0000.csv.zip` → official close
>   - Blocked: `api/quote-equity`, `api/historical/*`, all of BSE
> - XBRL facts are in rupees (divide by 1e7 for crore). Contexts: `OneD` = current-quarter duration, `OneI` = instant. Bank tags: `InterestEarned`, `InterestExpended`, `ProfitLossForThePeriod`, `Deposits`, `Borrowings`, `Capital`, `ReservesAndSurplus`, `Assets`, `PercentageOfGrossNpa`, `PercentageOfNpa` (net), `PaidUpValueOfEquityShareCapital`, `FaceValueOfEquityShareCapital`.
> - Approach: write an *official snapshot* in the same table shape as the Screener snapshot (`tables[name][0]` = header row of "Mon YYYY" + labelled rows) so the builders switch files with few code changes; relabel "Screener" to the NSE filing in the builders and text; re-lock the HDFC golden file.
> - **Progress (30 Oct, late):**
>   - **HDFC: DONE and deployed.** `ecc/data_export/nse.py` (official client); `test_bank/capture_hdfc_bank_official.py` → `hdfc_bank_official.json`; builder reads it; `hdfc_bank.json` re-sourced (backup in scratchpad); golden re-locked; 19 tests pass; 104 checks, 0 unexplained; site has 0 Screener mentions for HDFC.
>   - **Also done:** News tab (NSE announcements, all 527), pilot/gate hidden, ratio meanings, table alignment, placeholder headline.
>   - **IT services: DONE and deployed (31 Oct, early).**
>     - `test/capture_it_services_official.py` → `it_services_official.json`; the builder reads it.
>     - `it_services_fy26.json`: checks renamed `screener` → `official`, prices re-sourced to the bhavcopy (backup in scratchpad); `it_services_qualitative.md` numbers updated (backup in scratchpad).
>     - 0 mismatches; all tests pass (IT tests need `uv run --with pandas`); both xlsx rebuilt (IT needs `--with pillow`).
>     - The live site has 0 Screener mentions across all 4 research views.
>   - **31 Oct, founder: "authentic, no third parties".**
>     - Own canvas chart `ecc/web/chart.js` replaces TradingView; `marked` is served from `ecc/web/vendor/`; Google Fonts removed.
>     - Prices are rebuilt from the NSE bhavcopy (`fetch_prices.py`, bonus/split-adjusted via NSE corporate-action records), replacing Yahoo.
>     - HDFC beta comes from the NSE bhavcopy plus NIFTY 50 index closes (`capture_hdfc_bank_official.beta`).
>     - HDFC FY23 balance sheet comes from the FY24 annual report, p.286.
>     - Competitor links (Kotak Neo, Groww, HDFC Securities, Multibagg) are replaced with NSE filings or news publishers.
>     - ICICI Direct research report on the HDFC Research tab: founder says keep it. Research papers by any SEBI-registered analyst are welcome; the no-third-party rule covers charts, data and sources.
>   - **News summaries.** Founder: "give the summary of the pdf in few lines and after that give the hyperlink".
>     - `data_export/summarize_news.py` renders each filing's first 10 pages to images and has Claude Haiku write a 2–3 sentence summary.
>     - It uses page images because scanned filings carry OCR text layers that misread digits (HDFC Q2 FY27: text 19,609.96 vs printed 19,509.96).
>     - Results figures were cross-checked against NSE XBRL; all matched.
>     - The four featured companies have summaries for 115 of 119 items. Other companies fall back to NSE's one-liner until `ANTHROPIC_API_KEY` is set.
>     - `fetch_news.py` merges one PDF filed under two categories.
>   - **Design (31 Oct).** Two designs are saved in `ecc/designs/` (research-journal, modern-fintech). Research journal is live.
>     - The founder wants a unique redesign after YC: React (Vite + Tailwind) with Watermelon UI, references from Refero MCP and Mobbin, and a 3D element (Spline Pro, or self-hosted three.js to avoid third-party branding).
>     - The redesign needs the founder to connect Refero and Mobbin first. Inspired by Alpha Spread, but not a copy.
>   - **Metals & Mining (31 Oct).**
>     - Sectors switched to NSE's official names; a sector + archetype valuation rule was added (`companies/taxonomy.py` SECTOR_RULES).
>     - Research is in `ecc/research/metals-and-mining.md`.
>     - 14 company pages are live, built from `ecc/content/metals/*.md`, with quarterly results from NSE XBRL (`data_export/metals_results.py`) and a shared Policy and trade tab.
>     - NALCO was left out because its public data is thin.
>     - Full analysis added in the same pattern as HDFC and IT (`data_export/metals_view.py`, reusing `test/capture_it_services_official.py`). It covers Profile and quote, Peer screen, statements, Ratios, a five-year mid-cycle FCFF forecast, Valuation with a price-implied margin and sensitivity grids, Scenarios, Reconciliation, Research (rating actions and documents), and Prospects and risks.
>   - **Completed 4 Nov:** `build_it_services_charts.py` reads the official snapshot and stored NSE bhavcopy prices; the chart and Excel workbook were rebuilt. `test_it_services.py` now checks the official snapshot. Remaining third-party links in the IT News table are news publishers, not Screener.
> - Screener touch points:
>   - HDFC: `build_hdfc_bank_view.py` `screener()` reconciliation (lines 52–111), price and shares (`run()` ~121–126), summary/valuation text (195, 343–344), 13 `SCREENER` records in `hdfc_bank.json` (FY21 borrowings plus quarterly GNPA/NNPA %), Observations content (P/E, BV, ROCE).
>   - IT: `build_it_services_research_view.py` (headline_ratios, all statement tables, summary_cards, documents, `screener_value` reconciliation, quote text) and `it_services_qualitative.md` text.

## Summary
A static website, deployed on Vercel, with:
- a landing page
- search across the 527 registry companies
- a full research view for HDFC Bank, Birlasoft, Zensar and eClerx
- interactive end-of-day price charts with SMA, EMA and Bollinger overlays and RSI/MACD panes, on every company page

The research content comes **unchanged** from the existing Python prototypes. A small exporter calls the code that already builds the Excel workbooks and writes the same sections out as JSON. No analytics are rewritten. Prices are fetched once at build time, which matches the end-of-day refresh rule in the PRD.

## Key reuse finding
| Prototype | What already exists | How the site uses it |
|---|---|---|
| HDFC Bank | `sheets(m, tests)` in `test_bank/build_hdfc_bank_view.py:156` returns `(sheet name, title, markdown lines)` for every sheet. `run()` (`:118`) computes the model. | The exporter calls `run()` and `sheets()` and writes each sheet as one section |
| IT services | `test/it_services_research_view.md`, generated by `build_it_services_research_view.py`, plus the hand-written `test/it_services_qualitative.md`. `parse()` in `test/md_to_xlsx.py:121` splits on `## ` headings, and `main()` (`:134`) merges qualitative sections over same-named ones | The exporter reuses `parse()` and the same merge rule. Each section is assigned to a company (Birlasoft, Zensar or eClerx) or shared as a peer section |

## Patterns to Mirror
| Category | Source | Pattern |
|---|---|---|
| Naming (Python) | `test/build_it_services_research_view.py:114`, `test_bank/build_hdfc_bank_view.py:444` | snake_case modules and functions; `HERE = Path(__file__).parent`; repo root added to `sys.path`; `main()` with an `if __name__ == "__main__"` guard |
| Errors | `test/build_it_services_research_view.py:118`, `:296` | Fail loudly with `assert` on input shape and on the written output; no silent fallbacks |
| Logging | `test_bank/build_hdfc_bank_view.py:452`, `test/md_to_xlsx.py:154` | One `print(f"Wrote {OUT}: ...")` summary line per output; no logging framework |
| Data access | `test_bank/test_hdfc_bank.py:20`, `test/build_it_services_research_view.py:115` | Read JSON with `Path.read_text(encoding="utf-8")` and `json.loads`; UTF-8 everywhere |
| Tests (Python) | `test_bank/test_hdfc_bank.py:1-30` | stdlib `unittest`; tests live beside the code; golden-file lock for outputs |
| Frontend | none in Artha (MiroFish is a separate project) | **No existing pattern.** Conventions are set here: Next.js App Router, TypeScript, Tailwind, Vitest |

## Architecture (static, no server)
```
Python (build time, run locally)            Next.js static export (Vercel)
───────────────────────────────            ──────────────────────────────
companies/registry.csv ──┐                 /                 landing
test_bank/* sheets() ────┼─> export ──>    /search           client-side search (527)
test/*.md parse() ───────┘   JSON          /company/[symbol] research view + chart
Yahoo EOD chart API ──> fetch_prices ──>   (prices/*.json; indicators computed in browser)
```

## Files to Change
All new files go under `/home/ubuntu/Artha/ecc/`. No existing file is modified.

| File | Action | Why |
|---|---|---|
| `ecc/data_export/export_research.py` | CREATE | Writes `registry.json` and `research/{SYMBOL}.json` (sections of markdown) by calling the existing builders |
| `ecc/data_export/fetch_prices.py` | CREATE | Fetches 2 years of daily OHLCV for each registry ticker into `prices/{SYMBOL}.json`; stdlib only, with retries; records failures in `prices/_failed.json` |
| `ecc/data_export/test_export.py` | CREATE | `unittest` checks: 527 registry rows; 4 research files; HDFC sections match `sheets()`; every IT section is assigned to a company or shared |
| `ecc/web/` (Next.js app) | CREATE | The website |
| `ecc/web/app/page.tsx` | CREATE | Landing page: problem, two kinds of user, the "workstation for the Indian investor" vision, a search box, the 4 featured companies |
| `ecc/web/app/search/page.tsx` | CREATE | Client-side search by name, ticker, sector or subtype; a badge for "Full research view" vs "Core" |
| `ecc/web/app/company/[symbol]/page.tsx` | CREATE | Header (name, sector, subtype, last close) → chart → research sections as tabs, or "Full research view coming soon" for core-only companies |
| `ecc/web/components/PriceChart.tsx` | CREATE | TradingView `lightweight-charts`: candles + volume; SMA/EMA/Bollinger overlays on the price pane; RSI and MACD panes; indicator toggles |
| `ecc/web/lib/indicators.ts` | CREATE | Pure functions: SMA, EMA, Bollinger(20,2), RSI(14), MACD(12,26,9) |
| `ecc/web/lib/indicators.test.ts` | CREATE | Vitest checks against hand-computed values |
| `ecc/web/components/Section.tsx` | CREATE | Renders a markdown section: GFM tables, numbers aligned right, wide tables scroll horizontally on mobile |
| `ecc/web/components/Disclaimer.tsx` | CREATE | Footer: "Educational information, not investment advice", data sources and as-of dates, TradingView attribution |
| `ecc/web/public/data/` | CREATE (generated) | Exporter output, committed so the Vercel build needs no Python |
| `ecc/prds/artha-public-api-and-website.prd.md` | UPDATE | Milestone 0 status → in-progress, plan link |

## Tasks

### Task 1: Research exporter (Day 1)
- **Action:**
  - Write `export_research.py`. For HDFC, import `run` and `sheets` from `build_hdfc_bank_view` and emit `{symbol, name, archetype, as_of, sections:[{id, title, markdown}]}`.
  - For IT services, use `parse()` on the generated `.md`, then apply the qualitative-merge rule from `md_to_xlsx.main()`.
  - Assign each section by company short name (e.g. "Birlasoft input reconciliation" → BSOFT). Peer-wide sections (Peer screen, Observations, Business mix, Prospects and risks, News, Forecast) go into `shared` and appear on all three pages.
  - Write `registry.json` from `companies/registry.csv` with a `has_research` flag.
- **Mirror:** builder conventions (`HERE`, `assert`, one "Wrote …" line).
- **Validate:** `cd /home/ubuntu/Artha && $PY -I -m unittest ecc/data_export/test_export.py -v`

### Task 2: Price fetcher (Day 1, runs in the background)
- **Action:**
  - Fetch `query1.finance.yahoo.com/v8/finance/chart/{ticker}?range=2y&interval=1d` for 527 tickers.
  - Throttle to about 2 requests a second, retry 3 times, and write compact `[t,o,h,l,c,v]` arrays.
  - A failed ticker gets no chart and the page shows "chart unavailable". The build does not stop.
- **Mirror:** stdlib only (urllib, json); one "Wrote" summary with the failure count.
- **Validate:** the 4 demo tickers are present and contain more than 400 rows; failures are listed in `_failed.json`.

### Task 3: Next.js scaffold and data loading (Day 1)
- **Action:**
  - Create the app in `ecc/web` (Next.js 15, TypeScript, Tailwind, `output: "export"`).
  - `generateStaticParams` builds all 527 company pages from `registry.json`.
  - Pin exact versions; Node 18.19 is supported (Next 15 needs ≥ 18.18).
- **Validate:** `cd ecc/web && npm run build` produces `out/` with 527 company pages.

### Task 4: Research view rendering (Day 1–2)
- **Action:**
  - Render the sections as tabs, grouped as: Overview → Financials → Ratios / archetype sections (Loan mix, Asset quality for the bank; Business mix for IT) → Forecast → Valuation and scenarios → Observations / research → Trust (Reconciliation, Gate, Fields, Sources).
  - Source links stay clickable.
- **Validate:** visual check of all 4 demo pages at desktop and phone width.

### Task 5: Interactive chart and indicators (Day 2)
- **Action:**
  - Write `indicators.ts` test-first.
  - `PriceChart` overlays SMA, EMA and Bollinger on the price pane and adds RSI/MACD panes in the same chart. Toggles and period inputs (e.g. SMA 20/50/200); range buttons for 1M, 6M, 1Y and 2Y; crosshair tooltip.
- **Validate:** `cd ecc/web && npx vitest run`; manual check that the indicators line up with the price.

### Task 6: Landing and search (Day 2)
- **Action:** landing copy taken from the PRD problem statement and vision; search with instant filtering over 527 rows; the 4 full-view companies featured.
- **Validate:** searching "hdfc", "BSOFT", "bank" and "IT" returns the expected rows.

### Task 7: Deploy (Day 2 evening, final pass on Day 3)
- **Action:** the user runs `! npx vercel login` once; then `npx vercel --prod` from `ecc/web`. Then check the live URL on desktop and phone.
- **Validate:** the live URL loads `/`, `/search` and `/company/HDFCBANK` with a working chart.

## Validation
```bash
PY=/home/ubuntu/.local/share/uv/tools/graphifyy/bin/python   # has openpyxl; system python lacks pandas/openpyxl
cd /home/ubuntu/Artha
$PY -I -m unittest discover -s test_bank -v                   # existing prototype tests still pass
$PY ecc/data_export/export_research.py
$PY -I -m unittest ecc/data_export/test_export.py -v
python3 ecc/data_export/fetch_prices.py
cd ecc/web && npx vitest run && npm run build
```

## Cut order if time runs short
1. RSI/MACD panes: keep the overlays only.
2. Charts for the 523 core-only companies: show only name, sector and subtype with "coming soon".
3. Tab grouping polish: render the sections in workbook order.

## Out of this milestone
- The API
- Custom forecasting section
- Live news pipeline: the IT News sheet is shown as captured, with its date
- Filling the pilot gaps (HDFC Observations, IT research and asset quality): Milestone 1. If the founder writes HDFC Observations text before deployment, it slots in as a section.

## Risks
| Risk | Likelihood | Mitigation |
|---|---|---|
| Yahoo throttles or blocks the bulk price fetch | Medium | Throttle and retry; commit the fetched JSON; demo tickers first; cut order item 2 |
| Showing Screener-derived figures and Yahoo prices on a public site raises licensing questions | Medium | Acceptable for a YC demo with attribution and as-of dates; resolve with the PRD licensing risk before a real launch |
| SEBI: observations and valuations read as advice | Medium | "Educational, not investment advice" disclaimer on every page; full legal review before launch (PRD risk) |
| Vercel login or account blocks deployment late on | Low | Do a trial deploy of the bare scaffold on Day 1 |
| Deadline | High | Static architecture with no backend; daily cut order above; aim to be live by the evening of 1 November |
| Wide workbook tables (Fields has 422 rows × 12 columns) are hard to read on a phone | Medium | Horizontal scroll and a sticky first column; collapse Fields and Reconciliation by default |

## Acceptance
- [ ] All tasks complete
- [ ] Validation passes, and existing prototype tests are untouched and green
- [ ] Research content comes from the existing builders and parser, not reimplemented
- [ ] Live Vercel URL works on desktop and phone
