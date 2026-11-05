"""IT-sector capture, reporting-calendar and research-coverage regressions."""
import json
import re
import unittest
from datetime import date
from unittest.mock import patch

import nse
from it_services_view import FOLDER, ROOT, financials, profiles, ratio, series


class ITServicesTests(unittest.TestCase):
    def test_fiscal_year_context_is_calendar_aware(self):
        xml=b'''<xbrl xmlns:n="urn:test"><n:context id="FourD"><n:period><n:startDate>2026-01-01</n:startDate><n:endDate>2026-12-31</n:endDate></n:period></n:context><n:RevenueFromOperations contextRef="FourD" unitRef="INR">10000000</n:RevenueFromOperations></xbrl>'''
        with patch('nse.get',return_value=xml):
            calendar=nse.facts('test',date(2026,12,31),fiscal_start_month=1)
            march=nse.facts('test',date(2026,12,31))
        self.assertEqual(nse.year(calendar,'RevenueFromOperations',date(2026,12,31)),1)
        self.assertIsNone(nse.year(march,'RevenueFromOperations',date(2026,12,31)))
        self.assertEqual(march['RevenueFromOperations'][(date(2026,4,1),date(2026,12,31))],1)

    def test_all_registered_it_companies_have_sourced_views(self):
        members=profiles()
        self.assertEqual(len(members),24)
        self.assertEqual({p.stem for p in (FOLDER/'inputs').glob('*.json')},set(members))
        needed={'Summary','Observations','Talent and delivery','Demand and deal conversion','Business mix and clients','Cash conversion and contract assets','Prospects and risks','Sources'}
        for symbol in members:
            text=(FOLDER/f'{symbol}.md').read_text(encoding='utf-8')
            self.assertTrue(needed<=set(re.findall(r'^## (.+)$',text,re.M)),symbol)
            self.assertNotRegex(text,r'\]\[[^\]]+\]',symbol)
            self.assertIn('2026-11-05',text,symbol)
            self.assertRegex(text,r'\]\(https://',symbol)
            data=json.loads((FOLDER/'inputs'/f'{symbol}.json').read_text(encoding='utf-8'))
            self.assertLessEqual(max(data['filings']),'2026-11-05')
            self.assertTrue(all(u.startswith('https://nsearchives.nseindia.com/') for u in data['filings'].values()))
            self.assertEqual(data['basis'],'Standalone' if symbol=='TATAELXSI' else 'Consolidated')
            rendered=financials(data)
            for section in ('Annual','Quarterly','Cash flow','Balance sheet','Ratios','Reconciliation','Sources'):
                self.assertIn('## '+section,rendered,symbol)
            self.assertNotIn('| None |',rendered,symbol)

    def test_missing_cash_and_nonpositive_profit_are_not_zero(self):
        self.assertIsNone(ratio(None,10))
        self.assertIsNone(ratio(10,0))
        self.assertIsNone(ratio(10,-5))
        self.assertEqual(ratio(-5,10),-.5)
        data=json.loads((FOLDER/'inputs/BSOFT.json').read_text(encoding='utf-8'))
        self.assertAlmostEqual(nse.year(series(data),'RevenueFromOperations',date(2026,3,31)),5309.958)
        data['series'].pop('PurchaseOfIntangibleAssetsClassifiedAsInvestingActivities',None)
        cash=financials(data).split('## Cash flow',1)[1].split('## Ratios',1)[0]
        self.assertRegex(cash,r'FCF .*\| Not captured')

    def test_exported_coverage_and_unique_sections(self):
        rows=json.loads((ROOT/'ecc/web/data/registry.json').read_text(encoding='utf-8'))
        self.assertEqual(sum(r[3]=='IT_SERVICES' and r[4] for r in rows),24)
        for symbol in profiles():
            report=json.loads((ROOT/'ecc/web/data/research'/f'{symbol}.json').read_text(encoding='utf-8'))
            names=[s['name'] for s in report['sections']]
            self.assertEqual(len(names),len(set(names)),symbol)
            self.assertTrue({'Annual','Quarterly','Cash flow','Balance sheet','Talent and delivery','Demand and deal conversion','Valuation','Sources'}<=set(names),symbol)
            self.assertIn('Cash conversion and contract assets',{s['title'] for s in report['sections']},symbol)
            self.assertEqual(names[-2:],['Regulation and policy','Sources'])


if __name__=='__main__':
    unittest.main()
