"""Unit and data integrity tests for Nifty Total Market 750 universe expansion."""

import csv
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "ecc" / "web" / "data"
sys.path.insert(0, str(Path(__file__).resolve().parent))

import expand_nifty_total_market as exp  # noqa: E402


class ExpandNiftyTotalMarketTests(unittest.TestCase):
    def test_registry_json_csv_parity_and_subtypes(self):
        reg_json = json.loads((DATA / "registry.json").read_text(encoding="utf-8"))
        subtypes = set(json.loads((DATA / "subtypes.json").read_text(encoding="utf-8")).keys())
        with (ROOT / "companies" / "registry.csv").open(encoding="utf-8", newline="") as fh:
            reg_csv = list(csv.DictReader(fh))

        json_syms = [r[0] for r in reg_json]
        csv_syms = [r["ticker"].removesuffix(".NS") for r in reg_csv]

        self.assertGreaterEqual(len(json_syms), 750)
        self.assertEqual(len(json_syms), len(set(json_syms)))
        self.assertEqual(set(json_syms), set(csv_syms))
        self.assertEqual(len(json_syms), len(csv_syms))
        self.assertGreaterEqual(sum(1 for r in reg_json if r[4]), 300)
        self.assertTrue(all(r[3] in subtypes for r in reg_json))
        self.assertTrue(all(not r[0].startswith("DUMMY") for r in reg_json))
        for sym in ("AXISCADES", "AARTIPHARM", "SUNPHARMA", "HDFCBANK"):
            self.assertIn(sym, json_syms)
            self.assertTrue((DATA / "prices" / f"{sym}.json").exists(), f"Missing prices JSON for {sym}")

    def test_infer_subtype_and_sanitize_ohlc(self):
        subtypes = set(json.loads((DATA / "subtypes.json").read_text(encoding="utf-8")).keys())
        self.assertEqual(exp.infer_subtype("Financial Services", "CSB Bank Ltd.", subtypes), "PRIVATE_BANK")
        self.assertEqual(exp.infer_subtype("Forest Materials", "JK Paper Ltd.", subtypes), "FOREST_MATERIALS")
        self.assertEqual(exp.infer_subtype("Consumer Services", "Chalet Hotels Ltd.", subtypes), "HOTELS")
        self.assertEqual(exp.infer_subtype("Healthcare", "Yatharth Hospital Ltd.", subtypes), "HOSPITALS")

        bars = exp.sanitize_ohlc_bars(
            [1733184000, 1733270400],
            {
                "open": [100.0, None],
                "high": [99.0, 50.0],
                "low": [105.0, 40.0],
                "close": [102.0, 45.0],
                "volume": [1234.0, 0],
            },
        )
        self.assertEqual(len(bars), 1)
        ts, o, h, low, c, vol = bars[0]
        self.assertEqual((o, h, low, c, vol), (100.0, 105.0, 99.0, 102.0, 1234))


if __name__ == "__main__":
    unittest.main()
