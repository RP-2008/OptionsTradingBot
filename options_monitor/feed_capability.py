"""Fail-closed capability gate between a provider capture and alert scoring."""

from dataclasses import dataclass
from typing import Iterable


@dataclass(frozen=True)
class VerifiedFeedEvidence:
    """Set a flag only after documentation and a representative fixture agree."""

    source_identity: bool = False
    condition_mapping: bool = False
    correction_linkage: bool = False
    complete_window: bool = False
    quote_age: bool = False


@dataclass(frozen=True)
class FeedCapabilities:
    descriptive_prints: bool
    descriptive_quote_location: bool
    correction_aware_size_volume: bool
    qualified_quote_side: bool
    blockers: tuple[str, ...]


def assess_capabilities(fields: Iterable[str],
                        verified: VerifiedFeedEvidence = VerifiedFeedEvidence()
                        ) -> FeedCapabilities:
    columns = set(fields)
    prints = {"ts_event", "symbol", "price", "size"} <= columns
    quote = prints and {"bid_px_00", "ask_px_00"} <= columns
    blockers = []
    if not prints:
        blockers.append("trade time, symbol, price or size unavailable")
    if "trade_id" not in columns or not verified.source_identity:
        blockers.append("documented source message identity unavailable")
    if "condition" not in columns or not verified.condition_mapping:
        blockers.append("original trade condition or mapping unavailable")
    if "correction_of" not in columns or not verified.correction_linkage:
        blockers.append("linked cancellation and correction provenance unavailable")
    if not verified.complete_window:
        blockers.append("contract-level interval coverage unverified")
    size_volume = prints and not blockers
    if not quote:
        blockers.append("pre-trade bid and ask unavailable")
    if not verified.quote_age:
        blockers.append("quote last-update age unverified")
    return FeedCapabilities(prints, quote, size_volume,
                            size_volume and quote and verified.quote_age,
                            tuple(blockers))
