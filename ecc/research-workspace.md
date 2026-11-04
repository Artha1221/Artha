# Research workspace

The original homepage and animation source stay intact. New Search, Compare and Watchlist navigation opens the research tools. Search filters are not rebuilt when comparison selections change. Watchlists and comparison selections use browser storage on the current device, without account sync.

Company pages retain server-rendered research and metadata for crawlers and readers without JavaScript. The interactive view adds dated metrics, grouped research navigation, chart data alternatives, comparable annual periods and editable valuation scenarios. `/api/research/*` serves only already-published snapshots and stateless scenario calculations; it does not grant access to the protected `/api/v1` API.

`research_models/` packages the existing bank, IT and FCFF functions with their published input fixtures for the website's serverless runtime. The adapters distinguish exact fixtures from inputs reconstructed from rounded tables, retain model reference dates, validate assumption bounds and reset to the saved base. No formula changes are introduced by this integration.

The sign-in, registration and recovery pages use the approved two-panel layout with the existing server-managed account routes, CSRF checks, sessions and email delivery. No prototype account/password/reset simulation ships. Contact delivery remains on the existing Contact page.

Validation: `python -m unittest ecc.api.test_site ecc.api.test_research -q` (12 checks); `node --test ecc/web/indicators.test.mjs` (7 checks). Local browser checks exercise desktop, tablet, 390px and 320px layouts, search-filter preservation, scenario editing/reset, comparisons and real account/recovery form wiring. The existing account tests use a fake store/mail delivery; live account creation and reset emails are deliberately not sent during deployment verification. Security headers and authentication protections are not expanded by this change; demo settings are not deployed as security fixes.
