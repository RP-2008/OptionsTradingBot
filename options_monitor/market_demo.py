"""Offline multi-root replay, durable review allocation, and restart."""

from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory

from .fixture import OPEN_NS, SESSION, WINDOW_NS, events
from .market import Candidate
from .market_journal import MarketJournal
from .replay import replay


def _candidate(root: str, alert, close: int) -> Candidate:
    fractions = [e.upper_fraction for e in alert.evidence
                 if e.upper_fraction is not None
                 and e.upper_fraction <= Decimal("0.05")]
    return Candidate(alert.episode_key, root, SESSION, close, alert.version,
                     alert.status, alert.score_points,
                     min(fractions) if fractions else None)


def main() -> None:
    roots = ("ALPHA", "BETA", "GAMMA")
    close = OPEN_NS + WINDOW_NS + 1_000_000
    revisions = {root: replay(tuple(replace(event, root=root) for event in events()))[0]
                 for root in roots}
    coverage = dict.fromkeys(roots, True)
    with TemporaryDirectory() as directory:
        path = Path(directory) / "market.sqlite3"
        with MarketJournal(path, SESSION, roots, global_limit=2) as journal:
            journal.append_close(close,
                                 [_candidate(root, revisions[root][0], close)
                                  for root in roots], coverage)
            print("First close:", [(d["episode_key"].split("/")[0], d["disposition"])
                                   for d in journal.decisions()])
        with MarketJournal(path, SESSION, roots, global_limit=2) as journal:
            journal.append_close(close + 1,
                                 [_candidate("ALPHA", revisions["ALPHA"][1], close + 1)],
                                 coverage)
            print("After restart:", [(d["episode_key"].split("/")[0], d["version"],
                                      d["disposition"]) for d in journal.pending_outbox()])


if __name__ == "__main__":
    main()
