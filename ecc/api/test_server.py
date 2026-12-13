import http.client
import json
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from server import make_server
from api.index import handler as ProtectedHandler
from test_site import FakeRedis, STORE
import api_keys
import site_services


class APITest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.temp.name)
        fixtures = {
            "registry.json": [["AAA", "Alpha Bank", "Financial Services", "BANK", True],
                              ["J&KBANK", "Jammu Bank", "Financial Services", "BANK", False],
                              ["ZZZ", "Zinc Company", "Metals", "MINING", False]],
            "prices/AAA.json": [[1761868800, 10, 12, 9, 11, 100], [1761955200, 11, 13, 10, 12, 200]],
            "news/AAA.json": [{"date": "2025-10-30", "text": "Older"}, {"date": "2025-11-01", "text": "Newer"}],
            "research/AAA.json": {"symbol": "AAA", "sections": [{"name": "Observations", "markdown": "Company context"}]},
            "indices.json": {"as_of": "2025-10-31", "series": {"NIFTY50": [[1761868800, 10, 12, 9, 11]],
                                                                  "GIFTNIFTY": [[1761868800, 11, 13, 10, 12]]}},
            "screener.json": {"rows": [
                {"symbol": "AAA", "sector": "Finance", "subtype": "BANK", "modelMethod": "RI", "coverage": True, "pe": 12},
                {"symbol": "J&KBANK", "sector": "Finance", "subtype": "BANK", "coverage": False, "pe": 9},
                {"symbol": "ZZZ", "sector": "Metals", "pe": 30}]},
            "shareholding.json": {"AAA": {"quarters": [{"date": "2025-06", "fiis": 10}, {"date": "2025-09", "fiis": 11}],
                                          "holders": [{"name": "Alpha Fund", "pct": 3}]}},
            "live_market.json": {"companies": {"AAA": {"reports": [{"title": "A"}, {"title": "B"}],
                                                       "consensus": {"mean": 20}}}},
            "valuation.json": {"AAA": {"model": {"kind": "RI", "referenceDates": {"quote": "2025-10-31"}},
                                       "valuation_bands": {"available": ["pb"]}, "as_of": "2025-10-31"}},
        }
        fixtures["research/AAA.json"]["sections"].append(
            {"name": "Annual", "title": "Annual results", "markdown": "| Metric | FY25 |\n|---|---|\n| Sales | 123 |"})
        for name, value in fixtures.items():
            path = cls.root / name
            path.parent.mkdir(exist_ok=True)
            path.write_text(json.dumps(value), encoding="utf-8")
        cls.server = make_server(0, cls.root)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()
        cls.temp.cleanup()

    def request(self, path, method="GET", headers=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
        try:
            connection.request(method, "/api/v1" + path, headers=headers or {})
            response = connection.getresponse()
            body = response.read()
            return response.status, dict(response.getheaders()), json.loads(body) if body else None
        finally:
            connection.close()

    def test_screener(self):
        status, _, body = self.request("/screener?min_pe=9&max_pe=12&sort=pe&dir=asc&limit=1")
        self.assertEqual(status, 200)
        self.assertEqual(body["data"][0]["symbol"], "J&KBANK")
        self.assertEqual(body["meta"]["total"], 2)
        self.assertEqual(body["meta"]["next_offset"], 1)
        self.assertEqual(self.request("/screener?sort=pe&dir=asc&offset=1&limit=1")[2]["data"][0]["symbol"], "AAA")
        path = "/screener?q=aa&sector=Finance&subtype=BANK&method=RI&coverage=full"
        self.assertEqual([r["symbol"] for r in self.request(path)[2]["data"]], ["AAA"])
        for query in ("extra=x", "coverage=bad", "sort=x", "dir=up", "min_pe=no", "min_pe=inf", "limit=0"):
            with self.subTest(query=query):
                self.assertEqual(self.request("/screener?" + query)[0], 400)

    def test_company_snapshots(self):
        base = "/companies/AAA/"
        fundamentals = self.request(base + "fundamentals")[2]
        self.assertEqual(fundamentals["meta"], {"data_mode": "snapshot", "currency": "INR"})
        self.assertEqual(fundamentals["data"]["annual"]["2025-03"]["Sales"], "123")
        self.assertEqual(fundamentals["data"]["statements"][0]["title"], "Annual results")
        ownership = self.request(base + "shareholding")[2]["data"]
        self.assertEqual(ownership["holders"][0]["name"], "Alpha Fund")
        self.assertEqual(ownership["holdersDate"], "2025-09")
        self.assertEqual(ownership["deltas"]["fiis"], 1)
        reports = self.request(base + "reports?limit=1&offset=1")[2]
        self.assertEqual(reports["data"], [{"title": "B"}])
        self.assertEqual(reports["meta"]["total"], 2)
        self.assertEqual(reports["meta"]["consensus"]["mean"], 20)
        self.assertEqual(reports["meta"]["freshness_window_days"], 100)
        valuation = self.request(base + "valuation")[2]["data"]
        self.assertEqual(valuation["model"]["kind"], "RI")
        self.assertEqual(valuation["reference_dates"]["quote"], valuation["as_of"])
        self.assertEqual(valuation["valuation_bands"]["available"], ["pb"])
        for dataset in ("fundamentals", "shareholding", "reports", "valuation"):
            with self.subTest(dataset=dataset):
                status, _, body = self.request("/companies/UNKNOWN/" + dataset)
                self.assertEqual((status, body["error"]["code"]), (404, "unknown_company"))
                status, _, body = self.request("/companies/J%26KBANK/" + dataset)
                self.assertEqual((status, body["error"]["code"]), (404, "data_unavailable"))
                self.assertEqual(self.request(base + dataset + "?limit=0")[0], 400)

    def test_empty_custom_screener_never_reads_default_rows(self):
        with patch("artha_api.read_json", return_value=None), patch("research_data._screener_snapshot") as default:
            self.assertEqual(self.request("/screener")[0], 404)
            default.assert_not_called()

    def use_protected_server(self):
        self.server = make_server(0, self.root, ProtectedHandler)
        thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def test_admin_feedback(self):
        self.use_protected_server()
        path = "/admin/feedback"
        admin = {"Authorization": "Bearer admin"}
        store = FakeRedis()
        newest = {"topic": "API / Developer Docs", "page": "/api-docs", "rating": "5", "message": "Great examples!"}
        older = {"message": "Please add a filter."}
        store.run("LPUSH", "feedback", json.dumps(older), "broken", "[]", json.dumps(newest))
        with patch.dict("os.environ", {**STORE, "ARTHA_API_KEY": "admin"}), patch("site_services.redis", wraps=store) as redis:
            self.assertEqual(self.request(path)[0], 401)
            raw, _ = api_keys.create_key("me")
            status, _, body = self.request(path, headers={"Authorization": "Bearer " + raw})
            self.assertEqual((status, body), (403, {"error": {"code": "forbidden", "message": "Admin API key required."}}))
            redis.reset_mock()
            status, _, body = self.request(path, headers=admin)
            redis.assert_called_once_with(["LRANGE", "feedback", 0, 49], ["LLEN", "feedback"])
            self.assertEqual(status, 200)
            self.assertEqual(body, {"data": [newest, older], "meta": {
                "total": 4, "limit": 50, "offset": 0, "next_offset": None, "data_mode": "live"}})
            first = self.request(path + "?limit=1", headers=admin)[2]
            self.assertEqual(first["data"], [newest])
            self.assertEqual(first["meta"]["next_offset"], 1)
            last = self.request(path + "?limit=1&offset=3", headers=admin)[2]
            self.assertEqual(last, {"data": [older], "meta": {
                "total": 4, "limit": 1, "offset": 3, "next_offset": None, "data_mode": "live"}})
            for query in ("limit=101", "limit=0", "offset=-1", "limit=no", "extra=x"):
                with self.subTest(query=query):
                    self.assertEqual(self.request(path + "?" + query, headers=admin)[0], 400)
            with patch.dict("os.environ", {"KV_REST_API_URL": ""}):
                status, _, body = self.request(path, headers=admin)
                self.assertEqual((status, body["error"]["code"]), (503, "storage_unavailable"))

    def test_user_api_key_and_cors(self):
        self.assertEqual(self.request("/health", "OPTIONS")[0], 405)
        self.use_protected_server()
        store = FakeRedis()
        with patch.dict("os.environ", {**STORE, "ARTHA_API_KEY": ""}), patch("site_services.redis", store):
            raw, record = api_keys.create_key("me")
            bearer = {"Authorization": "Bearer " + raw}
            status, headers, body = self.request("/health", "OPTIONS")
            self.assertEqual((status, body), (204, None))
            self.assertEqual(headers["Access-Control-Allow-Origin"], "*")
            self.assertEqual(headers["Access-Control-Allow-Headers"], "Authorization, Content-Type")
            self.assertEqual(headers["Access-Control-Allow-Methods"], "GET, HEAD, OPTIONS")
            self.assertEqual(self.request("/health", headers={"Authorization": "Bearer artha_bad"})[0], 401)
            self.assertFalse(any(k.startswith("rl:") for k in store.data))
            status, headers, body = self.request("/health", headers=bearer)
            self.assertEqual(status, 200)
            self.assertEqual(body["data"]["access"], "user_api_key")
            self.assertEqual(headers["Access-Control-Allow-Origin"], "*")
            self.assertEqual(headers["X-RateLimit-Limit"], "500")
            self.assertEqual(headers["X-RateLimit-Remaining"], "499")
            self.assertEqual(int(headers["X-RateLimit-Reset"]) % 86400, 0)
            counter = f"rl:api:{site_services.digest(raw)}:{api_keys._utc_day_ttl()[0]}"
            self.assertEqual(store.data[counter], 1)
            store.data[counter] = 499
            with patch.dict("os.environ", {"ARTHA_API_KEY": "admin"}):
                self.assertEqual(self.request("/screener?path=screener", "HEAD", bearer)[0], 200)
                self.assertEqual(self.request("/health", headers={"Authorization": "Bearer admin"})[0], 200)
            status, headers, body = self.request("/health", headers=bearer)
            self.assertEqual((status, body["error"]["code"]), (429, "rate_limit_exceeded"))
            self.assertEqual(headers["X-RateLimit-Remaining"], "0")
            api_keys.revoke_key("me", record["id"])
            self.assertEqual(self.request("/health", headers=bearer)[0], 401)
            self.assertEqual(store.data[counter], 501)

    def test_filters_and_pagination(self):
        status, headers, body = self.request("/companies?sector=financial%20services&limit=1")
        self.assertEqual(status, 200)
        self.assertEqual(headers["Content-Type"], "application/json; charset=utf-8")
        self.assertEqual(body["meta"]["total"], 2)
        self.assertEqual(body["meta"]["next_offset"], 1)
        self.assertEqual(body["data"][0]["symbol"], "AAA")
        self.assertEqual(self.request("/companies?offset=1&limit=1")[2]["data"][0]["symbol"], "J&KBANK")
        self.assertEqual(self.request("/companies?q=alpha&has_research=true&subtype=bank")[2]["meta"]["total"], 1)
        self.assertEqual(self.request("/companies?q=missing")[2]["data"], [])

    def test_company_and_research(self):
        self.assertEqual(self.request("/companies/j%26kbank")[2]["data"]["symbol"], "J&KBANK")
        self.assertEqual(self.request("/companies/AAA/research")[2]["data"]["sections"][0]["name"], "Observations")
        self.assertEqual(self.request("/companies/ZZZ/research")[2]["error"]["code"], "data_unavailable")
        self.assertEqual(self.request("/companies/UNKNOWN")[2]["error"]["code"], "unknown_company")

    def test_prices_inclusive_dates_and_units(self):
        status, _, body = self.request("/companies/AAA/prices?start=2025-11-01&end=2025-11-01")
        self.assertEqual(status, 200)
        self.assertEqual(body["meta"]["currency"], "INR")
        self.assertEqual(body["meta"]["total"], 1)
        self.assertEqual(body["data"][0], {"timestamp": 1761955200, "date": "2025-11-01", "open": 11,
                                           "high": 13, "low": 10, "close": 12, "volume": 200})

    def test_indices_news_and_sectors(self):
        self.assertEqual(len(self.request("/indices")[2]["data"]), 2)
        index = self.request("/indices/giftnifty")[2]
        self.assertEqual(index["meta"]["instrument"], "near_month_futures")
        self.assertEqual(index["meta"]["unit"], "index_points")
        self.assertNotIn("volume", index["data"][0])
        self.assertEqual(self.request("/indices/UNKNOWN")[0], 404)
        self.assertEqual(self.request("/companies/AAA/news?limit=1")[2]["data"][0]["text"], "Newer")
        self.assertEqual(self.request("/sectors")[2]["data"][0], {
            "name": "Financial Services", "companies": 2, "researched": 1, "subtypes": ["BANK"]})

    def test_invalid_parameters(self):
        for path in ("/companies?limit=0", "/companies?limit=501", "/companies?limit=no", "/companies?offset=-1",
                     "/companies?limit=1&limit=2", "/companies?other=x", "/companies?q=", "/companies?has_research=yes",
                     "/companies/AAA/prices?start=2025-02-30", "/companies/AAA/prices?start=20251101",
                     "/companies/AAA/prices?start=2025-11-02&end=2025-10-31"):
            with self.subTest(path=path):
                self.assertEqual(self.request(path)[0], 400)

    def test_local_access_and_read_only(self):
        self.assertEqual(self.server.server_address[0], "127.0.0.1")
        self.assertEqual(self.request("/health", headers={"Host": "foreign.example"})[0], 403)
        self.assertEqual(self.request("/health", headers={"Origin": "https://foreign.example"})[0], 403)
        status, headers, _ = self.request("/companies", "POST")
        self.assertEqual(status, 405)
        self.assertEqual(headers["Allow"], "GET, HEAD")
        self.assertNotIn("Access-Control-Allow-Origin", headers)
        self.assertIsNone(self.request("/health", "HEAD")[2])

    def test_deployed_handler_requires_server_side_key(self):
        server = make_server(0, self.root, ProtectedHandler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            def call(headers=None, path="/api/v1/companies/AAA/research?path=companies/AAA/research"):
                connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)
                try:
                    connection.request("GET", path, headers=headers or {})
                    response = connection.getresponse()
                    return response.status, json.loads(response.read())
                finally:
                    connection.close()

            with patch.dict("os.environ", {"ARTHA_API_KEY": "secret-example"}):
                self.assertEqual(call()[0], 401)
                self.assertEqual(call({"Authorization": "Bearer wrong"})[0], 401)
                self.assertEqual(call({"Authorization": "Bearer secret-example"})[1]["data"]["symbol"], "AAA")
                self.assertEqual(call({"Authorization": "Bearer secret-example"}, "/api/v1/companies?limit=1&path=companies")[1]["meta"]["limit"], 1)
            with patch.dict("os.environ", {"ARTHA_API_KEY": ""}):
                self.assertEqual(call({"Authorization": "Bearer secret-example"})[0], 503)
        finally:
            server.shutdown()
            server.server_close()
            thread.join()

    def test_paths_do_not_expose_files(self):
        for path in ("/companies/%2e%2e%2fregistry", "/companies/AAA/../../registry.json", "/../server.py",
                     "/companies/AAA/unknown", "/sectors/AAA"):
            with self.subTest(path=path):
                self.assertEqual(self.request(path)[0], 404)

    def test_bad_snapshot_does_not_leak_internal_details(self):
        path = self.root / "news/ZZZ.json"
        path.write_text("broken json", encoding="utf-8")
        try:
            with self.assertLogs(level="ERROR"):
                status, _, body = self.request("/companies/ZZZ/news")
            self.assertEqual(status, 500)
            self.assertEqual(body["error"]["code"], "internal_error")
            self.assertNotIn(str(self.root), json.dumps(body))
        finally:
            path.unlink()


if __name__ == "__main__":
    unittest.main()
