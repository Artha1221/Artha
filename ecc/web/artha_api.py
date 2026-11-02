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

DATA = Path(__file__).resolve().parent / "data"
PREFIX = "/api/v1"


class APIError(Exception):
    def __init__(self, status, code, message):
        self.status, self.code, self.message = status, code, message


def fail(message):
    raise APIError(400, "invalid_request", message)


def read_json(root, name):
    try:
        return json.loads((root / name).read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise APIError(404, "data_unavailable", "This dataset is not available in the current export.") from None


def parameters(query, allowed):
    try:
        values = parse_qs(query, keep_blank_values=True, max_num_fields=20)
    except ValueError:
        fail("Too many query parameters.")
    if set(values) - set(allowed):
        fail("Unknown query parameter.")
    if any(len(v) != 1 or not v[0].strip() for v in values.values()):
        fail("Query parameters must be nonempty and supplied once.")
    return {k: v[0].strip() for k, v in values.items()}


def page(rows, params, **metadata):
    try:
        limit, offset = int(params.get("limit", "50")), int(params.get("offset", "0"))
    except ValueError:
        fail("limit and offset must be integers.")
    if not 1 <= limit <= 500 or offset < 0:
        fail("limit must be 1 to 500; offset must be nonnegative.")
    return {"data": rows[offset:offset + limit], "meta": {
        **metadata, "total": len(rows), "limit": limit, "offset": offset,
        "next_offset": offset + limit if offset + limit < len(rows) else None}}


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


def dispatch(root, target, access="local"):
    try:
        url = urlsplit(target)
    except ValueError:
        fail("Invalid request URL.")
    parts = unquote(url.path).rstrip("/").split("/")
    if parts[:3] != ["", "api", "v1"]:
        raise APIError(404, "not_found", "Unknown API route.")
    route = parts[3:]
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
    if dataset not in ("research", "prices", "news"):
        raise APIError(404, "not_found", "Unknown API route.")
    allowed = {"research": (), "news": ("limit", "offset"), "prices": ("start", "end", "limit", "offset")}
    params = parameters(url.query, allowed[dataset])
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

    def reply(self, status, payload):
        body = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        if status == 401:
            self.send_header("WWW-Authenticate", 'Bearer realm="Artha API"')
        if status == 405:
            self.send_header("Allow", "GET, HEAD")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def do_GET(self):
        try:
            if self.protected:
                key = os.environ.get("ARTHA_API_KEY", "")
                if not key:
                    raise APIError(503, "api_unavailable", "API access is not configured.")
                if not secrets.compare_digest(self.headers.get("Authorization", ""), f"Bearer {key}"):
                    raise APIError(401, "unauthorized", "A valid API key is required.")
            else:
                port = self.server.server_port
                hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
                origins = {f"http://{host}" for host in hosts}
                if self.headers.get("Host") not in hosts or self.headers.get("Origin") not in (None, *origins):
                    raise APIError(403, "local_access_only", "This API accepts local requests only.")
            self.reply(200, dispatch(getattr(self.server, "data_root", DATA), self.path,
                                     "bearer_key" if self.protected else "local"))
        except APIError as exc:
            self.reply(exc.status, {"error": {"code": exc.code, "message": exc.message}})
        except Exception:
            logging.exception("Failed to read API snapshot")
            self.reply(500, {"error": {"code": "internal_error", "message": "Unable to read the current dataset."}})

    do_HEAD = do_GET

    def unsupported(self):
        self.close_connection = True
        self.reply(405, {"error": {"code": "method_not_allowed", "message": "Only GET and HEAD are supported."}})

    do_POST = do_PUT = do_PATCH = do_DELETE = do_OPTIONS = do_TRACE = do_CONNECT = unsupported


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
