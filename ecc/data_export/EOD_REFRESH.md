# Published-company EOD refresh

`refresh_eod.py` prepares a complete local price batch for the registry's published-research companies, then applies it in a separate step. It does not commit, push, deploy, enable the public API or activate a scheduler. Website deployment/publication remains a separate release decision.

## Prepare and inspect

Run from the repository root. Obtain the **expected completed session** from the exchange calendar and market status, including special sessions. Do not use today's date mechanically, and do not assume the final bhavcopy exists exactly at the 15:30 close.

```powershell
python ecc/data_export/refresh_eod.py --download --expected-session YYYY-MM-DD --stage .codex-work/eod-YYYYMMDD
```

This uses official NSE corporate-action and daily bhavcopy sources. Missing downloads use a 15-second socket timeout, two attempts and an overall 180-second download deadline checked between chunks/requests (one in-flight read can finish up to its socket timeout after the deadline). Individual responses are limited to20MB and expanded bhavcopy CSVs to100MB. Increase `--max-seconds` only for a justified larger backlog; an incremental gap over45calendar days requires a separate historical rebuild. Existing cached files use the same filename derivation as `nse.get`.

The exact corporate-action URL covers the earliest pending day across the published scope through the explicit expected session. Cache entries are treated as previously retrieved official artifacts, with SHA256 recorded in the prepared manifest; the script does not independently reauthenticate old cached bytes. Malformed/stale data fail validation before current prices change.

For environments without network access, first cache the actual downloaded responses and supply an observed-response manifest for unavailable dates:

```powershell
python ecc/data_export/refresh_eod.py --cache-only --expected-session 2026-11-16 --source-manifest deliverables/orchestration/official-session-downloads.json --stage .codex-work/eod-20261116
```

Manifest format:

```json
{
  "checkedAt": "2026-11-17T05:00:00Z",
  "responses": [
    {"url": "https://nsearchives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_20261107_F_0000.csv.zip", "status": 404}
  ]
}
```

Only actual observed404responses belong in that file. An absent cache entry is an error, not evidence of a holiday. A source404 can also mean publication delay; the explicit expected-session gate still requires every covered symbol to reach that date. Do not reuse prior-day absence observations to bypass a still-pending session.

Review `<stage>/manifest.json`: all covered symbols, expected session, source URLs/hashes, new corporate actions, input/output file hashes and unavailable dates. Preparation checks actual CSV trade dates, financial OHLC bounds/volume/chronology and all-symbol freshness. Completed staging appears only after whole-batch validation. Failures leave current snapshots untouched.

## Corporate actions

Existing chart histories already contain adjusted prices. For each symbol the refresher only applies supported split/bonus events with `old_latest_session < ex_date <= expected_session`, after combining old history with new raw rows. Historical prices multiply by the new factor and historical volume divides by it. Newly appended rows on/after the ex-date retain their raw basis. A same-session retry finds no new adjustment interval, and a prepared batch cannot be reapplied over changed input hashes. Previously applied events must not be applied twice.

This assumes each starting history's adjustment basis is valid through its saved latest session. Correcting a previously misstated old action, reconstructing an undocumented adjustment basis, or updating a model's historical per-share inputs requires a separately reconciled historical/model-basis change. The price script does not silently restate scenario inputs or publication-era model prices.

Unsupported rights, mergers, demergers, capital reductions, unknown actions or ambiguous source series fail closed. Do not replace them with dividend logic or inferred factors. Cash dividends do not change these price/volume adjustment factors; the chart is not a total-return series.

## Apply local snapshots

```powershell
python ecc/data_export/refresh_eod.py --apply --stage .codex-work/eod-YYYYMMDD
python ecc/data_export/audit_research_integrity.py --expected-session YYYY-MM-DD --output deliverables/orchestration/research-integrity-current.json
```

Apply rechecks the exact published scope, baseline/staged hashes, every price array and the latest date. It copies original files to `<stage>/previous-prices`, then replaces each covered symbol's file atomically. On an ordinary write failure, replaced files are restored from retained backups. A power loss/process termination during replacement can leave a mixed batch; retain the manifest/backups and inspect/recover before another run. Multi-file filesystem replacement is not a database transaction. Run one refresh process at a time; do not run concurrent writers. Uncovered companies and all research/news/model files remain untouched.

## Daily operating schedule to activate later

Prepare a recurring invocation after final-file publication, for example18:00IST, with retries30and60minutes later for delayed files. The scheduler must supply the actual completed exchange session using a maintained exchange calendar, including special weekend sessions. Non-session days should verify the latest expected session instead of demanding a new price. A failed all-symbol gate must stop publication and report the missing symbols; retain the prior validated published batch. Do not mark success from process liveness alone.

Run preparation, review/monitor gate, apply locally, rerun integrity checks, and publish only through the user's approved release process. No scheduler has been registered or enabled by this change. Operational daily ingestion/publication remains unproven until a real scheduled run and approved publication path are observed.

## Tests

```powershell
python -m unittest ecc.data_export.test_refresh_eod ecc.data_export.test_research_integrity -v
```
