import unittest
from decimal import Decimal

from options_monitor.broad_preflight import quote_all_symbols


class Metadata:
    def __init__(self):
        self.cost_requests = []
        self.count_requests = []

    def get_cost(self, **kwargs):
        self.cost_requests.append(kwargs)
        return 0.12

    def get_record_count(self, **kwargs):
        self.count_requests.append(kwargs)
        return 2000


class Client:
    def __init__(self):
        self.metadata = Metadata()


class BroadPreflightTests(unittest.TestCase):
    def test_full_all_symbol_quotes_are_uncapped_and_download_nothing(self):
        client = Client()
        rows = quote_all_symbols(client, "2026-11-25T14:30:00Z",
                                 "2026-11-25T14:40:00Z")
        self.assertEqual([r.schema for r in rows],
                         ["ohlcv-1d", "ohlcv-1m", "trades", "tcbbo"])
        self.assertEqual(rows[0].start, "2026-11-25T00:00:00+00:00")
        self.assertEqual(rows[0].end, "2026-11-26T00:00:00+00:00")
        self.assertEqual(rows[1].start, "2026-11-25T14:30:00+00:00")
        self.assertEqual(rows[0].estimated_usd, Decimal("0.12"))
        self.assertTrue(all(q["symbols"] == "ALL_SYMBOLS" and "limit" not in q
                            for q in client.metadata.cost_requests))
        self.assertEqual(client.metadata.cost_requests, client.metadata.count_requests)

    def test_window_guard_runs_before_metadata(self):
        client = Client()
        with self.assertRaises(ValueError):
            quote_all_symbols(client, "2026-11-25T14:30:00Z",
                              "2026-11-25T14:41:00Z")
        self.assertEqual(client.metadata.cost_requests, [])


if __name__ == "__main__":
    unittest.main()
