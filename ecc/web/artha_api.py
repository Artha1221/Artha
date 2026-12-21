"""Read-only Artha API over the website's exported snapshots."""

import argparse
import json
import logging
import os
import secrets
from datetime import date, datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

import api_keys
import data_store
import live_market
import research_data
import site_services
import valuation_bands

DATA = Path(__file__).resolve().parent / "data"
PREFIX = "/api/v1"
EXPORT_AUTH = "Sign in to your free Artha account or pass a Bearer API key to download Excel workbooks."


class APIError(Exception):
    def __init__(self, status, code, message):
        self.status, self.code, self.message = status, code, message


def fail(message):
    raise APIError(400, "invalid_request", message)


def read_json(root, name):
    try:
        return data_store.load_json(name, data_root=root, raise_on_missing=True)
    except json.JSONDecodeError:
        raise
    except (FileNotFoundError, ValueError):
        raise APIError(404, "data_unavailable", "This dataset is not available in the current export.") from None


def parameters(query, allowed):
    try:
        values = parse_qs(query, keep_blank_values=True, max_num_fields=max(20, len(allowed)))
    except ValueError:
        fail("Too many query parameters.")
    if set(values) - set(allowed):
        fail("Unknown query parameter.")
    if any(len(v) != 1 or not v[0].strip() for v in values.values()):
        fail("Query parameters must be nonempty and supplied once.")
    return {k: v[0].strip() for k, v in values.items()}


def page_bounds(params, max_limit=500):
    try:
        limit, offset = int(params.get("limit", "50")), int(params.get("offset", "0"))
    except ValueError:
        fail("limit and offset must be integers.")
    if not 1 <= limit <= max_limit or offset < 0:
        fail(f"limit must be 1 to {max_limit}; offset must be nonnegative.")
    return limit, offset


def page_result(items, total, limit, offset, **metadata):
    return {"data": items, "meta": {
        **metadata, "total": total, "limit": limit, "offset": offset,
        "next_offset": offset + limit if offset + limit < total else None}}


def page(rows, params, **metadata):
    limit, offset = page_bounds(params)
    return page_result(rows[offset:offset + limit], len(rows), limit, offset, **metadata)


def feedback_inbox(query):
    limit, offset = page_bounds(parameters(query, ("limit", "offset")), max_limit=100)
    if not site_services.accounts_ready():
        raise APIError(503, "storage_unavailable", "Feedback storage is not configured.")
    entries, total = site_services.redis(["LRANGE", "feedback", offset, offset + limit - 1], ["LLEN", "feedback"])
    items = []
    for raw in entries:
        try:
            item = json.loads(raw)
        except (ValueError, TypeError, RecursionError):
            continue
        if isinstance(item, dict):
            items.append(item)
    return page_result(items, int(total or 0), limit, offset, data_mode="live")


def prices(bars, params, **metadata):
    bounds = {}
    for key in ("start", "end"):
        if key in params:
            try:
                bounds[key] = date.fromisoformat(params[key])
            except ValueError:
                fail(f"{key} must be a date in YYYY-MM-DD format.")
            if bounds[key].isoformat() != params[key]:
                fail(f"{key} must be a date in YYYY-MM-DD format.")
    if bounds.get("start", date.min) > bounds.get("end", date.max):
        fail("start must not be later than end.")
    rows = []
    for bar in bars:
        day = datetime.fromtimestamp(bar[0], timezone.utc).date()
        if bounds.get("start", date.min) <= day <= bounds.get("end", date.max):
            row = dict(zip(("timestamp", "open", "high", "low", "close", "volume"), bar))
            row["date"] = day.isoformat()
            rows.append(row)
    rows.sort(key=lambda row: row["timestamp"])
    return page(rows, params, **metadata, order="date_ascending", data_mode="snapshot")


def screener(root, query):
    allowed = {"q", "sector", "subtype", "method", "coverage", "sort", "dir", "limit", "offset"}
    allowed.update(key for key, _, _ in research_data.SCREENER_BOUNDS)
    params = parameters(query, allowed)
    if "sort" in params and params["sort"] not in research_data.SCREENER_SORT_KEYS:
        fail("Unknown screener sort field.")
    if params.get("dir", "desc").lower() not in ("asc", "desc"):
        fail("dir must be asc or desc.")
    if params.get("coverage", "all").lower() not in ("all", "full", "core"):
        fail("coverage must be all, full or core.")
    snapshot = None
    if root != DATA:
        snapshot = read_json(root, "screener.json")
        if isinstance(snapshot, list):
            snapshot = {"rows": snapshot}
        if not isinstance(snapshot, dict):
            raise APIError(404, "data_unavailable", "Screener data is not available.")
    try:
        result = research_data.screener(params, snapshot=snapshot)
    except ValueError as exc:
        fail(str(exc))
    return page(result["rows"], params, as_of=result["updatedAt"], data_mode="snapshot")


