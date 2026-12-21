"""Unit tests for Trendlyne, Google News RSS, and 3-month research report curation."""
import sys
import unittest
from datetime import datetime, timedelta
from email.utils import format_datetime
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import live_market


class LiveMarketReportTests(unittest.TestCase):
    def test_report_fetch_failures_warn_but_empty_results_do_not(self):
        with patch("urllib.request.urlopen") as fetch:
            fetch.return_value.__enter__.return_value.read.return_value = b"<rss><channel/></rss>"
            with self.assertNoLogs("live_market", level="WARNING"):
                self.assertEqual(live_market.fetch_broker_reports("TEST", "Test"), [])
                self.assertEqual(live_market.fetch_trendlyne_recent_reports(max_pages=1), {})

            fetch.side_effect = TimeoutError("offline")
            with self.assertLogs("live_market", level="WARNING") as warnings:
                self.assertEqual(live_market.fetch_broker_reports("TEST", "Test"), [])
                self.assertEqual(live_market.fetch_trendlyne_recent_reports(max_pages=1), {})
            self.assertIn("Broker RSS", warnings.output[0])
            self.assertIn("Trendlyne", warnings.output[1])

    def test_empty_yahoo_result_does_not_create_timestamp_only_fundamentals(self):
        opener = MagicMock()
        opener.open.return_value.__enter__.return_value.read.return_value = b'{"quoteSummary":{"result":[{}]}}'
        with patch.object(live_market, "_yahoo_opener", return_value=(opener, "crumb")):
            self.assertEqual(live_market.fetch_yahoo_summary("TEST"), (None, None))

    def test_parse_trendlyne_reports_html_extracts_public_urls_and_skips_noise(self):
        html = """
        <table>
          <tr><th>Summary</th><th>Date</th><th>Stock</th><th>Author</th></tr>
          <tr>
            <td><script type="application/ld+json">{
              "@context":"http://schema.org","@type":"Review",
              "author":{"@type":"Organization","name":"ICICI Direct"},
              "url":"https://trendlyne.com/posts/5858740/centum-electronics-ltd",
              "datePublished":"Sept. 23, 2026, midnight",
              "description":"ICICI Direct released a Buy report for Centum Electronics Ltd. with a price target of 5900.0 on 23 Sep, 2026."
            }</script></td>
            <td>23 Sep 2026</td>
            <td><a href="https://trendlyne.com/research-reports/stock/251/CENTUM/centum-electronics-ltd/">Centum Electronics</a></td>
            <td><a href="https://trendlyne.com/research-reports/broker/ICICI%20Direct/">ICICI Direct</a></td>
            <td>4698.30</td>
            <td>5900.00</td>
            <td>4826.10</td>
            <td>25.58</td>
            <td>Buy</td>
            <td><a href="https://trendlyne.com/get-document/post/pdf/5858740/">Centum Electronics Ltd.</a>
                <a href="https://trendlyne.com/posts/5858740/centum-electronics-ltd">Copy Link</a></td>
          </tr>
          <tr>
            <td></td><td>07 Dec 2026</td>
            <td><a href="https://trendlyne.com/research-reports/stock/1898/BANKNIFTY/bank-nifty/">Bank Nifty</a></td>
            <td><a href="https://trendlyne.com/research-reports/broker/SBI/">SBI Securities</a></td>
            <td>64155</td><td></td><td></td><td></td><td>Daily Note</td>
            <td><a href="https://trendlyne.com/posts/99999/bank-nifty">Copy Link</a></td>
          </tr>
          <tr>
            <td></td><td>07 Dec 2026</td>
            <td><a href="https://trendlyne.com/research-reports/stock/111/MEHTAHITEC/mehta/">Mehta</a></td>
            <td><a href="https://trendlyne.com/research-reports/broker/Ventura/">Ventura</a></td>
            <td>240</td><td></td><td></td><td></td><td>IPO Subscribe</td>
            <td><a href="https://trendlyne.com/posts/88888/mehta">Copy Link</a></td>
          </tr>
          <tr>
            <td></td><td>07 Dec 2026</td>
            <td><a href="https://trendlyne.com/research-reports/stock/942/COFORGE/coforge-ltd/">Coforge</a></td>
            <td><a href="https://trendlyne.com/research-reports/broker/IDBI%20Capital/">IDBI Capital</a></td>
            <td>2268.50</td><td>2470.00</td><td>2252.00</td><td>8.88</td><td>Buy</td>
            <td><a href="https://trendlyne.com/get-document/post/pdf/5976727/">TECHNICAL PICK UPDATE- COFORGE</a>
                <a href="https://trendlyne.com/posts/5976727/technical-pick-update-coforge">Copy Link</a></td>
          </tr>
          <tr>
            <td></td><td>10 May 2026</td>
            <td><a href="https://trendlyne.com/research-reports/stock/251/CENTUM/centum-electronics-ltd/">Centum Electronics</a></td>
            <td><a href="https://trendlyne.com/research-reports/broker/Motilal/">Motilal Oswal</a></td>
            <td>4000</td><td>4800.00</td><td>4000</td><td>20</td><td>Buy</td>
            <td><a href="https://trendlyne.com/posts/11111/old">Copy Link</a></td>
          </tr>
        </table>
        """
        rows, oldest = live_market.parse_trendlyne_reports_html(html, cutoff_iso="2026-08-30")
        self.assertEqual(oldest, "2026-05-10")
        self.assertEqual([sym for sym, _ in rows], ["CENTUM", "COFORGE"])
        centum = rows[0][1]
        self.assertEqual(centum["publisher"], "ICICI Direct")
        self.assertEqual(centum["target"], 5900.0)
        self.assertEqual(centum["stance"], "Buy")
        self.assertEqual(centum["url"], "https://trendlyne.com/posts/5858740/centum-electronics-ltd")
        self.assertNotIn("get-document/post/pdf", centum["url"])
        self.assertIn("5900", centum["title"])
        self.assertEqual(rows[1][1]["title"], "TECHNICAL PICK UPDATE- COFORGE")

    def test_parse_broker_rss_filters_social_spam_and_old_items(self):
        now = datetime.now(live_market.IST)
        recent = format_datetime(now - timedelta(days=5))
        stale = format_datetime(now - timedelta(days=150))
        xml = f"""<?xml version="1.0" encoding="UTF-8"?><rss><channel>
          <item>
            <title>Buy Centum Electronics; target of Rs 5150: Choice Institutional Equities - TradingView</title>
            <link>https://news.google.com/rss/articles/valid1</link>
            <source>TradingView</source>
            <pubDate>{recent}</pubDate>
          </item>
          <item>
            <title>Zee Business Stock Of The Day Buy Centum Electronics Tgt 4200 - Facebook</title>
            <link>https://news.google.com/rss/articles/fb1</link>
            <source>Facebook</source>
            <pubDate>{recent}</pubDate>
          </item>
          <item>
            <title>Buy Centum Electronics; target of Rs 4500: Motilal Oswal - Moneycontrol</title>
            <link>https://news.google.com/rss/articles/old1</link>
            <source>Moneycontrol</source>
            <pubDate>{stale}</pubDate>
          </item>
        </channel></rss>""".encode("utf-8")
        out = live_market.parse_broker_rss(xml, "CENTUM", "Centum Electronics", ref_price=4700.0)
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["publisher"], "Choice Institutional Equities")
        self.assertEqual(out[0]["target"], 5150.0)

    def test_merge_papers_enforces_window_dedups_and_sorts(self):
        now = datetime.now(live_market.IST)
        d_new = (now - timedelta(days=10)).strftime("%Y-%m-%d")
        d_mid = (now - timedelta(days=30)).strftime("%Y-%m-%d")
        d_old = (now - timedelta(days=140)).strftime("%Y-%m-%d")
        base = [
            {"kind": "Academic", "publisher": "NYU Stern", "title": "Valuing Firms", "date": "2009-04", "url": "https://example.com/1"},
            {"kind": "Industry", "publisher": "IEA", "title": "Old Outlook", "date": d_old, "url": "https://example.com/2"},
            {"kind": "Report", "publisher": "Unknown", "title": "Undated Note", "date": "", "url": "https://example.com/3"},
            {"kind": "Broker Research", "publisher": "ICICI Direct Research", "title": "Dup note", "date": d_mid, "target": 5900.0, "url": ""},
        ]
        live = [
            {"kind": "Broker Research", "publisher": "ICICI Direct", "title": "Centum Buy", "date": d_mid, "target": 5900.0, "url": "https://trendlyne.com/posts/5858740/centum-electronics-ltd"},
            {"kind": "Broker Research", "publisher": "Choice Institutional Equities", "title": "Centum Note", "date": d_new, "target": 5150.0, "url": "https://news.google.com/rss/articles/1"},
        ]
        merged = live_market.merge_papers(base, live, ref_price=4700.0, window_days=100)
        self.assertEqual(len(merged), 2)
        self.assertEqual([r["date"] for r in merged], [d_new, d_mid])
        self.assertEqual(merged[1]["url"], "https://trendlyne.com/posts/5858740/centum-electronics-ltd")


if __name__ == "__main__":
    unittest.main()
