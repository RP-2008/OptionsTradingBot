import unittest
from datetime import date, timedelta
from decimal import Decimal

from options_monitor.eod_screen import DailyBar, osi_root, screen_daily_bars


TODAY = date(2026, 11, 25)
AAPL_CALL = "AAPL  270115C00200000"
AMD_PUT = "AMD   270115P00100000"


class EndOfDayScreenTests(unittest.TestCase):
    def test_discovers_roots_automatically_and_ranks_active_days(self):
        bars = [DailyBar(TODAY - timedelta(days=i), AAPL_CALL, 100)
                for i in range(1, 21)]
        bars += [DailyBar(TODAY, AAPL_CALL, 900), DailyBar(TODAY, AMD_PUT, 50)]
        report = screen_daily_bars(bars, TODAY)
        self.assertEqual([row.root for row in report.detail_candidates], ["AAPL"])
        self.assertEqual(report.detail_candidates[0].active_day_rank.upper_fraction,
                         Decimal(1) / 21)
        self.assertEqual([row.root for row in report.unsupported_roots], ["AMD"])
        self.assertEqual(report.reviewed_roots[0].largest_contract, AAPL_CALL)

    def test_ties_count_and_no_zero_days_are_invented(self):
        bars = [DailyBar(TODAY - timedelta(days=i), AAPL_CALL,
                         900 if i == 20 else 100) for i in range(1, 21)]
        bars.append(DailyBar(TODAY, AAPL_CALL, 900))
        report = screen_daily_bars(bars, TODAY)
        self.assertEqual(report.reviewed_roots[0].active_day_rank.upper_fraction,
                         Decimal(2) / 21)
        self.assertEqual(report.detail_candidates, ())

    def test_duplicate_and_future_bars_fail_closed(self):
        row = DailyBar(TODAY, AAPL_CALL, 10)
        with self.assertRaisesRegex(ValueError, "duplicate"):
            screen_daily_bars((row, row), TODAY)
        with self.assertRaisesRegex(ValueError, "future"):
            screen_daily_bars((DailyBar(TODAY + timedelta(days=1), AAPL_CALL, 10),), TODAY)
        self.assertEqual(osi_root(AMD_PUT), "AMD")
        with self.assertRaises(ValueError):
            osi_root("AMD")


if __name__ == "__main__":
    unittest.main()