def company_snapshot(root, symbol, dataset):
    if root == DATA:
        return research_data.company(symbol, live=False)
    filename = {"reports": "live_market.json", "valuation": "valuation.json"}.get(dataset)
    if filename and (root / filename).is_file():
        snapshot = read_json(root, filename)
        entry = snapshot.get("companies", snapshot).get(symbol)
        if entry is not None:
            return entry
    return read_json(root, f"research/{symbol}.json")


def company_dataset(root, company, dataset, params):
    symbol = company["symbol"]
    meta = {"data_mode": "snapshot"}
    if dataset == "shareholding":
        if root == DATA:
            data = valuation_bands.get_shareholding(symbol)
        else:
            data = valuation_bands.normalize_shareholding(read_json(root, "shareholding.json").get(symbol))
        if not data:
            raise APIError(404, "data_unavailable", "Shareholding is not available for this company.")
        return {"data": {"symbol": symbol, **data}, "meta": meta}

    c = company_snapshot(root, symbol, dataset)
    if dataset == "reports":
        return page(c.get("researchPapers", c.get("reports", [])), params, symbol=symbol,
                    consensus=c.get("analystConsensus", c.get("consensus")),
                    freshness_window_days=live_market.REPORT_WINDOW_DAYS, **meta)

    identity = {k: company[k] for k in ("symbol", "name", "sector", "subtype")}
    meta["currency"] = "INR"
    if dataset == "fundamentals":
        if root == DATA and not c["coverage"]:
            raise APIError(404, "data_unavailable", "Fundamentals are not available for this company.")
        if root != DATA:
            annual, ratios = research_data.statement_values(c, company["subtype"])
            c = {"annual": annual, "ratios": ratios, **c}
        statements = [{"name": s["name"], "title": s.get("title", s["name"]), "markdown": s["markdown"]}
                      for s in c.get("sections", [])
                      if s["name"] in ("Quarterly", "Annual", "Balance sheet", "Cash flow", "Ratios")]
        data = {**identity, "basis": c.get("basis", "See filing"), "annual": c["annual"], "ratios": c["ratios"],
                "financial_metrics": c.get("financialMetrics", c.get("financial_metrics", [])),
                "reviewed_source_facts": c.get("reviewedSourceFacts", c.get("reviewed_source_facts")),
                "statements": statements}
    else:
        if root == DATA:
            from research_scenarios import public_config
            model = public_config(symbol)
        else:
            model = c.get("model") or {}
        guardrails = {k: model[k] for k in ("reason", "note", "assumptionPolicy") if k in model}
        data = {**identity, "model": model, "valuation_bands": c.get("valuationBands", c.get("valuation_bands")),
                "as_of": c.get("asOfDate", c.get("as_of")),
                "guardrails": c.get("guardrails", guardrails),
                "reference_dates": c.get("reference_dates", model.get("referenceDates"))}
    return {"data": data, "meta": meta}


def parse_target(target):
    try:
        url = urlsplit(target)
    except ValueError:
        fail("Invalid request URL.")
    parts = unquote(url.path).rstrip("/").split("/")
    if parts[:3] != ["", "api", "v1"]:
        raise APIError(404, "not_found", "Unknown API route.")
    return url, parts[3:]


