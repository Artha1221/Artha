# Artha — Action Checklist for Yogesh

_Updated after shipping Wave 4, +350 shareholding backfill, Dec 7 EOD/indices refresh, speed & usage-limit optimization, insurer valuation unlock, Share Card PNG, Watchlist Portfolio X-Ray, and `Cmd+K / Ctrl+K` Command Palette to `worktree/artha-live` and Vercel production._

---

## Shipped & Verified Tonight

- **Wave 4 Full Research Expansion:** Upgraded **+141** companies (`607 → 748 / 760` covered — **98.4%** of the NSE universe, 100% of stocks with ≥3 consistent annual fiscal periods on Yahoo Finance).
- **Shareholding Pattern Expansion:** Added **+350** top market-cap stocks across two clean batches (`70 → 420` symbols in `ecc/web/data/shareholding.json`, `421.3 KB`, `0` failed).
- **Same-Day EOD Prices, Indices & Filings:**
  - Updated `ecc/web/data/prices/*` via `ecc/data_export/update_eod_prices.py` (`2026-12-07`: `757` updated, `3` missing Bhavcopy).
  - Updated `ecc/web/data/indices.json` (`2026-10-30 → 2026-12-07`, all 6 series complete at 53 weeks) and wired `fetch_indices.py` + `indices.json` auto-commit into `.github/workflows/eod-prices.yml`.
  - Backfilled previously empty NSE filings (`M&M` `60`, `GVT&D` `40`, `ARE&M` `32`), refreshed `live_market.json` across `149` targets, and rebuilt `ecc/web/data/signal_feed.json` (`251.1 KB`, `450` curated items).
- **Speed, Edge CDN & Vercel Usage-Limit Optimization:**
  - `ecc/web/site_pages.py`: Cached static templates (`company.html`, `index.html`, `workspace.html`), `registry()`, and `screener` lookup in warm Lambda memory (`@lru_cache`), and switched `render_home()` to `merge_cached_bars()` so homepage SSR never waits on outbound Yahoo calls.
  - `ecc/web/api/pages.py` & `ecc/web/api/research.py`: Upgraded public CDN caching to `s-maxage=1800, stale-while-revalidate=86400` on SSR HTML, `directory`, `screener`, `company?mode=fast`, `scenario/*`, and public snapshots (`s-maxage=600` on `feed`/`compare`).
  - `ecc/web/workspace.js` & `ecc/web/research_scenarios.py`: Cut peer-table / scatter fetches from **5 separate company API calls down to 0 extra company calls** (using 1 cached `screener` index sorted by closest peer market cap), cached `company?mode=fast`, `scenario`, and Quick Compare responses (`sessionStorage` 5 min TTL), throttled background live refresh per symbol to once per 5 min, and fixed `research_scenarios.py` to use `company(symbol, live=False)`.
- **Accuracy & Flagship UX Upgrades:**
  - **Insurer Fair Value Unlock (`ecc/web/research-engine.js`):** Added `liveFundamentals` fallback for missing `Profile and quote` market cap/P/E/P/B/ROE, `Gross premium income` / `Gross premiums written` revenue parsing, and calibrated `Residual Income + P/B (Insurer)` bounds — unlocking `arthaFv` across life & general insurers (`LICI`, `SBILIFE`, `HDFCLIFE`, `ICICIGI`, `ICICILIFE`, `GICRE`, `STARHEALTH`, `CANHLIFE`) plus `BAJAJHFL` and `MCX` (`726 → 737` companies with Artha Fair Value in `ecc/web/data/screener.json`, `493.2 KB`, `ecc/web` total `44.5 MB` — well inside Vercel's 250 MB limit).
  - **One-Click Share Card PNG (`ecc/web/share-card.js`):** Lazy-loaded client-side `1200×630` dark-slate PNG generator on every company header (`Share Card` button) — 0 server cost, downloads `<SYMBOL>-artha-card.png` and copies to clipboard when supported.
  - **Watchlist Portfolio X-Ray (`ecc/web/portfolio-xray.js`):** Client-side X-Ray on `/watchlist` showing Portfolio Value & P&L (or equal-weight preview), weighted Artha Fair Value Upside, weighted Quality score, valuation mix, sector concentration bars (>35% warning pill), and inline Qty/Avg ₹ editor stored in `localStorage`.
  - **Instant `Cmd+K / Ctrl+K` Command Palette + Hover Prefetch (`ecc/web/site.js`, `ecc/web/navigation.css`):** Search all `760` NSE stocks, Screener presets, and key views from anywhere (`Cmd+K`/`Ctrl+K`), while `/` continues focusing the top search bar.
- **Verification (Post-Final-Edit):** `39/39` JS unit tests passed, `51/51` Python unit tests passed across all 4 suites, and `748/748` offline SSR integrity sweep passed (`0` errors, `sitemap.xml` `78,221` bytes).

---

## Remaining Manual Steps for You (After AI Project Milestone 1)

### P1 — Turn On Full Daily Autopilot (~15 mins, one-time)
- [ ] **Merge `worktree/artha-live` → `main` on GitHub:** GitHub Actions scheduled `cron` workflows only run on the default branch (`main`). Merging activates `.github/workflows/eod-prices.yml` automatically on Mon–Fri at **15:45 & 19:00 IST** (EOD Bhavcopy prices, live fundamentals/consensus, NSE filings, `indices.json`, `screener.json`, `signal_feed.json`, and alert digests).
- [ ] **Add GitHub Actions Repository Secrets** (GitHub repo → *Settings → Secrets and variables → Actions*):
  - `VERCEL_DEPLOY_HOOK_URL` (triggers fresh Vercel production deploy after daily data commits)
  - `KV_REST_API_URL`, `KV_REST_API_TOKEN` (Upstash Redis for alert subscribers)
  - `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `CONTACT_FROM`, `CONTACT_TO` (daily email alert digests)
  - `SITE_URL` (custom production domain so alert emails link cleanly)

### P2 — Custom Domain & Search Console SEO (~20 mins, one-time)
- [ ] Attach your custom domain in **Vercel Project Settings → Domains**.
- [ ] Set `SITE_URL` (matching your domain) and `GOOGLE_SITE_VERIFICATION` in **Vercel Environment Variables** (then redeploy once).
- [ ] Verify ownership in **Google Search Console** and submit `https://<your-domain>/sitemap.xml`.

### P3 — Optional / Later
- [ ] **Remaining 12 Uncovered Companies** (lack ≥3 consistent annual periods on Yahoo Finance): `NESTLEIND`, `ENRIN` (currently used as uncovered test fixture), `LGEINDIA`, `ITCHOTELS`, `ABLBL`, `LENSKART`, `KWIL`, `CRAMC`, `SUVENPHAR`, `GUJGASLTD`, `BAGMANE`, `WEWORK`.
- [ ] **Remaining 9 Empty NSE 1Y Filings** (`ABBOTINDIA`, `BAGMANE`, `BIRET`, `EMBASSY`, `GUJGASLTD`, `MCX`, `MINDSPACE`, `SUVENPHAR`, `TIMEX`) — return 0 1Y equity filings on NSE's `corporate-announcements` endpoint (REITs, BSE-only, or recently renamed tickers).
- [ ] **Remaining Shareholding Backfill:** Top `420/748` covered companies now have quarterly shareholding; run additional `fetch_shareholding.py` batches anytime for the remaining `328`.
- [ ] **AI Data Rail Synergy:** Plug your new Verified Filings & Sector-KPI MCP engine directly into Artha company pages once Milestone 1 is ready.
