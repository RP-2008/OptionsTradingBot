"""Offline root-volume discovery from a normalized, authorized daily report.

This module does not fetch market data or certify a source's market coverage.
Every row is a root with positive volume on one session. Missing roots are
unknown, never silently interpreted as covered zero-volume days.
"""

import argparse
import csv
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Iterable, TextIO

from .cohorts import RankResult, empirical_rank


@dataclass(frozen=True)
class RootDailyVolume:
    session_date: date
    root: str
    volume: int


@dataclass(frozen=True)
class RootVolumeCandidate:
    root: str
    volume: int
    active_day_rank: RankResult


@dataclass(frozen=True)
class RootVolumeScreen:
    reviewed_roots: tuple[RootVolumeCandidate, ...]
    detail_roots: tuple[RootVolumeCandidate, ...]
    unsupported_roots: tuple[RootVolumeCandidate, ...]


def read_root_volume_csv(stream: TextIO) -> tuple[RootDailyVolume, ...]:
    """Read a normalized CSV; source-specific importers must validate coverage."""
    reader = csv.DictReader(stream)
    if reader.fieldnames != ["session_date", "root", "volume"]:
        raise ValueError("expected CSV columns: session_date,root,volume")
    rows = []
    for line_number, row in enumerate(reader, 2):
        try:
            if None in row or any(value is None for value in row.values()):
                raise ValueError("wrong number of fields")
            session = date.fromisoformat(row["session_date"])
            root = row["root"]
            if not root or root != root.strip() or any(ch.isspace() for ch in root):
                raise ValueError("invalid root")
            raw_volume = row["volume"]
            if not raw_volume.isascii() or not raw_volume.isdecimal():
                raise ValueError("volume must be a nonnegative integer")
            volume = int(raw_volume)
            if volume < 1:
                raise ValueError("listed rows must have positive volume")
            rows.append(RootDailyVolume(session, root, volume))
        except ValueError as exc:
            raise ValueError(f"CSV line {line_number}: {exc}") from exc
    if not rows:
        raise ValueError("empty volume report")
    return tuple(rows)


def screen_root_daily_volume(
    rows: Iterable[RootDailyVolume], session_date: date, *,
    lookback_active_days: int = 20, min_support: int = 19,
    max_detail_roots: int = 10,
) -> RootVolumeScreen:
    """Find unusual root totals among roots present today, with no root list."""
    if lookback_active_days < 1 or min_support < 1 or max_detail_roots < 0:
        raise ValueError("invalid scan limits")
    by_root: dict[str, dict[date, int]] = defaultdict(dict)
    for row in rows:
        if (not row.root or row.root != row.root.strip()
                or any(ch.isspace() for ch in row.root)
                or isinstance(row.volume, bool) or row.volume < 1):
            raise ValueError("invalid root-volume row")
        if row.session_date > session_date:
            raise ValueError("future data cannot enter an as-of screen")
        if row.session_date in by_root[row.root]:
            raise ValueError("duplicate root-day volume")
        by_root[row.root][row.session_date] = row.volume

    reviewed = []
    for root, days in by_root.items():
        if session_date not in days:
            continue
        previous = sorted((day for day in days if day < session_date), reverse=True)
        history = [days[day] for day in previous[:lookback_active_days]]
        reviewed.append(RootVolumeCandidate(
            root, days[session_date], empirical_rank(days[session_date], history, min_support)))
    reviewed.sort(key=lambda row: (
        row.active_day_rank.upper_fraction if row.active_day_rank.upper_fraction is not None
        else Decimal("Infinity"), -row.volume, row.root))
    qualified = tuple(row for row in reviewed if row.active_day_rank.upper_fraction is not None
                      and row.active_day_rank.upper_fraction <= Decimal("0.05"))
    unsupported = tuple(row for row in reviewed if row.active_day_rank.reason is not None)
    return RootVolumeScreen(tuple(reviewed), qualified[:max_detail_roots], unsupported)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--file", required=True, type=Path,
                        help="normalized CSV from an authorized full-market source")
    parser.add_argument("--date", required=True, type=date.fromisoformat,
                        help="session date in YYYY-MM-DD")
    args = parser.parse_args()
    with args.file.open(newline="", encoding="utf-8") as stream:
        rows = read_root_volume_csv(stream)
    screen = screen_root_daily_volume(rows, args.date)
    print(f"Reviewed {len(screen.reviewed_roots)} roots; "
          f"{len(screen.unsupported_roots)} lack active-day history.")
    for candidate in screen.detail_roots:
        rank = candidate.active_day_rank
        print(f"{candidate.root} | {candidate.volume} contracts | "
              f"upper-tail {rank.upper_fraction:.4f} ({rank.k}/{rank.n} earlier active days)")
    print("Preliminary root-volume candidates only; source coverage is not verified by this tool.")


if __name__ == "__main__":
    main()
