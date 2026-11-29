import unittest

from options_monitor.feed_capability import VerifiedFeedEvidence, assess_capabilities


SAMPLE = {"ts_event", "symbol", "price", "size", "bid_px_00", "ask_px_00",
          "publisher_id", "flags", "side"}


class FeedCapabilityTests(unittest.TestCase):
    def test_saved_tcbbo_shape_is_descriptive_only(self):
        report = assess_capabilities(SAMPLE)
        self.assertTrue(report.descriptive_prints)
        self.assertTrue(report.descriptive_quote_location)
        self.assertFalse(report.correction_aware_size_volume)
        self.assertFalse(report.qualified_quote_side)
        self.assertTrue(any("condition" in reason for reason in report.blockers))
        self.assertTrue(any("coverage" in reason for reason in report.blockers))

    def test_fields_alone_never_claim_provider_qualification(self):
        fields = SAMPLE | {"trade_id", "condition", "correction_of"}
        self.assertFalse(assess_capabilities(fields).correction_aware_size_volume)
        qualified = assess_capabilities(fields, VerifiedFeedEvidence(True, True, True,
                                                                       True, True))
        self.assertTrue(qualified.correction_aware_size_volume)
        self.assertTrue(qualified.qualified_quote_side)
        self.assertEqual(qualified.blockers, ())

    def test_quote_location_and_quote_side_are_separate(self):
        report = assess_capabilities(SAMPLE - {"ask_px_00"})
        self.assertTrue(report.descriptive_prints)
        self.assertFalse(report.descriptive_quote_location)
        self.assertFalse(report.qualified_quote_side)


if __name__ == "__main__":
    unittest.main()
