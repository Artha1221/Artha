"""Reviewed issuer evidence must survive re-export and remain available in fundamentals."""
import sys
import json
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT/'ecc/web'),str(ROOT/'ecc/data_export')]
from export_research import bank_page, FINANCIAL_SERVICES, IT_ORDER, export_reviewed_sources
from public_snapshot import snapshot
from research_scenarios import public_config


class ReviewedStatementsTests(unittest.TestCase):
    def test_published_reviewed_map_matches_every_source_fixture(self):
        stored=json.loads((ROOT/'ecc/web/data/reviewed_source_facts.json').read_text(encoding='utf-8'))
        fixtures={}
        for file in (ROOT/'ecc/data_export/reviewed_sources').glob('*.json'):
            fixture=json.loads(file.read_text(encoding='utf-8'))
            fixtures[fixture['symbol']]=fixture
        self.assertEqual(stored,fixtures,'Rebuild the reviewed-source export after changing fixtures')

    def test_source_review_limits_reach_the_scenario_starting_assumptions(self):
        for symbol in ('SUNPHARMA','CIPLA','DRREDDY','AUROPHARMA'):
            with self.subTest(symbol=symbol):
                facts=snapshot(symbol,'fundamentals')['data']['reviewed_source_facts']
                policy=public_config(symbol)['assumptionPolicy']['reviewed_equity_bridge']
                self.assertEqual(policy,facts['model_consequence'])
                self.assertIsNone(facts['unresolved']['freely_distributable_net_cash'])

    def test_reviewed_facts_export_verbatim_including_null_gaps_and_variances(self):
        with tempfile.TemporaryDirectory() as folder:
            exported=export_reviewed_sources(Path(folder))
            for file in (ROOT/'ecc/data_export/reviewed_sources').glob('*.json'):
                source=json.loads(file.read_text(encoding='utf-8'))
                self.assertEqual(exported[source['symbol']],source)
            stored=json.loads((Path(folder)/'reviewed_source_facts.json').read_text(encoding='utf-8'))
            self.assertEqual(stored,exported)
        facts=snapshot('ABSLAMC','fundamentals')['data']['reviewed_source_facts']
        self.assertIsNone(facts['unresolved']['distributable_corporate_surplus'])
        self.assertTrue(any(f['value'] is None for f in facts['facts']))
        variance=facts['source_variances'][0]
        self.assertEqual(variance['reported'],14.78)
        self.assertEqual(variance['derived_closing_minus_opening'],14.72)
        self.assertEqual(variance['variance'],.06)

    def test_reviewed_facts_keep_ownership_period_and_units(self):
        data=snapshot('MCX','fundamentals')['data']['reviewed_source_facts']
        assets=[f for f in data['facts'] if f['metric']=='assets' and f['period_end']=='2026-03-31']
        self.assertEqual({f['basis'] for f in assets},{'standalone','consolidated'})
        self.assertTrue(all(f['unit']=='INR crore' and f['pdf_page'] for f in assets))
        self.assertIsNone(snapshot('HDFCBANK','fundamentals')['data']['reviewed_source_facts'])

    def test_mcx_reviewed_pdf_balances_survive_future_export(self):
        sections = {s['name']:s['markdown'] for s in bank_page(FINANCIAL_SERVICES/'MCX.md',FINANCIAL_SERVICES,IT_ORDER)}
        self.assertIn('7,500.63',sections['Balance sheet'])
        self.assertIn('1367.29',sections['Balance sheet'].replace(',',''))
        self.assertIn('manually extracted',sections['Reconciliation'])
        self.assertNotIn('Filing balance_sheet: extraction unavailable',sections['Reconciliation'])
        self.assertIn('Issuer financial source',sections['Sources'])
        self.assertIn('MCX Q2/H1 FY27 issuer investor presentation',sections['Sources'])

    def test_fundamentals_include_original_balance_scope_and_restrictions(self):
        sections = {s['name']:s['markdown'] for s in snapshot('MCX','fundamentals')['data']['statements']}
        self.assertIn('March 31, 2026',sections['Balance sheet'])
        self.assertIn('675.90',sections['Balance sheet'])
        self.assertIn('not all distributable',sections['Balance sheet'])
