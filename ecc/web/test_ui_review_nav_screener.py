"""Founder review regressions for the shared header and screener."""
import re
import unittest
from pathlib import Path


WEB = Path(__file__).resolve().parent


class NavScreenerTests(unittest.TestCase):
    def test_search_and_link_order(self):
        nav = (WEB / 'nav.html').read_text(encoding='utf-8')
        links = nav.split('id="site-links"', 1)[1].split('</nav>', 1)[0]
        self.assertLess(links.index('class="locator at-top"'), links.index('<a '))
        self.assertEqual(re.findall(r'<a [^>]*href="([^"]+)"', links),
                         ['/screener', '/ipos', '/api-docs', '/watchlist', '/login'])
        self.assertIn('href="/screener" class="screener-nav"', links)
        self.assertIn('href="/ipos" class="ipos-nav"', links)

    def test_mobile_search_hides_navigation(self):
        css = (WEB / 'shell.css').read_text(encoding='utf-8')
        mobile = css.split('@media(max-width:1050px){')[-1].split('@media', 1)[0]
        rule = re.search(r':has\(\.locator\.at-top\.is-open\)([^{}]+)\{visibility:hidden', mobile)
        self.assertIsNotNone(rule)
        for link in ('.screener-nav', '.ipos-nav', '.api-nav', '.saved-nav', '.account-link'):
            self.assertIn(link, rule[1])

    def test_current_screener_theme(self):
        css = (WEB / 'screener.css').read_text(encoding='utf-8')
        for token in ('background: #0c0b0a', '--ar-surface: #151311', '--ar-ink: var(--ivory)',
                      '--ar-accent: var(--artha-green)', '--font-ui: Hanken', '--font-mono: "IBM Plex Mono"'):
            self.assertIn(token, css)

    def test_screener_company_names_and_controls(self):
        js = (WEB / 'screener.js').read_text(encoding='utf-8')
        for token in ('Research coverage', 'data-cov', 'sc-meta', 'Snapshot close date', 'sc-dot-full'):
            self.assertNotIn(token, js)
        link = js.split('class="sc-co-link"', 1)[1].split('</a>', 1)[0]
        self.assertIn('href="/companies/${encodeURIComponent(r.symbol)}"', link)
        self.assertIn('<b>${esc(r.name)}</b>', link)
        self.assertNotIn('<small', link)

    def test_footer_rail_and_disclosure(self):
        layout = (WEB / 'layout.html').read_text(encoding='utf-8')
        footer = layout.split('id="site-foot"', 1)[1]
        rail = footer.split('<div class="rail">', 1)[1].split('</div>', 1)[0]
        self.assertEqual(re.findall(r'<a\b.*?</a>', rail, re.S), [
            '<a class="wordmark" href="/"><svg><use href="#lines"/></svg>Artha</a>',
            '<a href="#top" aria-label="Back to top">Back to top</a>',
        ])
        mini = footer.split('<div class="mini-print">', 1)[1].split('</div>', 1)[0]
        self.assertIn('Artha is not a SEBI-registered Research Analyst or Investment Adviser.', mini)
        self.assertEqual(re.findall(r'href="([^"]+)"', mini),
                         ['/companies', '/sectors', '/compare', '/feedback', '/privacy', '/contact'])
        self.assertIn('data-cookie-settings', mini)
