import unittest
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory

from options_monitor.fixture import events
from options_monitor.market import Candidate
from options_monitor.market_journal import MarketJournal
from options_monitor.replay import replay


ROOTS = ("ALPHA", "BETA", "GAMMA")


def scored(root):
    tape = tuple(replace(event, root=root) for event in events())
    alerts, _ = replay(tape)
    return alerts


def candidate(root, alert, close):
    qualifying = [e.upper_fraction for e in alert.evidence
                  if e.upper_fraction is not None and e.upper_fraction <= Decimal("0.05")]
    return Candidate(alert.episode_key, root, "2026-11-27-regular", close,
                     alert.version, alert.status, alert.score_points,
                     min(qualifying) if qualifying else None)


class MarketJournalTests(unittest.TestCase):
    def setUp(self):
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "market.sqlite3"
        self.session = "2026-11-27-regular"
        self.coverage = dict.fromkeys(ROOTS, True)

    def open_journal(self, path=None):
        return MarketJournal(path or self.path, self.session, ROOTS, global_limit=2)

    def test_multi_root_close_restart_and_late_revision(self):
        alerts = {root: scored(root) for root in ROOTS}
        batch = [candidate(root, alerts[root][0], 1) for root in reversed(ROOTS)]
        with self.open_journal() as journal:
            self.assertTrue(journal.append_close(1, batch, self.coverage))
            self.assertEqual([(d["episode_key"].split("/")[0], d["disposition"])
                              for d in journal.decisions()],
                             [("ALPHA", "selected"), ("BETA", "selected"),
                              ("GAMMA", "suppressed")])
            self.assertEqual(len(journal.pending_outbox()), 2)
        with self.open_journal() as journal:
            revision = candidate("ALPHA", alerts["ALPHA"][1], 2)
            self.assertTrue(journal.append_close(2, [revision], self.coverage))
            self.assertEqual([d["disposition"] for d in journal.pending_outbox()],
                             ["selected", "selected", "revision"])
            journal.acknowledge(revision.episode_key, 1)
        with self.open_journal() as journal:
            self.assertFalse(journal.append_close(1, list(reversed(batch)), self.coverage))
            self.assertEqual([d["version"] for d in journal.pending_outbox()
                              if d["episode_key"] == revision.episode_key], [2])
            actual = journal.decisions()
        other = Path(self.directory.name) / "uninterrupted.sqlite3"
        with self.open_journal(other) as journal:
            journal.append_close(1, batch, self.coverage)
            journal.append_close(2, [revision], self.coverage)
            self.assertEqual(journal.decisions(), actual)

    def test_explicit_uncovered_root_never_becomes_a_zero_or_candidate(self):
        coverage = {"ALPHA": True, "BETA": False, "GAMMA": True}
        alpha = candidate("ALPHA", scored("ALPHA")[0], 1)
        beta = candidate("BETA", scored("BETA")[0], 1)
        with self.open_journal() as journal:
            with self.assertRaisesRegex(ValueError, "explicit boolean coverage"):
                journal.append_close(1, [alpha], {"ALPHA": True})
            with self.assertRaisesRegex(ValueError, "covered session"):
                journal.append_close(1, [alpha, beta], coverage)
            journal.append_close(1, [alpha], coverage)
            self.assertEqual(len(journal.decisions()), 1)
            with self.assertRaisesRegex(ValueError, "conflicting contents"):
                journal.append_close(1, [alpha], self.coverage)

    def test_empty_close_and_failed_batch_are_atomic(self):
        alpha = candidate("ALPHA", scored("ALPHA")[0], 2)
        with self.open_journal() as journal:
            journal.append_close(1, (), self.coverage)
            with self.assertRaisesRegex(ValueError, "duplicate episode"):
                journal.append_close(2, [alpha, alpha], self.coverage)
            self.assertEqual(journal.decisions(), ())
            self.assertTrue(journal.append_close(2, [alpha], self.coverage))
        with self.assertRaisesRegex(ValueError, "policy changed"):
            MarketJournal(self.path, self.session, ("ALPHA",), global_limit=2)

    def test_late_new_close_cannot_rewrite_prior_decisions(self):
        alpha = candidate("ALPHA", scored("ALPHA")[0], 3)
        with self.open_journal() as journal:
            journal.append_close(3, [alpha], self.coverage)
            with self.assertRaisesRegex(ValueError, "advance in decision time"):
                journal.append_close(2, (), self.coverage)
            self.assertEqual(len(journal.decisions()), 1)

    def test_late_gap_carries_incomplete_revision_for_uncovered_root(self):
        alpha = candidate("ALPHA", scored("ALPHA")[0], 1)
        with self.open_journal() as journal:
            journal.append_close(1, [alpha], self.coverage)
            incomplete = replace(alpha, close_time_ns=2, version=2, status="incomplete",
                                 score_points=0, smallest_qualifying_fraction=None)
            coverage = {**self.coverage, "ALPHA": False}
            journal.append_close(2, [incomplete], coverage)
            self.assertEqual(journal.decisions()[-1]["disposition"], "revision")
            self.assertEqual([row["version"] for row in journal.pending_outbox()
                              if row["episode_key"] == alpha.episode_key], [1, 2])


if __name__ == "__main__":
    unittest.main()
