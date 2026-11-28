"""Local browser regression checks; uses the existing Playwright QA environment."""
import json
import mimetypes
import os
import sys
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
from unittest.mock import patch

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / 'ecc/web'
sys.path.insert(0, str(WEB))
from api.pages import handler as Pages
from api.research import handler as Research
from site_pages import SITE


class Local(Research, Pages):
    def log_message(self, *args):
        pass

    def do_POST(self):
        # The test origin stands in for production; HTTP unit tests verify origin rejection.
        if self.headers.get('Origin'):
            self.headers.replace_header('Origin', SITE)
        return Research.do_POST(self)

    def do_GET(self):
        path = urlsplit(self.path).path
        if path.startswith('/api/research/'):
            return Research.do_GET(self)
        if path == '/api/site/config':
            return self.reply(200, {'csrf': 'local', 'signedIn': False, 'analyticsId': '', 'googleClientId': ''})
        file = (WEB / path.lstrip('/')).resolve()
        if file.is_relative_to(WEB) and file.is_file() and file.suffix in ('.css', '.js', '.woff2', '.svg', '.png'):
            body = file.read_bytes()
            self.send_response(200)
            self.send_header('Content-Type', mimetypes.guess_type(file.name)[0])
            self.end_headers()
            self.wfile.write(body)
            return
        return Pages.do_GET(self)


