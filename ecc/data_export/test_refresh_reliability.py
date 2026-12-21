"""Offline regression tests for snapshot refreshes and watchlist delivery."""

import json
import os
import re
import sys
import unittest
from datetime import date, datetime
from pathlib import Path
from unittest.mock import Mock, patch

from ecc.data_export import refresh_all_data as refresh
import alerts_engine
import live_market

with patch.dict(sys.modules, site_services=Mock(), site_pages=Mock()):
    import send_daily_alerts as digest


WORKFLOWS = Path(__file__).resolve().parents[2] / ".github" / "workflows"


class RefreshReliabilityTests(unittest.TestCase):
    def test_workflow_setup_and_concurrency(self):
        for name in ("refresh-reports", "eod-prices", "update-ipos"):
            with self.subTest(workflow=name):
                workflow = (WORKFLOWS / f"{name}.yml").read_text(encoding="utf-8")
                self.assertRegex(workflow, r"(?m)^concurrency:\n  group: artha-data-snapshots\n  cancel-in-progress: false$")
                jobs = re.split(r"(?m)^  [\w-]+:$", workflow.partition("\njobs:\n")[2])[1:]
                self.assertTrue(jobs)
                for job in jobs:
                    steps = job.partition("\n    steps:\n")[2].splitlines()
                    self.assertIn("      - uses: actions/setup-python@v5", steps)

    def test_report_branch_guard(self):
        workflow = (WORKFLOWS / "refresh-reports.yml").read_text(encoding="utf-8")
        guard = re.search(
            r'(?m)^          case "\$GITHUB_REF" in\n'
            r'            ([\w/|-]+)\) ;;\n'
            r'            \*\)\n              echo [^\n]+\n'
            r'              exit 1\n              ;;\n          esac$',
            workflow,
        )
        self.assertIsNotNone(guard)
        allowed = guard.group(1).split("|")
        self.assertCountEqual(allowed, ["refs/heads/main", "refs/heads/worktree/bank-research-views"])
        for ref in ("refs/heads/main-fix", "refs/heads/feature", "refs/tags/main", "refs/pull/1/merge", ""):
            self.assertNotIn(ref, allowed)

    def test_empty_and_identical_reports_preserve_snapshot(self):
        report = {"date": datetime.now(refresh.IST).date().isoformat(), "target": 100, "thesis": ""}
        previous = {"updatedAt": "2025-05-16", "companies": {"TEST": {"reports": [report]}}}
        with (
            patch.object(sys, "argv", ["refresh_all_data.py", "--reports-only"]),
            patch.object(refresh, "DATA") as data,
            patch.object(refresh, "_ref_price", return_value=None),
            patch.object(live_market, "SNAPSHOT_PATH") as snapshot,
            patch.object(live_market, "fetch_trendlyne_recent_reports", return_value={}),
            patch.object(live_market, "fetch_broker_reports") as rss,
            patch.object(refresh, "_atomic_json") as write,
        ):
            (data / "registry.json").read_text.return_value = '[["TEST","Test","","",true]]'
            snapshot.stat.return_value.st_size = 100
            # An empty fetch must not publish cleanup of an expired report.
            expired = {**report, "date": "2020-01-01"}
            snapshot.read_text.return_value = json.dumps({**previous, "companies": {"TEST": {"reports": [expired]}}})
            rss.return_value = []
            self.assertEqual(refresh.main(), 0)
            write.assert_not_called()

            snapshot.read_text.return_value = json.dumps(previous)
            rss.return_value = [report]
            self.assertEqual(refresh.main(), 0)
            write.assert_not_called()

            rss.return_value = [{**report, "target": 120}]
            self.assertEqual(refresh.main(), 0)
            write.assert_called_once()
            self.assertNotEqual(write.call_args.args[1]["updatedAt"], previous["updatedAt"])

    def test_price_freshness_is_independent_of_filings(self):
        today = date(2026, 12, 21)
        row = {"price": 100, "arthaUpside": 25}
        rules = [{"symbol": "SUVENPHAR", "type": kind, "threshold": threshold} for kind, threshold in (
            ("price_below", 110), ("price_above", 90), ("fair_value_upside", 20), ("material_filing", None),
        )]
        with (
            patch.object(alerts_engine, "_registry_map", return_value={"SUVENPHAR": ("Suven",)}),
            patch.object(alerts_engine, "_screener_map", return_value={"SUVENPHAR": row}),
            patch.object(alerts_engine, "_latest_filing", return_value={"date": today.isoformat()}),
        ):
            for price_date in (None, "invalid", "2025-05-16", "2026-12-13", "2026-12-22"):
                row["priceDate"] = price_date
                *prices, filing = alerts_engine.evaluate_alerts(rules, today=today)
                self.assertTrue(filing["triggered"])
                self.assertEqual(len(prices), 3)
                for item in prices:
                    self.assertFalse(item["triggered"])
                    self.assertTrue(item["stale"])
                    self.assertIn("Stale", item["summary"])

            row["priceDate"] = "2026-12-14"
            fresh = alerts_engine.evaluate_alerts(rules, today=today)
            by_type = {item["type"]: item for item in fresh}
            for active in ("price_below", "price_above", "material_filing"):
                self.assertTrue(by_type[active]["triggered"] and not by_type[active]["stale"], active)
            self.assertFalse(by_type["fair_value_upside"]["triggered"])
            self.assertIn("retired", by_type["fair_value_upside"]["summary"].lower())
            self.assertTrue(alerts_engine.evaluate_alerts(rules, today=today, price_max_age_days=6)[0]["stale"])

    @patch.dict(os.environ, ARTHA_SEND_ALERTS="1")
    def test_digest_failure_is_nonzero_and_next_recipient_still_gets_mail(self):
        with (
            patch.object(digest, "accounts") as accounts,
            patch.object(alerts_engine, "evaluate_alerts", return_value=[{"triggered": True}]),
            patch.object(alerts_engine, "format_digest_email", return_value=("Subject", "Body")),
        ):
            accounts.redis.return_value = [["first", "second"]]
            accounts.get_user.return_value = {"verified": True, "email": "test@example.com"}
            accounts.get_alerts.return_value = {"emailDigest": True}
            accounts.send_mail.side_effect = [OSError("offline"), None]
            self.assertNotEqual(digest.main(), 0)
            self.assertEqual(accounts.send_mail.call_count, 2)
            accounts.set_alerts.assert_called_once()
            self.assertEqual(accounts.set_alerts.call_args.args[0], "second")

    def test_digest_skips_disabled_or_unconfigured_delivery(self):
        with patch.object(digest, "accounts") as accounts:
            with patch.dict(os.environ, ARTHA_SEND_ALERTS="0"):
                self.assertEqual(digest.main(), 0)
            accounts.email_ready.return_value = False
            self.assertEqual(digest.main(), 0)
            accounts.redis.assert_not_called()
