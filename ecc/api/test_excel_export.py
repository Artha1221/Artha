import http.client
import json
import sys
import tempfile
import threading
import unittest
from datetime import datetime, timedelta
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

from openpyxl import load_workbook

sys.path.insert(0, str(Path(__file__).resolve().parent))
from server import make_server
from api.index import handler as ProtectedHandler
from test_site import FakeRedis, STORE
import api_keys
import excel_export
import live_market
import site_services


SHEETS = ["Summary & Valuation", "Annual P&L", "Quarterly", "Balance Sheet", "Cash Flow",
          "XBRL Shareholding", "Broker Reports"]


class WorkbookTests(unittest.TestCase):
    @patch("live_market.datetime", wraps=datetime)
    @patch("excel_export.datetime", wraps=datetime)
    def test_production_snapshots(self, export_clock, market_clock):
        # Evaluate the rolling report window as of the saved market snapshot.
        updated = json.loads(live_market.SNAPSHOT_PATH.read_text(encoding="utf-8"))["updatedAt"]
        export_clock.now.return_value = market_clock.now.return_value = datetime.fromisoformat(updated)
        for symbol in ("HDFCBANK", "TCS", "CENTUM"):
            with self.subTest(symbol=symbol):
                raw = excel_export.build_workbook_bytes(symbol.lower())
                wb = load_workbook(BytesIO(raw))
                self.assertEqual(wb.sheetnames, SHEETS)
                for ws in wb:
                    self.assertEqual(ws.freeze_panes, "A2")
                    self.assertEqual(ws["A1"].fill.fgColor.rgb[-6:], "0F172A")
                    self.assertTrue(ws["A1"].font.bold)
                    self.assertTrue(ws["A2"].value)
                    self.assertLessEqual(max(c.width for c in ws.column_dimensions.values()), 48)
                    self.assertFalse(any(c.data_type == "f" for row in ws for c in row))
                summary = {row[0]: row[1:] for row in wb.active.values}
                self.assertEqual(summary["Symbol"][0], symbol)
                self.assertGreater(summary["EOD close (₹)"][0], 0)
                self.assertGreater(summary["Target price"][4], 0)
                self.assertGreater(summary["P/B"][1], 0)
                self.assertIsInstance(wb["Annual P&L"]["B2"].value, (int, float))
                self.assertGreater(wb["XBRL Shareholding"].max_row, 5)
                if symbol == "HDFCBANK":
                    bear, base, bull = (summary[k][0] for k in ("Bear", "Base", "Bull"))
                    self.assertLess(bear, base)
                    self.assertLess(base, bull)
                    self.assertIn("Not available", wb["Cash Flow"]["A2"].value)
                if symbol == "CENTUM":
                    self.assertTrue(wb["Broker Reports"]["B2"].value)

    def test_fixture_values_and_report_window(self):
        titles = [prefix + "test" for prefix in ("=", "+", "-", "@", "\t", "\r")]
        today = datetime.now(live_market.IST).date()
        reports = [{"title": title, "date": (today - timedelta(days=i)).isoformat(), "publisher": str(i)}
                   for i, title in enumerate(titles + ["expired"], 95)]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            registry = [["AAA", "=Alpha", "Sector", "Type", True], ["BAD\r\n", "Bad", "", "", False]]
            (root / "registry.json").write_text(json.dumps(registry))
            (root / "research").mkdir()
            path = root / "research/AAA.json"
            path.write_text(json.dumps({"sections": [{"name": "Annual", "markdown":
                            "|Metric|FY25|FY26|\n|---|---|---|\n|Loss|-1,234|-12.5|\n|Margin|-5%|+6%|"}]}))
            (root / "live_market.json").write_text(json.dumps({"companies": {"AAA": {"reports": reports}}}))
            wb = load_workbook(BytesIO(excel_export.build_workbook_bytes("aaa", root)))
            self.assertEqual(wb.active["B3"].value, "'=Alpha")
            self.assertEqual(list(wb["Annual P&L"].values)[1:], [("Loss", -1234, -12.5), ("Margin", -0.05, 0.06)])
            # XML readers may normalize carriage returns to line feeds.
            actual = [c.value.replace("\r", "\n") for c in wb["Broker Reports"]["F"][1:]]
            self.assertEqual(actual, ["'" + s.replace("\r", "\n") for s in titles])
            with self.assertRaises(KeyError):
                excel_export.build_workbook_bytes("TCS", root)
            with self.assertRaises(KeyError):
                excel_export.build_workbook_bytes("BAD\r\n", root)
            path.write_text("invalid json")
            with self.assertRaises(ValueError):
                excel_export.build_workbook_bytes("AAA", root)


