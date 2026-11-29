import unittest
from types import SimpleNamespace

from options_monitor.cost import estimate


class CostQuoteTests(unittest.TestCase):
    def test_narrow_quote_uses_same_boundaries_and_record_limit(self):
        calls = []
        client = SimpleNamespace(metadata=SimpleNamespace(
            get_cost=lambda **kwargs: calls.append(kwargs) or 0.12))
        amount = estimate(client, "DEMO  261127C00100000",
                          "2026-11-27T14:30:00Z", "2026-11-27T14:40:00Z")
        self.assertEqual(str(amount), "0.12")
        self.assertEqual(calls[0]["dataset"], "OPRA.PILLAR")
        self.assertEqual(calls[0]["schema"], "tcbbo")
        self.assertEqual(calls[0]["limit"], 1000)

    def test_broad_request_is_rejected_without_contacting_provider(self):
        client = SimpleNamespace(metadata=SimpleNamespace(
            get_cost=lambda **kwargs: self.fail("provider called")))
        with self.assertRaises(ValueError):
            estimate(client, "ALL_SYMBOLS", "2026-11-27T14:30:00Z",
                     "2026-11-27T14:31:00Z")
        with self.assertRaises(ValueError):
            estimate(client, "DEMO", "2026-11-27T14:30:00Z",
                     "2026-11-27T15:00:00Z")

    def test_nvda_parent_is_explicit_and_bounded(self):
        calls = []
        client = SimpleNamespace(metadata=SimpleNamespace(
            get_cost=lambda **kwargs: calls.append(kwargs) or 0.1))
        estimate(client, "NVDA.OPT", "2026-11-25T14:30:00Z",
                 "2026-11-25T14:40:00Z", "parent")
        self.assertEqual(calls[0]["symbols"], ["NVDA.OPT"])
        self.assertEqual(calls[0]["stype_in"], "parent")
        self.assertEqual(calls[0]["limit"], 1000)


if __name__ == "__main__":
    unittest.main()
