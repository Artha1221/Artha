"""Checks for the static exchange-sourced home-page benchmark charts."""

import json
import unittest
from datetime import date, datetime, timezone
from pathlib import Path


class IndexExportTest(unittest.TestCase):
    def test_six_weekly_series_are_complete_and_plausible(self):
        data = json.loads((Path(__file__).parents[1] / "web" / "data" / "indices.json").read_text(encoding="utf-8"))
        self.assertEqual(set(data["series"]), {"NIFTY50", "BANKNIFTY", "GIFTNIFTY", "SMALLCAP", "MIDCAP", "LARGECAP"})
        latest = date.fromisoformat(data["as_of"])
        for name, bars in data["series"].items():
            self.assertGreaterEqual(len(bars), 45, name)
            self.assertEqual([b[0] for b in bars], sorted({b[0] for b in bars}), name)
            self.assertTrue(all(len(b) == 5 and b[2] >= b[3] > 0 and b[4] > 0 for b in bars), name)
            self.assertLessEqual((latest - datetime.fromtimestamp(bars[-1][0], timezone.utc).date()).days, 7, name)
        self.assertEqual(datetime.fromtimestamp(data["series"]["NIFTY50"][-1][0], timezone.utc).date(), latest)


if __name__ == "__main__":
    unittest.main()
