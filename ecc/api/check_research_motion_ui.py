"""Check shared company motion, interruption and reduced-motion behavior."""
import os
import sys
import threading
from pathlib import Path
from http.server import ThreadingHTTPServer
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'ecc/api'), str(ROOT / 'ecc/web')]
from check_workspace_ui import Local
from research_data import directory


def run():
    server = ThreadingHTTPServer(('127.0.0.1', 0), Local)
    threading.Thread(target=server.serve_forever, daemon=True).start()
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
                page.goto(f'http://127.0.0.1:{server.server_port}/companies/HDFCBANK')
                root = page.locator('[data-research-motion]')
                expect(root).to_have_attribute('data-research-motion', 'full',timeout=30000)

                def idle():
                    page.wait_for_timeout(950)
                    assert page.locator('.ex-number-visual,.ex-motion-ghost').count() == 0
                    assert root.evaluate('(e)=>e.getAnimations({subtree:true}).filter(a=>a.playState==="running").length') == 0

                def choose(group, value):
                    page.locator('#ex-'+group).click()
                    page.locator(f'[data-ex-parent="ex-{group}"][data-ex-choice="{value}"]').click()

                idle()
                page.locator('#ex-market-chart').scroll_into_view_if_needed()
                page.select_option('#ex-range', '30')
                path = page.locator('#ex-market-chart .ex-line')
                first = path.get_attribute('d')
                page.wait_for_timeout(100)
                assert path.get_attribute('d') != first, 'History must morph over time'
                idle()
                final = path.get_attribute('d')
                page.wait_for_timeout(70)
                assert path.get_attribute('d') == final

                # A moving visual readout must not expose intermediate financial data to assistive tech.
                frames = page.evaluate('''async()=>{
                    const input=document.querySelector('#ex-market-chart input[type=range]');
                    const el=document.querySelector('[data-market-readout]');
                    input.value=0;input.dispatchEvent(new Event('input',{bubbles:true}));
                    const read=()=>({semantic:el.textContent,visual:el.querySelector('.ex-number-visual')?.dataset.value??null});
                    const first=read();await new Promise(r=>setTimeout(r,40));const second=read();
                    input.value=input.max;input.dispatchEvent(new Event('input',{bubbles:true}));
                    await new Promise(r=>setTimeout(r,190));return {first,second,last:read()};
                }''')
                assert frames['first']['semantic'] == frames['second']['semantic']
                assert frames['first']['visual'] != frames['second']['visual'], frames
                assert frames['last']['visual'] is None

                for value in ['0', '91', '365', '30']:
                    page.select_option('#ex-range', value)
                idle()
                assert page.locator('#ex-range').input_value() == '30'
                assert len(page.locator('#ex-market-chart [data-series]').get_attribute('data-series')) > 20

                button=page.locator('#ex-fundamentals')
                button.click()
                menu=page.locator('#ex-fundamentals-menu')
                assert menu.evaluate('(e)=>e.getAnimations().some(a=>a.playState==="running")')
                page.keyboard.press('Escape')
                expect(button).to_be_focused()
                assert page.locator('.ex-motion-ghost [data-ex-choice]').count() == 0
                idle()
                choose('fundamentals', 'statements')
                choose('fundamentals', 'solvency')
                choose('fundamentals', 'profitability')
                expect(button).to_have_attribute('aria-pressed','true')
                idle()
                marker=page.locator('.ex-filter-track>.ex-active-indicator')
                a,b=marker.bounding_box(),button.bounding_box()
                assert abs(a['x']-b['x']) < 2 and abs(a['width']-b['width']) < 2
                page.locator('[data-ex-tab=overview]').click()

                quarter=page.locator('[data-bank-frequency=quarterly]')
                quarter.scroll_into_view_if_needed()
                idle()
                quarter.click()
                expect(quarter).to_have_attribute('aria-pressed','true')
                assert page.locator('[data-bank-financials]').evaluate('(e)=>e.getAnimations({subtree:true}).some(a=>a.playState==="running")')
                expect(page.locator('[data-bank-financials]')).to_contain_text('Q2FY27')
                page.locator('[data-bank-frequency=annual]').click()
                quarter.click()
                idle()
                expect(page.locator('[data-bank-financials]')).to_contain_text('Q2FY27')

                for width in [1440, 390, 320]:
                    page.set_viewport_size({'width':width, 'height':1000})
                    for theme in ['light','dark']:
                        page.select_option('.research-theme',theme)
                        page.locator('#ex-market').scroll_into_view_if_needed()
                        page.select_option('#ex-market','pe')
                        page.select_option('#ex-market','price')
                        idle()
                        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
                        assert page.locator('[data-market-readout]').evaluate('(e)=>getComputedStyle(e).color!==getComputedStyle(e.parentElement).backgroundColor')

                page.set_viewport_size({'width':1440,'height':1000})
                page.locator('[data-cr-pause]').scroll_into_view_if_needed()
                # Pause during an active chart transition, rather than after everything has finished.
                page.evaluate('''()=>{
                    const select=document.querySelector('#ex-range');select.value='0';select.dispatchEvent(new Event('change',{bubbles:true}));
                    document.querySelector('[data-cr-pause]').click();
                }''')
                expect(root).to_have_attribute('data-research-motion','reduced')
                assert root.evaluate('(e)=>!e.researchMotion.enabled()&&e.getAnimations({subtree:true}).every(a=>a.playState!=="running")')
                assert page.locator('.ex-number-visual,.ex-motion-ghost').count() == 0
                page.locator('[data-cr-pause]').click()
                expect(root).to_have_attribute('data-research-motion','full')

                reduced=browser.new_page(reduced_motion='reduce',viewport={'width':390,'height':900})
                reduced.on('pageerror',lambda error:errors.append(str(error)))
                reduced.goto(page.url)
                reduced_root=reduced.locator('[data-research-motion]')
                expect(reduced_root).to_have_attribute('data-research-motion','reduced',timeout=30000)
                assert reduced_root.evaluate('(e)=>!e.researchMotion.enabled()&&e.getAnimations({subtree:true}).every(a=>a.playState!=="running")')
                reduced.locator('[data-cr-pause]').click()
                expect(reduced_root).to_have_attribute('data-research-motion','full')
                reduced.close()
                candidates=directory()
                symbols=['TCS','BSOFT','TATASTEEL','SUNPHARMA','LT','HDFCLIFE']
                for forward in [True,False]:
                    symbols.append(next(c['symbol'] for c in candidates if not c['coverage'] and c['forwardAvailable']==forward))
                for symbol in dict.fromkeys(symbols):
                    page.goto(f'http://127.0.0.1:{server.server_port}/companies/{symbol}')
                    expect(root).to_have_attribute('data-research-motion','full',timeout=30000)
                    expect(page.locator('.ex-filter-track>.ex-active-indicator')).to_be_attached()
                    page.select_option('#ex-market','price')
                    page.locator('#ex-market-chart').scroll_into_view_if_needed()
                    idle()
                    if page.locator('#ex-market-chart input[type=range]').count():
                        state=page.evaluate('''async()=>{
                            const input=document.querySelector('#ex-market-chart input[type=range]');
                            input.value=0;input.dispatchEvent(new Event('input',{bubbles:true}));
                            const el=document.querySelector('[data-market-readout]');
                            const semantic=el.textContent;
                            const moving=!!el.querySelector('.ex-number-visual');
                            const size=el.querySelector('.ex-number-final')?getComputedStyle(el.querySelector('.ex-number-final')).fontSize:getComputedStyle(el).fontSize;
                            await new Promise(r=>setTimeout(r,190));
                            return {moving,semantic,settled:el.textContent,size,originalSize:getComputedStyle(el).fontSize};
                        }''')
                        assert state['settled']==state['semantic'],state
                        assert state['size']==state['originalSize'],state
                        if symbol in ['TCS','BSOFT']:assert state['moving'],(symbol,state)
                    choose('fundamentals','profitability')
                    choose('forecast','targets')
                    page.locator('[data-ex-tab=overview]').click()
                    page.set_viewport_size({'width':390,'height':900})
                    for theme in ['light','dark']:
                        page.select_option('.research-theme',theme)
                        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),symbol
                    page.set_viewport_size({'width':1440,'height':1000})
                    print('Shared company motion:',symbol,flush=True)
                assert not errors,errors
                print('Shared motion: chart morphs, numeric frames, interruption, menus, filters, financial periods, themes, mobile and reduced motion passed.',flush=True)
            finally:
                browser.close()
    finally:
        server.shutdown()


if __name__ == '__main__':
    run()
