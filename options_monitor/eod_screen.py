"""Preliminary all-symbol end-of-day volume discovery from cached OHLCV bars.

This is a candidate screen, not a calibrated alert. Historical bars have no
zero-trade rows, so comparisons use only earlier active days and say so.
"""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Iterable

from .cohorts import RankResult, empirical_rank


@dataclass(frozen=True)
class DailyBar:
    session_date: date
    raw_symbol: str
    volume: int


@dataclass(frozen=True)
class RootActivity:
    root: str
    volume: int
    contracts_traded: int
    largest_contract: str
    largest_contract_volume: int
    active_day_rank: RankResult


@dataclass(frozen=True)
class ScreenResult:
    reviewed_roots: tuple[RootActivity, ...]
    detail_candidates: tuple[RootActivity, ...]
    unsupported_roots: tuple[RootActivity, ...]


def osi_root(symbol: str) -> str:
    if (not isinstance(symbol, str) or len(symbol) != 21
            or not symbol[:6].strip() or not symbol[6:12].isdigit()
            or symbol[12] not in "CP" or not symbol[13:].isdigit()):
        raise ValueError("a 21-character OCC option raw symbol is required")
    return symbol[:6].strip()


def screen_daily_bars(bars: Iterable[DailyBar], session_date: date, *,
                      lookback_active_days: int = 20, min_support: int = 19,
                      max_detail_roots: int = 10) -> ScreenResult:
    """Rank every root present today against its prior traded days, without root input."""
    if lookback_active_days < 1 or min_support < 1 or max_detail_roots < 0:
        raise ValueError("invalid scan limits")
    by_root_day: dict[str, dict[date, int]] = defaultdict(lambda: defaultdict(int))
    current_contracts: dict[str, list[DailyBar]] = defaultdict(list)
    seen: set[tuple[date, str]] = set()
    for bar in bars:
        if bar.volume < 1:
            raise ValueError("OHLCV bars must represent a positive-volume interval")
        if bar.session_date > session_date:
            raise ValueError("future bars cannot enter an as-of screen")
        identity = (bar.session_date, bar.raw_symbol)
        if identity in seen:
            raise ValueError("duplicate contract-day bar")
        seen.add(identity)
        root = osi_root(bar.raw_symbol)
        by_root_day[root][bar.session_date] += bar.volume
        if bar.session_date == session_date:
            current_contracts[root].append(bar)

    rows = []
    for root, contracts in current_contracts.items():
        earlier = by_root_day[root]
        dates = sorted((day for day in earlier if day < session_date), reverse=True)
        references = [earlier[day] for day in dates[:lookback_active_days]]
        volume = by_root_day[root][session_date]
        leader = max(contracts, key=lambda bar: (bar.volume, bar.raw_symbol))
        rows.append(RootActivity(
            root, volume, len(contracts), leader.raw_symbol, leader.volume,
            empirical_rank(volume, references, min_support)))
    rows.sort(key=lambda row: (row.active_day_rank.upper_fraction
                               if row.active_day_rank.upper_fraction is not None
                               else Decimal("Infinity"), -row.volume, row.root))
    selected = tuple(row for row in rows if row.active_day_rank.upper_fraction is not None
                     and row.active_day_rank.upper_fraction <= Decimal("0.05"))
    unsupported = tuple(row for row in rows if row.active_day_rank.reason is not None)
    return ScreenResult(tuple(rows), selected[:max_detail_roots], unsupported)
