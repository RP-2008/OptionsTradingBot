"""Synthetic receipt stream with a hand-checkable alert and withdrawal."""

from decimal import Decimal

from .models import EventEnvelope, EventKind

ROOT = "DEMO"
SESSION = "2026-11-27-regular"
OPEN_NS = 9 * 3_600_000_000_000 + 30 * 60_000_000_000
WINDOW_NS = 5 * 60_000_000_000


def historical_windows() -> tuple[dict[str, int], ...]:
    """Twenty complete prior sessions at the same five-minute offset."""
    return tuple({"largest_trade": 200, "root_volume": 900,
                  "dominant_side_count": 13 if index < 4 else 10,
                  "classified": 16} for index in range(20))


def events() -> tuple[EventEnvelope, ...]:
    stream = []

    def add(kind: EventKind, *, size: int | None = None, execution: str | None = None,
            correction: str | None = None, condition: str | None = None,
            contract: str | None = None, bid: str | None = None,
            ask: str | None = None, price: str = "2") -> None:
        ordinal = len(stream) + 1
        stream.append(EventEnvelope(
            schema_version=1, source="synthetic", partition="demo-1",
            session_id=SESSION, receipt_ordinal=ordinal,
            receipt_time_ns=OPEN_NS + ordinal * 1_000_000,
            event_time_ns=(OPEN_NS + WINDOW_NS + 1_000_000
                           if kind in (EventKind.CLOCK, EventKind.CANCEL)
                           else OPEN_NS + ordinal * 1_000_000),
            clock_precision_ns=1_000_000, kind=kind, root=ROOT,
            contract=contract, message_id=f"message-{ordinal}",
            execution_id=execution, correction_of=correction,
            contracts=size, option_price=Decimal(price) if size else None,
            condition=condition, venue="TEST" if size else None,
            bid=Decimal(bid) if bid else None, ask=Decimal(ask) if ask else None))

    add(EventKind.QUOTE, contract="DEMO-C-1", bid="1.90", ask="2.00")
    add(EventKind.QUOTE, contract="DEMO-C-2", bid="1.90", ask="2.00")
    add(EventKind.TRADE, size=600, execution="large", contract="DEMO-C-1", condition="simple")
    for index in range(19):
        add(EventKind.TRADE, size=150 if index == 0 else 55 if index == 1 else 35,
            execution=f"small-{index}", contract="DEMO-C-2",
            condition="simple",
            price="1.90" if 11 <= index < 15 else "1.95" if index >= 15 else "2")
    add(EventKind.CLOCK)
    add(EventKind.CANCEL, correction="large")
    return tuple(stream)
