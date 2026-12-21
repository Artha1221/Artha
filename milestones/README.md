# Artha — Milestone Archive (`worktree/bank-research-views`)

This directory tracks every completed milestone locally on `worktree/bank-research-views` (Layout A: live production code stays in its runtime paths under `ecc/` and `companies/`, while each milestone records its audit summary, changed-file list, and commit patch here).

| Milestone | Status | Local Commit(s) | Scope |
|---|---|---|---|
| [M0](./M0/SUMMARY.md) | **PASS** | Baseline `7f348199` | Dual Codex CLI verification, Option 1 non-destructive backup (`1,301/1,301` files), clean branch reconciliation, canonical issue register |
| [M1](./M1/SUMMARY.md) | **PASS** *(non-UI)* | `7feabb04`, `9922c2ab` | IST IPO status/API parity, `1,683` NSE sector backfills, snapshot-first company hydration, UX/a11y/contact fixes, CI & stale-alert reliability |
| [M2](./M2/SUMMARY.md) | **PASS** *(engineering)* | `c5d59285` | SEBI compliance remediation (`0` banned strings across 11 surfaces), non-RA disclosure, AI crawler `robots.txt`, API `noindex` & isolation tests |
| [M3](./M3/SUMMARY.md) | **PASS** | `13a20c49` | Since-last-visit watchlist briefing API (`/api/research/briefing`), client UI (`watchlist-feed.js`), 14 Python replay + 12 JS tests |
| [M5](./M5/SUMMARY.md) | **PASS** *(engine)* | `db20b58e` | Sector-enforced valuation routing (`2,449` tickers), `m5.1` reproducibility envelope, Operating FCFF reverse DCF, NAV & rNPV calculators, `212/212` tests |
| [M6](./M6/SUMMARY.md) | **PASS** *(engine + API)* | `4182e367` | White-box fundamental formula parser/evaluator, versioned private/community persistence (public disabled by default), forks, moderation, `200/200` tests |
| [M7](./M7/SUMMARY.md) | **PASS** *(engine + matrix)* | `9d1de0e4` | Multi-agent research engine (Astra/Nova 6-role roster), provenance & 6 seeded-fault gate checks, provider-independent sessions & secret redaction, `132/132` tests |
