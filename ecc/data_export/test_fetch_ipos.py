import unittest
from contextlib import redirect_stderr
from io import StringIO
from unittest.mock import call, patch
from urllib.error import HTTPError

from ecc.data_export import fetch_ipos as ipo


class IpoRefreshTests(unittest.TestCase):
    def refresh(self, *payloads, previous=None, seed=False):
        with patch.object(ipo, "fetch", side_effect=payloads) as fetch, redirect_stderr(StringIO()):
            result = ipo.refresh(previous or {}, seed)
        self.assertEqual(fetch.call_args_list, [call("ipo-current-issue"), call("ipo-upcoming-issue"),
                                                call("ipo-past-issue")])
        return result

    def test_normalizes_all_feeds_and_orders_listings(self):
        current = dict(companyName=" A & B (India) Ltd. ", symbol="ab", issueStartDate="01-Dec-2026",
                       issueEndDate="03-Dec-2026", issuePrice="100 - 110", issueSize="1,000,000",
                       lotSize="120", noOfTime="2.65x")
        upcoming = dict(companyName="Next", symbol="NX", minPrice=90, maxPrice=99,
                        issueSizeInCr="1,200.50", issueOpenDate="05/12/2026")
        past = [dict(companyName="Earlier", listingDate="2026-10-02"),
                dict(companyName="Later", dateOfListing="02-Nov-2026")]
        rows = self.refresh([current], {"data": [upcoming]}, past)["ipos"]
        self.assertEqual([r["status"] for r in rows], ["open", "upcoming", "listed", "listed"])
        self.assertEqual([r["slug"] for r in rows], ["a-b-india-ltd", "next", "later", "earlier"])
        self.assertEqual(rows[0]["symbol"], "AB")
        self.assertEqual(rows[0]["priceBand"], "₹100 - 110")
        self.assertEqual(rows[0]["openDate"], "2026-12-01")
        self.assertEqual(rows[0]["closeDate"], "2026-12-03")
        self.assertEqual(rows[0]["lotSize"], 120)
        self.assertEqual(rows[0]["subscriptionTimes"], 2.65)
        self.assertIsNone(rows[0]["issueSizeCr"])
        self.assertEqual(rows[1]["priceBand"], "₹90–99")
        self.assertEqual(rows[1]["issueSizeCr"], 1200.5)
        self.assertEqual(rows[1]["openDate"], "2026-12-05")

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
        self.assertIn("dataNote", saved)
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

    def test_curated_overlay_also_applies_on_first_live_refresh(self):
        live = dict(companyName="Atomberg Technologies Ltd", symbol="ATOMBERG",
                    issueSize="₹1,329.57 Cr.", noOfTime="0")
        row, = self.refresh([live], [], [])["ipos"]
        self.assertEqual(row["issueSizeCr"], 1329.57)
        self.assertEqual(row["subscriptionTimes"], 0)
        self.assertIn("Ceiling fans", row["products"])
        self.assertIn("CROMPTON", row["peerSymbols"])


if __name__ == "__main__":
    unittest.main()
