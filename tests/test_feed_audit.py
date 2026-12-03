import unittest

from options_monitor.feed_audit import quote_location


class QuoteLocationTests(unittest.TestCase):
    def test_location_retains_ambiguous_and_outside_cases(self):
        self.assertEqual(quote_location("2.00", "1.90", "2.00"), "at_ask")
        self.assertEqual(quote_location("1.90", "1.90", "2.00"), "at_bid")
        self.assertEqual(quote_location("1.95", "1.90", "2.00"), "at_midpoint")
        self.assertEqual(quote_location("2.05", "1.90", "2.00"), "outside_quote")
        self.assertEqual(quote_location("2.00", "2.00", "2.00"), "invalid_quote")
        self.assertEqual(quote_location("2.00", "NaN", "2.00"), "invalid_quote")


if __name__ == "__main__":
    unittest.main()
