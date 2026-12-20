"""Unit tests for 5Y valuation bands and quarterly shareholding helpers."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import valuation_bands as vb


def _ts(year: int, month: int, day: int = 15) -> int:
    return int(datetime(year, month, day, tzinfo=timezone.utc).timestamp())


class ValuationBandsTests(unittest.TestCase):
    def setUp(self):
        vb._CACHE.clear()

    def test_operating_company_builds_pe_pb_and_ev_ebitda_bands(self):
        hist = {"SUNPHARMA": [[f"2022-{m:02d}", 900 + m * 20] for m in range(1, 13)] + [[f"2023-{m:02d}", 1100 + m * 25] for m in range(1, 13)]}
        annual = {
            "2022-03": {"Sales": "38000", "Operating Profit": "10000", "Net Profit": "7200", "EPS in Rs": "30", "Equity Capital": "240", "Reserves": "47760", "Borrowings (excl. lease liabilities)": "1200"},
            "2023-03": {"Sales": "44000", "Operating Profit": "12000", "Net Profit": "9600", "EPS in Rs": "40", "Equity Capital": "240", "Reserves": "59760", "Borrowings (excl. lease liabilities)": "1000"},
        }
        bars = [[_ts(2023, 12, 29), 1400, 1420, 1390, 1400, 100000]]
        lf = {"trailingEps": 40.0, "bookValue": 250.0, "ebitdaCr": 12000.0, "marketCapCr": 336000.0, "totalDebtCr": 1000.0, "totalCashCr": 10000.0}
        with patch.object(vb, "_load_cached_json", side_effect=lambda name: hist if name == "valuation_history.json" else {}):
            res = vb.build_valuation_bands("SUNPHARMA", annual, {}, bars, "GENERICS_FORMULATIONS", lf)

        self.assertIsNotNone(res)
        self.assertFalse(res["skipEvEbitda"])
        self.assertEqual(res["available"], ["pe", "pb", "ev_ebitda"])
        for key in ("pe", "pb", "ev_ebitda"):
            m = res["metrics"][key]
            for fld in ("series", "current", "median", "mean", "std", "plus1sd", "minus1sd", "min", "max", "percentile", "zone"):
                self.assertIn(fld, m)
            self.assertGreaterEqual(m["plus1sd"], m["mean"])
            self.assertLessEqual(m["minus1sd"], m["mean"])
            self.assertTrue(0 <= m["percentile"] <= 100)
        self.assertAlmostEqual(res["metrics"]["pe"]["current"], 35.0, places=2)
        self.assertAlmostEqual(res["metrics"]["pb"]["current"], 5.6, places=2)

    def test_banks_and_financials_skip_ev_ebitda(self):
        hist = {"HDFCBANK": [[f"2024-{m:02d}", 750 + m * 10] for m in range(1, 13)]}
        annual = {
            "2024-03": {"Net interest income": "108000", "Profit after tax": "60812", "EPS (Rs, bonus-adjusted)": "40.0", "Book value per share (Rs)": "280.0"},
            "2025-03": {"Net interest income": "120000", "Profit after tax": "67347", "EPS (Rs, bonus-adjusted)": "44.0", "Book value per share (Rs)": "320.0"},
        }
        bars = [[_ts(2024, 12, 30), 860, 875, 855, 870, 500000]]
        with patch.object(vb, "_load_cached_json", side_effect=lambda name: hist if name == "valuation_history.json" else {}):
            res = vb.build_valuation_bands("HDFCBANK", annual, {}, bars, "Banks", {})
        self.assertIsNotNone(res)
        self.assertTrue(res["skipEvEbitda"])
        self.assertNotIn("ev_ebitda", res["metrics"])
        self.assertEqual(res["available"], ["pb", "pe"])

    def test_split_bonus_jump_normalizes_historical_eps(self):
        hist = {"SPLITCO": [[f"2025-{m:02d}", 900 + m * 10] for m in range(1, 13)]}
        # Simulate a 1:10 split/bonus in FY26 where PAT grew slightly but EPS fell ~10x.
        annual = {
            "2025-03": {"Operating Profit": "20000", "Net Profit": "16000", "EPS in Rs": "260.0", "Total equity": "96000"},
            "2026-03": {"Operating Profit": "22000", "Net Profit": "18000", "EPS in Rs": "30.0", "Total equity": "114000"},
        }
        bars = [[_ts(2025, 12, 30), 1010, 1030, 1005, 1020, 100000]]
        with patch.object(vb, "_load_cached_json", side_effect=lambda name: hist if name == "valuation_history.json" else {}):
            res = vb.build_valuation_bands("SPLITCO", annual, {}, bars, "NBFC_HFC", {"marketCapCr": 612000.0})
        self.assertIsNotNone(res)
        # Historical P/E in 2025 should be ~34x, NOT ~3.5x.
        self.assertGreater(res["metrics"]["pe"]["min"], 25.0)
        self.assertLess(res["metrics"]["pe"]["max"], 45.0)

    def test_fallback_to_bars_only_and_short_series_guard(self):
        annual = {"2025-03": {"Net Profit": "1000", "EPS in Rs": "20", "Total equity": "5000", "Operating Profit": "1500"}}
        bars = [[_ts(2025, m, 20), 400, 410, 390, 400 + m * 10, 1000] for m in range(1, 9)]
        with patch.object(vb, "_load_cached_json", return_value={}):
            res = vb.build_valuation_bands("TESTCO", annual, {}, bars, "IT", None)
            too_short = vb.build_valuation_bands("TESTCO", annual, {}, bars[:3], "IT", None)
        self.assertIsNotNone(res)
        self.assertIsNone(too_short)

    def test_get_shareholding_normalizes_and_computes_qoq_deltas(self):
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            (data_dir / "shareholding.json").write_text(json.dumps({
                "SUNPHARMA": {
                    "quarters": [
                        {"date": "2026-06", "label": "Jun 2026", "promoters": 54.48, "fiis": 14.54, "diis": 22.06, "govt": 0.11, "public": 8.81, "shareholders": 710246},
                        {"date": "2026-09", "label": "Sep 2026", "promoters": 52.68, "fiis": 14.36, "diis": 22.27, "govt": 0.0, "public": 10.70, "shareholders": 714266},
                    ]
                }
            }), encoding="utf-8")
            with patch.object(vb, "DATA", data_dir):
                vb._CACHE.clear()
                shp = vb.get_shareholding("sunpharma")
                missing = vb.get_shareholding("UNKNOWN")

        self.assertIsNotNone(shp)
        self.assertIsNone(missing)
        self.assertEqual(shp["latest"]["label"], "Sep 2026")
        self.assertIsNone(shp["latest"]["pledge"])
        self.assertEqual(shp["holders"], [])
        self.assertEqual(shp["holdersDate"], "Sep 2026")
        self.assertAlmostEqual(shp["deltas"]["promoters"], -1.80, places=2)
        self.assertAlmostEqual(shp["deltas"]["diis"], 0.21, places=2)
        self.assertIn("DIIs increased", shp["takeaway"])
        self.assertIn("Promoters trimmed", shp["takeaway"])

    def test_get_shareholding_normalizes_named_holders_and_pledge(self):
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            (data_dir / "shareholding.json").write_text(json.dumps({
                "JSWSTEEL": {
                    "quarters": [{"date": "2026-09", "label": "Sep 2026", "promoters": 44.3, "fiis": 26.23, "diis": 11.34, "govt": 0.51, "public": 17.49, "pledge": 12.25}],
                    "holdersDate": "Sep 2026",
                    "holders": [
                        {"name": "JFE STEEL", "group": "fii", "pct": 15.0},
                        {"name": "JSW TECHNO", "group": "promoter", "pct": 10.82, "pledge": 20.96},
                        {"name": "ZERO", "group": "public", "pct": 0},
                    ],
                }
            }), encoding="utf-8")
            with patch.object(vb, "DATA", data_dir):
                vb._CACHE.clear()
                shp = vb.get_shareholding("JSWSTEEL")
        self.assertEqual(len(shp["holders"]), 2)
        self.assertEqual(shp["holders"][1]["pledge"], 20.96)
        self.assertEqual(shp["holdersDate"], "Sep 2026")


if __name__ == "__main__":
    unittest.main()
