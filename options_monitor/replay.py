"""Minimal deterministic replay for the first integration contract."""

from decimal import Decimal

from .fixture import OPEN_NS, WINDOW_NS, historical_windows
from .models import AlertVersion, ChangeSet, EventEnvelope, EventKind, Evidence


def episode_key(event: EventEnvelope) -> str:
    return f"{event.root}/{event.session_id}/{OPEN_NS}"


def replay(events: tuple[EventEnvelope, ...]) -> tuple[tuple[AlertVersion, ...], tuple[ChangeSet, ...]]:
    """Return receipt-time revisions. This fixture is an interface exemplar, not a provider adapter."""
    active: dict[str, EventEnvelope] = {}
    quotes: dict[str, EventEnvelope] = {}
    ask_executions: set[str] = set()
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
                    if (event.condition == "simple" and quote is not None
                            and quote.event_time_ns < event.event_time_ns
                            and event.event_time_ns - quote.event_time_ns <= 1_000_000_000
                            and quote.bid is not None and quote.ask is not None
                            and quote.bid < quote.ask == event.option_price):
                        ask_executions.add(event.execution_id or "")
            if closed:
                affected = (episode_key(event),)
        elif event.kind == EventKind.CANCEL:
            reference = event.correction_of or ""
            if reference not in active and reference not in cancelled:
                pending_cancels.add(reference)
            cancelled.add(reference)
            active.pop(reference, None)
            ask_executions.discard(reference)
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
            next_alert = (score(first, tuple(active.values()), ask_executions, last_ordinal,
                                len(alerts) + 1) if complete else
                          AlertVersion(episode_key(first), len(alerts) + 1, "incomplete",
                                       last_ordinal, 0, ()))
            if next_alert and (not alerts or next_alert.status != alerts[-1].status
                               or next_alert.evidence != alerts[-1].evidence):
                alerts.append(next_alert)
        changes.append(ChangeSet(last_ordinal, affected, complete,
                                 tuple(sorted(pending_cancels))))
    return tuple(alerts), tuple(changes)


def score(first: EventEnvelope, trades: tuple[EventEnvelope, ...],
          ask_executions: set[str],
          cursor: int, version: int) -> AlertVersion:
    history = historical_windows()
    largest = max((trade.contracts or 0 for trade in trades), default=0)
    volume = sum(trade.contracts or 0 for trade in trades)
    classified = [trade for trade in trades if trade.execution_id in ask_executions]
    ask_count = len(classified)
    coverage = Decimal(len(classified)) / len(trades) if trades else Decimal(0)

    def ranked(name: str, value: int, unit: str, reference_field: str) -> Evidence:
        return Evidence(name, Decimal(value), unit,
                        sum(row[reference_field] >= value for row in history),
                        len(history), "20 earlier complete regular sessions, same root and interval")

    evidence = [ranked("largest_trade", largest, "contracts", "largest_trade"),
                ranked("root_volume", volume, "contracts", "root_volume")]
    if len(classified) >= 10 and coverage >= Decimal("0.80"):
        share = Decimal(ask_count) / len(classified)
        count = sum(Decimal(row["dominant_side_count"]) / row["classified"] >= share
                    for row in history)
        evidence.append(Evidence("dominant_quote_side_share", share, "fraction",
                                 count, len(history), "20 earlier complete regular sessions"))
    else:
        evidence.append(Evidence("dominant_quote_side_share", None, "fraction",
                                 None, len(history), "20 earlier complete regular sessions",
                                 "fewer than 10 classified prints or under 80% coverage"))

    points = sum(item.upper_fraction is not None
                 and item.upper_fraction <= Decimal("0.05") for item in evidence)
    return AlertVersion(episode_key(first), version,
                        "active" if points >= 2 else "withdrawn", cursor,
                        points, tuple(evidence))
