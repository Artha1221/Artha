"""A missing quarter must not become a shorter year's cash-flow starting point."""
import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'test'))
from capture_it_services_official import trailing_year, mon


class TrailingYearCaptureTests(unittest.TestCase):
    def setUp(self):
        self.ends = [date(2025, 9, 30), date(2025, 12, 31), date(2026, 3, 31), date(2026, 6, 30)]
        self.q = {mon(e): {'Sales': sales, 'Operating Profit': op, 'Net Profit': profit}
                  for e, sales, op, profit in zip(self.ends, [2715, 2604, 2831, 3080], [888, 890, 934, 1255], [689, 583, 751, 902])}

    def test_complete_year_is_order_independent(self):
        values, count = trailing_year(self.q, list(reversed(self.ends)))
        self.assertEqual((values['Sales'], values['Operating Profit'], count), (11230, 3967, 4))

    def test_blank_march_does_not_sum_three_quarters(self):
        self.q['Mar 2026']['Sales'] = None
        values, count = trailing_year(self.q, self.ends)
        self.assertEqual(count, 0)
        self.assertTrue(all(v is None for v in values.values()))

    def test_missing_period_cannot_pull_in_an_older_quarter(self):
        ends = [date(2025, 6, 30), *self.ends[:2], self.ends[-1]]
        self.q['Jun 2025'] = self.q['Mar 2026']
        values, count = trailing_year(self.q, ends)
        self.assertEqual(count, 0)
        self.assertIsNone(values['Sales'])

    def test_missing_profit_does_not_create_partial_pe_denominator(self):
        self.q['Mar 2026']['Net Profit'] = None
        values, count = trailing_year(self.q, self.ends)
        self.assertEqual((values['Sales'], count), (11230, 4))
        self.assertIsNone(values['Net Profit'])

    def test_invalid_core_cells_and_incomplete_year_are_unavailable(self):
        for value in (float('nan'), float('inf'), True):
            with self.subTest(value=value):
                self.q['Mar 2026']['Operating Profit'] = value
                self.assertEqual(trailing_year(self.q, self.ends)[1], 0)
        self.assertEqual(trailing_year(self.q, self.ends[:3])[1], 0)
