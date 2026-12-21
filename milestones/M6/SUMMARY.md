# M6 — White-Box Community & Private Screens Engine

- **Status:** **PASS** *(engine + API; `/screener` UI held behind Section 5.4 Founder UI gate)*
- **Local Commit:** `4182e367` on `worktree/bank-research-views` (unpushed, local only)
- **Owner:** Codex Account B (`M6-SCREENS-ENGINE`, thread `01a298c7-aa01-7b61-ac75-2000c9da88cb`, `gpt-6.3-astra`)

## Scope & Changes

1. **Bounded White-Box Formula Parser & Validator (`ecc/web/community_screens.py`):**
   - Hand-written precedence-climbing parser (zero `eval`/`exec`, zero function calls, zero attribute/index access, max 500 chars, max 60 AST nodes, max depth 12).
   - 22 explicit numeric fundamental/valuation fields + 2 text fields (`sector`, `subtype`) with units & descriptions; explicitly rejects opaque/advisory/out-of-scope identifiers (`arthaUpside`, `analystUpside`, `arthaFv`, `analystTarget`, `buy`, `sell`, `target`, `recommendation`, `signal`, `profit`, `pnl`, `commission`, `broker`, etc.).
   - Evaluates both sides of `OR` and checks `_present` on all referenced keys so missing/non-finite metrics or division-by-zero cannot be masked (explicit `missingPolicy: "exclude"`, counted in `excludedMissingCount`, never coerced to `0`).
   - Neutral deterministic sorting with `symbol` ascending tie-breaker and nulls sorted last; strips opaque target/upside fields from matched rows.
2. **Versioned Persistence, Privacy Isolation, Forks, Comments & Moderation:**
   - Community publishing gated on `ARTHA_COMMUNITY_SCREENS_PUBLIC=true` (defaults to **disabled**, while private screens work end-to-end).
   - Immutable version history (`v1`, `v2`, ...); private-to-public transitions do not leak prior private notes; public-to-private edits revoke public permalinks across all versions; public forks of private screens strip `forkedFrom` provenance.
   - Comments, reporting (`screen_reports`), and moderator hiding (`screen_hidden:<id>`, verified strictly against account `user:<uid>` role rather than user-editable `identity:<uid>`); rejects SEBI advisory, promotion, commission, execution, and HTML/URL strings in titles, notes, and comments; erases user screens on account deletion (`erase_screens`).
3. **API Routes (`ecc/web/api/research.py`, `ecc/web/api/site.py`):**
   - `POST /api/research/screen/evaluate` (stateless formula replay with Origin + rate limit + `Cache-Control: no-store`).
   - `GET/POST /api/site/screens` (owner list, versioned permalink lookup, save, fork, comment, report, moderate, account delete cleanup — `Cache-Control: no-store`).
4. **Regression Tests (`ecc/web/test_m6_community_screens.py`):**
   - 16 tests covering live-snapshot replay, precedence, division-by-zero/NaN, unsafe/opaque rejection, AST/length bounds, HTTP Origin/CSRF/rate-limit, tenant isolation, version history, fork privacy, publishing flag, moderation role separation, and account deletion.

## Verification Evidence

- **Python M6 + M1–M5 Web & Data Export Suite:** `105/105` PASS (`test_m6_community_screens.py` 16/16).
- **Python Public Research & Developer API Suite:** `27/27` PASS (`test_public_research.py`, `test_server.py`).
- **JS Suite (`ecc/web/*.test.mjs`):** `68/68` PASS.
- **Total Verified:** `200/200` PASS.
- **Independent Neon Live-Snapshot Replay:** `marketCapCr >= 5000 AND roe >= 18 AND de <= 0.5 AND cfoPat >= 0.8` on `2026-12-18` snapshot (`2,449` rows): `excludedMissing=286`, `matched=135`, deterministic replay `r1 == r2`.

## Known Risks / Deferred

- Redis persistence tested against in-memory `FakeRedis`; live Upstash Redis & production moderator role provisioning remain untested locally.
- `/screener` UI authoring/forking panels remain held behind the Section 5.4 Founder UI gate.

## Artifacts in this Folder

- `m6_stat_4182e367.txt` — file change summary
- `m6_4182e367.patch` — full commit patch
