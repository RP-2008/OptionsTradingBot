import unittest
from decimal import Decimal

from options_monitor.market import Candidate, MarketAllocator


def candidate(root, points, fraction="0.05", *, close=1, version=1,
              status="active", suffix="0"):
    return Candidate(f"{root}/session/{suffix}", root, "session", close,
                     version, status, points, Decimal(fraction))


class MarketAllocatorTests(unittest.TestCase):
    def test_simultaneous_roots_rank_before_global_budget(self):
        allocator = MarketAllocator("session", global_limit=2)
        batch = [candidate("ZETA", 2, "0.04"), candidate("BETA", 3, "0.03"),
                 candidate("ALPHA", 2, "0.04")]
        decisions = allocator.allocate_close(batch)
        self.assertEqual([(d.episode_key.split("/")[0], d.disposition) for d in decisions],
                         [("BETA", "selected"), ("ALPHA", "selected"),
                          ("ZETA", "suppressed")])
        self.assertEqual(decisions[-1].reason, "global review limit")

    def test_root_limit_and_revisions_do_not_consume_new_slots(self):
        allocator = MarketAllocator("session", global_limit=3, per_root_limit=1)
        first = candidate("A", 2)
        second = candidate("A", 3, close=2, suffix="1")
        third = candidate("B", 2, close=3)
        self.assertEqual(allocator.allocate_close([first])[0].disposition, "selected")
        self.assertEqual(allocator.allocate_close([second])[0].reason,
                         "root review limit")
        revision = candidate("A", 0, close=3, version=2, status="withdrawn")
        outcomes = allocator.allocate_close([third, revision])
        self.assertEqual([d.disposition for d in outcomes], ["selected", "revision"])
        self.assertEqual((allocator.global_used, allocator.root_used), (2, {"A": 1, "B": 1}))
        stronger_later = candidate("A", 4, close=4, version=2, suffix="1")
        self.assertEqual(allocator.allocate_close([stronger_later])[0].disposition,
                         "suppressed")
        self.assertEqual(allocator.global_used, 2)

    def test_same_close_must_be_one_batch(self):
        allocator = MarketAllocator("session", global_limit=1)
        allocator.allocate_close([candidate("A", 2)])
        with self.assertRaisesRegex(ValueError, "once"):
            allocator.allocate_close([candidate("B", 3)])

    def test_invalid_batch_is_atomic(self):
        allocator = MarketAllocator("session", global_limit=1)
        with self.assertRaisesRegex(ValueError, "duplicate"):
            allocator.allocate_close([candidate("A", 2), candidate("A", 3)])
        self.assertEqual(allocator.global_used, 0)
        self.assertEqual(allocator.allocate_close([candidate("B", 2)])[0].disposition,
                         "selected")

    def test_empty_covered_close_consumes_no_review_slots(self):
        allocator = MarketAllocator("session", global_limit=1)
        self.assertEqual(allocator.allocate_close((), close_time_ns=1), ())
        self.assertEqual(allocator.allocate_close([candidate("A", 2, close=2)])[0].disposition,
                         "selected")


if __name__ == "__main__":
    unittest.main()
