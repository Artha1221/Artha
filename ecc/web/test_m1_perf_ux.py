"""M1 company load, service pages and responsive layout regressions."""
import os
import runpy
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

WEB = Path(__file__).resolve().parent
sys.path.insert(0, str(WEB))
import site_pages
from ecc.api.test_public_research import request


def source(name):
    return (WEB / name).read_text(encoding='utf-8')


class M1PerfUxTests(unittest.TestCase):
    def test_only_explicit_live_uses_upstream_and_short_cache(self):
        fast = 'public, max-age=60, s-maxage=1800, stale-while-revalidate=86400'
        live = 'public, max-age=30, s-maxage=180, stale-while-revalidate=900'
        for query in ('', '?mode=fast', '?mode=unknown', '?mode=live'):
            with self.subTest(query=query), patch('api.research.company', return_value={}) as company:
                status, headers, _ = request('/api/research/company/TCS' + query)
                self.assertEqual(status, 200)
                company.assert_called_once_with('TCS', live=query == '?mode=live')
                self.assertEqual(headers['Cache-Control'], live if query == '?mode=live' else fast)

    def test_initial_company_request_is_fast(self):
        js = source('research.js')
        self.assertIn("get(endpoint+'?mode=fast')", js)
        self.assertNotIn('get(endpoint)', js)

    @patch('site_pages._screener_map', return_value={})
    @patch('site_pages.registry', return_value=[
        ('A', 'Alpha', 'Oil & Gas', '', True),
        ('B', 'Beta', 'Banks', '', False), ('C', 'Gamma', 'Banks', '', True)])
    def test_sector_counts_and_title(self, registry, screener):
        index = site_pages.sectors_index()
        self.assertIn('1 company (1 full research)', index)
        self.assertIn('2 companies (1 full research)', index)
        detail = site_pages.render_sector('oil-gas')
        self.assertIn('<title>Oil &amp; Gas Stocks — NSE Research &amp; Screener | Artha</title>', detail)
        self.assertIn('1 NSE company', detail)

    def test_contact_fallback_and_configured_address(self):
        for email in ('', 'help@example.org'):
            with self.subTest(email=email), patch.dict(os.environ, {'SUPPORT_EMAIL': email}, clear=True):
                contact = runpy.run_path(str(WEB / 'site_services.py'))['contact_page']
                main = contact().split('</main>')[0]
                self.assertIn('href="/feedback"', main)
                self.assertIn('mailto:' + (email or 'support@arthaa.xyz'), main)
                self.assertNotIn('id="contact-form"', main)
                os.environ.update(RESEND_API_KEY='test', CONTACT_TO='team@example.org')
                self.assertIn('id="contact-form"', contact())

    def test_service_and_navigation_colors(self):
        shared = source('shared.css')
        for token in ('ink:var(--ivory)', 'ink-2:#e1d9cc', 'rule-2:var(--separator)',
                      'accent:var(--artha-green)', 'focus:var(--artha-green)'):
            self.assertIn('--color-' + token, shared)
        self.assertIn('body.artha-chrome main a:not(.btn):not(.primary)', source('chrome-pages.css'))
        shell = source('shell.css')
        self.assertIn('#site-head .account-link{color:var(--ivory)', shell)
        self.assertIn('#site-head .account-link span{color:inherit}', shell)

    def test_chapter_overflow_and_chart_motion(self):
        report = source('report.css')
        self.assertIn('padding:0 clamp(8px,.8vw,16px)', report)
        self.assertIn('.nav-scroll.can-scroll-right{mask-image:', report.split('@media')[0])
        self.assertIn("classList.toggle('can-scroll-right'", source('research.js'))
        self.assertRegex(report, r'\.trace-line\{[^}]*stroke-dashoffset:0')
        self.assertRegex(report, r'@media\(prefers-reduced-motion:no-preference\)\{\s*#main \.trace-line\{[^}]*animation:ink-path')
        self.assertIn('to{stroke-dashoffset:0}', report)

    def test_tiles_spotlights_and_comparison_dock(self):
        css = source('company-research.css')
        self.assertRegex(css, r'\.stat-tile \.pill \{[^}]*max-width: 100%[^}]*white-space: normal')
        self.assertRegex(css, r'\.sr-spotlights \{[^}]*grid-template-columns: repeat\(4, minmax\(0, 1fr\)\)')
        self.assertIn('.sr-spotlights { grid-template-columns: repeat(2, minmax(0, 1fr))', css)
        self.assertIn('.sr-spotlights { grid-template-columns: 1fr', css)
        self.assertRegex(css, r'\.qc-dock \{[^}]*position: sticky[^}]*max-height:[^}]*overflow-y: auto')
