"""Quote a tightly bounded historical OPRA sample without downloading records."""

import argparse
import os
from datetime import datetime, timedelta, timezone
from decimal import Decimal

DATASET = "OPRA.PILLAR"
SCHEMA = "tcbbo"
MAX_ESTIMATED_USD = Decimal("0.50")
MAX_RECORDS = 1000
MAX_DURATION = timedelta(minutes=10)


def parse_utc(value: str) -> datetime:
    timestamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if timestamp.tzinfo is None:
        raise ValueError("timestamps must include a timezone, such as Z")
    return timestamp.astimezone(timezone.utc)


def estimate(client: object, symbol: str, start: str, end: str) -> Decimal:
    if not symbol or "," in symbol or symbol == "ALL_SYMBOLS":
        raise ValueError("provide one specific option contract raw symbol")
    start_time, end_time = parse_utc(start), parse_utc(end)
    if not timedelta(0) < end_time - start_time <= MAX_DURATION:
        raise ValueError("the estimate must cover at most 10 minutes")

    cost = client.metadata.get_cost(
        dataset=DATASET,
        symbols=[symbol],
        schema=SCHEMA,
        stype_in="raw_symbol",
        start=start_time.isoformat(),
        end=end_time.isoformat(),
        limit=MAX_RECORDS,
    )
    estimate_usd = Decimal(str(cost))
    if not estimate_usd.is_finite() or estimate_usd < 0:
        raise ValueError("invalid provider cost estimate")
    return estimate_usd


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--symbol", required=True, help="one option contract raw symbol")
    parser.add_argument("--start", required=True, help="ISO 8601 timestamp with timezone")
    parser.add_argument("--end", required=True, help="ISO 8601 timestamp with timezone")
    args = parser.parse_args()
    if not os.environ.get("DATABENTO_API_KEY"):
        parser.error("DATABENTO_API_KEY is missing from this shell")
    try:
        # Validate locally before creating an authenticated client.
        parse_utc(args.start)
        parse_utc(args.end)
        if not args.symbol or "," in args.symbol or args.symbol == "ALL_SYMBOLS":
            raise ValueError("provide one specific option contract raw symbol")
        if not timedelta(0) < parse_utc(args.end) - parse_utc(args.start) <= MAX_DURATION:
            raise ValueError("the estimate must cover at most 10 minutes")
        import databento as db

        amount = estimate(db.Historical(), args.symbol, args.start, args.end)
    except (ValueError, ImportError) as exc:
        parser.error(str(exc))
    print(f"Estimated cost: ${amount:.4f} for up to {MAX_RECORDS} records")
    print(f"Configured estimate ceiling: ${MAX_ESTIMATED_USD:.2f}")
    print("Status: within estimate ceiling" if amount <= MAX_ESTIMATED_USD
          else "Status: over estimate ceiling")
    print("No market data was downloaded.")


if __name__ == "__main__":
    main()
