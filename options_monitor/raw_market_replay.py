"""Receipt-order synthetic replay over an explicit multi-root universe.

The first implementation supports one five-minute session interval. It keeps
each root's trades, quotes and corrections separate, then closes all roots on
one global clock tick. Nothing in this module reads licensed market data.
"""

from dataclasses import dataclass, replace
from decimal import Decimal
from typing import Mapping, Sequence

from .eligibility import assess_trade
from .market import Candidate
from .models import AlertVersion, ChangeSet, EventEnvelope, EventKind
from .scoring import score_episode
from .universe import UniverseManifest


WINDOW_NS = 5 * 60 * 1_000_000_000


@dataclass(frozen=True)
class RawClose:
    close_time_ns: int
    candidates: tuple[Candidate, ...]
    coverage: dict[str, bool]
    alerts: tuple[AlertVersion, ...]
    reasons: dict[str, str]


@dataclass(frozen=True)
class RawReplayResult:
    closes: tuple[RawClose, ...]
    changes: tuple[ChangeSet, ...]


def _candidate(alert: AlertVersion, root: str, session_id: str,
               close_time_ns: int) -> Candidate:
    fractions = [e.upper_fraction for e in alert.evidence
                 if e.upper_fraction is not None and e.upper_fraction <= Decimal("0.05")]
    return Candidate(alert.episode_key, root, session_id, close_time_ns, alert.version,
                     alert.status, alert.score_points,
                     min(fractions) if fractions else None)


