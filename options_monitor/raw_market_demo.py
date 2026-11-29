"""Offline receipt tape across three roots with a durable shared close."""

from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

from .fixture import OPEN_NS, SESSION, WINDOW_NS, events, historical_windows
from .market_journal import MarketJournal
from .models import EventEnvelope, EventKind
from .raw_market_replay import replay_market
from .universe import UniverseManifest


def main() -> None:
    roots = ("ALPHA", "BETA", "GAMMA")
    end = OPEN_NS + WINDOW_NS
    tape: list[EventEnvelope] = []

    def add(event: EventEnvelope, receipt_time_ns: int | None = None) -> None:
        ordinal = len(tape) + 1
        tape.append(replace(event, receipt_ordinal=ordinal,
                            receipt_time_ns=(receipt_time_ns if receipt_time_ns is not None
                                             else OPEN_NS + ordinal * 1_000_000)))

    source = events()
    for event in source[:-2]:
        for root in roots[:2]:
            add(replace(event, root=root, message_id=f"{root}-{event.message_id}",
                        contract=f"{root}-{event.contract}" if event.contract else None))
    for root in roots:
        add(EventEnvelope(1, "synthetic", "market", SESSION, 1, 1, end - 1_000_000,
                          1_000_000, EventKind.COVERAGE, root,
                          message_id=f"coverage-{root}"))
    add(EventEnvelope(1, "synthetic", "market", SESSION, 1, 1, end + 1_000_000,
                      1_000_000, EventKind.CLOCK, "*", message_id="global-close"),
        end + 2_000_000)
    add(replace(source[-1], root="ALPHA", message_id="ALPHA-cancel"), end + 3_000_000)

    universe = UniverseManifest(SESSION, roots, OPEN_NS - 1, OPEN_NS,
                                "synthetic-fixture", "v1")
    result = replay_market(tuple(tape), universe,
                           {root: historical_windows() for root in roots}, OPEN_NS)
    with TemporaryDirectory() as directory:
        path = Path(directory) / "market.sqlite3"
        with MarketJournal(path, SESSION, roots, global_limit=1) as journal:
            first = result.closes[0]
            journal.append_close(first.close_time_ns, first.candidates, first.coverage)
            print("First close:", [(d["episode_key"].split("/")[0], d["disposition"])
                                   for d in journal.decisions()])
        with MarketJournal(path, SESSION, roots, global_limit=1) as journal:
            late = result.closes[1]
            journal.append_close(late.close_time_ns, late.candidates, late.coverage)
            print("After restart:", [(d["episode_key"].split("/")[0], d["version"],
                                      d["disposition"]) for d in journal.pending_outbox()])


if __name__ == "__main__":
    main()
