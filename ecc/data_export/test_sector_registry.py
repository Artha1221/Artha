"""Sector coverage and parity across the NSE registry and screener."""

import csv
import json
import unittest

from ecc.data_export.expand_nifty_total_market import DATA, ROOT, SECTOR_DEFAULT_SUBTYPE


class SectorRegistryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.registry = json.loads((DATA / "registry.json").read_text(encoding="utf-8"))

    def test_registry_order_and_screener_coverage(self):
        self.assertEqual(len(self.registry), 2449)
        self.assertEqual(len({row[0] for row in self.registry}), 2449)
        self.assertEqual(sum(row[4] is True for row in self.registry), 2389)
        with (ROOT / "companies" / "registry.csv").open(encoding="utf-8", newline="") as fh:
            rows = list(csv.DictReader(fh))
        self.assertEqual(len(rows), len(self.registry))
        for row, (symbol, name, sector, subtype, _) in zip(rows, self.registry):
            self.assertEqual(
                (row["ticker"], row["name"], row["sector"], row["subtype"]),
                (symbol + ".NS", name, sector, subtype),
            )

        screener = json.loads((DATA / "screener.json").read_text(encoding="utf-8"))
        self.assertEqual((screener["total"], screener["covered"]), (2449, 2389))
        self.assertEqual(screener["sectors"], sorted({r[2] for r in self.registry}))
        # The screener ranks companies by coverage and market cap.
        fields = ("symbol", "name", "sector", "subtype", "coverage")
        self.assertEqual(
            sorted([[row[key] for key in fields] for row in screener["rows"]]),
            sorted(self.registry),
        )

    def test_taxonomy_and_unresolved_profiles(self):
        self.assertEqual(len(SECTOR_DEFAULT_SUBTYPE), 22)
        subtypes = json.loads((DATA / "subtypes.json").read_text(encoding="utf-8"))
        unresolved = set()
        for symbol, _, sector, subtype, covered in self.registry:
            self.assertIsInstance(covered, bool, symbol)
            self.assertIn(subtype, subtypes, symbol)
            if sector == "Unclassified":
                unresolved.add(symbol)
            else:
                self.assertIn(sector, SECTOR_DEFAULT_SUBTYPE, symbol)
        # Missing .NS asset profiles in the 2026-12-21 Yahoo snapshot.
        self.assertEqual(unresolved, {"AARNAV", "ARTEMISMED", "DISAQ", "SINGERIND", "TCC", "ZODIAC"})

    def test_sample_classifications(self):
        classes = {symbol: (sector, subtype) for symbol, _, sector, subtype, _ in self.registry}
        self.assertEqual(classes["3IINFOLTD"], ("Information Technology", "IT_SERVICES"))
        self.assertEqual(classes["20MICRONS"], ("Metals & Mining", "METAL_PRODUCTS"))
        self.assertEqual(classes["HDFCBANK"], ("Financial Services", "PRIVATE_BANK"))
        self.assertEqual(classes["INFY"], ("Information Technology", "IT_SERVICES"))
        self.assertEqual(classes["PSB"], ("Financial Services", "PSU_BANK"))
        self.assertEqual(classes["GODIGIT"], ("Financial Services", "GENERAL_INSURANCE"))
