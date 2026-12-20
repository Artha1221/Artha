import unittest
from contextlib import redirect_stderr
from datetime import date
from io import StringIO
from unittest.mock import call, patch
from urllib.error import HTTPError

from ecc.data_export import fetch_ipos as ipo


class IpoRefreshTests(unittest.TestCase):
    def refresh(self, *payloads, previous=None, seed=False, details=None):
        with patch.object(ipo, "fetch", side_effect=payloads) as fetch, \
             patch.object(ipo, "fetch_detail", side_effect=details or (lambda *a: None)), \
             redirect_stderr(StringIO()):
            result = ipo.refresh(previous or {}, seed, today=date(2026, 12, 14))
        self.assertEqual(fetch.call_args_list, [
            call("ipo-current-issue"),
            call("all-upcoming-issues?category=ipo"),
            call("public-past-issues?from_date=15-09-2026&to_date=14-12-2026"),
        ])
        return result

    def test_normalizes_all_feeds_skips_debt_and_orders_listings(self):
        current = dict(companyName=" A & B (India) Ltd. ", symbol="ab", issueStartDate="01-Dec-2026",
                       issueEndDate="03-Dec-2026", issuePrice="Rs.100 to Rs.110", issueSize="1000000",
                       lotSize="120", noOfTotalMeantcons="2.654", series="EQ")
        upcoming = dict(companyName="Next", symbol="NX", minPrice=90, maxPrice=99,
                        issueSizeInCr="1,200.50", issueStartDate="05/12/2026", series="SME")
        past = [
            dict(company="Adani NCD", symbol="AELNCD4", securityType="DEBT", priceRange="Rs.1000"),
            dict(company="Closed Co", symbol="CLS", ipoStartDate="09-DEC-2026", ipoEndDate="11-DEC-2026",
                 listingDate="-", priceRange="Rs.333 to Rs.351", issuePrice="-", securityType="Equity"),
            dict(company="Earlier", symbol="ERL", listingDate="02-Oct-2026", issuePrice="  152", securityType="Equity"),
            dict(company="Later", symbol="LTR", listingDate="02-Nov-2026", priceRange="Rs.80 to Rs.85", securityType="Equity"),
        ]
        rows = self.refresh([current], {"data": [upcoming]}, past)["ipos"]
        self.assertEqual([r["status"] for r in rows], ["open", "upcoming", "closed", "listed", "listed"])
        self.assertEqual([r["slug"] for r in rows], ["a-b-india-ltd", "next", "closed-co", "later", "earlier"])
        self.assertEqual(rows[0]["symbol"], "AB")
        self.assertEqual(rows[0]["priceBand"], "₹100–₹110")
        self.assertEqual(rows[0]["openDate"], "2026-12-01")
        self.assertEqual(rows[0]["closeDate"], "2026-12-03")
        self.assertEqual(rows[0]["lotSize"], 120)
        self.assertEqual(rows[0]["subscriptionTimes"], 2.65)
        self.assertEqual(rows[0]["issueSizeCr"], 11)
        self.assertEqual(rows[1]["exchange"], "NSE SME")
        self.assertEqual(rows[1]["issueType"], "SME IPO")
        self.assertEqual(rows[1]["priceBand"], "₹90–₹99")
        self.assertEqual(rows[2]["openDate"], "2026-12-09")
        self.assertEqual(rows[2]["priceBand"], "₹333–₹351")
        self.assertEqual(rows[4]["priceBand"], "₹152")

    def test_enriches_lot_size_and_rhp_from_ipo_detail(self):
        current = dict(companyName="Social Worth Technologies Limited", symbol="FIBE",
                       issuePrice="Rs.170 to Rs.179", issueStartDate="10-Dec-2026", issueEndDate="14-Dec-2026")
        detail = {"issueInfo": {"dataList": [
            {"title": "Bid Lot", "value": "83 Equity Shares and in multiples thereof"},
            {"title": "Red Herring Prospectus", "value": "https://nsearchives.nseindia.com/content/ipo/RHP_FIBE.zip"},
        ]}}
        row, = self.refresh([current], [], [], details=lambda sym, ser: detail)["ipos"]
        self.assertEqual(row["lotSize"], 83)
        self.assertEqual(row["drhpUrl"], "https://nsearchives.nseindia.com/content/ipo/RHP_FIBE.zip")
        self.assertIn("Personal loans", row["products"])

    def test_slug_collision_and_duplicate_issue(self):
        first = dict(companyName="A/B", symbol="ONE")
        second = dict(companyName="A B", symbol="TWO")
        rows = self.refresh([first, second], [first], [])["ipos"]
        self.assertEqual({r["slug"] for r in rows}, {"a-b", "a-b-two"})
        self.assertEqual([r["status"] for r in rows], ["open", "open"])

    def test_manual_research_and_url_survive_new_status_and_name(self):
        previous = self.refresh([], [dict(companyName="A B", symbol="AB", lotSize=50)], [])
        research = dict(whatTheyBuild="Tools", products=["Hammer"], preIpoInvestors=["One"],
                        anchorInvestors=["Two"], peerSymbols=["PEER"], summary="Makes tools.")
        previous["ipos"][0].update(research)
        row, = self.refresh([dict(companyName="A B Limited", symbol="AB", priceBand="₹90")],
                            [], [], previous=previous)["ipos"]
        self.assertEqual((row["status"], row["slug"], row["priceBand"], row["lotSize"]),
                         ("open", "a-b", "₹90", 50))
        self.assertEqual({k: row[k] for k in research}, research)

    def test_blocked_or_changed_feeds_keep_original_date_and_rows(self):
        failures = [HTTPError("url", 401, "Unauthorized", {}, None),
                    HTTPError("url", 403, "Forbidden", {}, None), {"data": "changed"}]
        self.assertIsNone(self.refresh(*failures))
        saved = self.refresh(*failures, seed=True)
        self.assertTrue(saved["ipos"])
        result = self.refresh(OSError(), ValueError(), [None, {"companyName": []}], previous=saved)
        self.assertEqual(result["updatedAt"], saved["updatedAt"])
        self.assertEqual(result["ipos"], saved["ipos"])
        self.assertIn("dataNote", result)

    def test_partial_failure_still_refreshes_valid_rows(self):
        data = self.refresh(TimeoutError(), [None, {"companyName": "New", "lotSize": {}}], [])
        self.assertIn("upcoming", [r["status"] for r in data["ipos"]])
        self.assertIsNone(data["ipos"][0]["lotSize"])
        self.assertIn("open", data["dataNote"])

    def test_curated_overlay_keeps_verified_issue_size_on_live_refresh(self):
        live = dict(companyName="Atomberg Technologies Limited", symbol="ATOMBERG",
                    issuePrice="Rs.120 to Rs.127", issueSize="57736392", noOfTotalMeantcons="15.67")
        row, = self.refresh([live], [], [])["ipos"]
        self.assertEqual(row["issueSizeCr"], 1329.57)
        self.assertEqual(row["subscriptionTimes"], 15.67)
        self.assertIn("Ceiling fans", row["products"])
        self.assertIn("CROMPTON", row["peerSymbols"])


if __name__ == "__main__":
    unittest.main()
