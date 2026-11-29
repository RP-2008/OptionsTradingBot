import unittest
from datetime import date

from options_monitor.cost import CONTRACT_SYMBOL
from options_monitor.zero_day_audit import mapping_covers_day


class MappingTests(unittest.TestCase):
    def test_mapping_interval_is_exclusive_at_end(self):
        response = {"result": {CONTRACT_SYMBOL: [
            {"d0": "2026-10-28", "d1": "2026-10-30", "s": "123"}]}}
        self.assertTrue(mapping_covers_day(response, date(2026, 10, 29)))
        self.assertFalse(mapping_covers_day(response, date(2026, 10, 30)))
        self.assertFalse(mapping_covers_day({"not_found": [CONTRACT_SYMBOL]},
                                            date(2026, 10, 29)))


if __name__ == "__main__":
    unittest.main()
