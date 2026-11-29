"""Black-box acceptance checks for the synthetic multi-root intake contract."""

import unittest
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory

from options_monitor.fixture import OPEN_NS, SESSION, WINDOW_NS, events, historical_windows
from options_monitor.market_journal import MarketJournal
from options_monitor.models import EventEnvelope, EventKind
from options_monitor.raw_market_replay import replay_market
from options_monitor.universe import UniverseManifest


ROOTS = ("ALPHA", "BETA", "GAMMA")
END = OPEN_NS + WINDOW_NS


def manifest(**changes):
    return replace(UniverseManifest(
        session_id=SESSION, roots=ROOTS, published_at_ns=OPEN_NS - 1,
        effective_at_ns=OPEN_NS, source="synthetic-fixture", version="v1"), **changes)


def tape(*, with_gap=False, with_cancel=False):
    """Two interleaved, economically identical roots; a third covered zero."""
    originals = events()
    stream = []

    def append(event):
        ordinal = len(stream) + 1
        stream.append(replace(event, receipt_ordinal=ordinal,
                              receipt_time_ns=OPEN_NS + ordinal * 1_000_000))

    for original in originals[:-2]:
        for root in ROOTS[:2]:
            append(replace(original, root=root,
                           contract=f"{root}-{original.contract}" if original.contract else None,
                           message_id=f"{root}-{original.message_id}"))
    for root in ROOTS:
        append(EventEnvelope(1, "synthetic", "market", SESSION, 1, 1, END - 1_000_000,
                             1_000_000, EventKind.COVERAGE, root,
                             message_id=f"coverage-{root}", covered=True))
    if with_gap:
        append(EventEnvelope(1, "synthetic", "market", SESSION, 1, 1, END - 1_000_000,
                             1_000_000, EventKind.GAP, "BETA", message_id="gap-BETA",
                             covered=False))
    clock = EventEnvelope(1, "synthetic", "market", SESSION, 1, 1, END + 1_000_000,
                          1_000_000, EventKind.CLOCK, "*", message_id="market-close")
    append(clock)
    stream[-1] = replace(stream[-1], receipt_time_ns=END + 2_000_000)
    if with_cancel:
        original_cancel = originals[-1]
        append(replace(original_cancel, root="ALPHA", message_id="ALPHA-cancel"))
        stream[-1] = replace(stream[-1], receipt_time_ns=END + 3_000_000)
    return tuple(stream)


def run(stream, *, universe=None):
    return replay_market(stream, universe or manifest(),
                         {root: historical_windows() for root in ROOTS}, OPEN_NS,
                         window_ns=WINDOW_NS)


class MarketAcceptanceTests(unittest.TestCase):
    def test_interleaved_roots_zero_and_targeted_late_cancel(self):
        stream = tape(with_cancel=True)
        result = run(stream)
        self.assertEqual(len(result.closes), 2)
        first, late = result.closes
        self.assertEqual(first.coverage, dict.fromkeys(ROOTS, True))
        first_alerts = {a.episode_key.split("/")[0]: a for a in first.alerts}
        for root in ROOTS[:2]:
            self.assertEqual(first_alerts[root].status, "active")
            self.assertEqual(first_alerts[root].evidence[0].observed, Decimal(600))
            self.assertEqual(first_alerts[root].evidence[1].observed, Decimal(1400))
            self.assertEqual(first_alerts[root].evidence[2].observed, Decimal(12) / 16)
        self.assertEqual(first_alerts["GAMMA"].evidence[1].observed, Decimal(0))
        self.assertIsNone(first_alerts["GAMMA"].evidence[0].observed)
        self.assertEqual([c.root for c in late.candidates], ["ALPHA"])
        self.assertEqual(late.alerts[0].status, "withdrawn")
        self.assertEqual(late.alerts[0].evidence[0].observed, Decimal(150))
        self.assertEqual(late.alerts[0].evidence[1].observed, Decimal(800))
        self.assertEqual(run(stream[:-1]).closes, result.closes[:1])

    def test_gap_is_not_a_covered_zero(self):
        result = run(tape(with_gap=True))
        first = result.closes[0]
        self.assertEqual(first.coverage, {"ALPHA": True, "BETA": False, "GAMMA": True})
        self.assertNotIn("BETA", [c.root for c in first.candidates])
        self.assertIn("GAMMA", [a.episode_key.split("/")[0] for a in first.alerts])

    def test_unknown_root_and_future_manifest_fail_closed(self):
        stream = tape()
        unknown = replace(stream[0], root="UNKNOWN")
        with self.assertRaises(ValueError):
            run((unknown,) + stream[1:])
        with self.assertRaises(ValueError):
            run(stream, universe=manifest(published_at_ns=END + 3_000_000))

    def test_late_gap_revises_only_affected_root_without_new_slot(self):
        stream = tape()
        gap = EventEnvelope(1, "synthetic", "market", SESSION, len(stream) + 1,
                            END + 3_000_000, END - 1_000_000, 1_000_000,
                            EventKind.GAP, "BETA", message_id="late-gap-BETA", covered=False)
        first, late = run(stream + (gap,)).closes
        self.assertEqual(late.coverage, {"ALPHA": True, "BETA": False, "GAMMA": True})
        self.assertEqual([c.root for c in late.candidates], ["BETA"])
        self.assertEqual((late.alerts[0].status, late.alerts[0].version),
                         ("incomplete", 2))
        with TemporaryDirectory() as directory:
            path = Path(directory) / "gap.sqlite3"
            with MarketJournal(path, SESSION, ROOTS, global_limit=2) as journal:
                journal.append_close(first.close_time_ns, first.candidates, first.coverage)
                journal.append_close(late.close_time_ns, late.candidates, late.coverage)
                decisions = journal.decisions()
                self.assertEqual(sum(d["disposition"] == "selected" for d in decisions), 2)
                self.assertEqual([d["disposition"] for d in decisions
                                  if d["episode_key"].startswith("BETA/")],
                                 ["selected", "revision"])

    def test_market_journal_restart_matches_uninterrupted_decisions(self):
        closes = run(tape(with_cancel=True)).closes
        with TemporaryDirectory() as directory:
            path = Path(directory) / "restart.sqlite3"
            with MarketJournal(path, SESSION, ROOTS, global_limit=1) as journal:
                journal.append_close(closes[0].close_time_ns,
                                     closes[0].candidates, closes[0].coverage)
            with MarketJournal(path, SESSION, ROOTS, global_limit=1) as journal:
                journal.append_close(closes[1].close_time_ns,
                                     closes[1].candidates, closes[1].coverage)
                resumed = journal.decisions()
            clean_path = Path(directory) / "clean.sqlite3"
            with MarketJournal(clean_path, SESSION, ROOTS, global_limit=1) as journal:
                for close in closes:
                    journal.append_close(close.close_time_ns, close.candidates, close.coverage)
                self.assertEqual(resumed, journal.decisions())
            statuses = {d["episode_key"].split("/")[0]: d["disposition"]
                        for d in resumed if d["version"] == 1}
            self.assertEqual(statuses["ALPHA"], "selected")
            self.assertEqual(statuses["BETA"], "suppressed")
            self.assertEqual(statuses["GAMMA"], "below_threshold")


if __name__ == "__main__":
    unittest.main()
