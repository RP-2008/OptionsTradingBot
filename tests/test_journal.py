"""Durability and identity guarantees for the offline replay journal."""

import unittest
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from options_monitor.fixture import events
from options_monitor.journal import Journal
from options_monitor.models import EventKind


class JournalTests(unittest.TestCase):
    def setUp(self):
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "journal.sqlite3"

    def test_restarts_with_alert_and_persists_cancellation_revision(self):
        tape = events()
        with Journal(self.path) as journal:
            for event in tape[:-1]:
                self.assertTrue(journal.append(event))
            self.assertEqual([(a["version"], a["status"]) for a in journal.pending_outbox()],
                             [(1, "active")])
        with Journal(self.path) as journal:
            self.assertEqual(len(journal.events()), len(tape) - 1)
            journal.append(tape[-1])
            self.assertEqual([(a["version"], a["status"]) for a in journal.pending_outbox()],
                             [(1, "active"), (2, "withdrawn")])
            self.assertEqual(journal.pending_outbox()[1]["evidence"][1]["observed"], "800")
            journal.acknowledge(journal.pending_outbox()[0]["episode_key"], 1)
        with Journal(self.path) as journal:
            self.assertEqual([(a["version"], a["status"]) for a in journal.pending_outbox()],
                             [(2, "withdrawn")])
            self.assertFalse(journal.append(tape[-1]))
            self.assertEqual(len(journal.events()), len(tape))

    def test_proven_redelivery_is_ignored_but_distinct_print_survives(self):
        original = events()[2]
        redelivery = replace(original, receipt_ordinal=100, receipt_time_ns=999)
        distinct_print = replace(original, receipt_ordinal=101, receipt_time_ns=1000,
                                 message_id="different-source-message",
                                 execution_id="different-execution")
        with Journal(self.path) as journal:
            self.assertTrue(journal.append(original))
            self.assertFalse(journal.append(redelivery))
            self.assertTrue(journal.append(distinct_print))
            self.assertEqual([e.execution_id for e in journal.events()],
                             ["large", "different-execution"])
            with self.assertRaisesRegex(ValueError, "conflicting contents"):
                journal.append(replace(original, contracts=999))
            self.assertEqual(len(journal.events()), 2)

    def test_cancel_before_new_survives_restart(self):
        cancellation = events()[-1]
        original = events()[2]
        with Journal(self.path) as journal:
            journal.append(cancellation)
        with Journal(self.path) as journal:
            journal.append(original)
            self.assertEqual(len(journal.events()), 2)
            self.assertEqual(journal.pending_outbox(), ())

    def test_late_gap_persists_incomplete_revision(self):
        tape = events()
        gap = replace(tape[-1], kind=EventKind.GAP, correction_of=None)
        with Journal(self.path) as journal:
            for event in tape[:-1]:
                journal.append(event)
        with Journal(self.path) as journal:
            journal.append(gap)
        with Journal(self.path) as journal:
            self.assertEqual([a["status"] for a in journal.pending_outbox()],
                             ["active", "incomplete"])

    def test_replay_error_rolls_back_input_and_outbox(self):
        with Journal(self.path) as journal:
            with patch("options_monitor.journal.replay", side_effect=RuntimeError("scoring failed")):
                with self.assertRaisesRegex(RuntimeError, "scoring failed"):
                    journal.append(events()[0])
            self.assertEqual(journal.events(), ())
            self.assertEqual(journal.pending_outbox(), ())
            self.assertTrue(journal.append(events()[0]))
        with Journal(self.path) as journal:
            self.assertEqual(len(journal.events()), 1)

    def test_scope_and_documented_identity_are_required(self):
        tape = events()
        with Journal(self.path) as journal:
            with self.assertRaisesRegex(ValueError, "identity"):
                journal.append(replace(tape[0], message_id=None))
            journal.append(tape[0])
            with self.assertRaisesRegex(ValueError, "scope changed"):
                journal.append(replace(tape[1], partition="another-partition"))
            self.assertEqual(len(journal.events()), 1)


if __name__ == "__main__":
    unittest.main()
