"""Run from repo root: python3 -m unittest companies.test_registry"""

import csv
import os
import unittest

from companies.taxonomy import SUBTYPES, resolve_valuation_type

NSE_SECTORS = {
    "Automobile and Auto Components", "Capital Goods", "Chemicals", "Construction", "Construction Materials",
    "Consumer Durables", "Consumer Services", "Diversified", "Fast Moving Consumer Goods", "Financial Services",
    "Forest Materials", "Healthcare", "Information Technology", "Media Entertainment & Publication",
    "Metals & Mining", "Oil Gas & Consumable Fuels", "Power", "Realty", "Services", "Telecommunication",
    "Textiles", "Utilities",
}


class ValuationRouting(unittest.TestCase):
    def test_sector_rule_sits_between_override_and_default(self):
        self.assertEqual(resolve_valuation_type("Financial Services", "CONGLOMERATE"), ("HOLDING_COMPANY", "registry sector rule"))
        self.assertEqual(resolve_valuation_type("Oil Gas & Consumable Fuels", "CONGLOMERATE"), ("CONGLOMERATE", "registry"))
        self.assertEqual(resolve_valuation_type("Financial Services", "CONGLOMERATE", "BANK"), ("BANK", "registry override"))

    def test_registry_uses_nse_sectors(self):
        with open(os.path.join(os.path.dirname(__file__), "registry.csv"), encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh))
        self.assertEqual({r["sector"] for r in rows} - NSE_SECTORS, set())
        self.assertTrue(all(r["subtype"] in SUBTYPES for r in rows))


if __name__ == "__main__":
    unittest.main()
