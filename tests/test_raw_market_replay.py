import unittest
from dataclasses import replace
from decimal import Decimal

from options_monitor.fixture import OPEN_NS, SESSION, WINDOW_NS, events, historical_windows
from options_monitor.models import EventKind
from options_monitor.raw_market_replay import replay_market
from options_monitor.universe import UniverseManifest


ROOTS = ("ALPHA", "BETA", "GAMMA")


def manifest(**changes):
    data = {"session_id": SESSION, "roots": ROOTS, "published_at_ns": 1,
            "effective_at_ns": 1, "source": "synthetic", "version": "v1"}
    data.update(changes)
    return UniverseManifest(**data)


def tape(*, covered=ROOTS, cancel=False, gap=False):
    source = events()
    items = []
    for root in covered:
        items.append(replace(source[0], kind=EventKind.COVERAGE, root=root,
                             contract=None, bid=None, ask=None,
                             message_id=f"coverage-{root}"))
    for event in source[:-2]:
        for root in ("ALPHA", "BETA"):
            items.append(replace(event, root=root, message_id=f"{root}-{event.message_id}"))
    items.append(replace(source[-2], root="*", message_id="global-clock"))
    if cancel:
        items.append(replace(source[-1], root="ALPHA", message_id="ALPHA-cancel"))
    if gap:
        items.append(replace(source[-1], kind=EventKind.GAP, root="BETA",
                             correction_of=None, message_id="BETA-gap"))
    return tuple(replace(event, receipt_ordinal=i + 1,
                         receipt_time_ns=OPEN_NS + (i + 1) * 1_000_000)
                 for i, event in enumerate(items))


def run(stream, selected_manifest=None):
    history = {root: historical_windows() for root in ROOTS}
    return replay_market(stream, selected_manifest or manifest(), history, OPEN_NS,
                         window_ns=WINDOW_NS)


class MultiRootReplayTests(unittest.TestCase):
    def test_interleaved_roots_and_explicit_covered_zero(self):
        result = run(tape())
        self.assertEqual(len(result.closes), 1)
        first = result.closes[0]
        self.assertEqual(first.coverage, dict.fromkeys(ROOTS, True))
        by_root = {c.root: c for c in first.candidates}
        self.assertEqual({root: by_root[root].score_points for root in ROOTS},
                         {"ALPHA": 2, "BETA": 2, "GAMMA": 0})
        gamma = next(a for a in first.alerts if a.episode_key.startswith("GAMMA/"))
        self.assertEqual(gamma.evidence[1].observed, Decimal(0))
        self.assertIsNone(gamma.evidence[0].observed)

    def test_late_cancel_only_changes_matching_root_even_when_ids_collide(self):
        result = run(tape(cancel=True))
        self.assertEqual(len(result.closes), 2)
        revised = result.closes[1]
        self.assertEqual([(c.root, c.version, c.status) for c in revised.candidates],
                         [("ALPHA", 2, "withdrawn")])
        self.assertEqual(revised.alerts[0].evidence[1].observed, Decimal(800))
        self.assertEqual(result.closes[0].candidates[1].root, "BETA")

    def test_gap_marks_root_uncovered_and_emits_incomplete_revision(self):
        result = run(tape(gap=True))
        revised = result.closes[-1]
        self.assertFalse(revised.coverage["BETA"])
        self.assertEqual((revised.candidates[0].root, revised.candidates[0].status),
                         ("BETA", "incomplete"))
        self.assertEqual(revised.reasons["BETA"], "feed_gap")

    def test_absent_coverage_never_becomes_zero(self):
        result = run(tape(covered=("ALPHA", "BETA")))
        first = result.closes[0]
        self.assertFalse(first.coverage["GAMMA"])
        self.assertNotIn("GAMMA", {c.root for c in first.candidates})
        self.assertEqual(first.reasons["GAMMA"], "coverage_not_declared")

    def test_unknown_root_future_manifest_and_second_clock_fail(self):
        stream = tape()
        with self.assertRaisesRegex(ValueError, "outside the point-in-time universe"):
            run((replace(stream[0], root="OTHER"),) + stream[1:])
        with self.assertRaisesRegex(ValueError, "not published"):
            run(stream, manifest(published_at_ns=OPEN_NS + WINDOW_NS + 100_000_000_000))
        clock = replace(stream[-1], receipt_ordinal=len(stream) + 1,
                        message_id="another-clock")
        with self.assertRaisesRegex(ValueError, "only one global clock"):
            run(stream + (clock,))

    def test_proven_redelivery_is_idempotent_and_conflict_fails(self):
        stream = tape()
        original = stream[0]
        redelivery = replace(original, receipt_ordinal=len(stream) + 1,
                             receipt_time_ns=OPEN_NS + 100_000_000)
        self.assertEqual(run(stream + (redelivery,)).closes, run(stream).closes)
        with self.assertRaisesRegex(ValueError, "conflicting contents"):
            run(stream + (replace(redelivery, covered=False),))
        with self.assertRaisesRegex(ValueError, "identity is required"):
            run((replace(stream[0], message_id=""),) + stream[1:])


if __name__ == "__main__":
    unittest.main()
