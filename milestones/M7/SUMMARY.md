# M7 — Evidence-Backed Multi-Agent Research Engine & Nova Verification Gate

- **Status:** **PASS** *(engine + gate tests + independent provider authorization matrix)*
- **Local Commit:** `9d1de0e4` on `worktree/bank-research-views` (unpushed, local only)
- **Owner:** Codex Account B (`M7-RESEARCH-TEAM`, thread `01a298d0-aa6f-7510-9359-73509339ea28`, `gpt-6.3-astra`) + Neon independent provider commercial-authorization matrix (`M7_PROVIDER_AUTHORIZATION_MATRIX.md`)

## Scope & Changes

1. **Six-Role Roster & Lifecycle (`ecc/web/research_team.py`):**
   - Pinned coordinator `Astra` (`stableId="astra"`, `pinned=True`, immutable); five specialists with stable IDs (`atlas` models, `lyra` filings, `vega` risk, `orion` peers, `nova` independent verification); strict `MAX_ROLES = 6` cap (`strategyTesting` routes to `atlas`).
   - Simple factual queries answered directly by Astra with source URL + timestamp without spawning specialists (`answer_fact`).
   - Full lifecycle: `spawn_specialist`, `rename_specialist` (immutable `stableId` preserved), `start_task`, `interrupt_task`, `reassign_task`, `merge_specialists` (Astra & Nova protected), `cancel_task`, `replay_session`.
   - Deterministic idle/sleep recovery (`idle_seconds=120`, `warning_seconds=30` defaults): warning at `>= 90s`, sleeping at `>= 120s`, `wake_specialist` preserves tasks & history; Nova sleeping immediately revokes verified status.
2. **Financial Evidence Provenance & Execution Guardrails:**
   - Every financial handoff requires `symbol`, `reportingPeriod`, `basis` (`consolidated`/`standalone`), `asOfDate`, HTTPS `sourceUrl`, `companyTabUrl`, `units`, `currency`, ISO-tz `retrievedAt`, `metric`, and finite numeric `value`.
   - Distinguishes `hypotheticalPnl` from `realizedTransaction` (withholds mixed-kind comparisons and rejects unlabelled `pnl` facts); refuses trade decisions, order placement, strategy deployment, and broker account control.
3. **Nova Independent Verification Gate (`verify_handoffs`, `verify_session`):**
   - Independently validates required provenance, cross-handoff period/basis/unit/currency/kind compatibility (`withheldComparisons`), restatements, declared arithmetic (`ratio`, `percent`, `difference`), and independent external reference confirmation (specialists cannot self-confirm or cross-confirm each other's URLs; shared bad inputs echoed by multiple specialists are caught).
   - Fail-closed verifier: unavailable, sleeping, or errored Nova forces `verificationStatus="unverified"`, `verifiedSummaryAllowed=False`. `ResearchSession.from_dict()` re-runs Nova verification on any record claiming a saved pass so tampered JSON cannot spoof verification.
4. **Provider-Independent Session Record & Secret Redaction:**
   - Tracks `chatgpt`, `codex`, `claude`, `gemini`, `deepseek` (`proposed`, `paid=True`) and `local` (`verified`, `paid=False`), decoupled from the 6-role roster.
   - Detached snapshot `ProviderAdapter` interface supports live `switch_provider()` across adapters over the exact same JSON session record; disconnections/errors return `{connected: False, providerId: None, savedWorkPreserved: True}` with zero silent paid fallback.
   - Recursive `_clean()` secret scrubber redacts `sk-*`, `AIza*`, `Bearer *`, `api_key`, `password`, `secret`, `token`, and URL credentials before logging, saving, restoring, or passing snapshots to adapters.
5. **Gate Test Suite (`ecc/web/test_m7_research_team.py`):**
   - 27 tests covering all 6 v1.9 M7 seeded gate faults (wrong quarter, mixed bases, restatements, incorrect units, missing sources, shared bad input), Nova unavailability/sleep/error, Astra pinning, 6-role cap, lifecycle/replay, idle boundaries, PnL distinction, execution refusal, actual provider switching, disconnection with zero paid fallback, and secret redaction.

## Verification Evidence

- **Python M7 + M1–M6 Web & Data Export Suite:** `132/132` PASS (`test_m7_research_team.py` 27/27, `test_m6_community_screens.py` 16/16, `test_m5_valuation_repro.py` 14/14, plus all M1–M3 suites).
- **Zero existing files modified** (pure additive engine + gate tests; `ecc/web` JS & API suites unaffected).

## Known Risks / Deferred

- All remote AI providers remain `proposed` (no live network/paid calls or credentials configured); Founder selection of the first commercial provider + M2 upstream data-rights clearance is required before connecting a live LLM adapter.
- Secret redaction is pattern-based (must remain paired with never storing raw provider credentials in session inputs).
- M8 voice-first terminal UI remains strictly gated behind Section 5.4 Founder UI approval.

## Artifacts in this Folder

- `m7_stat_9d1de0e4.txt` — file change summary
- `m7_9d1de0e4.patch` — full commit patch
