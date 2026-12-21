"""M2 checks against rendered pages, exports, alerts and authenticated handlers."""
import json
import os
import re
import unittest
from datetime import date
from io import BytesIO
from unittest.mock import patch
from urllib.robotparser import RobotFileParser

from openpyxl import load_workbook

from ecc.api.test_public_research import request
from ecc.api.test_site import FakeRedis, STORE
from api.index import handler as PrivateAPI
from api.pages import handler as Pages
from api.site import handler as SiteAPI
from site_pages import site_url
import alerts_engine
import api_keys
import excel_export
import site_services


BANNED = re.compile(r"Artha Fair Value|Price target|key investment merits|Undervalued by Artha", re.I)
LEGACY = {"id": "old", "symbol": "INFY", "type": "fair_value_upside", "threshold": 10}


class OutputTests(unittest.TestCase):
    def test_public_pages_and_disclosure(self):
        for path, expected in (
            ("/companies/INFY", 'data-server-rendered="true"'),
            ("/companies/INFY/business", "summaries of exchange filings"),
            ("/screener", "ROE, ROCE, P/E, P/B, debt and cash conversion"),
        ):
            with self.subTest(path=path):
                status, headers, body = request(path, handler_class=Pages)
                self.assertEqual(status, 200)
                self.assertNotIn("X-Robots-Tag", headers)
                html = body.decode()
                self.assertNotIn('name="robots" content="noindex', html)
                self.assertIn(expected, html)
                self.assertIn("not a SEBI-registered Research Analyst or Investment Adviser", html)
                self.assertIn("educational DIY calculators", html)
                self.assertIn("do not give investment advice or set targets for share prices", html)
                self.assertNotRegex(html, BANNED)

    def test_workbook_outputs(self):
        book = load_workbook(BytesIO(excel_export.build_workbook_bytes("INFY")))
        rows = list(book["Summary & Valuation"].values)
        self.assertIn(("Scenario Model Output", "Illustrative Value (₹/share)", "Output vs. CMP (%)",
                       "Method / Inputs"), [row[:4] for row in rows])
        self.assertIn("Illustrative only. No investment advice or target prices.", [row[1] for row in rows])
        for sheet in book:
            for row in sheet.values:
                self.assertNotRegex(str(row), BANNED, sheet.title)

    def test_threshold_validation_and_legacy_retirement(self):
        with self.assertRaisesRegex(ValueError, "Unsupported alert type"):
            alerts_engine.validate_rule(LEGACY)
        with self.assertRaisesRegex(ValueError, "Alert threshold price must be") as error:
            alerts_engine.validate_rule({"symbol": "INFY", "type": "price_above", "threshold": -1})
        self.assertNotRegex(str(error.exception), BANNED)
        today = date(2026, 12, 21)
        row = {"price": 100, "priceDate": today.isoformat(), "arthaFv": 150, "arthaUpside": 50}
        rules = [alerts_engine.validate_rule({"symbol": "INFY", "type": kind, "threshold": 100})
                 for kind in ("price_above", "price_below")]
        with patch.object(alerts_engine, "_screener_map", return_value={"INFY": row}):
            results = alerts_engine.evaluate_alerts([LEGACY, *rules], today=today)
            self.assertEqual(results[0]["summary"], "Legacy model-threshold rule (retired)")
            self.assertEqual([r["triggered"] for r in results], [False, True, True])
            self.assertNotRegex(str(results), BANNED)
            digest = alerts_engine.format_digest_email("Member", results[1:], site_url())
            self.assertNotRegex(str(digest), BANNED)
            row["priceDate"] = "2026-12-13"
            stale = alerts_engine.evaluate_alerts([LEGACY, *rules], today=today)
            self.assertTrue(all(r["stale"] and not r["triggered"] for r in stale))

    def test_crawler_preferences(self):
        status, headers, body = request("/robots.txt", handler_class=Pages)
        self.assertEqual(status, 200)
        self.assertEqual(headers["Content-Type"], "text/plain; charset=utf-8")
        robots = RobotFileParser()
        robots.parse(body.decode().splitlines())
        self.assertEqual(robots.site_maps(), [site_url() + "/sitemap.xml"])
        self.assertIn("Allow: /", body.decode().splitlines())
        for agent in ("Googlebot", "bingbot", "ExampleSearch"):
            self.assertTrue(robots.can_fetch(agent, "/companies/INFY"), agent)
            self.assertFalse(robots.can_fetch(agent, "/api/v1/companies"), agent)
            self.assertFalse(robots.can_fetch(agent, "/account"), agent)
        for agent in ("GPTBot", "CCBot", "ClaudeBot", "Google-Extended", "Bytespider", "Amazonbot"):
            self.assertFalse(robots.can_fetch(agent, "/"), agent)
            self.assertFalse(robots.can_fetch(agent, "/screener"), agent)
        status, headers, _ = request("/account", handler_class=Pages)
        self.assertEqual(status, 200)
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.assertEqual(headers["X-Robots-Tag"], "noindex")


