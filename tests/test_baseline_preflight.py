import unittest
from datetime import date

from options_monitor.baseline_preflight import market_open_window, prior_weekdays


class BaselinePreflightTests(unittest.TestCase):
    def test_weekday_count_and_daylight_saving_shift(self):
        days = prior_weekdays(date(2026, 11, 25))
        self.assertEqual(len(days), 20)
        self.assertEqual(days[-1], date(2026, 11, 24))
        self.assertTrue(all(day.weekday() < 5 for day in days))
        self.assertEqual(market_open_window(date(2026, 10, 30))[0],
                         "2026-10-30T13:30:00+00:00")
        self.assertEqual(market_open_window(date(2026, 11, 2))[0],
                         "2026-11-02T14:30:00+00:00")


if __name__ == "__main__":
    unittest.main()
