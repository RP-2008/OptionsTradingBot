"""Deterministic review allocation across many roots at each decision close.

This module accepts already scored episodes. Feed coverage and scoring are
separate prerequisites; no symbol is privileged by the allocator.
"""

from dataclasses import dataclass
from decimal import Decimal
from typing import Iterable


@dataclass(frozen=True)
class Candidate:
    episode_key: str
    root: str
    session_id: str
    close_time_ns: int
    version: int
    status: str
    score_points: int
    smallest_qualifying_fraction: Decimal | None

    def __post_init__(self) -> None:
        if not self.episode_key or not self.root or not self.session_id:
            raise ValueError("candidate identity is required")
        if not self.episode_key.startswith(f"{self.root}/{self.session_id}/"):
            raise ValueError("episode key does not match root and session")
        if self.version < 1 or self.score_points < 0:
            raise ValueError("invalid version or points")
        if self.status not in ("active", "withdrawn", "incomplete"):
            raise ValueError("invalid candidate status")
        if (self.smallest_qualifying_fraction is not None and
                not 0 <= self.smallest_qualifying_fraction <= 1):
            raise ValueError("fraction must be between zero and one")


@dataclass(frozen=True)
class Decision:
    episode_key: str
    version: int
    disposition: str
    reason: str | None


class MarketAllocator:
    """Session-scoped state; call once with every candidate at a given close."""

    def __init__(self, session_id: str, *, global_limit: int = 10,
                 per_root_limit: int = 2, minimum_points: int = 2) -> None:
        if not session_id or global_limit < 0 or per_root_limit < 0 or minimum_points < 1:
            raise ValueError("invalid allocator settings")
        self.session_id = session_id
        self.global_limit = global_limit
        self.per_root_limit = per_root_limit
        self.minimum_points = minimum_points
        self.global_used = 0
        self.root_used: dict[str, int] = {}
        self._last_close: int | None = None
        self._last_version: dict[str, int] = {}
        self._original_disposition: dict[str, str] = {}

    def allocate_close(self, candidates: Iterable[Candidate], *,
                       close_time_ns: int | None = None) -> tuple[Decision, ...]:
        batch = tuple(candidates)
        if close_time_ns is None and not batch:
            raise ValueError("an empty close requires its decision time")
        close = close_time_ns if close_time_ns is not None else batch[0].close_time_ns
        if self._last_close is not None and close <= self._last_close:
            raise ValueError("closes must be submitted once in increasing order")
        if any(c.session_id != self.session_id or c.close_time_ns != close for c in batch):
            raise ValueError("all candidates must share session and close")
        if len({c.episode_key for c in batch}) != len(batch):
            raise ValueError("duplicate episode at one close")
        for candidate in batch:
            prior = self._last_version.get(candidate.episode_key)
            if prior is not None and candidate.version <= prior:
                raise ValueError("revisions must increase in version")

        # Rank the entire simultaneous batch before consuming any capacity.
        ranked = sorted(batch, key=lambda c: (-c.score_points,
                       c.smallest_qualifying_fraction if c.smallest_qualifying_fraction
                       is not None else Decimal("Infinity"), c.root, c.episode_key))
        decisions = []
        for candidate in ranked:
            original = self._original_disposition.get(candidate.episode_key)
            if original is not None:
                decisions.append(Decision(candidate.episode_key, candidate.version,
                                          "revision" if original == "selected" else "suppressed",
                                          None if original == "selected" else "previously suppressed"))
            elif candidate.status != "active" or candidate.score_points < self.minimum_points:
                decisions.append(Decision(candidate.episode_key, candidate.version,
                                          "below_threshold", "not a qualifying active episode"))
            elif self.root_used.get(candidate.root, 0) >= self.per_root_limit:
                decisions.append(Decision(candidate.episode_key, candidate.version,
                                          "suppressed", "root review limit"))
                self._original_disposition[candidate.episode_key] = "suppressed"
            elif self.global_used >= self.global_limit:
                decisions.append(Decision(candidate.episode_key, candidate.version,
                                          "suppressed", "global review limit"))
                self._original_disposition[candidate.episode_key] = "suppressed"
            else:
                self.global_used += 1
                self.root_used[candidate.root] = self.root_used.get(candidate.root, 0) + 1
                self._original_disposition[candidate.episode_key] = "selected"
                decisions.append(Decision(candidate.episode_key, candidate.version,
                                          "selected", None))
            self._last_version[candidate.episode_key] = candidate.version
        self._last_close = close
        return tuple(decisions)
