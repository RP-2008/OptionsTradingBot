import unittest
from decimal import Decimal

from options_monitor.fixture import events, historical_windows
from options_monitor.scoring import score_episode


class ScoringTests(unittest.TestCase):
    def test_one_size_family_even_if_print_has_multiple_comparisons(self):
        tape = events()
        trades = [event for event in tape if event.execution_id]
        sides = {trade.execution_id: "at_ask" for trade in trades[:12]}
        sides.update({trade.execution_id: "at_bid" for trade in trades[12:16]})
        result = score_episode(tape[0], trades, sides, historical_windows(), 23, 1, "episode")
        self.assertEqual(result.score_points, 2)
        self.assertEqual([e.name for e in result.evidence],
                         ["largest_trade", "root_volume", "dominant_quote_side_share"])

    def test_insufficient_history_abstains(self):
        tape = events()
        result = score_episode(tape[0], [tape[2]], {"large": "at_ask"},
                               historical_windows()[:18], 23, 1, "episode")
        self.assertEqual(result.score_points, 0)
        self.assertEqual(result.evidence[0].historical_count, 18)
        self.assertIsNone(result.evidence[0].upper_fraction)
        self.assertIsNotNone(result.evidence[0].reason)

    def test_target_larger_than_all_has_exact_fraction(self):
        tape = events()
        result = score_episode(tape[0], [tape[2]], {}, historical_windows(), 23, 1,
                               "episode")
        self.assertEqual(result.evidence[0].upper_fraction, Decimal(1) / 21)


if __name__ == "__main__":
    unittest.main()
