import unittest
from dataclasses import replace
from decimal import Decimal

from options_monitor.fixture import events
from options_monitor.models import EventKind
from options_monitor.replay import replay


class ReplayContractTests(unittest.TestCase):
    def test_alert_then_withdrawal_and_restart_prefix(self):
        tape = events()
        alerts, _ = replay(tape)
        self.assertEqual([(a.version, a.status, a.score_points) for a in alerts],
                         [(1, "active", 2), (2, "withdrawn", 0)])
        self.assertEqual(alerts[0].evidence[0].upper_fraction, Decimal(1) / 21)
        self.assertEqual(alerts[0].evidence[1].upper_fraction, Decimal(1) / 21)
        self.assertEqual(alerts[0].evidence[2].observed, Decimal(12) / 16)
        self.assertEqual(alerts[0].evidence[2].upper_fraction, Decimal(5) / 21)
        self.assertEqual(alerts[1].evidence[1].observed, Decimal(800))
        self.assertEqual(alerts[1].evidence[0].observed, Decimal(150))
        self.assertEqual(alerts[1].evidence[2].reason,
                         "fewer than 10 classified prints or under 80% coverage")
        self.assertEqual(replay(tape[:-1])[0], alerts[:1])
        self.assertEqual(replay(tape)[0], alerts)

    def test_two_real_identical_prints_survive(self):
        tape = list(events())
        original = tape[3]
        second = replace(original, receipt_ordinal=original.receipt_ordinal + 1,
                         message_id="another-message", execution_id="another-execution")
        tape.insert(4, second)
        tape = tuple(replace(event, receipt_ordinal=index + 1)
                     for index, event in enumerate(tape))
        alerts, _ = replay(tape)
        self.assertEqual(alerts[0].evidence[1].observed, Decimal(1550))

    def test_cancel_before_new_survives(self):
        tape = events()
        cancellation = tape[-1]
        original = tape[2]
        prelude = (replace(cancellation, receipt_ordinal=1),
                   replace(original, receipt_ordinal=2))
        alerts, changes = replay(prelude)
        self.assertEqual(alerts, ())
        self.assertEqual(changes[0].unresolved_execution_ids, ("large",))
        self.assertEqual(changes[-1].unresolved_execution_ids, ())

    def test_gap_suspends_scoring(self):
        tape = list(events())
        tape[1] = replace(tape[1], kind=EventKind.GAP)
        alerts, changes = replay(tuple(tape))
        self.assertEqual([(a.status, a.score_points) for a in alerts], [("incomplete", 0)])
        self.assertFalse(changes[-1].complete)

    def test_late_gap_invalidates_active_alert(self):
        tape = events()
        gap = replace(tape[-1], kind=EventKind.GAP, correction_of=None)
        alerts, changes = replay(tape[:-1] + (gap,))
        self.assertEqual([a.status for a in alerts], ["active", "incomplete"])
        self.assertEqual(alerts[-1].decision_receipt_ordinal, gap.receipt_ordinal)
        self.assertFalse(changes[-1].complete)

    def test_unresolved_late_cancel_invalidates_active_alert(self):
        tape = events()
        unknown = replace(tape[-1], correction_of="missing-execution")
        alerts, changes = replay(tape[:-1] + (unknown,))
        self.assertEqual([a.status for a in alerts], ["active", "incomplete"])
        self.assertEqual(changes[-1].unresolved_execution_ids, ("missing-execution",))
        self.assertFalse(changes[-1].complete)


if __name__ == "__main__":
    unittest.main()
