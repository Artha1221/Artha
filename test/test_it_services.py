"""Run from repo root: python -m unittest discover -s test -v."""

import json
import sys
import unittest
from pathlib import Path

from companies import get_profile
from forecasts.operating import forecast_it_services


DATA = json.loads(Path(__file__).with_name("it_services_fy26.json").read_text(encoding="utf-8"))
SNAPSHOT = json.loads(Path(__file__).with_name("it_services_official.json").read_text(encoding="utf-8"))
sys.stdout.reconfigure(encoding="utf-8")  # Windows console default cannot print the rupee sign


class ITServicesForecastTest(unittest.TestCase):
    def test_comparable_snapshot_and_reverse_price(self):
        self.assertEqual(DATA["fiscal_year_end"], "2026-03-31")
        self.assertEqual(len(DATA["companies"]), 3)
        for company in DATA["companies"]:
            with self.subTest(ticker=company["ticker"]):
                self.assertEqual(get_profile(company["ticker"]).subtype, "IT_SERVICES")
                self.assertGreater(company["revenue_fy25_cr"], 0)
                self.assertGreater(company["revenue_fy26_cr"], 0)
                self.assertGreater(company["operating_cash_fy26_cr"], 0)
                self.assertTrue(company["sources"])
                usd_growth = company["revenue_usd_fy26_m"] / company["revenue_usd_fy25_m"] - 1
                inr_growth = company["revenue_fy26_cr"] / company["revenue_fy25_cr"] - 1
                fx_effect = (1 + inr_growth) / (1 + usd_growth) - 1
                self.assertGreater(fx_effect, 0)
                self.assertLess(fx_effect, 0.1)
                self.assertAlmostEqual((1 + usd_growth) * (1 + fx_effect) - 1, inr_growth)
                if company["ticker"] == "ECLERX.NS":
                    self.assertLess(company["shares_fy26_m"], 2 * company["shares_fy25_m"])
                net_cash = (company["cash_and_current_investments_fy26_cr"]
                            - company["borrowing_fy26_cr"] - company["lease_fy26_cr"]
                            - company.get("minority_interest_fy26_cr", 0))
                inputs = dict(revenue_cr=company["revenue_fy26_cr"],
                              shares_m=company["shares_fy26_m"], price=company["price"],
                              net_cash_cr=net_cash, **company["forecast"])
                result = forecast_it_services(**inputs)
                rate = forecast_it_services.__kwdefaults__["discount_rate"]
                print(f"\n=== {company['ticker']} forecast (Rs crore) ===")
                ratios = SNAPSHOT["companies"][company["ticker"].removesuffix(".NS")]["headline_ratios"]
                key_ratios = ("Market Cap", "Stock P/E", "Dividend Yield", "ROCE", "ROE")
                for name in key_ratios:
                    self.assertIn(name, ratios)
                print("NSE filings: " + " | ".join(f"{name} {ratios[name]}" for name in key_ratios))
                print(f"FY26 revenue growth: USD {usd_growth:.2%}, INR {inr_growth:.2%}, rupee effect {fx_effect:.2%}")
                print(f"Net cash Rs {net_cash:,.0f} cr | Assumptions: {company['forecast']}")
                print(f"{'Year':>5} {'Revenue':>10} {'Growth':>7} {'EBIT':>8} {'Reinvest':>9} {'FCFF':>8} {'Op. EPS':>8}")
                for y in result["forecast"]:
                    eps = y["ebit_cr"] * 0.75 * 10 / company["shares_fy26_m"]
                    print(f"FY{26 + y['year']:>3} {y['revenue_cr']:>10,.0f} {y['growth']:>7.2%} {y['ebit_cr']:>8,.0f} "
                          f"{y['reinvestment_cr']:>9,.0f} {y['fcff_cr']:>8,.0f} {eps:>8.2f}")
                print(f"Enterprise value Rs {result['enterprise_value_cr']:,.0f} cr | Equity value "
                      f"Rs {result['equity_value_cr']:,.0f} cr | Terminal share {result['terminal_value_share']:.1%}")
                for y in result["value_by_year"]:
                    if y["year"] in (1, 5):
                        print(f"Separate valuation at end FY{26 + y['year']}: Rs {y['price']:,.2f} per share "
                              f"(interim FCFF held as cash at zero yield, before dividends; not a price target)")
                self.assertEqual(len(result["forecast"]), 5)
                self.assertAlmostEqual(result["forecast"][0]["revenue_cr"],
                                       company["revenue_fy26_cr"] * (1 + company["forecast"]["usd_growth"])
                                       * (1 + company["forecast"]["inr_per_usd_change"]))
                self.assertAlmostEqual(result["forecast"][0]["fcff_cr"],
                                       result["forecast"][0]["ebit_cr"] * 0.75
                                       - result["forecast"][0]["reinvestment_cr"])
                implied = result["price_implied_usd_growth"]
                self.assertIsNotNone(implied)
                reverse_price = forecast_it_services(**(inputs | {"usd_growth": implied}))["price"]
                print(f"Fair value today Rs {result['price']:,.2f} vs market Rs {company['price']:,.2f}; market price "
                      f"implies first-year USD growth of {implied:.2%}, fading to 4% by year 5 (reprices to Rs {reverse_price:,.2f})")
                for side in ("pros", "cons"):
                    for point in company[side]:
                        print(f"  {side[:-1].upper()}: {point}")
                print("Descriptive research only, not investment advice.")
                self.assertAlmostEqual(reverse_price, company["price"], places=6)

    def test_print_official_snapshot(self):
        self.assertIn("NSE", SNAPSHOT["source"])
        self.assertEqual(set(SNAPSHOT["companies"]), {"BSOFT", "ZENSARTECH", "ECLERX"})
        print(f"\nOfficial snapshot captured {SNAPSHOT['captured_at_ist']} ({SNAPSHOT['source']})")
        for symbol, company in SNAPSHOT["companies"].items():
            with self.subTest(symbol=symbol):
                self.assertTrue(company["headline_ratios"])
                print(f"\n##### {company['company_name']} ({symbol}) {company['source_url']}")
                for name, value in company["headline_ratios"].items():
                    print(f"  {name}: {value}")
                for card in company["summary_cards"]:
                    print("  " + card[0][0] + ": " + ", ".join(" ".join(row) for row in card[1:]))
                for section, tables in company["tables"].items():
                    for table in tables:
                        print(f"\n  [{section}] (Rs crore unless noted)")
                        for row in table:
                            if row[0] != "Raw PDF":
                                print("  " + " | ".join(row))

    def test_invalid_discount_spread_rejected(self):
        with self.assertRaises(ValueError):
            forecast_it_services(revenue_cr=100, shares_m=10, price=100, net_cash_cr=0,
                                 usd_growth=.05, inr_per_usd_change=.02, ebit_margin=.15,
                                 reinvestment_per_incremental_revenue=.1,
                                 discount_rate=.04, terminal_growth=.04)


if __name__ == "__main__":
    unittest.main()
