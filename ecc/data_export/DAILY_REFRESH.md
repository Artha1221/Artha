# Calendar-gated daily price operation

`daily_refresh.py` composes the existing EOD source, staging, validation, local apply and recovery helpers. It does not activate a scheduler, commit, push, publish or deploy the website/API.

It verifies the canonical repository and branch before applying project changes. It selects the latest eligible session using an aware India-time clock, the reviewed NSE capital-market calendar, special weekend sessions and a conservative 18:00 IST operating cutoff. The cutoff is an operating choice, not a guarantee of final-file availability. An absent expected file fails the batch; it never silently becomes a holiday. Calendar expiry, unsupported years and overdue review fail closed.

The 2026 calendar uses NSE [CMTR71775](https://nsearchives.nseindia.com/content/circulars/CMTR71775.pdf), its [CM-specific January 15 amendment CMTR72260](https://nsearchives.nseindia.com/content/circulars/CMTR72260.pdf), and the [exchange holiday page](https://www.nseindia.com/resources/exchange-communication-holidays). Settlement calendars must not replace trading calendars. Review new circulars and special sessions before extending its review date. No 2027 calendar has been inferred.

Prepare only, with existing validated cache:

```powershell
python ecc/data_export/daily_refresh.py --report deliverables/orchestration/daily-refresh.json
```

With network access, prepare and apply **locally**:

```powershell
python ecc/data_export/daily_refresh.py --download --apply --with-news --report deliverables/orchestration/daily-refresh.json
```

Preparation/application and malformed-source protections are inherited from `EOD_REFRESH.md`. Filesystem multi-file replacement is not a database transaction: ordinary failures restore prices, while power loss still requires inspecting the retained stage and backups. Run only one writer. Intermediate batches stay under ignored `.codex-work/daily-refresh`; the report identifies the batch. New split/bonus events merge into the model share-basis ledger idempotently with conflict checks; ledger gaps are verified even if price files were updated separately. Unknown capital actions block instead of generating inferred factors. The ledger does not independently update all company forecasts or reconcile ESOP cash proceeds; historical-only models must retain their comparison blocks until those financial bridges are reviewed.

`--download` performs new HTTP requests even when the same URL is cached or an older source manifest records404. The current expected-session bhavcopy is checked even when prices already end on that session; an exchange-file revision that disagrees with a saved current quote fails closed for explicit reconciliation. Fresh corporate-action JSON and bhavcopy trade dates are validated before replacing the prior cache. The report includes actual HTTP observation times, statuses and hashes. Cache-only mode is labelled `cached_source_read` and also checks the expected-session cached file; it cannot claim a new live poll. An absent cache entry is never inferred to be a holiday. Each URL is fetched once per run and reused within that run; request/deadline/body bounds remain those of the existing EOD source helper.

Post-apply freshness validation runs inside the ordinary-failure recovery boundary, so a validation exception restores both saved prices and the original model action ledger. Reports are written atomically. A process termination, power loss or failure during recovery can still require manual inspection of retained backups; these filesystem operations are not a durable cross-file transaction.

Each pending calendar session must have its official archive and a quote for every covered symbol needing that session. A later close cannot conceal an intermediate missing archive or symbol. Missing rows require a trading-status reconciliation before preparation succeeds. A file dated on a calendar closure requires reviewing the calendar. Supported archive rows require finite positive OHLC bounds and an explicitly reported nonnegative integer volume. A same-session price revision of one paise also blocks automatic application until it is reconciled.

`--with-news` adds a separately reported, bounded `refresh_news.py` step. With `--download`, it polls official announcement feeds; without that flag, it reads the existing caches. A successful cached news merge does not demonstrate a newly polled feed. News failures retain each affected company's prior news, return failure and report any price batch already applied. Price and news steps are not one transaction. Omitting `--with-news` leaves news unchanged. No mode publishes the website.

News timestamps use the issuer feed's India-time clock for the rolling-year cutoff. Malformed fields and unexpected per-company exceptions produce retained-company records and allow the remaining companies to be checked. Duplicate attachment feeds are ordered by announcement time before merging, so an older duplicate cannot replace newer text. Source-linked saved summaries survive only unchanged text. Validated news files and reports use unique temporary files and atomic replacement; a failed file replacement retains the original news. A successful company update can precede a later company's failure, so the report's per-company results determine the complete-scope gate.

`daily_refresh.cron.example` is an **inactive template** for an always-on host with the verified checkout and dependencies. Its three daily attempts cover 18:00, 18:30 and 19:00 IST when the host cron timezone is UTC. It includes weekends so special sessions are processed. Exit failures must alert an operator; deployment/publication must remain a separately authorized step. No host, credentials, publication access or redistribution permission is configured by this template.

The cycle-4 manual November 17 run updated and validated all 207 covered local histories. A manual invocation and synthetic clock tests do not satisfy the requirement for an observed recurring scheduled run. That gate remains open until an actual authorized scheduler and publication path have been activated and observed.
