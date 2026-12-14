import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ipo_pages as ipo
from api import pages as http_pages


class IpoPageTests(unittest.TestCase):
    def setUp(self):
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
            self.assertIn('class="artha-chrome ipos-page"', html)
            self.assertIn('src="/research-theme.js"', html)
            self.assertIn('/chrome-pages.css', html)
            self.assertIn("Host Grotesk", html)
            self.assertIn("IBM Plex Mono", html)
            self.assertNotIn("cr-eyebrow", html)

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


if __name__ == "__main__":
    unittest.main()
