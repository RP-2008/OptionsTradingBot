"""Inspect saved TCBBO records without additional Databento requests."""

import argparse
from collections import Counter
from decimal import Decimal, InvalidOperation
from pathlib import Path

from .cost import CONTRACT_SAMPLE_PATH
from .feed_capability import assess_capabilities


def quote_location(price: object, bid: object, ask: object) -> str:
    try:
        price_value = Decimal(str(price))
        bid_value = Decimal(str(bid))
        ask_value = Decimal(str(ask))
    except (InvalidOperation, TypeError, ValueError):
        return "invalid_quote"
    if (not all(value.is_finite() for value in (price_value, bid_value, ask_value))
            or bid_value <= 0 or bid_value >= ask_value):
        return "invalid_quote"
    if price_value < bid_value or price_value > ask_value:
        return "outside_quote"
    if price_value == ask_value:
        return "at_ask"
    if price_value == bid_value:
        return "at_bid"
    if price_value == (bid_value + ask_value) / 2:
        return "at_midpoint"
    return "inside_quote"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--file", type=Path, default=CONTRACT_SAMPLE_PATH,
                        help="an existing local DBN file; no network request is made")
    args = parser.parse_args()
    if not args.file.is_file():
        raise SystemExit(f"Local DBN file not found: {args.file}")

    import databento as db

    frame = db.DBNStore.from_file(args.file).to_df(price_type="decimal")
    if frame.empty:
        raise SystemExit("The contract file is empty.")
    print(f"Records: {len(frame)}")
    print("Fields: " + ", ".join(frame.columns))
    capabilities = assess_capabilities(frame.columns)
    print("Descriptive print counts: " + ("available" if capabilities.descriptive_prints
                                          else "unavailable"))
    print("Correction-aware size/volume alerts: "
          + ("qualified" if capabilities.correction_aware_size_volume else "disabled"))
    print("Qualified quote-side alerts: "
          + ("qualified" if capabilities.qualified_quote_side else "disabled"))
    for reason in capabilities.blockers:
        print(f"Capability blocker: {reason}")
    for field in ("action", "side", "flags", "publisher_id"):
        if field in frame.columns:
            print(f"{field} values: {frame[field].value_counts(dropna=False).to_dict()}")
    for field in ("condition", "trade_id", "sequence"):
        print(f"Original {field} field: "
              f"{'present' if field in frame.columns else 'absent in this sample'}")

    quote_fields = ("price", "bid_px_00", "ask_px_00")
    if not all(field in frame.columns for field in quote_fields):
        print("Pre-trade quote fields unavailable. No quote location calculated.")
        return
    locations = Counter(quote_location(row.price, row.bid_px_00, row.ask_px_00)
                        for row in frame.itertuples(index=False))
    print(f"Observed price location against TCBBO quote: {dict(locations)}")
    at_quote_side = locations["at_ask"] + locations["at_bid"]
    print(f"At displayed bid or ask: {at_quote_side}/{len(frame)} records")
    if "condition" not in frame.columns:
        print("Condition-qualified quote-side executions: unavailable; "
              "trade condition was not supplied.")
    if "trade_id" not in frame.columns:
        print("Correction-linked volume: unavailable; no original trade ID "
              "or cancellation linkage was supplied.")
    largest = frame.sort_values("size", ascending=False).iloc[0]
    print(f"Largest print: {largest['size']} contracts at "
          f"{quote_location(largest['price'], largest['bid_px_00'], largest['ask_px_00'])}")
    print(f"Largest print quote: bid={largest['bid_px_00']} "
          f"ask={largest['ask_px_00']} execution={largest['price']}")
    print("TCBBO provides a pre-trade NBBO snapshot. This file does not establish "
          "the quote's last update time, original trade condition, initiating "
          "party, or linked corrections. Quote location remains descriptive; "
          "the synthetic replay's scoring rules are not enabled for this feed.")


if __name__ == "__main__":
    main()
