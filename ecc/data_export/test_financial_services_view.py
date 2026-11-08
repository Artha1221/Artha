"""Reporting scope, calibrated metrics and full Financial Services publication coverage."""
import json
import re
import unittest
from datetime import date

import nse
from financial_services_view import FOLDER, ROOT, financials, first, periods, profiles, series, valuation


class FinancialServicesTests(unittest.TestCase):
    def test_all_registered_businesses_have_evidence_and_exports(self):
        members = profiles()
        self.assertEqual(len(members),72)
        self.assertEqual({p.stem for p in (FOLDER/'inputs').glob('*.json')},set(members))
        required = {'Summary','Profile and quote','Observations','Peer screen','Annual','Quarterly',
                    'Balance sheet','Cash flow','Research','Forecast','Valuation','Scenarios','Reconciliation','Sources'}
        for symbol,profile in members.items():
            text = (FOLDER/f'{symbol}.md').read_text(encoding='utf-8')
            self.assertTrue({'Summary','Observations','Sources'} <= set(re.findall(r'^## (.+)$',text,re.M)),symbol)
            self.assertIn('2026-11-07',text,symbol)
            self.assertNotRegex(text,r'\]\[[^\]]+\]',symbol)
            self.assertRegex(text,r'\]\(https://',symbol)
            data = json.loads((FOLDER/'inputs'/f'{symbol}.json').read_text(encoding='utf-8'))
            self.assertEqual(data['symbol'],symbol)
            self.assertEqual(data['checked'],'2026-11-07')
            self.assertLessEqual(max(data['filings']),'2026-11-07')
            self.assertTrue(periods(series(data),profile),symbol)
            report = json.loads((ROOT/'ecc/web/data/research'/f'{symbol}.json').read_text(encoding='utf-8'))
            names = [s['name'] for s in report['sections']]
            self.assertEqual(len(names),len(set(names)),symbol)
            self.assertTrue(required <= set(names),(symbol,required-set(names)))
            self.assertGreater(len(set(names)-required),2,symbol)
        registry = json.loads((ROOT/'ecc/web/data/registry.json').read_text(encoding='utf-8'))
        self.assertEqual(sum(r[2]=='Financial Services' and r[4] for r in registry),98)

    def test_lender_funding_is_not_industrial_operating_margin(self):
        data = json.loads((FOLDER/'inputs/BAJFINANCE.json').read_text(encoding='utf-8'))
        facts = series(data)
        self.assertAlmostEqual(nse.year(facts,'FinanceCosts',date(2026,3,31)),28665.95)
        self.assertAlmostEqual(nse.year(facts,'ProfitOrLossAttributableToOwnersOfParent',date(2026,3,31)),19017.39)
        annual = financials(data,profiles()['BAJFINANCE']).split('## Annual',1)[1].split('## Balance sheet',1)[0]
        self.assertIn('Impairment of financial instruments',annual)
        self.assertNotIn('OPM %',annual)
        self.assertNotIn('ROCE',annual)
        self.assertIsNone(first(facts,nse.year,date(2026,3,31),['MissingTag']))
        self.assertIn('residual income',valuation(profiles()['BAJFINANCE']))

    def test_insurer_premiums_and_calendar_year_are_preserved(self):
        members = profiles()
        life = json.loads((FOLDER/'inputs/HDFCLIFE.json').read_text(encoding='utf-8'))
        self.assertEqual(life['basis'],'Standalone')
        self.assertAlmostEqual(nse.year(series(life),'GrossPremiumIncome',date(2026,3,31)),79387.07)
        self.assertIn('embedded value',valuation(members['HDFCLIFE']).lower())
        crisil = json.loads((FOLDER/'inputs/CRISIL.json').read_text(encoding='utf-8'))
        ends = periods(series(crisil),members['CRISIL'])
        self.assertTrue(ends)
        self.assertTrue(all(e.month==12 for e in ends))
        self.assertIn(date(2025,12,31),ends)
        aavas = json.loads((FOLDER/'inputs/AAVAS.json').read_text(encoding='utf-8'))
        self.assertEqual(aavas['basis'],'Standalone')
        self.assertEqual(max(aavas['filings']),'2026-09-30')


if __name__ == '__main__':
    unittest.main()
