# Artha API v1 — private deployment

This API reads the existing exports in `ecc/web/data`. It is read-only and has no external dependencies. Python 3.10 or later is required.

Production base URL: `https://artha-ruddy.vercel.app/api/v1`. Every GET and HEAD request requires `Authorization: Bearer <key>`. The key is stored as the Vercel Production Secret `ARTHA_API_KEY` and in the ignored local file `ecc/api/.env.production.key`. Share the key privately with people you authorize. Never put it in browser code, a public repository, or a URL. The API sends no CORS permission headers, so it is intended for server-side clients and command-line use.

```powershell
$apiKey = Get-Content ecc/api/.env.production.key -Raw
curl.exe -H "Authorization: Bearer $apiKey" "https://artha-ruddy.vercel.app/api/v1/companies?limit=5"
```

The website remains public. Its existing static export files are also public; the key protects API routes, not the underlying website data. To revoke a shared key, replace `ARTHA_API_KEY` in Vercel and redeploy, then give the new key to approved users.

## Run

From the worktree root:

```powershell
python ecc/api/server.py
```

Local base URL: `http://127.0.0.1:8787/api/v1`. The local server binds only to `127.0.0.1` and checks Host and Origin; it does not require the production key. Stop with Ctrl+C. Use `--port 8788` if the default port is occupied.

```powershell
curl.exe "http://127.0.0.1:8787/api/v1/companies?q=bank&has_research=true&limit=10"
curl.exe "http://127.0.0.1:8787/api/v1/companies/HDFCBANK/research"
curl.exe "http://127.0.0.1:8787/api/v1/companies/HDFCBANK/prices?start=2026-10-01&end=2026-10-30"
curl.exe "http://127.0.0.1:8787/api/v1/indices/NIFTY50?limit=100"
```

## Routes

All routes accept GET and HEAD. Paths below are relative to the base URL.

| Route | Result | Query parameters |
| --- | --- | --- |
| `/health` | Process health, API version and access mode | None |
| `/companies` | Company registry with named fields | `q`, `sector`, `subtype`, `has_research`, `limit`, `offset` |
| `/companies/{symbol}` | Company name, sector, subtype and research coverage | None |
| `/companies/{symbol}/research` | Existing research sections, titles and Markdown | None |
| `/companies/{symbol}/prices` | Daily OHLCV bars in INR | `start`, `end`, `limit`, `offset` |
| `/companies/{symbol}/news` | Exported announcements and source links, newest first | `limit`, `offset` |
| `/sectors` | Sector counts, research coverage and subtype identifiers | None |
| `/indices` | Available index identifiers and snapshot date | None |
| `/indices/{symbol}` | Weekly OHLC observations in index points | `start`, `end`, `limit`, `offset` |

Symbols are case insensitive. URL-encode symbols containing special characters: `J%26KBANK`. Supported index identifiers come from `/indices`; currently they are `NIFTY50`, `BANKNIFTY`, `GIFTNIFTY`, `SMALLCAP`, `MIDCAP`, and `LARGECAP`. GIFT Nifty is a near-month futures series, identified in the response metadata. The broad-market series correspond to Nifty Smallcap 100, Nifty Midcap 100 and Nifty 100 respectively.

`q` searches company name and symbol. Sector and subtype filters are exact, case-insensitive matches. `has_research` accepts `true` or `false`. Companies sort by symbol. Pagination defaults to `limit=50&offset=0`, with a maximum limit of 500. Follow `meta.next_offset` until it is null. `meta.total` is the count after filtering, before pagination.

Dates must use `YYYY-MM-DD`. Price date bounds are inclusive and results are oldest first. Timestamps are Unix seconds; `date` is derived in UTC. Prices expose `timestamp`, `date`, `open`, `high`, `low`, `close`, and `volume`; index observations omit volume because the source export has none.

## Responses and errors

Success responses contain `data`, plus `meta` where pagination or dataset context is relevant. Company fields are `symbol`, `name`, `sector`, `subtype`, and `has_research`.

```json
{
  "data": [],
  "meta": {"total": 0, "limit": 50, "offset": 0, "next_offset": null}
}
```

Errors contain `error.code` and `error.message`. Invalid or repeated parameters return 400; missing or invalid production keys return 401; forbidden local Host/Origin returns 403; unknown routes/symbols and unavailable datasets return 404; unsupported methods return 405. A deployment without `ARTHA_API_KEY` fails closed with 503. An unreadable dataset returns 500 without filesystem paths or tracebacks in the response. Empty search results return 200 with an empty list. A known company without a research export returns `data_unavailable`, rather than an empty research report.

## Data and publication boundary

These are the website's stored snapshots, not a live market feed. Price rows carry their own dates, indices include `as_of`, and research preserves the dates and source links already in its Markdown. `/health` is process liveness, not a guarantee that all exports exist or are current. Updating the existing export files updates API responses on the next request; the API does not fetch or recompute financial data.

The production function reads the snapshots bundled with each Vercel deployment. Export changes become visible after a new deployment. The local server reads files directly on each request. The website does not call this private API.

## Test

```powershell
python -m unittest discover -s ecc/api -v
```

Tests run a loopback HTTP server against temporary fixtures. They cover search and pagination, encoded symbols, date filters, snapshot formats, missing data, bad inputs, read-only methods, local access checks and path traversal attempts.
