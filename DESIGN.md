# Artha Current

The production templates and assets live in `ecc/web`. The homepage, company reports, watchlist, account flows and API overview share `layout.html`, `nav.html`, `shell.css`, `shell.js` and `shared.css`. The public routes are assembled by `site_pages.py` and `api/pages.py`. Extend the shared shell for new pages.

## Visual language

- Use Hanken for text and figures, Newsreader for the opening message and tabular figures for comparisons. Fonts are self-hosted.
- Use the charcoal canvas, ivory text and green controls from the shared tokens. Use `--rise`, `--fall` and `--flat` for direction. Pair colour with a value, sign or label.
- Keep content aligned with the main rail. Preserve legibility at 320, 390 and 1280 pixels. Scroll wide statements within their own container.
- Use pill controls, visible focus, a light lift on hover and a short press response. Honour reduced motion and the landing page pause control.
- Company search expands in place. Keep it blank until the visitor types. Show financial information within its research tab. Label periods, units and sources where the numbers appear.
- Keep client-specific data out of cacheable pages. Use the existing same-origin account endpoints, public research handlers and authenticated API. The reviewer, local database and preview server are development-only.

## Regression checks

Run the JavaScript tests from `ecc/web` with `node --test *.test.mjs`. Run the web and API Python suites from the repository root with the web requirements installed. Check the full directory against the published registry, a company without a valuation model, a partial-coverage listing, and a symbol containing an ampersand. Verify recovery, API key management, saved companies and mobile navigation before promotion.
