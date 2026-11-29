import unittest
from decimal import Decimal

from options_monitor.market_preflight import preflight, validate_roots


class Metadata:
    def __init__(self):
        self.quoted = []
        self.counted = []

    def get_cost(self, **params):
        self.quoted.append(params)
        return 0.015

    def get_record_count(self, **params):
        self.counted.append(params)
        return 185 if params["symbols"] == ["AMD.OPT"] else 1200


class Client:
    def __init__(self):
        self.metadata = Metadata()


class MarketPreflightTests(unittest.TestCase):
    def test_three_roots_make_only_capped_metadata_requests(self):
        client = Client()
        rows = preflight(client, ("AAPL", "AMD", "NVDA"),
                         "2026-11-25T14:30:00Z", "2026-11-25T14:40:00Z")
        self.assertEqual([r.root for r in rows], ["AAPL", "AMD", "NVDA"])
        self.assertEqual([r.cap_covers_interval for r in rows], [False, True, False])
        self.assertEqual(rows[1].capped_estimate_usd, Decimal("0.015"))
        self.assertEqual([q["limit"] for q in client.metadata.quoted], [1000] * 3)
        self.assertTrue(all("limit" not in q for q in client.metadata.counted))
        self.assertEqual(client.metadata.quoted[0]["symbols"], ["AAPL.OPT"])

    def test_invalid_scope_is_rejected_before_any_request(self):
        client = Client()
        for roots in ((), ("AAPL",) * 2, ("AAPL", "AMD", "NVDA", "SPY"),
                      ("ALL_SYMBOLS",), ("aapl",)):
            with self.subTest(roots=roots), self.assertRaises(ValueError):
                preflight(client, roots, "2026-11-25T14:30:00Z",
                          "2026-11-25T14:40:00Z")
        with self.assertRaises(ValueError):
            preflight(client, ("AAPL",), "2026-11-25T14:30:00Z",
                      "2026-11-25T15:00:00Z")
        self.assertEqual(client.metadata.quoted, [])
        self.assertEqual(client.metadata.counted, [])

    def test_valid_adjusted_and_index_parent_names(self):
        self.assertEqual(validate_roots(("SPXW", "MSFT1", "BRK.B")),
                         ("SPXW", "MSFT1", "BRK.B"))


if __name__ == "__main__":
    unittest.main()
