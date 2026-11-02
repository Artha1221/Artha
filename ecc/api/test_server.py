import http.client
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from server import make_server
from api.index import handler as ProtectedHandler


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
        }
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
