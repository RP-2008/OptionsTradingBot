"""SQLite receipt journal and idempotent local alert outbox for one replay scope."""

import json
import sqlite3
from dataclasses import asdict
from decimal import Decimal
from pathlib import Path

from .models import AlertVersion, EventEnvelope, EventKind
from .replay import replay


def event_json(event: EventEnvelope) -> str:
    payload = asdict(event)
    payload["kind"] = event.kind.value
    for key in ("option_price", "bid", "ask"):
        if payload[key] is not None:
            payload[key] = str(payload[key])
    return json.dumps(payload, sort_keys=True)


def event_from_json(payload: str, ordinal: int) -> EventEnvelope:
    data = json.loads(payload)
    data["receipt_ordinal"] = ordinal
    data["kind"] = EventKind(data["kind"])
    for key in ("option_price", "bid", "ask"):
        if data[key] is not None:
            data[key] = Decimal(data[key])
    return EventEnvelope(**data)


def stable_message(payload: str) -> dict:
    data = json.loads(payload)
    data.pop("receipt_ordinal")
    data.pop("receipt_time_ns")
    return data


def alert_json(alert: AlertVersion) -> str:
    data = asdict(alert)
    for evidence in data["evidence"]:
        if evidence["observed"] is not None:
            evidence["observed"] = str(evidence["observed"])
    return json.dumps(data, sort_keys=True)


class Journal:
    """One root, session and documented source partition per database file."""

    def __init__(self, path: Path) -> None:
        self.connection = sqlite3.connect(path, isolation_level=None, timeout=30)
        self.connection.execute("PRAGMA journal_mode=WAL")
        self.connection.execute("PRAGMA synchronous=FULL")
        self.connection.executescript("""
            CREATE TABLE IF NOT EXISTS events (
                ordinal INTEGER PRIMARY KEY AUTOINCREMENT,
                source TEXT NOT NULL,
                partition TEXT NOT NULL,
                session_id TEXT NOT NULL,
                root TEXT NOT NULL,
                message_id TEXT NOT NULL,
                payload TEXT NOT NULL,
                UNIQUE(source, partition, session_id, message_id)
            );
            CREATE TABLE IF NOT EXISTS alert_outbox (
                episode_key TEXT NOT NULL,
                version INTEGER NOT NULL,
                payload TEXT NOT NULL,
                delivered INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (episode_key, version)
            );
        """)

    def close(self) -> None:
        self.connection.close()

    def __enter__(self) -> "Journal":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def events(self) -> tuple[EventEnvelope, ...]:
        rows = self.connection.execute(
            "SELECT ordinal, payload FROM events ORDER BY ordinal").fetchall()
        return tuple(event_from_json(payload, ordinal) for ordinal, payload in rows)

    def append(self, event: EventEnvelope) -> bool:
        """Commit input and new alert versions together; return False on proven redelivery."""
        if not event.message_id:
            raise ValueError("a documented source message identity is required")
        payload = event_json(event)
        connection = self.connection
        connection.execute("BEGIN IMMEDIATE")
        try:
            first = connection.execute(
                "SELECT source, partition, session_id, root FROM events LIMIT 1").fetchone()
            scope = (event.source, event.partition, event.session_id, event.root)
            if first and first != scope:
                raise ValueError("journal scope changed; use another session database")
            existing = connection.execute(
                "SELECT payload FROM events WHERE source=? AND partition=? "
                "AND session_id=? AND message_id=?",
                (event.source, event.partition, event.session_id, event.message_id),
            ).fetchone()
            if existing:
                if stable_message(existing[0]) != stable_message(payload):
                    raise ValueError("same source message ID has conflicting contents")
                connection.execute("COMMIT")
                return False
            connection.execute(
                "INSERT INTO events(source, partition, session_id, root, message_id, payload) "
                "VALUES (?, ?, ?, ?, ?, ?)", (*scope, event.message_id, payload))
            alerts, _ = replay(self.events())
            for alert in alerts:
                encoded = alert_json(alert)
                row = connection.execute(
                    "SELECT payload FROM alert_outbox WHERE episode_key=? AND version=?",
                    (alert.episode_key, alert.version)).fetchone()
                if row and row[0] != encoded:
                    raise ValueError("replay changed an already versioned alert")
                if not row:
                    connection.execute(
                        "INSERT INTO alert_outbox(episode_key, version, payload) VALUES (?, ?, ?)",
                        (alert.episode_key, alert.version, encoded))
            connection.execute("COMMIT")
            return True
        except Exception:
            connection.execute("ROLLBACK")
            raise

    def pending_outbox(self) -> tuple[dict, ...]:
        rows = self.connection.execute(
            "SELECT payload FROM alert_outbox WHERE delivered=0 "
            "ORDER BY episode_key, version").fetchall()
        return tuple(json.loads(payload) for (payload,) in rows)

    def acknowledge(self, episode_key: str, version: int) -> None:
        """A sink must deduplicate on (episode_key, version) before acknowledging."""
        cursor = self.connection.execute(
            "UPDATE alert_outbox SET delivered=1 WHERE episode_key=? AND version=?",
            (episode_key, version))
        if cursor.rowcount != 1:
            raise ValueError("unknown alert version")