def replay_market(
    events: tuple[EventEnvelope, ...],
    manifest: UniverseManifest,
    history_by_root: Mapping[str, Sequence[Mapping[str, int]]],
    session_open_ns: int,
    *,
    window_ns: int = WINDOW_NS,
) -> RawReplayResult:
    """Rebuild one complete receipt prefix, returning all close and revision batches.

    A COVERAGE(True) message is required for each observed root. A GAP is
    irrevocable in this version, so later COVERAGE(True) cannot restore it.
    Retrying a source message ID with different contents is an error.
    """
    if session_open_ns < 0 or window_ns <= 0:
        raise ValueError("session open and interval length must be valid")
    roots = tuple(sorted(manifest.roots))
    if set(history_by_root) != set(roots):
        raise ValueError("provide a separate history entry for every universe root")
    end_ns = session_open_ns + window_ns
    active: dict[str, dict[str, EventEnvelope]] = {root: {} for root in roots}
    quotes: dict[str, dict[str, EventEnvelope]] = {root: {} for root in roots}
    sides: dict[str, dict[str, str]] = {root: {} for root in roots}
    pending: dict[str, set[str]] = {root: set() for root in roots}
    cancelled: dict[str, set[str]] = {root: set() for root in roots}
    declared = {root: False for root in roots}
    gaps = {root: False for root in roots}
    conflict = {root: False for root in roots}
    last_alert: dict[str, AlertVersion] = {}
    seen: dict[tuple[str, str, str, str], EventEnvelope] = {}
    closes: list[RawClose] = []
    changes: list[ChangeSet] = []
    last_ordinal = 0
    clock_seen = False
    last_close_time = -1

    def covered(root: str) -> bool:
        return declared[root] and not gaps[root]

    def reasons() -> dict[str, str]:
        result = {}
        for root in roots:
            if gaps[root]:
                result[root] = "feed_gap"
            elif not declared[root]:
                result[root] = "coverage_not_declared"
            elif conflict[root]:
                result[root] = "execution_identity_conflict"
            elif pending[root]:
                result[root] = "unresolved_correction"
        return result

    def resolve(root: str, decision_cursor: int, stamp: int,
                reference: EventEnvelope) -> AlertVersion | None:
        key = f"{root}/{manifest.session_id}/{session_open_ns}"
        if not covered(root) and root not in last_alert:
            return None
        if gaps[root] or conflict[root] or pending[root] or not covered(root):
            next_alert = AlertVersion(key, last_alert[root].version + 1 if root in last_alert
                                      else 1, "incomplete", decision_cursor, 0, ())
        else:
            next_alert = score_episode(reference, tuple(active[root].values()), sides[root],
                                       history_by_root[root], decision_cursor,
                                       last_alert[root].version + 1 if root in last_alert else 1,
                                       key)
        previous = last_alert.get(root)
        if previous and next_alert.status == previous.status and next_alert.evidence == previous.evidence:
            return None
        last_alert[root] = next_alert
        return next_alert

    for event in events:
        if event.receipt_ordinal <= last_ordinal:
            raise ValueError("receipt ordinals must increase")
        last_ordinal = event.receipt_ordinal
        if event.session_id != manifest.session_id:
            raise ValueError("event session differs from universe")
        if event.kind == EventKind.CLOCK:
            if event.root != "*":
                raise ValueError("global clock must use root '*'")
        elif event.root not in roots:
            raise ValueError("event root is outside the point-in-time universe")
        if not event.message_id:
            raise ValueError("documented message identity is required")
        identity = (event.source, event.partition, event.session_id, event.message_id)
        previous_message = seen.get(identity)
        if previous_message is not None:
            if replace(event, receipt_ordinal=previous_message.receipt_ordinal,
                       receipt_time_ns=previous_message.receipt_time_ns) != previous_message:
                raise ValueError("same source message ID has conflicting contents")
            changes.append(ChangeSet(last_ordinal, (),
                                     all(covered(root) and not pending[root] and not conflict[root]
                                         for root in roots),
                                     tuple(sorted(f"{root}:{ref}" for root in roots
                                                  for ref in pending[root]))))
            continue
        seen[identity] = event
        root = event.root
        if event.kind == EventKind.CLOCK:
            if clock_seen:
                raise ValueError("only one global clock is supported per interval")
            if event.event_time_ns < end_ns:
                raise ValueError("decision clock precedes the interval close")
            clock_seen = True
            stamp = max(event.event_time_ns, event.receipt_time_ns)
            manifest.require_as_of(manifest.session_id, stamp)
            evaluated = tuple((r, resolve(r, last_ordinal, stamp, replace(event, root=r)))
                              for r in roots)
            alerts = tuple(alert for _, alert in evaluated if alert is not None)
            close_coverage = {r: covered(r) for r in roots}
            closes.append(RawClose(stamp,
                                   tuple(_candidate(alert, r, manifest.session_id, stamp)
                                         for r, alert in evaluated if alert is not None),
                                   close_coverage, alerts, reasons()))
            last_close_time = stamp
            affected = tuple(alert.episode_key for alert in alerts)
        else:
            affected = ()
            if event.kind in (EventKind.TRADE, EventKind.QUOTE):
                if not session_open_ns <= event.event_time_ns < end_ns:
                    raise ValueError("trade or quote is outside the supported interval")
            if event.kind == EventKind.TRADE:
                ref = event.execution_id or ""
                if ref in pending[root]:
                    pending[root].remove(ref)
                elif ref not in cancelled[root]:
                    if ref in active[root]:
                        conflict[root] = True
                    else:
                        active[root][ref] = event
                        quote = quotes[root].get(event.contract or "")
                        assessment = assess_trade(event, (quote,) if quote is not None else ())
                        if assessment.quote_side:
                            sides[root][ref] = assessment.quote_side
            elif event.kind == EventKind.CANCEL:
                ref = event.correction_of or ""
                if ref not in active[root] and ref not in cancelled[root]:
                    pending[root].add(ref)
                cancelled[root].add(ref)
                active[root].pop(ref, None)
                sides[root].pop(ref, None)
            elif event.kind == EventKind.QUOTE:
                quotes[root][event.contract or ""] = event
            elif event.kind == EventKind.COVERAGE:
                declared[root] = event.covered
            elif event.kind == EventKind.GAP:
                gaps[root] = True
            if clock_seen and event.kind in (EventKind.TRADE, EventKind.CANCEL,
                                              EventKind.COVERAGE, EventKind.GAP):
                stamp = max(last_close_time + 1, event.receipt_time_ns, event.event_time_ns)
                manifest.require_as_of(manifest.session_id, stamp)
                revised = resolve(root, last_ordinal, stamp, event)
                changed_coverage = closes[-1].coverage[root] != covered(root)
                if revised is not None or changed_coverage:
                    current_coverage = {r: covered(r) for r in roots}
                    alerts = (revised,) if revised is not None else ()
                    closes.append(RawClose(stamp,
                                           (_candidate(revised, root, manifest.session_id, stamp),)
                                           if revised is not None else (),
                                           current_coverage, alerts, reasons()))
                    last_close_time = stamp
                    affected = (f"{root}/{manifest.session_id}/{session_open_ns}",)
        changes.append(ChangeSet(last_ordinal, affected,
                                 all(covered(r) and not pending[r] and not conflict[r]
                                     for r in roots),
                                 tuple(sorted(f"{r}:{ref}" for r in roots for ref in pending[r]))))
    return RawReplayResult(tuple(closes), tuple(changes))
