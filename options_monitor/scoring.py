"""Pure per-episode scoring with explicit historical observations.

The caller selects point-in-time comparison windows before calling this module.
The bundled replay passes only its synthetic reference fixture.
"""

from collections import Counter
from decimal import Decimal
from typing import Mapping, Sequence

from .cohorts import empirical_rank
from .models import AlertVersion, EventEnvelope, Evidence


def score_episode(first: EventEnvelope, trades: Sequence[EventEnvelope],
                  sides: Mapping[str, str], history: Sequence[Mapping[str, int]],
                  cursor: int, version: int, episode_key: str) -> AlertVersion:
    """Award at most one point each for size, volume and quote-side concentration."""
    eligible_trades = [trade for trade in trades
                       if trade.covered and trade.condition == "simple"]
    largest = max((trade.contracts or 0 for trade in eligible_trades), default=None)
    volume = sum(trade.contracts or 0 for trade in eligible_trades)
    eligible_ids = {trade.execution_id for trade in eligible_trades}
    counts = Counter(side for execution, side in sides.items()
                     if execution in eligible_ids and side in ("at_ask", "at_bid"))
    classified = sum(counts.values())
    coverage = Decimal(classified) / len(eligible_trades) if eligible_trades else Decimal(0)
    cohort = "earlier complete sessions, same root and elapsed interval"

    def ranked(name: str, observed: Decimal | None, unit: str,
               references: Sequence[Decimal]) -> Evidence:
        result = empirical_rank(observed, references, min_support=19)
        return Evidence(name, observed, unit, result.k if result.reason is None else None,
                        result.n, cohort, result.reason)

    evidence = [ranked("largest_trade", Decimal(largest) if largest is not None else None,
                       "contracts",
                       [Decimal(row["largest_trade"]) for row in history]),
                ranked("root_volume", Decimal(volume), "contracts",
                       [Decimal(row["root_volume"]) for row in history])]
    if classified >= 10 and coverage >= Decimal("0.80"):
        share = Decimal(max(counts.values())) / classified
        evidence.append(ranked(
            "dominant_quote_side_share", share, "fraction",
            [Decimal(row["dominant_side_count"]) / row["classified"]
             for row in history if row["classified"] >= 10]))
    else:
        evidence.append(Evidence(
            "dominant_quote_side_share", None, "fraction", None, len(history), cohort,
            "fewer than 10 classified prints or under 80% coverage"))

    points = sum(item.upper_fraction is not None
                 and item.upper_fraction <= Decimal("0.05") for item in evidence)
    return AlertVersion(episode_key, version, "active" if points >= 2 else "withdrawn",
                        cursor, points, tuple(evidence))
