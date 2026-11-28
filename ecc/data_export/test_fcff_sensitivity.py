"""Unsupported terminal points must not break source tables or fabricate reverse solutions."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parent))
from metals_view import equity_bridge,grid,implied_margin,value
from datetime import date


class FCFFSensitivityTests(unittest.TestCase):
    def test_equity_bridge_preserves_missing_versus_reported_zero(self):
        end = date(2026, 3, 31)
        series = {tag:{(None,end):0} for tag in ('BorrowingsCurrent','BorrowingsNoncurrent',
                  'CashAndCashEquivalents','BankBalanceOtherThanCashAndCashEquivalents',
                  'CurrentInvestments','NonControllingInterest')}
        self.assertEqual(equity_bridge(series,end),(0,0,False,[]))
        del series['CurrentInvestments']
        net_debt,minority,derived,missing = equity_bridge(series,end)
        self.assertIsNone(net_debt)
        self.assertEqual(minority,0)
        self.assertFalse(derived)
        self.assertEqual(missing,['CurrentInvestments'])

    def test_missing_minority_needs_both_reported_equity_components(self):
        end = date(2026, 3, 31)
        series = {tag:{(None,end):0} for tag in ('BorrowingsCurrent','BorrowingsNoncurrent',
                  'CashAndCashEquivalents','BankBalanceOtherThanCashAndCashEquivalents','CurrentInvestments')}
        series['Equity'] = {(None,end):2399.59}
        self.assertTrue(equity_bridge(series,end)[3])
        series['EquityAttributableToOwnersOfParent'] = {(None,end):2399.59}
        self.assertEqual(equity_bridge(series,end),(0,0,True,[]))
        series['EquityAttributableToOwnersOfParent'][(None,end)] = 2399.58
        self.assertAlmostEqual(equity_bridge(series,end)[1],.01)

    def test_grid_keeps_supported_cells_and_marks_loss_terminals_unavailable(self):
        table=grid([.05,.20],[0],'Margin','Growth',
                   lambda margin,growth:value(1000,margin,margin,growth,.10,1,.20,.10,0,0,10,terminal_g=0)[0])
        self.assertIn('Unavailable',table)
        self.assertIn('75',table)

    def test_reverse_margin_does_not_invent_an_unsupported_loss_terminal_solution(self):
        args=(1000,.20,.20,0,.10,1,.20,.10,0,0,10)
        target=value(*args)[0]
        self.assertAlmostEqual(implied_margin(target,args),.20)
        self.assertIsNone(implied_margin(-100,args))
        self.assertIsNone(implied_margin(1e10,args))


if __name__=='__main__':
    unittest.main()
