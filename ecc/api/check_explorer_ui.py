"""Browser checks for company explorer controls, themes and responsive layouts."""
import os
import sys
import threading
from pathlib import Path
from http.server import ThreadingHTTPServer
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'ecc/api'), str(ROOT / 'ecc/web')]
from check_workspace_ui import Local


def run():
    server = ThreadingHTTPServer(('127.0.0.1', 0), Local)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f'http://127.0.0.1:{server.server_port}'
    errors = []
    try:
        with sync_playwright() as p:
            options = {'headless': True}
            if os.environ.get('ARTHA_QA_CHROMIUM'):
                options['executable_path'] = os.environ['ARTHA_QA_CHROMIUM']
            browser = p.chromium.launch(**options)
            try:
                page = browser.new_page(viewport={'width':1440, 'height':1000})
                page.on('pageerror', lambda error: errors.append(str(error)))
                def choose(group,value):
                    trigger=page.locator('#ex-'+group)
                    trigger.scroll_into_view_if_needed()
                    trigger.click()
                    page.locator('[data-ex-parent="ex-'+group+'"][data-ex-choice="'+value+'"]').click()

                for symbol in ['HDFCBANK','TCS','BSOFT','TATASTEEL','SUNPHARMA','LT','HDFCLIFE']:
                    page.goto(base+'/companies/'+symbol)
                    page.wait_for_selector('#ex-method')
                    expect(page.locator('[data-ex-tab=overview]')).to_have_attribute('aria-pressed','true')
                    assert not page.locator('.cr-library, [data-compare]').count()
                    page.select_option('#ex-market','price')
                    expect(page.locator('#ex-market-chart svg')).to_be_visible()
                    slider = page.locator('#ex-market-chart input[type=range]')
                    slider.focus()
                    slider.press('Home')
                    expect(slider).to_have_value('0')
                    choose('fundamentals','statements')
                    expect(page.locator('#ex-statement')).to_have_value('income')
                    expect(page.locator('#ex-frequency')).to_have_value('annual')
                    choose('fundamentals','profitability')
                    choose('fundamentals','solvency')
                    if symbol == 'BSOFT':
                        assert 'Borrowings / equity' in page.locator('#ex-ratio').inner_text()
                        expect(page.locator('.ex-peer-bars a').first).to_be_visible()
                    choose('fundamentals','statements')
                    page.select_option('#ex-statement','balance')
                    page.select_option('#ex-frequency','quarterly')
                    if symbol == 'HDFCLIFE':
                        assert 'Jun 2026' in page.locator('#ex-statements').inner_text()
                    if symbol == 'TCS':
                        assert 'not captured' in page.locator('#ex-statements').inner_text().lower()
                    choose('forecast','targets')
                    if page.locator('#ex-targets').count():
                        assert '₹' in page.locator('#ex-targets .bank-target-summary' if symbol=='HDFCBANK' else '#ex-targets output').inner_text()
                    choose('forecast','estimates')
                    page.select_option('#ex-est-frequency','quarterly')
                    page.locator('[data-ex-tab=overview]').click()
                    expect(page.locator('#intrinsic')).to_be_visible()
                    print('Company controls:', symbol, flush=True)

                page.goto(base+'/companies/HDFCBANK')
                page.wait_for_selector('.bank-health-strip')
                page.get_by_role('button',name='Quarterly',exact=True).click()
                expect(page.locator('[data-bank-financials]')).to_contain_text('Q2FY27')
                page.select_option('#bank-chart-metric','nii')
                assert page.locator('.bank-overlay-bar').count()==1
                page.select_option('[data-bank-balance-year]','0')
                expect(page.locator('[data-bank-balance]')).to_contain_text('FY22')
                page.select_option('[data-bank-safety]','30')
                level=page.locator('[data-bank-safety-value]').inner_text()
                page.locator('[data-bank-save-level]').click()
                expect(page.locator('[data-bank-level-status]')).to_contain_text('Saved')
                page.reload();page.wait_for_selector('.bank-health-strip')
                expect(page.locator('[data-bank-safety-value]')).to_have_text(level)
                choose('fundamentals','statements')
                page.select_option('#ex-statement-view','growth')
                expect(page.locator('#ex-statements')).to_contain_text('Change versus previous displayed period')
                page.select_option('#ex-statement-view','common')
                expect(page.locator('#ex-statements')).to_contain_text('Common size')
                choose('forecast','targets')
                page.get_by_role('button',name='High ₹925',exact=True).click()
                expect(page.locator('[data-bank-target-line="2"]')).to_have_class('is-highlighted')
                for bank_width in (390,320):
                    page.set_viewport_size({'width':bank_width,'height':900})
                    choose('fundamentals','profitability')
                    expect(page.locator('.bank-ratio-grid')).to_be_visible()
                    choose('fundamentals','solvency')
                    choose('forecast','targets')
                    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
                page.set_viewport_size({'width':1440,'height':1000})
                print('HDFC video-reference controls: passed',flush=True)

                page.goto(base+'/companies/BSOFT')
                page.wait_for_selector('#ex-method')
                original = page.locator('.ex-value-summary strong').inner_text()
                page.get_by_text('Valuation evidence & assumptions', exact=True).click()
                page.locator('#ex-valuation-form input[name=discount_rate]').fill('13')
                page.get_by_role('button',name='Recalculate cases').click()
                expect(page.locator('#ex-valuation-status')).to_contain_text('updated')
                assert page.locator('.ex-value-summary strong').inner_text() != original
                page.select_option('#ex-method','multiple')
                page.locator('#ex-valuation-form input[name=per_share]').fill('25')
                page.locator('#ex-valuation-form input[name=multiple]').fill('15')
                page.get_by_role('button',name='Recalculate cases').click()
                expect(page.locator('.ex-value-summary strong')).to_have_text('₹375')
                page.get_by_role('button',name='Reset this method').click()
                expect(page.locator('.ex-value-summary strong')).to_have_text('₹350')
                page.select_option('#ex-method','default')
                assert page.locator('#ex-valuation-form input[name=discount_rate]').input_value() == '13'
                page.get_by_role('button',name='Reset this method').click()
                expect(page.locator('.ex-value-summary strong')).to_have_text(original)
                print('Method-specific recalculation and reset: passed', flush=True)

                for width in (1440,768,390,320):
                    page.set_viewport_size({'width':width,'height':900})
                    for theme in ('light','dark'):
                        page.select_option('.research-theme',theme)
                        size = page.evaluate('({width:innerWidth,scroll:document.documentElement.scrollWidth})')
                        assert size['scroll'] <= size['width'], size
                        button=page.locator('#ex-fundamentals');button.scroll_into_view_if_needed();button.focus();button.press('ArrowDown')
                        menu=page.locator('#ex-fundamentals-menu');expect(menu).to_be_visible()
                        box=menu.bounding_box();assert box['x']>=0 and box['x']+box['width']<=width
                        page.keyboard.press('Escape');expect(menu).to_be_hidden()
                        expect(button).to_be_focused()
                        if os.environ.get('ARTHA_QA_EVIDENCE') and width in (1440,390):
                            evidence=Path(os.environ['ARTHA_QA_EVIDENCE']);evidence.mkdir(parents=True,exist_ok=True)
                            page.evaluate('scrollTo(0,0)')
                            page.screenshot(path=str(evidence/f'company-{width}-{theme}.png'),full_page=True)
                page.locator('.ex-peer').first.click()
                page.wait_for_selector('#ex-method')
                assert not page.url.endswith('/BSOFT')
                assert page.locator('html').get_attribute('data-research-theme') == 'dark'
                print('Peer navigation, theme persistence and four viewport widths: passed', flush=True)

                for path in ['/','/search','/watchlist','/account','/account/new','/account/reset','/privacy','/contact']:
                    page.goto(base+path)
                    for theme in ('light','dark'):
                        page.select_option('.research-theme',theme)
                        expect(page.locator('html')).to_have_attribute('data-research-theme',theme)
                        colors=page.evaluate('({bg:getComputedStyle(document.body).backgroundColor,ink:getComputedStyle(document.body).color})')
                        assert colors['bg'] != colors['ink'], colors
                        if path=='/':
                            artwork=page.locator('.hero-market img').get_attribute('src')
                            assert artwork==('/market-motion-light.svg' if theme=='light' else '/market-motion.svg')
                            if os.environ.get('ARTHA_QA_EVIDENCE'):
                                page.screenshot(path=str(Path(os.environ['ARTHA_QA_EVIDENCE'])/f'home-{theme}.png'))
                    print('Page themes:', path, flush=True)
                page.goto(base+'/compare')
                assert page.url.endswith('/search')
                assert not errors, errors
                print('No browser errors; legacy comparison redirects to Search.', flush=True)
            finally:
                browser.close()
    finally:
        server.shutdown()

if __name__ == '__main__':
    run()
