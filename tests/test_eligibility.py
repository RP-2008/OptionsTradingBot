import unittest
from dataclasses import replace
from decimal import Decimal

from options_monitor.eligibility import assess_trade
from options_monitor.fixture import events
from options_monitor.models import EventKind


class EligibilityTests(unittest.TestCase):
    def setUp(self):
        tape = events()
        self.quote = tape[0]
        self.trade = tape[2]

    def test_exact_quote_sides_and_size_are_separate(self):
        at_ask = assess_trade(self.trade, (self.quote,))
        self.assertTrue(at_ask.size_eligible)
        self.assertEqual(at_ask.quote_side, "at_ask")
        self.assertEqual(at_ask.quote_message_id, self.quote.message_id)
        self.assertEqual(at_ask.quote_age_ns, 2_000_000)
        at_bid = assess_trade(replace(self.trade, option_price=self.quote.bid), (self.quote,))
        self.assertEqual(at_bid.quote_side, "at_bid")

    def test_unknown_condition_cannot_supply_size_or_side(self):
        result = assess_trade(replace(self.trade, condition="unknown"), (self.quote,))
        self.assertFalse(result.size_eligible)
        self.assertEqual(result.size_reason, "unsupported_condition")
        self.assertEqual(result.side_reason, "ineligible_trade")

    def test_newer_quote_and_post_receipt_quote_are_not_backfilled(self):
        newer = replace(self.quote, receipt_ordinal=2, event_time_ns=self.trade.event_time_ns,
                        message_id="newer", bid=Decimal("1.80"), ask=Decimal("2.00"))
        result = assess_trade(self.trade, (self.quote, newer))
        self.assertEqual(result.side_reason, "unresolved_time_tie")
        later_receipt = replace(newer, receipt_ordinal=4)
        result = assess_trade(self.trade, (self.quote, later_receipt))
        self.assertEqual(result.quote_message_id, self.quote.message_id)
        self.assertEqual(result.quote_side, "at_ask")

    def test_stale_and_future_quotes_abstain(self):
        self.assertEqual(assess_trade(self.trade, (self.quote,), max_quote_age_ns=1_000_000)
                         .side_reason, "stale_quote")
        future = replace(self.quote, event_time_ns=self.trade.event_time_ns + 1)
        self.assertEqual(assess_trade(self.trade, (future,)).side_reason, "future_quote")

    def test_invalid_wide_and_missing_quotes_abstain(self):
        self.assertEqual(assess_trade(self.trade, ()).side_reason, "missing_prior_quote")
        locked = replace(self.quote, bid=Decimal("2"), ask=Decimal("2"))
        self.assertEqual(assess_trade(self.trade, (locked,)).side_reason, "invalid_spread")
        self.assertEqual(assess_trade(self.trade, (self.quote,), max_spread=Decimal("0.05"))
                         .side_reason, "wide_quote")

    def test_inside_midpoint_and_outside_abstain(self):
        for price, expected in (("1.95", "midpoint"), ("1.92", "inside_quote"),
                                ("2.01", "outside_quote")):
            with self.subTest(price=price):
                result = assess_trade(replace(self.trade, option_price=Decimal(price)),
                                      (self.quote,))
                self.assertTrue(result.size_eligible)
                self.assertIsNone(result.quote_side)
                self.assertEqual(result.side_reason, expected)

    def test_clock_precision_tie_and_wrong_event_type(self):
        close = replace(self.quote, event_time_ns=self.trade.event_time_ns - 500_000)
        self.assertEqual(assess_trade(self.trade, (close,)).side_reason,
                         "unresolved_time_tie")
        with self.assertRaises(ValueError):
            assess_trade(replace(self.trade, kind=EventKind.CLOCK), ())


if __name__ == "__main__":
    unittest.main()
