"""Conservative, point-in-time eligibility for individual synthetic prints."""

from dataclasses import dataclass
from decimal import Decimal
from typing import Iterable

from .models import EventEnvelope, EventKind


@dataclass(frozen=True)
class TradeAssessment:
    """Size eligibility and observed quote location are separate decisions."""

    size_eligible: bool
    size_reason: str | None
    quote_side: str | None
    side_reason: str | None
    quote_message_id: str | None
    quote_age_ns: int | None


def assess_trade(
    trade: EventEnvelope,
    prior_quotes: Iterable[EventEnvelope],
    *,
    max_quote_age_ns: int = 1_000_000_000,
    max_spread: Decimal | None = None,
) -> TradeAssessment:
    """Classify an exact quote-side execution only when the quote precedes the print.

    ``prior_quotes`` may include later receipts; they are excluded here. Quote
    location is an observation, never a claim about the trade initiator. The
    caller must supply an entitled, correctly mapped NBBO stream when adapting
    this function beyond the synthetic fixture.
    """
    if trade.kind != EventKind.TRADE:
        raise ValueError("assess_trade expects a trade")
    if max_quote_age_ns < 0 or (max_spread is not None and max_spread <= 0):
        raise ValueError("quote age and spread limits must be valid")

    size_reason = ("uncovered_trade" if not trade.covered else
                   "unsupported_condition" if trade.condition != "simple" else None)
    if size_reason is not None:
        return TradeAssessment(False, size_reason, None, "ineligible_trade", None, None)

    quote = max(
        (q for q in prior_quotes if q.kind == EventKind.QUOTE
         and q.session_id == trade.session_id and q.root == trade.root
         and q.contract == trade.contract and q.receipt_ordinal < trade.receipt_ordinal),
        key=lambda q: q.receipt_ordinal,
        default=None,
    )
    if quote is None:
        return TradeAssessment(True, None, None, "missing_prior_quote", None, None)

    def abstain(reason: str, age: int | None = None) -> TradeAssessment:
        return TradeAssessment(True, None, None, reason, quote.message_id, age)

    if not quote.covered:
        return abstain("uncovered_quote")
    age = trade.event_time_ns - quote.event_time_ns
    if age < 0:
        return abstain("future_quote", age)
    if age < max(trade.clock_precision_ns, quote.clock_precision_ns):
        return abstain("unresolved_time_tie", age)
    if age > max_quote_age_ns:
        return abstain("stale_quote", age)
    if quote.bid is None or quote.ask is None or quote.bid < 0 or quote.ask <= quote.bid:
        return abstain("invalid_spread", age)
    if max_spread is not None and quote.ask - quote.bid > max_spread:
        return abstain("wide_quote", age)
    if trade.option_price == quote.ask:
        return TradeAssessment(True, None, "at_ask", None, quote.message_id, age)
    if trade.option_price == quote.bid:
        return TradeAssessment(True, None, "at_bid", None, quote.message_id, age)
    if trade.option_price is None:
        return abstain("missing_price", age)
    if quote.bid < trade.option_price < quote.ask:
        reason = ("midpoint" if trade.option_price * 2 == quote.bid + quote.ask
                  else "inside_quote")
        return abstain(reason, age)
    return abstain("outside_quote", age)
