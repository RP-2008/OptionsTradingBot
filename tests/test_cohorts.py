import unittest
from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal

from options_monitor.cohorts import (
    CohortTarget, HistoricalPrint, HistoricalWindow,
    empirical_rank, select_windows, size_comparisons, window_comparisons,
)


TARGET_DATE = date(2026, 11, 27)


def target(**changes):
    base = CohortTarget(
        session_date=TARGET_DATE, decision_time_ns=10_000,
        interval_index=0, contract="SERIES-A", root="DEMO", product="equity",
        right="C", dte_days=0, dte_band=0, moneyness_band=1,
        liquidity_band="medium", session_type="regular", event_regime="ordinary",
        settlement_class="physical",
    )
    return replace(base, **changes)


def window(index, **changes):
    base = HistoricalWindow(
        session_date=TARGET_DATE - timedelta(days=index), published_at_ns=500,
        interval_index=0, root="DEMO", product="equity",
        session_type="regular", event_regime="ordinary",
        settlement_class="physical", volume=10, maximum=10, complete=True,
    )
    return replace(base, **changes)


def historical_print(index, **changes):
    base = HistoricalPrint(
        session_date=TARGET_DATE - timedelta(days=index), published_at_ns=500,
        interval_index=0, contract="PEER-B", root="DEMO", product="equity",
        right="C", dte_days=0, dte_band=0, moneyness_band=1,
        liquidity_band="medium", session_type="regular", event_regime="ordinary",
        settlement_class="physical", size=10,
    )
    return replace(base, **changes)


class CohortTests(unittest.TestCase):
    def test_ties_and_support_abstention(self):
        rank = empirical_rank(20, [10] * 19 + [20])
        self.assertEqual((rank.k, rank.n, rank.upper_fraction),
                         (1, 20, Decimal(2) / 21))
        unsupported = empirical_rank(20, [20] * 18)
        self.assertEqual((unsupported.k, unsupported.n, unsupported.upper_fraction),
                         (18, 18, None))
        self.assertIn("insufficient history", unsupported.reason)

    def test_covered_zeros_count_for_volume_but_not_maximum(self):
        history = [window(i) for i in range(1, 20)] + [window(20, volume=0, maximum=None)]
        comparison = window_comparisons(target(), history, 100, 50)
        self.assertEqual(comparison.volume.n, 20)
        self.assertEqual(comparison.volume.upper_fraction, Decimal(1) / 21)
        self.assertEqual(comparison.maximum.n, 19)
        self.assertEqual(comparison.maximum.upper_fraction, Decimal(1) / 20)
        self.assertEqual(window_comparisons(target(), history, 0, None).maximum.reason,
                         "no observed value")

    def test_future_and_unavailable_data_do_not_leak(self):
        history = [window(i) for i in range(1, 21)]
        history += [window(0, volume=999),
                    window(21, published_at_ns=10_001, volume=999),
                    window(22, complete=False, volume=999),
                    window(23, event_regime="scheduled-event", volume=999)]
        chosen = select_windows(target(), history)
        self.assertEqual(len(chosen), 20)
        self.assertEqual(chosen[0].session_date, TARGET_DATE - timedelta(days=1))
        self.assertEqual(chosen[-1].session_date, TARGET_DATE - timedelta(days=20))
        self.assertEqual(window_comparisons(target(), history, 1000, 1000).volume.n, 20)
        self.assertEqual(len(select_windows(target(), history, lookback=60)), 20)

    def test_sixty_session_sensitivity_uses_earlier_complete_rows(self):
        history = [window(i, volume=i) for i in range(1, 61)]
        self.assertEqual(len(select_windows(target(), history)), 20)
        sensitivity = window_comparisons(target(), history, 61, 100, lookback=60)
        self.assertEqual((sensitivity.volume.k, sensitivity.volume.n,
                          sensitivity.volume.upper_fraction),
                         (0, 60, Decimal(1) / 61))

    def test_peer_fallback_excludes_target_series_and_preserves_zero_dte(self):
        history = [window(i) for i in range(1, 21)]
        prints = [historical_print(i, contract="SERIES-A", size=500) for i in range(1, 21)]
        prints += [historical_print(i, moneyness_band=2, size=10) for i in range(1, 20)]
        prints += [historical_print(i, dte_days=1, dte_band=1, size=999) for i in range(1, 21)]
        comparisons = size_comparisons(target(), history, prints, 100)
        self.assertEqual((comparisons.exact_series.k, comparisons.exact_series.n), (20, 20))
        self.assertEqual(comparisons.exact_series.upper_fraction, Decimal(1))
        self.assertEqual(comparisons.peer_fallback, "wider_moneyness")
        self.assertEqual((comparisons.same_root_peer.k, comparisons.same_root_peer.n), (0, 19))
        self.assertEqual(comparisons.same_root_peer.upper_fraction, Decimal(1) / 20)

    def test_peer_fallback_widens_dte_within_nonzero_class(self):
        t = target(dte_days=12, dte_band=2)
        history = [window(i) for i in range(1, 21)]
        prints = [historical_print(i, dte_days=8, dte_band=1, size=10)
                  for i in range(1, 20)]
        comparison = size_comparisons(t, history, prints, 100)
        self.assertEqual(comparison.peer_fallback, "wider_dte")
        self.assertEqual(comparison.same_root_peer.n, 19)
        self.assertEqual(comparison.exact_series.reason,
                         "insufficient history: 0 observations; require 19")

    def test_zero_dte_exact_series_excludes_earlier_dte_class(self):
        history = [window(i) for i in range(1, 21)]
        earlier_series = [historical_print(i, contract="SERIES-A", dte_days=1,
                                           dte_band=1, size=500) for i in range(1, 21)]
        comparison = size_comparisons(target(), history, earlier_series, 100)
        self.assertEqual(comparison.exact_series.n, 0)
        self.assertIsNone(comparison.exact_series.upper_fraction)


if __name__ == "__main__":
    unittest.main()