def run():
    evidence = ROOT / 'deliverables/site-fixes-2026-11-05'
    evidence.mkdir(exist_ok=True)
    axe_file = ROOT / '.codex-work/artha-prototype/qa-tools/node_modules/axe-core/axe.min.js'
    axe = axe_file.read_text(encoding='utf-8') if axe_file.exists() else None
    reports = []
    with patch('site_services.accounts_ready', return_value=False), patch('site_services.contact_ready', return_value=False), patch('api.pages.session_user', return_value=None):
        server = ThreadingHTTPServer(('127.0.0.1', 0), Local)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f'http://127.0.0.1:{server.server_port}'
        try:
            with sync_playwright() as p:
                executable = r'C:\Program Files\Google\Chrome\Application\chrome.exe' if os.name == 'nt' else None
                browser = p.chromium.launch(executable_path=executable)
                try:
                    for width in (1440, 768, 390, 320):
                        context = browser.new_context(viewport={'width': width, 'height': 900}, reduced_motion='reduce')
                        context.route('**/*', lambda r: r.continue_() if r.request.url.startswith(base + '/') else r.abort())
                        page = context.new_page()
                        errors = []
                        page.on('pageerror', lambda e: errors.append(str(e)))

                        def visit(path):
                            page.goto(base + path)
                            expect(page.locator('#main')).to_be_visible()

                        def fit():
                            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), (width, page.url)

                        def accessible():
                            if axe:
                                page.evaluate(axe)
                                violations = page.evaluate("async () => (await axe.run(document, {runOnly: {type: 'tag', values: ['wcag2a','wcag2aa','wcag21aa']}})).violations.map(v => ({id: v.id, targets: v.nodes.map(n => n.target)}))")
                                assert not violations, (width, page.url, violations)

                        def section(name):
                            if not page.locator('.cr-library').is_visible():
                                page.get_by_role('button', name='All research').click()
                            if width <= 680:
                                page.locator('#research-section').select_option(name)
                            else:
                                button = page.locator('[data-section="' + name + '"]')
                                button.locator('..').evaluate('(e) => e.open = true')
                                button.click()
                            expect(page.locator('#company-content')).to_have_attribute('data-research-view', name)

                        visit('/search?q=HDFC')
                        expect(page.locator('#result-count')).to_contain_text('matching')
                        page.locator('#clear-filters').click()
                        expect(page.locator('#company-search')).to_have_value('')
                        expect(page.locator('#result-count')).to_have_text('527 companies')
                        page.locator('#company-search').fill('Birlasoft')
                        expect(page.locator('#result-count')).to_contain_text('1 company')
                        for selector in ('[data-watch]', '[data-compare]'):
                            button = page.locator(selector).first
                            box = button.bounding_box()
                            assert box and box['x'] >= 0 and box['x'] + box['width'] <= width, (width, selector, box)
                            button.click()
                            expect(button).to_have_attribute('aria-pressed', 'true')
                        fit()
                        accessible()
                        if width in (1440, 390):
                            page.screenshot(path=str(evidence / f'{width}-search.png'), full_page=True)

                        visit('/watchlist/')
                        expect(page.locator('#company-list')).to_contain_text('Birlasoft')
                        page.locator('#sector').select_option('Healthcare')
                        expect(page.locator('#company-list')).to_contain_text('No companies match these filters.')
                        assert 'watchlist is empty' not in page.locator('#company-list').inner_text()
                        page.locator('#clear-filters').click()
                        page.locator('#clear-watch').click()
                        expect(page.locator('#company-list')).to_contain_text('Your watchlist is empty.')

                        visit('/compare/')
                        page.locator('#load-peers').click()
                        expect(page.locator('.compare-table')).to_be_visible()
                        fit()

                        visit('/companies/BSOFT')
                        expect(page.locator('.cr-identity h1')).to_contain_text('Birlasoft')
                        expect(page.locator('#valuation-overview')).to_contain_text('Intrinsic value')
                        expect(page.locator('.cr-coverage')).to_have_count(0)
                        fit()
                        accessible()
                        if width in (1440, 390):
                            page.screenshot(path=str(evidence / f'{width}-company.png'), full_page=True)
                        expect(page.locator('[data-ind="macd"]')).not_to_be_visible()
                        page.locator('.cr-price-tools > summary').click()
                        page.locator('.indicator-controls summary').click()
                        expect(page.locator('.indicator-help')).to_contain_text('relative strength index')
                        page.locator('[data-ind="macd"]').check()
                        expect(page.locator('#price-data')).to_contain_text('SIGNAL')
                        section('Observations')
                        expect(page).to_have_url(base + '/companies/BSOFT#Observations')
                        expect(page.locator('#company-content')).to_have_attribute('data-research-view', 'Observations')
                        section('Scenario lab')
                        expect(page.locator('.scenario-number')).to_have_text('₹360.04')
                        page.locator('[name="usd_growth"]').fill('8')
                        page.locator('#calculate').click()
                        expect(page.locator('.scenario-number')).not_to_have_text('₹360.04')
                        page.locator('#reset-scenario').click()
                        expect(page.locator('.scenario-number')).to_have_text('₹360.04')

                        visit('/companies/HDFCBANK#Quarterly')
                        expect(page.locator('#company-content')).to_have_attribute('data-research-view', 'Quarterly')
                        expect(page.locator('.research-copy table').first).to_be_attached()
                        assert '| Q3FY25 |' not in page.locator('.research-copy').inner_text()
                        section('Sources')
                        page.reload()
                        expect(page.locator('#company-content')).to_have_attribute('data-research-view', 'Sources')
                        section('Quarterly')
                        page.go_back()
                        expect(page.locator('#company-content')).to_have_attribute('data-research-view', 'Sources')
                        fit()

                        visit('/companies/RELIANCE')
                        expect(page.locator('.cr-coverage')).to_contain_text('Core listing')
                        assert not page.locator('.cr-library-nav [data-section="Observations"]').count()
                        section('Scenario lab')
                        expect(page.locator('#company-content')).to_contain_text('Scenario lab unavailable')
                        assert not page.locator('#scenario-form').count()
                        page.get_by_role('button', name='Close research library').click()
                        page.locator('.cr-actions [data-compare]').click()
                        expect(page.locator('#toast')).to_contain_text('Published financial statements are needed')
                        fit()

                        visit('/account/reset')
                        assert 'Request a recovery link' not in page.locator('main').inner_text()
                        expect(page.locator('main a[href="/companies"]')).to_be_visible()
                        expect(page.locator('main a[href="mailto:cloveapi12@gmail.com"]')).to_be_visible()
                        visit('/contact')
                        expect(page.locator('main a[href="mailto:cloveapi12@gmail.com"]')).to_be_visible()
                        visit('/privacy')
                        expect(page.get_by_role('navigation', name='Privacy policy sections')).to_be_visible()
                        page.get_by_role('navigation', name='Privacy policy sections').get_by_role('link', name='Sessions', exact=True).click()
                        expect(page).to_have_url(base + '/privacy#sessions')
                        page.route('**/api/site/config', lambda r: r.fulfill(json={'csrf': 'local', 'signedIn': False, 'analyticsId': 'G-LOCALTEST', 'googleClientId': ''}))
                        visit('/')
                        expect(page.locator('#cookie-choice')).to_be_visible()
                        headline = page.locator('.hero h1')
                        expect(headline).to_have_text('Artha. A better way to analyze.')
                        expect(page.locator('.hero-market')).to_be_visible()
                        expect(page.locator('.hero input[type="search"]')).to_have_count(0)
                        expect(page.locator('.masthead a[href="/search"]')).to_be_visible()
                        hero_title = headline.bounding_box()
                        consent = page.locator('#cookie-choice').bounding_box()
                        assert not (hero_title['x'] < consent['x'] + consent['width'] and consent['x'] < hero_title['x'] + hero_title['width'] and hero_title['y'] < consent['y'] + consent['height'] and consent['y'] < hero_title['y'] + hero_title['height']), (width, hero_title, consent)
                        page.locator('#cookie-choice').get_by_role('button', name='Decline').click()
                        fit()
                        assert not errors, (width, errors)
                        reports.append({'width': width, 'passed': True, 'javascript_errors': errors, 'axe': 'passed' if axe else 'not installed'})
                        context.close()
                finally:
                    browser.close()
        finally:
            server.shutdown()
            server.server_close()
            thread.join()
    (evidence / 'checks.json').write_text(json.dumps(reports, indent=2), encoding='utf-8')
    print(json.dumps(reports))


if __name__ == '__main__':
    run()
