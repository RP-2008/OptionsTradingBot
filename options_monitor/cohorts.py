"""Point-in-time historical cohorts and conservative empirical upper-tail ranks.

These functions accept already qualified observations. They do not query a feed,
infer an option's initiator, or treat an incomplete interval as an empty one.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Iterable


@dataclass(frozen=True)
class CohortTarget:
    session_date: date
    decision_time_ns: int
    interval_index: int
    contract: str
    root: str
    product: str
    right: str
    dte_days: int
    dte_band: int
    moneyness_band: int
    liquidity_band: str
    session_type: str
    event_regime: str
    settlement_class: str


@dataclass(frozen=True)
class HistoricalWindow:
    session_date: date
    published_at_ns: int
    interval_index: int
    root: str
    product: str
    session_type: str
    event_regime: str
    settlement_class: str
    volume: int
    maximum: int | None
    complete: bool

    def __post_init__(self) -> None:
        if self.volume < 0 or (self.maximum is not None and self.maximum < 1):
            raise ValueError("volume must be nonnegative and maximum positive")
        if self.volume == 0 and self.maximum is not None:
            raise ValueError("a zero-trade window has no largest print")


@dataclass(frozen=True)
class HistoricalPrint:
    session_date: date
    published_at_ns: int
    interval_index: int
    contract: str
    root: str
    product: str
    right: str
    dte_days: int
    dte_band: int
    moneyness_band: int
    liquidity_band: str
    session_type: str
    event_regime: str
    settlement_class: str
    size: int

    def __post_init__(self) -> None:
        if self.size < 1:
            raise ValueError("print size must be positive")


@dataclass(frozen=True)
class RankResult:
    observed: Decimal | None
    k: int | None
    n: int
    upper_fraction: Decimal | None
    reason: str | None = None


@dataclass(frozen=True)
class WindowComparisons:
    volume: RankResult
    maximum: RankResult
    session_dates: tuple[date, ...]


@dataclass(frozen=True)
class SizeComparisons:
    exact_series: RankResult
    same_root_peer: RankResult
    peer_fallback: str


def _decimal(value: Decimal | int) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, (Decimal, int)):
        raise TypeError("rank observations must be integers or Decimals")
    return Decimal(value)


def empirical_rank(
    observed: Decimal | int | None,
    references: Iterable[Decimal | int | None],
    min_support: int = 19,
) -> RankResult:
    """Ties count as at least as extreme; missing observations do not enter n."""
    if min_support < 1:
        raise ValueError("min_support must be positive")
    values = tuple(_decimal(value) for value in references if value is not None)
    n = len(values)
    if observed is None:
        return RankResult(None, None, n, None, "no observed value")
    current = _decimal(observed)
    k = sum(value >= current for value in values)
    if n < min_support:
        return RankResult(current, k, n, None,
                          f"insufficient history: {n} observations; require {min_support}")
    return RankResult(current, k, n, Decimal(k + 1) / Decimal(n + 1))


def select_windows(
    target: CohortTarget,
    history: Iterable[HistoricalWindow],
    lookback: int = 20,
) -> tuple[HistoricalWindow, ...]:
    """Use the latest completed, available same-root/session/interval windows."""
    if lookback < 1:
        raise ValueError("lookback must be positive")
    eligible = [row for row in history if row.complete
                and row.session_date < target.session_date
                and row.published_at_ns <= target.decision_time_ns
                and row.interval_index == target.interval_index
                and row.root == target.root and row.product == target.product
                and row.session_type == target.session_type
                and row.event_regime == target.event_regime
                and row.settlement_class == target.settlement_class]
    dates = [row.session_date for row in eligible]
    if len(dates) != len(set(dates)):
        raise ValueError("duplicate complete windows for the same session and interval")
    return tuple(sorted(eligible, key=lambda row: row.session_date, reverse=True)[:lookback])


def window_comparisons(
    target: CohortTarget,
    history: Iterable[HistoricalWindow],
    observed_volume: int,
    observed_maximum: int | None,
    *,
    lookback: int = 20,
    min_support: int = 19,
) -> WindowComparisons:
    """Include covered zeros in volume; never assign a maximum to a zero window."""
    windows = select_windows(target, history, lookback)
    if observed_volume < 0:
        raise ValueError("observed volume must be nonnegative")
    if observed_volume == 0 and observed_maximum is not None:
        raise ValueError("a zero-trade window has no largest print")
    return WindowComparisons(
        empirical_rank(observed_volume, (row.volume for row in windows), min_support),
        empirical_rank(observed_maximum, (row.maximum for row in windows), min_support),
        tuple(row.session_date for row in windows),
    )


def _matching_print(target: CohortTarget, row: HistoricalPrint,
                    selected_dates: set[date]) -> bool:
    return (row.session_date in selected_dates
            and row.published_at_ns <= target.decision_time_ns
            and row.interval_index == target.interval_index
            and row.root == target.root and row.product == target.product
            and row.right == target.right
            and row.liquidity_band == target.liquidity_band
            and row.session_type == target.session_type
            and row.event_regime == target.event_regime
            and row.settlement_class == target.settlement_class)


def _peer_dte_compatible(target: CohortTarget, row: HistoricalPrint) -> bool:
    """No fallback may merge a 0DTE contract with one expiring later."""
    return (target.dte_days == 0) == (row.dte_days == 0)


def size_comparisons(
    target: CohortTarget,
    history: Iterable[HistoricalWindow],
    prints: Iterable[HistoricalPrint],
    observed_size: int,
    *,
    lookback: int = 20,
    min_support: int = 19,
) -> SizeComparisons:
    """Keep exact-series and same-root peer ranks separate.

    Peer fallback uses matching bands, then moneyness +/-1, then DTE +/-1.
    It stops at the first supported tier. Each wider tier includes narrower rows.
    """
    if observed_size < 1:
        raise ValueError("observed print size must be positive")
    dates = {row.session_date for row in select_windows(target, history, lookback)}
    rows = tuple(row for row in prints if _matching_print(target, row, dates))
    exact = empirical_rank(observed_size,
                           (row.size for row in rows if row.contract == target.contract
                            and _peer_dte_compatible(target, row)),
                           min_support)
    peers = tuple(row for row in rows if row.contract != target.contract
                  and _peer_dte_compatible(target, row))
    tiers = (
        ("strict", lambda row: row.moneyness_band == target.moneyness_band
         and row.dte_band == target.dte_band),
        ("wider_moneyness", lambda row: abs(row.moneyness_band - target.moneyness_band) <= 1
         and row.dte_band == target.dte_band),
        ("wider_dte", lambda row: abs(row.moneyness_band - target.moneyness_band) <= 1
         and abs(row.dte_band - target.dte_band) <= 1),
    )
    last_rank: RankResult | None = None
    for name, predicate in tiers:
        last_rank = empirical_rank(observed_size,
                                   (row.size for row in peers if predicate(row)),
                                   min_support)
        if last_rank.reason is None:
            return SizeComparisons(exact, last_rank, name)
    assert last_rank is not None
    return SizeComparisons(exact, last_rank, "wider_dte")
