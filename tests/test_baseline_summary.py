import unittest
from decimal import Decimal

from options_monitor.baseline_summary import exceedance_fraction


class ExceedanceTests(unittest.TestCase):
    def test_zero_days_do_not_enter_size_support(self):
        self.assertEqual(exceedance_fraction(1, 17), Decimal(2) / 18)
        self.assertEqual(exceedance_fraction(2, 17), Decimal(3) / 18)
        self.assertEqual(exceedance_fraction(2, 20), Decimal(3) / 21)

    def test_requires_support(self):
        with self.assertRaises(ValueError):
            exceedance_fraction(0, 0)


if __name__ == "__main__":
    unittest.main()