class AccessTests(unittest.TestCase):
    def setUp(self):
        store = FakeRedis()
        self.enterContext(patch.dict(os.environ, {**STORE, "ARTHA_API_KEY": ""}))
        self.enterContext(patch.object(site_services, "redis", store))
        self.cookies = {}
        for uid in ("alice", "bob"):
            store.data["user:" + uid] = json.dumps({"name": uid})
            self.cookies[uid] = "__Host-artha-session=" + site_services.start_session(uid)

    def post(self, uid, route, data):
        body = json.dumps(data).encode()
        headers = {"Cookie": self.cookies[uid] + "; __Host-artha-csrf=test", "X-CSRF-Token": "test",
                   "Content-Type": "application/json", "Content-Length": str(len(body)), "Origin": site_url()}
        return request("/api/site/" + route, "POST", SiteAPI, headers, body)

    def test_saved_rule_is_readable_and_deletable_only_by_owner(self):
        site_services.set_alerts("alice", {"rules": [LEGACY]})
        for uid, rules in (("bob", []), ("alice", [LEGACY])):
            status, headers, body = request("/api/site/alerts?uid=alice", handler_class=SiteAPI,
                                            headers={"Cookie": self.cookies[uid]})
            self.assertEqual(status, 200)
            self.assertEqual(headers["Cache-Control"], "no-store")
            self.assertEqual(headers["X-Robots-Tag"], "noindex")
            self.assertEqual(json.loads(body)["rules"], rules)
            self.assertEqual(len(json.loads(body)["evaluated"]), len(rules))
            self.assertEqual(self.post(uid, "alerts", {"action": "delete", "id": "old"})[0], 200)
        self.assertEqual(site_services.get_alerts("alice")["rules"], [])
        self.assertEqual(self.post("alice", "alerts", {"action": "add", "rule": LEGACY})[0], 400)

    def test_key_ownership_and_revocation(self):
        key, record = api_keys.create_key("alice")
        bearer = {"Authorization": "Bearer " + key}
        revoke = {"action": "revoke", "id": record["id"]}
        self.assertEqual(self.post("bob", "api-keys", revoke)[0], 404)
        status, _, body = request("/api/site/api-keys?uid=alice", handler_class=SiteAPI,
                                  headers={"Cookie": self.cookies["bob"]})
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["keys"], [])
        status, headers, _ = request("/api/v1/companies/INFY", handler_class=PrivateAPI, headers=bearer)
        self.assertEqual(status, 200)
        self.assertEqual(headers["X-Robots-Tag"], "noindex")
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.assertEqual(request("/api/v1/admin/feedback", handler_class=PrivateAPI, headers=bearer)[0], 403)
        self.assertEqual(self.post("alice", "api-keys", revoke)[0], 200)
        for path in ("/api/v1/companies/INFY", "/api/v1/companies/INFY/export.xlsx"):
            status, headers, body = request(path, handler_class=PrivateAPI,
                                            headers={**bearer, "Cookie": self.cookies["bob"]})
            self.assertEqual(status, 401)
            self.assertEqual(json.loads(body)["error"]["code"], "unauthorized")
            self.assertEqual(headers["Cache-Control"], "no-store")
            self.assertEqual(headers["X-Robots-Tag"], "noindex")

    def test_invalid_and_ended_sessions(self):
        cookie = self.cookies["alice"]
        site_services.end_session("alice", cookie.split("=", 1)[1])
        for token in (cookie, "__Host-artha-session=invalid"):
            for path, handler in (("/api/site/api-keys", SiteAPI), ("/api/site/watchlist", SiteAPI),
                                  ("/api/v1/companies/INFY/export.xlsx", PrivateAPI)):
                with self.subTest(path=path):
                    status, headers, _ = request(path, handler_class=handler, headers={"Cookie": token})
                    self.assertEqual(status, 401)
                    self.assertEqual(headers["Cache-Control"], "no-store")
                    self.assertEqual(headers["X-Robots-Tag"], "noindex")
