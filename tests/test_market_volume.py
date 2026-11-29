import io
import unittest
from datetime import date, timedelta
from decimal import Decimal

from options_monitor.market_volume import (
    RootDailyVolume, read_root_volume_csv, screen_root_daily_volume,
)


TODAY = date(2026, 11, 25)


class MarketVolumeTests(unittest.TestCase):
    def test_reads_normalized_report_and_discovers_roots(self):
        history = [RootDailyVolume(TODAY - timedelta(days=n), "AAA", 100)
                   for n in range(1, 21)]
        rows = history + list(read_root_volume_csv(io.StringIO(
            "session_date,root,volume\n2026-11-25,AAA,500\n2026-11-25,BBB,80\n")))
        result = screen_root_daily_volume(rows, TODAY)
        self.assertEqual([row.root for row in result.detail_roots], ["AAA"])
        self.assertEqual(result.detail_roots[0].active_day_rank.upper_fraction,
                         Decimal(1) / 21)
        self.assertEqual([row.root for row in result.unsupported_roots], ["BBB"])

    def test_missing_history_is_not_assumed_zero_and_ties_count(self):
        rows = [RootDailyVolume(TODAY - timedelta(days=n), "AAA", 500 if n == 1 else 100)
                for n in range(1, 21)]
        rows.append(RootDailyVolume(TODAY, "AAA", 500))
        result = screen_root_daily_volume(rows, TODAY)
        self.assertEqual(result.reviewed_roots[0].active_day_rank.upper_fraction,
                         Decimal(2) / 21)
        self.assertFalse(result.detail_roots)
        missing = screen_root_daily_volume([RootDailyVolume(TODAY, "BBB", 10)], TODAY)
        self.assertEqual(missing.unsupported_roots[0].active_day_rank.n, 0)

    def test_rejects_ambiguous_or_corrupt_input(self):
        with self.assertRaisesRegex(ValueError, "duplicate"):
            row = RootDailyVolume(TODAY, "AAA", 1)
            screen_root_daily_volume([row, row], TODAY)
        with self.assertRaisesRegex(ValueError, "future"):
            screen_root_daily_volume([RootDailyVolume(TODAY + timedelta(days=1), "A", 1)], TODAY)
        for content in (
            "session_date,root,volume\n2026-11-25,A,0\n",
            "session_date,root,volume\n2026-11-25,A,1,extra\n",
            "session_date,root,volume\n2026-11-25,A,not-a-number\n",
            "date,root,volume\n2026-11-25,A,1\n",
        ):
            with self.subTest(content=content), self.assertRaises(ValueError):
                read_root_volume_csv(io.StringIO(content))


if __name__ == "__main__":
    unittest.main()