class ExportHTTPTests(unittest.TestCase):
    path = "/api/v1/companies/m%26m/export.xlsx"

    def start(self, **kwargs):
        self.server = make_server(0, **kwargs)
        thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def request(self, path=None, method="GET", headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=10)
        try:
            conn.request(method, path or self.path, headers=headers or {})
            response = conn.getresponse()
            return response.status, dict(response.getheaders()), response.read()
        finally:
            conn.close()

    def workbook(self, result):
        status, headers, raw = result
        self.assertEqual(status, 200)
        self.assertEqual(headers["Content-Type"], "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        self.assertEqual(headers["Content-Disposition"], 'attachment; filename="M&M-artha.xlsx"')
        self.assertEqual(int(headers["Content-Length"]), len(raw))
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.assertEqual(headers["X-Content-Type-Options"], "nosniff")
        self.assertEqual(load_workbook(BytesIO(raw)).sheetnames, SHEETS)
        return headers

    def test_local_export(self):
        self.start()
        status, _, body = self.request("/api/v1/companies/UNKNOWN/export.xlsx")
        self.assertEqual((status, json.loads(body)["error"]["code"]), (404, "unknown_company"))
        self.assertEqual(self.request(self.path + "?extra=1")[0], 400)
        self.assertEqual(self.request(headers={"Origin": "https://foreign.example"})[0], 403)
        self.assertNotIn("X-RateLimit-Limit", self.workbook(self.request()))

    @patch.dict("os.environ", {"ARTHA_API_KEY": ""}, clear=True)
    def test_no_store(self):
        self.start(handler=ProtectedHandler)
        status, _, body = self.request()
        self.assertEqual(status, 401)
        self.assertEqual(json.loads(body), {"error": {"code": "unauthorized", "message":
                         "Sign in to your free Artha account or pass a Bearer API key to download Excel workbooks."}})
        self.assertEqual(self.request("/api/v1/health")[0], 503)
        with patch.dict("os.environ", {"ARTHA_API_KEY": "configured"}):
            headers = self.workbook(self.request(headers={"Authorization": "Bearer configured"}))
            self.assertEqual(headers["X-RateLimit-Limit"], "500")

    @patch.dict("os.environ", {**STORE, "ARTHA_API_KEY": ""})
    def test_protected_export(self):
        self.start(handler=ProtectedHandler)
        store = FakeRedis()
        with patch("site_services.redis", store):
            store.data["user:me"] = json.dumps({"name": "Member"})
            cookie = {"Cookie": "__Host-artha-session=" + site_services.start_session("me")}
            key, _ = api_keys.create_key("me")
            bearer = {"Authorization": "Bearer " + key}
            self.assertEqual(self.request(headers={**cookie, "Authorization": "Bearer artha_invalid"})[0], 401)
            self.assertEqual(self.request("/api/v1/health", headers=cookie)[0], 401)
            headers = self.workbook(self.request(headers={**cookie, **bearer}))
            self.assertEqual(headers["Access-Control-Allow-Origin"], "*")
            self.assertEqual(headers["X-RateLimit-Remaining"], "499")
            headers = self.workbook(self.request(self.path + "?path=companies/m%26m/export.xlsx", headers=cookie))
            self.assertEqual(headers["X-RateLimit-Limit"], "25")
            self.assertEqual(headers["X-RateLimit-Remaining"], "24")
            day, _ = api_keys._utc_day_ttl()
            store.data[f"rl:export:me:{day}"] = 24
            status, headers, body = self.request(method="HEAD", headers=cookie)
            self.assertEqual((status, body), (200, b""))
            self.assertGreater(int(headers["Content-Length"]), 0)
            self.assertEqual(headers["X-RateLimit-Remaining"], "0")
            status, headers, body = self.request(headers=cookie)
            self.assertEqual((status, json.loads(body)["error"]["code"]), (429, "rate_limit_exceeded"))
            self.assertEqual(headers["X-RateLimit-Remaining"], "0")
            store.data[f"rl:api:{site_services.digest(key)}:{day}"] = 500
            self.assertEqual(self.request(headers=bearer)[0], 429)
            with patch.dict("os.environ", {"ARTHA_API_KEY": "configured"}):
                store.data[f"rl:api:{site_services.digest('configured')}:{day}"] = 500
                self.assertEqual(self.request(headers={"Authorization": "Bearer configured"})[0], 429)


if __name__ == "__main__":
    unittest.main()
