"""Unit tests for EOD multi-day backfill, warm fast-mode cache, and update_eod_prices catch-up."""

from __future__ import annotations

import csv
import io
import json
import os
import sys
import tempfile
import unittest
import urllib.error
import zipfile
from datetime import date, datetime, timezone
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "ecc" / "web"))
sys.path.insert(0, str(ROOT / "ecc" / "data_export"))

import live_eod  # noqa: E402
import research_data  # noqa: E402
import update_eod_prices  # noqa: E402


def _ts(d: date) -> int:
    return int(datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp())


def _bhav_zip(rows: list[tuple[str, float, float, float, float, int]]) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["TckrSymb", "SctySrs", "OpnPric", "HghPric", "LwPric", "ClsPric", "TtlTradgVol", "PrvsClsgPric"])
    for sym, o, h, low, c, vol in rows:
        w.writerow([sym, "EQ", o, h, low, c, vol, o])
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as zf:
        zf.writestr("bhav.csv", buf.getvalue())
    return out.getvalue()


def _yahoo_payload(entries: list[tuple[date, float, float, float, float, int]]) -> bytes:
    stamps = [int(datetime(d.year, d.month, d.day, 10, 0, tzinfo=timezone.utc).timestamp()) for d, *_ in entries]
    return json.dumps({
        "chart": {
            "result": [{
                "timestamp": stamps,
                "indicators": {
                    "quote": [{
                        "open": [x[1] for x in entries],
                        "high": [x[2] for x in entries],
                        "low": [x[3] for x in entries],
                        "close": [x[4] for x in entries],
                        "volume": [x[5] for x in entries],
                    }]
                },
            }]
        }
    }).encode("utf-8")