def dispatch(root, url, route, access):
    if route == ["screener"]:
        return screener(root, url.query)
    if route == ["ipos"]:
        from ipo_pages import STATUS, ipo_data
        params = parameters(url.query, ("status", "limit", "offset"))
        payload = ipo_data(lambda name: read_json(root, name))
        rows = payload.get("ipos", [])
        if "status" in params:
            st = params["status"].lower()
            if st not in STATUS:
                fail("status must be open, upcoming, closed or listed.")
            rows = [r for r in rows if r.get("status") == st]
        return page(rows, params, updatedAt=payload.get("updatedAt"), source=payload.get("source"), data_mode="snapshot")
    if route == ["health"]:
        parameters(url.query, ())
        return {"data": {"status": "ok", "version": "v1", "access": access, "data_mode": "snapshot"}}
    if route and route[0] == "indices" and len(route) <= 2:
        params = parameters(url.query, () if len(route) == 1 else ("start", "end", "limit", "offset"))
        data = read_json(root, "indices.json")
        if len(route) == 1:
            return {"data": [{"symbol": key, "observations": len(bars),
                              "instrument": "near_month_futures" if key == "GIFTNIFTY" else "cash_index"}
                             for key, bars in data["series"].items()],
                    "meta": {"as_of": data["as_of"], "interval": "weekly", "data_mode": "snapshot"}}
        symbol = route[1].upper()
        if symbol not in data["series"]:
            raise APIError(404, "unknown_index", "Unknown index symbol.")
        return prices(data["series"][symbol], params, symbol=symbol, as_of=data["as_of"],
                      interval="weekly", unit="index_points",
                      instrument="near_month_futures" if symbol == "GIFTNIFTY" else "cash_index")
    if not route or route[0] not in ("companies", "sectors"):
        raise APIError(404, "not_found", "Unknown API route.")
    if (route[0] == "sectors" and len(route) != 1) or len(route) > 3:
        raise APIError(404, "not_found", "Unknown API route.")
    companies = [dict(zip(("symbol", "name", "sector", "subtype", "has_research"), row))
                 for row in read_json(root, "registry.json")]
    if route == ["sectors"]:
        parameters(url.query, ())
        sectors = {}
        for company in companies:
            entry = sectors.setdefault(company["sector"], {"name": company["sector"], "companies": 0, "researched": 0, "subtypes": set()})
            entry["companies"] += 1
            entry["researched"] += bool(company["has_research"])
            entry["subtypes"].add(company["subtype"])
        return {"data": [{**entry, "subtypes": sorted(entry["subtypes"])} for _, entry in sorted(sectors.items())]}
    if route == ["companies"]:
        params = parameters(url.query, ("q", "sector", "subtype", "has_research", "limit", "offset"))
        if params.get("has_research", "true") not in ("true", "false"):
            fail("has_research must be true or false.")
        for key in ("sector", "subtype"):
            if key in params:
                companies = [c for c in companies if c[key].casefold() == params[key].casefold()]
        if "has_research" in params:
            companies = [c for c in companies if bool(c["has_research"]) == (params["has_research"] == "true")]
        if "q" in params:
            companies = [c for c in companies if params["q"].casefold() in (c["symbol"] + " " + c["name"]).casefold()]
        return page(sorted(companies, key=lambda c: c["symbol"]), params)
    symbol = route[1].upper()
    company = next((c for c in companies if c["symbol"] == symbol), None)
    if company is None:
        raise APIError(404, "unknown_company", "Unknown company symbol.")
    if len(route) == 2:
        parameters(url.query, ())
        return {"data": company}
    dataset = route[2]
    allowed = {"research": (), "news": ("limit", "offset"), "prices": ("start", "end", "limit", "offset"),
               "fundamentals": (), "shareholding": (), "reports": ("limit", "offset"), "valuation": ()}
    if dataset not in allowed:
        raise APIError(404, "not_found", "Unknown API route.")
    params = parameters(url.query, allowed[dataset])
    if dataset not in ("research", "prices", "news"):
        return company_dataset(root, company, dataset, params)
    # Only a registry symbol and a fixed dataset name may reach the filesystem.
    data = read_json(root, f"{dataset}/{symbol}.json")
    if dataset == "prices":
        return prices(data, params, symbol=symbol, interval="daily", currency="INR")
    if dataset == "news":
        return page(sorted(data, key=lambda row: row["date"], reverse=True), params,
                    symbol=symbol, order="date_descending", data_mode="snapshot")
    return {"data": data, "meta": {"data_mode": "snapshot"}}


