import unittest

from ecc.api.test_public_research import request
from api.pages import handler as Pages
from api_keys import PLANS
from site_services import pricing_page


class PricingTests(unittest.TestCase):
    def test_pricing_route_matches_template(self):
        html = pricing_page()
        status, _, body = request('/pricing', handler_class=Pages)
        self.assertEqual(status, 200)
        self.assertEqual(body.decode(), html)
        for marker in ('<main id="main" class="dev plans">', 'Pricing<span>.</span>',
                       'href="/developer.css"', 'href="/api-docs">API docs',
                       'Included in every plan', 'Plan details', 'id="site-foot"'):
            self.assertIn(marker, html)
        self.assertEqual(html.count('<svg class="tier-wave"'), 3)
        self.assertEqual(html.count('<details>'), 3)

    def test_cards_show_plan_limits_and_actions(self):
        html = pricing_page()
        for plan_id, price, href, label in (
            ('free', '₹0', '/signup', 'Create free account'),
            ('pro', '₹399', '/api-docs?plan=Pro#beta-waitlist', 'Upgrade to Pro'),
            ('builder', '₹1,999', '/api-docs?plan=Ultra#beta-waitlist', 'Upgrade to Ultra'),
        ):
            with self.subTest(plan=plan_id):
                plan = PLANS[plan_id]
                card = html.split(f"<h2>{plan['name']}</h2>", 1)[1].split('</article>', 1)[0]
                self.assertIn(f'<p class="price">{price}', card)
                self.assertIn(f'href="{href}">{label}</a>', card)
                self.assertIn(f"<dt>API requests / day</dt><dd>{plan['api_daily_limit']:,}</dd>", card)
                self.assertIn(f"<dt>Excel exports / day</dt><dd>{plan['export_daily_limit']:,}</dd>", card)
                self.assertIn(f"<dt>Active API keys</dt><dd>{plan['max_keys']}</dd>", card)
                self.assertIn('<dt>MCP server</dt>', card)
                self.assertIn('<dd>Included</dd>' if plan['mcp_access'] else '—</span>', card)