class _FakeResp:
    def __init__(self, data: bytes):
        self._data = data

    def read(self) -> bytes:
        return self._data

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class EodFreshnessTests(unittest.TestCase):
    def setUp(self):
        live_eod._CACHE.update({"trade_date": None, "rows": None, "fetched_at": 0.0, "fail_until": 0.0})
        live_eod._BHAV_CACHE.clear()
        live_eod._YAHOO_CACHE.clear()

    def test_latest_market_date_ist_cutoff(self):
        # 2026-12-03 10:14 UTC = 15:44 IST (before close cutoff -> Dec 02)
        self.assertEqual(live_eod.latest_market_date(datetime(2026, 12, 3, 10, 14, tzinfo=timezone.utc)), date(2026, 12, 2))
        # 2026-12-03 10:15 UTC = 15:45 IST (after close cutoff -> Dec 03)
        self.assertEqual(live_eod.latest_market_date(datetime(2026, 12, 3, 10, 15, tzinfo=timezone.utc)), date(2026, 12, 3))
        # Monday before 15:45 IST -> Friday
        self.assertEqual(live_eod.latest_market_date(datetime(2026, 11, 30, 9, 0, tzinfo=timezone.utc)), date(2026, 11, 27))
        # Sunday -> Friday
        self.assertEqual(live_eod.latest_market_date(datetime(2026, 11, 29, 12, 0, tzinfo=timezone.utc)), date(2026, 11, 27))

    def test_multiday_backfill_bhavcopy_and_yahoo_fallback_zero_gaps(self):
        # Static JSON ends Friday 2026-11-27; target is Thursday 2026-12-03.
        # NSE has 11-30, 12-01, 12-02, while 12-03 is not yet published (404) -> Yahoo fills 12-03.
        base_bars = [[_ts(date(2026, 11, 27)), 100.0, 102.0, 99.0, 101.0, 1000]]

        def fake_open(req, timeout=4):
            url = req.full_url if hasattr(req, "full_url") else str(req)
            if "20261203" in url:
                raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)
            if "20261202" in url:
                return _FakeResp(_bhav_zip([("SUNPHARMA", 104.0, 106.0, 103.0, 105.0, 2200)]))
            if "20261201" in url:
                return _FakeResp(_bhav_zip([("SUNPHARMA", 102.0, 105.0, 101.0, 104.0, 2100)]))
            if "20261130" in url:
                return _FakeResp(_bhav_zip([("SUNPHARMA", 101.0, 103.0, 100.5, 102.5, 2000)]))
            if "finance.yahoo.com" in url:
                return _FakeResp(_yahoo_payload([
                    (date(2026, 11, 30), 101.0, 103.0, 100.0, 102.0, 1900),
                    (date(2026, 12, 1), 102.0, 105.0, 101.0, 104.0, 2100),
                    (date(2026, 12, 2), 104.0, 106.0, 103.0, 105.0, 2200),
                    (date(2026, 12, 3), 105.0, 108.0, 104.5, 107.5, 2500),
                ]))
            raise AssertionError(f"Unexpected URL: {url}")

        with patch.dict(os.environ, {}, clear=False), \
             patch("live_eod.latest_market_date", return_value=date(2026, 12, 3)), \
             patch("urllib.request.urlopen", side_effect=fake_open):
            os.environ.pop("ARTHA_DISABLE_LIVE_EOD", None)
            merged = live_eod.merge_live_bars("SUNPHARMA", base_bars)

            dates = [datetime.fromtimestamp(b[0], timezone.utc).date() for b in merged]
            self.assertEqual(dates, [
                date(2026, 11, 27),
                date(2026, 11, 30),
                date(2026, 12, 1),
                date(2026, 12, 2),
                date(2026, 12, 3),
            ])
            # Bhavcopy wins over Yahoo for 11-30 (close 102.5 vs 102.0) and Yahoo fills 12-03 (107.5)
            self.assertEqual(merged[1][4], 102.5)
            self.assertEqual(merged[-1][4], 107.5)

            # Warm fast mode must include the cached 12-03 bar with ZERO network calls
            with patch("urllib.request.urlopen", side_effect=AssertionError("network must not be called in warm fast mode")):
                fast_bars = live_eod.merge_cached_bars("SUNPHARMA", base_bars)
                self.assertEqual(fast_bars, merged)

    def test_update_eod_prices_catchup_and_yahoo_fallback(self):
        with tempfile.TemporaryDirectory() as tmp:
            pdir = Path(tmp)
            (pdir / "_failed.json").write_text("[]", encoding="utf-8")
            (pdir / "OLDSTOCK.json").write_text(json.dumps([[_ts(date(2025, 1, 1)), 10, 11, 9, 10, 100]]), encoding="utf-8")
            (pdir / "SUNPHARMA.json").write_text(json.dumps([[_ts(date(2026, 11, 27)), 100, 102, 99, 101, 1000]]), encoding="utf-8")

            # Active stocks end 2026-11-27 -> catchup_dates returns Nov 30 .. Dec 03
            dates = update_eod_prices.catchup_dates(pdir, date(2026, 12, 3))
            self.assertEqual(dates, [date(2026, 11, 30), date(2026, 12, 1), date(2026, 12, 2), date(2026, 12, 3)])

            def fake_bhav(d):
                if d == date(2026, 12, 3):
                    raise urllib.error.HTTPError("https://nse", 404, "Not Found", {}, None)
                return {"SUNPHARMA": (101.0, 103.0, 100.0, 102.0, 1500, 101.0)}

            def fake_yahoo(sym, target):
                if sym == "SUNPHARMA":
                    return {date(2026, 12, 3): (105.0, 108.0, 104.0, 107.0, 2000)}
                return {}

            with patch.object(sys, "argv", ["update_eod_prices.py", "--prices-dir", str(pdir)]), \
                 patch("update_eod_prices.to_trade_date", return_value=date(2026, 12, 3)), \
                 patch("update_eod_prices.nse.bhav_all", side_effect=fake_bhav), \
                 patch("update_eod_prices._fetch_yahoo_bars", side_effect=fake_yahoo):
                rc = update_eod_prices.main()
            self.assertEqual(rc, 0)
            bars = json.loads((pdir / "SUNPHARMA.json").read_text(encoding="utf-8"))
            self.assertEqual([datetime.fromtimestamp(b[0], timezone.utc).date() for b in bars], [
                date(2026, 11, 27), date(2026, 11, 30), date(2026, 12, 1), date(2026, 12, 2), date(2026, 12, 3),
            ])
            self.assertEqual(bars[-1][4], 107.0)

    def test_company_price_date_and_workflow_wiring(self):
        with patch.dict(os.environ, {"ARTHA_DISABLE_LIVE_EOD": "1", "ARTHA_DISABLE_LIVE_MARKET": "1"}):
            c_fast = research_data.company("SUNPHARMA", live=False)
            self.assertIn("priceDate", c_fast)
            self.assertIn("asOfDate", c_fast)
            self.assertEqual(c_fast["priceDate"], datetime.fromtimestamp(c_fast["bars"][-1][0], timezone.utc).date().isoformat())

        wf = (ROOT / ".github" / "workflows" / "eod-prices.yml").read_text(encoding="utf-8")
        self.assertIn("build_screener_index.mjs", wf)
        self.assertIn("build_signal_feed.py", wf)
        self.assertIn("screener.json", wf)
        self.assertIn("signal_feed.json", wf)
        self.assertIn("VERCEL_DEPLOY_HOOK_URL", wf)


if __name__ == "__main__":
    unittest.main()
