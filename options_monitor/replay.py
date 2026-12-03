"""Minimal deterministic replay for the first integration contract."""

from .eligibility import assess_trade
from .fixture import OPEN_NS, WINDOW_NS, historical_windows
from .models import AlertVersion, ChangeSet, EventEnvelope, EventKind
from .scoring import score_episode


def episode_key(event: EventEnvelope) -> str:
    return f"{event.root}/{event.session_id}/{OPEN_NS}"


def replay(events: tuple[EventEnvelope, ...]) -> tuple[tuple[AlertVersion, ...], tuple[ChangeSet, ...]]:
    """Return receipt-time revisions. This fixture is an interface exemplar, not a provider adapter."""
    active: dict[str, EventEnvelope] = {}
    quotes: dict[str, EventEnvelope] = {}
    quote_sides: dict[str, str] = {}
    pending_cancels: set[str] = set()
    cancelled: set[str] = set()
    seen: set[tuple[str, str, str]] = set()
    alerts: list[AlertVersion] = []
    changes: list[ChangeSet] = []
    closed = False
    incomplete = False
    last_ordinal = 0
    first: EventEnvelope | None = None

    for event in events:
        if event.receipt_ordinal <= last_ordinal:
            raise ValueError("receipt ordinals must increase")
        last_ordinal = event.receipt_ordinal
        first = first or event
        identity = (event.source, event.partition, event.message_id or f"receipt-{last_ordinal}")
        if identity in seen:
            changes.append(ChangeSet(last_ordinal, (), not incomplete and not pending_cancels,
                                     tuple(sorted(pending_cancels))))
            continue
        seen.add(identity)
        affected = ()
        if event.kind == EventKind.TRADE:
            if event.execution_id in pending_cancels:
                pending_cancels.remove(event.execution_id)
            elif event.execution_id not in cancelled:
                if event.execution_id in active:
                    incomplete = True
                else:
                    active[event.execution_id] = event
                    quote = quotes.get(event.contract or "")
                    assessment = assess_trade(event, (quote,) if quote is not None else ())
                    if assessment.quote_side:
                        quote_sides[event.execution_id or ""] = assessment.quote_side
            if closed:
                affected = (episode_key(event),)
        elif event.kind == EventKind.CANCEL:
            reference = event.correction_of or ""
            if reference not in active and reference not in cancelled:
                pending_cancels.add(reference)
            cancelled.add(reference)
            active.pop(reference, None)
            quote_sides.pop(reference, None)
            if closed:
                affected = (episode_key(event),)
        elif event.kind == EventKind.QUOTE:
            quotes[event.contract or ""] = event
        elif event.kind == EventKind.GAP:
            incomplete = True
            affected = (episode_key(event),)
        elif event.kind == EventKind.CLOCK:
            if event.event_time_ns < OPEN_NS + WINDOW_NS:
                raise ValueError("decision clock is before episode close")
            closed = True
            affected = (episode_key(event),)

        complete = not incomplete and not pending_cancels
        if affected and closed:
            next_alert = (score_episode(first, tuple(active.values()), quote_sides,
                                        historical_windows(), last_ordinal, len(alerts) + 1,
                                        episode_key(first)) if complete else
                          AlertVersion(episode_key(first), len(alerts) + 1, "incomplete",
                                       last_ordinal, 0, ()))
            if next_alert and (not alerts or next_alert.status != alerts[-1].status
                               or next_alert.evidence != alerts[-1].evidence):
                alerts.append(next_alert)
        changes.append(ChangeSet(last_ordinal, affected, complete,
                                 tuple(sorted(pending_cancels))))
    return tuple(alerts), tuple(changes)
