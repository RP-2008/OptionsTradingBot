"""Durable offline replay of scored, simultaneous multi-root closes.

This receives qualified per-root candidates, not raw market messages. Every
configured root must have an explicit covered/uncovered state at each close.
An uncovered root may emit an incomplete revision to retract an earlier alert.
"""

import json
import sqlite3
from dataclasses import asdict
from decimal import Decimal
from pathlib import Path
from typing import Mapping, Sequence

from .market import Candidate, MarketAllocator


def _batch_json(candidates: Sequence[Candidate], coverage: Mapping[str, bool]) -> str:
    rows = []
    for candidate in sorted(candidates, key=lambda item: item.episode_key):
        row = asdict(candidate)
        fraction = row["smallest_qualifying_fraction"]
        row["smallest_qualifying_fraction"] = str(fraction) if fraction is not None else None
        rows.append(row)
    return json.dumps({"candidates": rows, "coverage": dict(coverage)}, sort_keys=True)


def _candidate(row: dict) -> Candidate:
    fraction = row["smallest_qualifying_fraction"]
    row["smallest_qualifying_fraction"] = Decimal(fraction) if fraction is not None else None
    return Candidate(**row)


class MarketJournal:
    """One session/universe/policy per SQLite file, with atomic decision outbox."""

    def __init__(self, path: Path, session_id: str, expected_roots: Sequence[str], *,
                 global_limit: int = 10, per_root_limit: int = 2,
                 minimum_points: int = 2) -> None:
        roots = tuple(sorted(set(expected_roots)))
        if not roots or len(roots) != len(expected_roots) or any(not root for root in roots):
            raise ValueError("expected roots must be distinct and nonempty")
        # Validate settings before recording them in a persistent file.
        MarketAllocator(session_id, global_limit=global_limit,
                        per_root_limit=per_root_limit, minimum_points=minimum_points)
        self.session_id = session_id
        self.roots = roots
        self.settings = {"session_id": session_id, "roots": roots,
                         "global_limit": global_limit, "per_root_limit": per_root_limit,
                         "minimum_points": minimum_points}
        self.connection = sqlite3.connect(path, isolation_level=None, timeout=30)
        self.connection.execute("PRAGMA journal_mode=WAL")
        self.connection.execute("PRAGMA synchronous=FULL")
        self.connection.executescript("""
            CREATE TABLE IF NOT EXISTS policy (id INTEGER PRIMARY KEY CHECK (id=1), payload TEXT);
            CREATE TABLE IF NOT EXISTS closes (
                close_time_ns INTEGER PRIMARY KEY, payload TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS decisions (
                episode_key TEXT NOT NULL, version INTEGER NOT NULL,
                close_time_ns INTEGER NOT NULL, disposition TEXT NOT NULL,
                payload TEXT NOT NULL,
                delivered INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (episode_key, version)
            );
        """)
        policy = json.dumps(self.settings, sort_keys=True)
        existing = self.connection.execute("SELECT payload FROM policy WHERE id=1").fetchone()
        if existing is None:
            self.connection.execute("INSERT INTO policy(id, payload) VALUES (1, ?)", (policy,))
        elif existing[0] != policy:
            self.connection.close()
            raise ValueError("journal session, universe or budget policy changed")

    def close(self) -> None:
        self.connection.close()

    def __enter__(self) -> "MarketJournal":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def append_close(self, close_time_ns: int, candidates: Sequence[Candidate],
                     coverage: Mapping[str, bool]) -> bool:
        """Commit a complete cross-root close and its decisions; False on exact retry."""
        if set(coverage) != set(self.roots) or any(type(v) is not bool for v in coverage.values()):
            raise ValueError("every configured root needs explicit boolean coverage")
        if any(c.root not in self.roots or
               (not coverage[c.root] and c.status != "incomplete") or
               c.session_id != self.session_id or c.close_time_ns != close_time_ns
               for c in candidates):
            raise ValueError("candidate is outside the covered session/close universe")
        payload = _batch_json(candidates, coverage)
        connection = self.connection
        connection.execute("BEGIN IMMEDIATE")
        try:
            existing = connection.execute(
                "SELECT payload FROM closes WHERE close_time_ns=?", (close_time_ns,)
            ).fetchone()
            if existing is not None:
                if existing[0] != payload:
                    raise ValueError("conflicting contents for an existing close")
                connection.execute("COMMIT")
                return False
            latest = connection.execute("SELECT MAX(close_time_ns) FROM closes").fetchone()[0]
            if latest is not None and close_time_ns <= latest:
                raise ValueError("new closes must advance in decision time")
            connection.execute("INSERT INTO closes(close_time_ns, payload) VALUES (?, ?)",
                               (close_time_ns, payload))
            allocator = MarketAllocator(self.session_id,
                                        global_limit=self.settings["global_limit"],
                                        per_root_limit=self.settings["per_root_limit"],
                                        minimum_points=self.settings["minimum_points"])
            rows = connection.execute(
                "SELECT close_time_ns, payload FROM closes ORDER BY close_time_ns"
            ).fetchall()
            for stamp, encoded in rows:
                batch = json.loads(encoded)
                decisions = allocator.allocate_close(
                    tuple(_candidate(row) for row in batch["candidates"]),
                    close_time_ns=stamp)
                for decision in decisions:
                    decision_payload = json.dumps(asdict(decision), sort_keys=True)
                    old = connection.execute(
                        "SELECT payload, close_time_ns FROM decisions "
                        "WHERE episode_key=? AND version=?",
                        (decision.episode_key, decision.version),
                    ).fetchone()
                    if old is not None and old != (decision_payload, stamp):
                        raise ValueError("replay changed a committed market decision")
                    if old is None:
                        connection.execute(
                            "INSERT INTO decisions(episode_key, version, close_time_ns, "
                            "disposition, payload) VALUES (?, ?, ?, ?, ?)",
                            (decision.episode_key, decision.version, stamp,
                             decision.disposition, decision_payload))
            connection.execute("COMMIT")
            return True
        except Exception:
            connection.execute("ROLLBACK")
            raise

    def decisions(self) -> tuple[dict, ...]:
        rows = self.connection.execute(
            "SELECT payload FROM decisions ORDER BY close_time_ns, episode_key, version"
        ).fetchall()
        return tuple(json.loads(payload) for (payload,) in rows)

    def pending_outbox(self) -> tuple[dict, ...]:
        rows = self.connection.execute(
            "SELECT payload FROM decisions WHERE delivered=0 "
            "AND disposition IN ('selected', 'revision') "
            "ORDER BY close_time_ns, episode_key, version"
        ).fetchall()
        return tuple(json.loads(payload) for (payload,) in rows)

    def acknowledge(self, episode_key: str, version: int) -> None:
        cursor = self.connection.execute(
            "UPDATE decisions SET delivered=1 WHERE episode_key=? AND version=? "
            "AND disposition IN ('selected', 'revision')",
            (episode_key, version))
        if cursor.rowcount != 1:
            raise ValueError("unknown deliverable version")
