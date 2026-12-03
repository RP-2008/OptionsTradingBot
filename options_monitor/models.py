"""Versioned contracts shared by intake, scoring, and alert delivery."""

from dataclasses import dataclass
from decimal import Decimal
from enum import Enum


class EventKind(str, Enum):
    TRADE = "trade"
    CANCEL = "cancel"
    QUOTE = "quote"
    CLOCK = "clock"
    GAP = "gap"
    COVERAGE = "coverage"


@dataclass(frozen=True)
class EventEnvelope:
    schema_version: int
    source: str
    partition: str
    session_id: str
    receipt_ordinal: int
    receipt_time_ns: int
    event_time_ns: int
    clock_precision_ns: int
    kind: EventKind
    root: str
    contract: str | None = None
    message_id: str | None = None
    execution_id: str | None = None
    correction_of: str | None = None
    contracts: int | None = None
    option_price: Decimal | None = None
    condition: str | None = None
    venue: str | None = None
    bid: Decimal | None = None
    ask: Decimal | None = None
    covered: bool = True

    def __post_init__(self) -> None:
        if self.schema_version != 1:
            raise ValueError("unsupported event schema")
        if self.receipt_ordinal < 1 or self.clock_precision_ns < 1:
            raise ValueError("invalid ordinal or clock precision")
        if self.kind == EventKind.TRADE:
            if not self.execution_id or not self.contract or not self.contracts or self.contracts < 1:
                raise ValueError("trade needs execution, contract and positive size")
            if self.option_price is None or self.option_price < 0:
                raise ValueError("trade needs nonnegative price")
        if self.kind == EventKind.CANCEL and not self.correction_of:
            raise ValueError("cancel needs original execution reference")
        if self.kind == EventKind.QUOTE and (self.bid is None or self.ask is None):
            raise ValueError("quote needs both sides")
        if self.kind == EventKind.COVERAGE and (not self.root or self.root == "*"):
            raise ValueError("coverage must name one root")


@dataclass(frozen=True)
class ChangeSet:
    cursor: int
    affected_episode_keys: tuple[str, ...]
    complete: bool
    unresolved_execution_ids: tuple[str, ...]


@dataclass(frozen=True)
class Evidence:
    name: str
    observed: Decimal | None
    unit: str
    historical_at_least: int | None
    historical_count: int
    cohort: str
    reason: str | None = None

    @property
    def upper_fraction(self) -> Decimal | None:
        if self.observed is None or self.historical_at_least is None:
            return None
        return Decimal(self.historical_at_least + 1) / Decimal(self.historical_count + 1)


@dataclass(frozen=True)
class AlertVersion:
    episode_key: str
    version: int
    status: str
    decision_receipt_ordinal: int
    score_points: int
    evidence: tuple[Evidence, ...]