class Handler(BaseHTTPRequestHandler):
    server_version = "ArthaLocalAPI/1"
    sys_version = ""
    protected = False

    def reply(self, status, payload, headers=None, filename=None):
        body = payload if filename else json.dumps(payload, ensure_ascii=False, allow_nan=False).encode("utf-8")
        self.send_response(status)
        if filename:
            self.send_header("Content-Type", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
            self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        else:
            self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        if self.protected:
            self.send_header("X-Robots-Tag", "noindex")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Expose-Headers", "X-RateLimit-Limit, X-RateLimit-Remaining, X-RateLimit-Reset, X-Artha-Plan")
        for name, value in (headers or {}).items():
            self.send_header(name, value)
        if status == 401:
            self.send_header("WWW-Authenticate", 'Bearer realm="Artha API"')
        if status == 405:
            self.send_header("Allow", "GET, HEAD, OPTIONS" if self.protected else "GET, HEAD")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def authorize(self, export, rate_headers):
        if not self.protected:
            port = self.server.server_port
            hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
            origins = {f"http://{host}" for host in hosts}
            if self.headers.get("Host") not in hosts or self.headers.get("Origin") not in (None, *origins):
                raise APIError(403, "local_access_only", "This API accepts local requests only.")
            return "local"

        auth = self.headers.get("Authorization", "").split(None, 1)
        bearer = bool(auth) and auth[0].lower() == "bearer"
        token = auth[1].strip() if bearer and len(auth) == 2 else ""
        key = os.environ.get("ARTHA_API_KEY", "")
        if export and not bearer:
            cookie = site_services.read_cookie(self.headers.get("Cookie"), "__Host-artha-session")
            session = site_services.session_user(cookie)
            if not session:
                raise APIError(401, "unauthorized", EXPORT_AUTH)
            access = "session"
            allowed, headers = api_keys.consume_session_export(session[0])
        elif key and secrets.compare_digest(token.encode(), key.encode()):
            if not export:
                return "bearer_key"
            access = "bearer_key"
            allowed, headers = api_keys.consume_configured_export(token)
        else:
            if not export and not key and not site_services.accounts_ready():
                raise APIError(503, "api_unavailable", "API access is not configured.")
            access = "user_api_key"
            allowed, result, headers = api_keys.authenticate_key(token)
            if not allowed and result != "rate_limited":
                raise APIError(401, "unauthorized", EXPORT_AUTH if export else "A valid API key is required.")

        rate_headers.update(headers)
        if not allowed:
            if access == "session":
                limit = headers.get("X-RateLimit-Limit", api_keys.DAILY_EXPORT_LIMIT)
                raise APIError(429, "rate_limit_exceeded",
                               f"Daily Excel quota exceeded ({limit} exports/day).")
            limit = headers.get("X-RateLimit-Limit", api_keys.DAILY_API_LIMIT)
            raise APIError(429, "rate_limit_exceeded",
                           f"Daily API quota exceeded ({limit} requests/day).")
        return access

    def do_GET(self):
        rate_headers = {}
        try:
            url, route = parse_target(self.path)
            export = len(route) == 3 and route[0] == "companies" and route[2] == "export.xlsx"
            access = self.authorize(export, rate_headers)
            if route == ["admin", "feedback"]:
                if self.protected and access != "bearer_key":
                    raise APIError(403, "forbidden", "Admin API key required.")
                return self.reply(200, feedback_inbox(url.query), rate_headers)
            root = getattr(self.server, "data_root", DATA)
            if export:
                parameters(url.query, ())
                from excel_export import build_workbook_bytes
                symbol = route[1].upper()
                try:
                    body = build_workbook_bytes(symbol, root)
                except KeyError as exc:
                    if exc.args != (symbol,):
                        raise
                    raise APIError(404, "unknown_company", "Unknown company symbol.") from None
                return self.reply(200, body, rate_headers, f"{symbol}-artha.xlsx")
            self.reply(200, dispatch(root, url, route, access), rate_headers)
        except APIError as exc:
            self.reply(exc.status, {"error": {"code": exc.code, "message": exc.message}}, rate_headers)
        except Exception:
            logging.exception("Failed to read API snapshot")
            self.reply(500, {"error": {"code": "internal_error", "message": "Unable to read the current dataset."}}, rate_headers)

    do_HEAD = do_GET

    def do_OPTIONS(self):
        if not self.protected:
            return self.unsupported()
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type")
        self.send_header("Access-Control-Allow-Methods", "GET, HEAD, OPTIONS")
        self.end_headers()

    def unsupported(self):
        self.close_connection = True
        self.reply(405, {"error": {"code": "method_not_allowed", "message": "Only GET and HEAD are supported."}})

    do_POST = do_PUT = do_PATCH = do_DELETE = do_TRACE = do_CONNECT = unsupported


def make_server(port=8787, data_root=DATA, handler=Handler):
    server = ThreadingHTTPServer(("127.0.0.1", port), handler)
    server.data_root = Path(data_root)
    return server


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8787)
    args = parser.parse_args()
    with make_server(args.port) as server:
        print(f"Artha API: http://127.0.0.1:{server.server_port}{PREFIX}/health (local only)", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
