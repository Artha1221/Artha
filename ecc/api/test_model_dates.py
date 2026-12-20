"""New chart observations cannot silently become historical model-reference dates."""
import sys
import copy
import re
import unittest
from datetime import datetime,timezone
from unittest.mock import patch
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'ecc/web'))
from research_scenarios import public_config,calculate,config
from public_snapshot import snapshot
from research_data import company,tables


class ModelDateTests(unittest.TestCase):
    def test_partial_ttm_cannot_support_an_operating_valuation(self):
        c=copy.deepcopy(company('SUNPHARMA'))
        # Original DIVISLAB cells: three reported quarters were presented as a trailing year.
        broken={
            'Quarterly':'| INR crore | Dec 2024 | Mar 2025 | Jun 2025 | Sep 2025 | Dec 2025 | Mar 2026 | Jun 2026 |\n'
                        '| Sales | 2,319 | 2,585 | 2,410 | 2,715 | 2,604 | | 3,080 |\n'
                        '| Operating Profit | 743 | 886 | 729 | 888 | 890 | | 1,255 |',
            'Annual':'| INR crore | Mar 2026 | TTM |\n| Sales | 10,560 | 8,399 |\n'
                     '| Operating Profit | 3,441 | 3,033 |'}
        for s in c['sections']:
            if s['name'] in broken:s['markdown']=broken[s['name']]
        with patch('research_scenarios.company',return_value=c),patch('public_snapshot.company',return_value=c):
            cfg=public_config('DIVISLAB')
            self.assertIsNone(cfg['kind'])
            self.assertIn('Sales for Mar 2026 is missing or invalid',cfg['reason'])
            self.assertNotIn('baseResult',cfg)
            with self.assertRaisesRegex(ValueError,'Four|four'):
                calculate('DIVISLAB',{})
            data=snapshot('DIVISLAB','analysis')['data']
            self.assertEqual(data['interpretation'],'unavailable')
            self.assertFalse(data['intrinsic_value_available'])

    def test_operating_ttm_rejects_incomplete_periods_and_stale_totals(self):
        source=company('SUNPHARMA')
        for fault in ('missing_sales','invalid_profit','nonfinite_sales','negative_sales','short_row',
                      'duplicate_period','gap','invalid_period','three_quarters','no_ttm',
                      'partial_count','stale_sales','stale_profit','stale_margin'):
            with self.subTest(fault=fault):
                c=copy.deepcopy(source)
                section=next(s for s in c['sections'] if s['name']==('Annual' if fault in
                    ('no_ttm','partial_count','stale_sales','stale_profit') else 'Model assumptions' if fault=='stale_margin' else 'Quarterly'))
                if fault=='partial_count':
                    section['markdown']+='\nTTM sums only 3 reported quarters, not a trailing year.'
                elif fault=='stale_margin':
                    section['markdown']=re.sub(r'last four quarters \([\d.]+%\)','last four quarters (40.0%)',section['markdown'])
                else:
                    table=tables(section['markdown'])[0]
                    sales=next(r for r in table if r[0]=='Sales')
                    profit=next(r for r in table if r[0]=='Operating Profit')
                    if fault=='missing_sales':sales[-2]=''
                    elif fault=='invalid_profit':profit[-2]='unavailable'
                    elif fault=='nonfinite_sales':sales[-1]='NaN'
                    elif fault=='negative_sales':sales[-1]='-1'
                    elif fault=='short_row':sales.pop()
                    elif fault=='duplicate_period':table[0][-2]=table[0][-1]
                    elif fault=='gap':table[0][-2]='Mar 2026'
                    elif fault=='invalid_period':table[0][-1]='Jul 2026'
                    elif fault=='three_quarters':table=[r[:1]+r[-3:] for r in table]
                    elif fault=='no_ttm':table[0][-1]='Mar 2027'
                    elif fault=='stale_sales':sales[-1]='1'
                    elif fault=='stale_profit':profit[-1]='1'
                    section['markdown']='\n'.join('| '+' | '.join(r)+' |' for r in table)
                with patch('research_scenarios.company',return_value=c):
                    cfg=public_config('SUNPHARMA')
                    self.assertIsNone(cfg['kind'])
                    self.assertIn('Operating FCFF is unavailable',cfg['reason'])
                    self.assertNotIn('baseResult',cfg)
                    with self.assertRaises(ValueError):calculate('SUNPHARMA',{})

    def test_complete_operating_ttm_preserves_the_saved_inputs_and_value(self):
        cfg=config('SUNPHARMA')
        self.assertEqual(cfg['kind'],'Operating FCFF')
        self.assertEqual(cfg['args'][0],61631)
        self.assertAlmostEqual(calculate('SUNPHARMA',{})['value'],712.0999582577753)

    def test_quote_age_changes_at_india_midnight_instead_of_utc_midnight(self):
        from research_data import company
        c={**company('HDFCBANK'),'bars':[[int(datetime(2026,11,17,tzinfo=timezone.utc).timestamp()),1,1,1,1,0]]}
        for clock,expected in [('2026-11-17T18:29:59+00:00',0),('2026-11-17T18:30:00+00:00',1),
                               ('2026-11-18T00:00:00+00:00',1)]:
            class Clock(datetime):
                @classmethod
                def now(cls,tz=None):
                    return datetime.fromisoformat(clock).astimezone(tz or timezone.utc)
            with self.subTest(clock=clock),patch('public_snapshot.datetime',Clock),patch('public_snapshot.company',return_value=c):
                meta=snapshot('HDFCBANK','prices')['meta']
                self.assertEqual(meta['quote_age_calendar_days'],expected)
                self.assertEqual(meta['quote_age_timezone'],'Asia/Kolkata')
                self.assertEqual(meta['quote_as_of'],'2026-11-17')

    def test_loss_stress_discloses_terminal_dependence_and_unverified_capital(self):
        result=calculate('HDFCBANK',{'nim_shift':-1,'credit_shift':3})
        diagnostics=result['diagnostics']
        self.assertAlmostEqual(diagnostics['terminal_contribution_to_dividend_value'],1)
        self.assertEqual(diagnostics['capital_feasibility_status'],'unverified')
        self.assertGreater(diagnostics['minimum_accounting_capital_proxy'],0)

    def test_model_quotes_retain_their_own_dates(self):
        for symbol,date in [('BSOFT','2026-10-26'),('HDFCBANK','2026-10-30'),('AAVAS','2026-09-30')]:
            with self.subTest(symbol=symbol):
                cfg=public_config(symbol)
                self.assertEqual(cfg['referenceDates']['quote'],date)
                self.assertEqual(calculate(symbol,{})['priceDate'],date)
                payload=snapshot(symbol,'analysis')
                self.assertEqual(payload['data']['model_reference_dates']['quote'],date)
                self.assertNotEqual(payload['meta']['quote_as_of'],date)

    def test_unknown_valuation_date_is_not_filled_from_quote_or_annual_period(self):
        cfg=public_config('BSOFT')
        self.assertEqual(cfg['referenceDates']['financial_statement'],'2026-03-31')
        self.assertIsNone(cfg['referenceDates']['valuation'])
        self.assertIn('No stub-period',cfg['note'])
        self.assertIn('not a reconciled current valuation',cfg['note'])
        lender=public_config('AAVAS')['referenceDates']
        self.assertEqual(lender['valuation'],lender['financial_statement'])


if __name__=='__main__':
    unittest.main()
