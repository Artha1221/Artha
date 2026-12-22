import sys
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import artha_api
import ipo_pages as ipo
from api import pages as http_pages


class IpoPageTests(unittest.TestCase):
    def setUp(self):
        self.clock = self.enterContext(patch.object(ipo, "datetime", wraps=datetime))
        self.clock.now.return_value = datetime(2026, 12, 14, 12, tzinfo=ipo.IST)
        self.row = dict(slug="a-b", name="A & B", symbol="AB", status="open", exchange="NSE",
                        issueType="IPO", sector="Tools", priceBand="₹90–₹100", issueSizeCr=250,
                        lotSize=150, openDate="2026-12-10", closeDate="2026-12-14",
                        listingDate="2026-12-17", subscriptionTimes=12.4,
                        summary="Makes tools.", whatTheyBuild="Builds drills for workshops.",
                        products=["Drills", "Saws"], preIpoInvestors=["First & Co"],
                        anchorInvestors=["Fund A", "Fund B"], peerSymbols=["PEER", "UNKNOWN"],
                        drhpUrl="https://example.org/offer?a=1&b=2")
        self.data = dict(updatedAt="2026-12-14", source="NSE", ipos=[self.row])
        self.loader = Mock(return_value=self.data)

    def test_http_html_contract_for_saved_export(self):
        slug = ipo.pages.load("ipos.json")["ipos"][0]["slug"]
        for render in (ipo.ipos_index_page, lambda: ipo.ipo_detail_page(slug)):
            request = Mock(path="/", command="GET")
            with patch.object(http_pages, "render_home", render):
                http_pages.handler.do_GET(request)
            request.send_response.assert_called_once_with(200)
            request.send_header.assert_any_call("Content-Type", "text/html; charset=utf-8")
            html = request.wfile.write.call_args.args[0].decode()
            self.assertTrue(html.startswith("<!doctype html>"))
            self.assertIn('class="service artha-chrome ipos-page"', html)
            self.assertIn('src="/shell.js"', html)
            self.assertIn('/chrome-pages.css', html)
            self.assertIn("Host Grotesk", html)
            self.assertIn("IBM Plex Mono", html)
            self.assertNotIn("cr-eyebrow", html)

    def test_index_and_detail_use_current_dark_theme(self):
        for html in (ipo.ipos_index_page(self.loader), ipo.ipo_detail_page("a-b", self.loader)):
            theme = html.split(".ipos-page {", 1)[1].split("}", 1)[0]
            for token in ("#0c0b0a", "var(--ivory)", "var(--artha-green)", "Hanken"):
                self.assertIn(token, theme)

    def test_index_is_filler_free_with_five_status_filters(self):
        html = ipo.ipos_index_page(self.loader)
        self.loader.assert_called_once_with("ipos.json")
        for text in ("<h1>Indian IPOs</h1>", "All", "Open Now", "Upcoming", "Closed", "Listed",
                     'data-status="open"', 'href="/ipos/a-b"', "₹90–₹100", "₹250 cr",
                     "10 Dec 2026", "14 Dec 2026", "17 Dec 2026", "12.4× subscribed",
                     "Makes tools.", "First &amp; Co", "Fund A"):
            self.assertIn(text, html)
        self.assertNotIn("Company profile pending", html)
        self.assertEqual(html.count('type="radio"'), 5)

    def test_detail_and_conditional_empty_cards(self):
        with patch.object(ipo.pages, "registry", return_value=[("PEER", "Peer Ltd")]):
            html = ipo.ipo_detail_page("a-b", self.loader)
        for text in ('aria-label="Breadcrumb"', 'href="/ipos"', "A &amp; B", "₹90–₹100", "₹250 cr", "150",
                     "12.4×", "Builds drills for workshops.", "Drills", "Saws", "First &amp; Co", "Fund A", "Fund B",
                     'href="/companies/PEER"', 'href="https://example.org/offer?a=1&amp;b=2"'):
            self.assertIn(text, html)
        self.assertNotIn("/companies/UNKNOWN", html)

        minimal = dict(slug="min-co", name="Min Co", symbol="MIN", status="listed", priceBand="₹50")
        min_html = ipo.ipo_detail_page("min-co", Mock(return_value=dict(updatedAt="2026-12-14", ipos=[minimal])))
        for absent in ("What the company builds", "Pre-IPO &amp; Anchor Investors", "Artha Peer Comparisons",
                       "No names recorded", "No listed peers recorded", "Company profile pending"):
            self.assertNotIn(absent, min_html)

    def test_untrusted_html_and_source_urls(self):
        payload = '"><script>alert(1)</script>'
        self.row.update(name=payload, priceBand=payload, summary=payload, products=[payload],
                        anchorInvestors=[payload], whatTheyBuild=payload, drhpUrl="javascript:alert(2)")
        for html in (ipo.ipos_index_page(self.loader), ipo.ipo_detail_page("a-b", self.loader)):
            self.assertNotIn("<script>alert", html)
            self.assertNotIn("javascript:", html)
            self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", html)

    def test_missing_ipo_or_export(self):
        self.assertIsNone(ipo.ipo_detail_page("unknown", self.loader))
        self.assertIn("No IPOs", ipo.ipos_index_page(lambda name: None))

    def test_expired_saved_offer_does_not_appear_open_after_partial_refresh(self):
        self.data["updatedAt"] = "2026-12-15"
        html = ipo.ipos_index_page(self.loader)
        self.assertNotIn('data-status="open"', html)
        self.assertIn('data-status="closed"', html)
        self.assertIn('ipo-closed">Closed</span>', html)
        self.assertIn('ipo-closed">Closed</span>', ipo.ipo_detail_page("a-b", self.loader))
        self.assertEqual(self.row["status"], "open")

    def test_stale_snapshot_page_and_api_parity(self):
        self.clock.now.return_value = datetime(2026, 12, 21, 12, tzinfo=ipo.IST)
        self.data.update(updatedAt="2026-12-18", ipos=[
            dict(slug="sillverton-industries-limited", name="Sillverton", status="open",
                 openDate="2026-12-16", closeDate="2026-12-18"),
            dict(slug="svatantra-microfin-limited", name="Svatantra", status="upcoming",
                 openDate="2026-12-16", closeDate="2026-12-18", listingDate="2026-12-23"),
            dict(slug="eco-fuel-systems-india-limited", name="Eco Fuel", status="upcoming",
                 openDate="2026-12-21", closeDate="2026-12-23"),
            dict(slug="extended", name="Extended", status="open", openDate="2026-12-16",
                 closeDate="2026-12-18", extendedCloseDate="2026-12-21"),
            dict(slug="future", name="Future", status="open", openDate="2026-12-22", closeDate="2026-12-24"),
            self.row,
        ])
        expected = ["closed", "closed", "open", "open", "upcoming", "listed"]
        index = ipo.ipos_index_page(self.loader)
        self.assertIn("Snapshot as of 18 Dec 2026", index)
        self.assertIn("16 Dec 2026 – 21 Dec 2026 (cutoff unconfirmed)", index)
        self.assertIn(f'value="all" checked>All <span class="mono">{len(expected)}</span>', index)
        cards = index.split('<article class="ac-card" ')[1:]
        self.assertEqual(len(cards), len(expected))
        self.enterContext(patch.object(ipo.pages, "registry", return_value=[]))
        for card, row, status in zip(cards, self.data["ipos"], expected):
            self.assertIn(f'data-status="{status}"', card)
            self.assertIn(f'href="/ipos/{row["slug"]}"', card)
            detail = ipo.ipo_detail_page(row["slug"], self.loader)
            self.assertIn("Snapshot as of 18 Dec 2026", detail)
            self.assertIn(f'ipo-{status}">{ipo.STATUS[status]}</span>', detail)
            if row["slug"] == "extended":
                self.assertIn("21 Dec 2026 (cutoff unconfirmed)", detail)

        def request(query=""):
            handler = Mock(path="/api/v1/ipos" + query)
            artha_api.Handler.do_GET(handler)
            return handler.reply.call_args.args[:2]

        self.enterContext(patch.object(artha_api, "read_json", return_value=self.data))
        code, result = request()
        self.assertEqual(code, 200)
        self.assertEqual(result["meta"]["total"], len(cards))
        self.assertEqual(result["meta"]["updatedAt"], "2026-12-18")
        self.assertEqual([r["status"] for r in result["data"]], expected)
        self.assertEqual(result["data"][3]["closeDate"], "2026-12-21")
        self.assertEqual(self.data["ipos"][3]["closeDate"], "2026-12-18")
        for status, label in ipo.STATUS.items():
            code, filtered = request("?status=" + status)
            self.assertEqual(code, 200)
            count = expected.count(status)
            self.assertIn(f'value="{status}">{label} <span class="mono">{count}</span>', index)
            self.assertEqual(filtered["meta"]["total"], count)
            self.assertEqual(filtered["data"], [r for r in result["data"] if r["status"] == status])
        self.assertEqual(request("?status=unknown")[0], 400)
        code, page = request("?status=closed&limit=1&offset=1")
        self.assertEqual((code, page["meta"]["total"], page["data"]), (200, 2, result["data"][1:2]))

    def test_ist_midnight_open_and_close_after_weekend(self):
        self.data["updatedAt"] = "2026-12-18"
        self.row.update(status="upcoming", openDate="2026-12-21", closeDate="2026-12-21",
                        listingDate="2026-12-24")
        for instant, expected in (("2026-12-20T18:29:59Z", "upcoming"), ("2026-12-20T18:30:00Z", "open"),
                                  ("2026-12-21T18:29:59Z", "open"), ("2026-12-21T18:30:00Z", "closed")):
            with self.subTest(instant=instant):
                data = ipo.ipo_data(self.loader, now=datetime.fromisoformat(instant))
                self.assertEqual(data["ipos"][0]["status"], expected)

    def test_known_bidding_cutoff_and_unknown_time(self):
        self.row["closeTimeIST"] = "16:30"
        self.assertIn("14 Dec 2026 16:30 IST", ipo.ipos_index_page(self.loader))
        for minute, expected in ((29, "open"), (30, "closed"), (31, "closed")):
            now = datetime(2026, 12, 14, 16, minute, tzinfo=ipo.IST)
            self.assertEqual(ipo.ipo_data(self.loader, now)["ipos"][0]["status"], expected)
        self.row["closeTimeIST"] = "TBD"
        self.assertEqual(ipo.ipo_data(self.loader, now)["ipos"][0]["status"], "open")

    def test_snapshot_timestamp_is_a_floor_in_ist(self):
        self.data["updatedAt"] = "2026-12-14T18:30:00Z"
        html = ipo.ipos_index_page(self.loader)
        self.assertIn("Snapshot as of 15 Dec 2026", html)
        self.assertIn('data-status="closed"', html)
        self.data["updatedAt"] = "unknown"
        self.assertIn('data-status="open"', ipo.ipos_index_page(self.loader))

    def test_revised_and_extended_dates_across_holiday(self):
        for field in ("revisedCloseDate", "extendedCloseDate"):
            with self.subTest(field=field):
                self.data["ipos"] = [dict(self.row, listingDate=None, **{field: "2026-12-25"})]
                for day, expected in ((24, "open"), (25, "open"), (26, "closed")):
                    now = datetime(2026, 12, day, tzinfo=ipo.IST)
                    self.assertEqual(ipo.ipo_data(self.loader, now)["ipos"][0]["status"], expected)

    def test_revised_date_precedence_and_invalid_date_fallback(self):
        self.row.update(revisedCloseDate="2026-12-13", extendedCloseDate="2026-12-15")
        self.assertEqual(ipo.ipo_data(self.loader)["ipos"][0]["status"], "closed")
        self.row["revisedCloseDate"] = "2026-02-30"
        self.assertEqual(ipo.ipo_data(self.loader)["ipos"][0]["closeDate"], "2026-12-15")
        self.row["extendedCloseDate"] = None
        self.assertEqual(ipo.ipo_data(self.loader)["ipos"][0]["closeDate"], "2026-12-14")

    def test_reported_closure_on_last_day_and_future_listing(self):
        self.data["ipos"] = [dict(self.row, status="closed"), dict(self.row, status="listed"),
                             dict(self.row, status="closed", extendedCloseDate="2026-12-15")]
        rows = ipo.ipo_data(self.loader)["ipos"]
        self.assertEqual([r["status"] for r in rows], ["closed", "closed", "open"])

    def test_incomplete_dates_and_listing_confirmation(self):
        self.data = {"ipos": [
            dict(status="open"), dict(status="upcoming", openDate="2026-12-13"),
            dict(status="open", openDate="2026-12-10", closeDate="TBD"),
            dict(status="open", closeDate="2026-12-13"),
            dict(status="listed", listingDate="2026-12-16"), dict(status="listed"),
            dict(status="closed", listingDate="2026-12-14"), dict(status="closed"),
            dict(openDate="2026-12-15"), {},
        ]}
        rows = ipo.ipo_data(lambda name: self.data)["ipos"]
        self.assertEqual([r["status"] for r in rows], [
            "unconfirmed", "unconfirmed", "unconfirmed", "closed", "closed",
            "listed", "listed", "closed", "upcoming", "unconfirmed",
        ])
        self.assertNotIn("closeDate", rows[0])


if __name__ == "__main__":
    unittest.main()
