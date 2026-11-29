import unittest
from dataclasses import FrozenInstanceError

from options_monitor.universe import UniverseManifest


def manifest(**changes):
    defaults = dict(session_id="synthetic-session", roots=("NVDA", "AMD", "AAPL"),
                    published_at_ns=100, effective_at_ns=200,
                    source="synthetic-reference", version="v1")
    defaults.update(changes)
    return UniverseManifest(**defaults)


class UniverseManifestTests(unittest.TestCase):
    def test_sorted_roots_only_after_publication_and_effective_time(self):
        snapshot = manifest()
        self.assertEqual(snapshot.require_as_of("synthetic-session", 200),
                         ("AAPL", "AMD", "NVDA"))
        with self.assertRaisesRegex(ValueError, "published"):
            snapshot.require_as_of("synthetic-session", 99)
        with self.assertRaisesRegex(ValueError, "effective"):
            snapshot.require_as_of("synthetic-session", 199)

    def test_wrong_session_and_late_publication_are_rejected(self):
        snapshot = manifest(published_at_ns=300, effective_at_ns=100)
        with self.assertRaisesRegex(ValueError, "session"):
            snapshot.require_as_of("another-session", 400)
        with self.assertRaisesRegex(ValueError, "published"):
            snapshot.require_as_of("synthetic-session", 200)
        self.assertEqual(snapshot.require_as_of("synthetic-session", 300),
                         ("AAPL", "AMD", "NVDA"))

    def test_immutability_and_no_implicit_market_coverage(self):
        snapshot = manifest()
        with self.assertRaises(FrozenInstanceError):
            snapshot.roots = ("NVDA",)
        self.assertFalse(hasattr(snapshot, "coverage"))

    def test_invalid_roots_and_provenance_are_rejected(self):
        for changes in ({"roots": ()}, {"roots": ("AAPL", "AAPL")},
                        {"roots": ("AAPL", " ")}, {"roots": (" AAPL",)},
                        {"roots": ["AAPL"]}, {"source": " "},
                        {"version": ""}, {"session_id": ""}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                manifest(**changes)

    def test_invalid_clocks_are_rejected(self):
        for changes in ({"published_at_ns": -1}, {"effective_at_ns": -1},
                        {"published_at_ns": True}, {"effective_at_ns": 1.5}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                manifest(**changes)
        with self.assertRaises(ValueError):
            manifest().require_as_of("synthetic-session", 2.5)


if __name__ == "__main__":
    unittest.main()
