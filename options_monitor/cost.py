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


def estimate(client: object, symbol: str, start: str, end: str,
             stype_in: str = "raw_symbol") -> Decimal:
    if not symbol or "," in symbol or symbol == "ALL_SYMBOLS":
        raise ValueError("provide one specific option contract raw symbol")
    if stype_in not in ("raw_symbol", "parent"):
        raise ValueError("unsupported symbol type")
    if stype_in == "parent" and symbol != "NVDA.OPT":
        raise ValueError("the pilot parent is NVDA.OPT")
    start_time, end_time = parse_utc(start), parse_utc(end)
    if not timedelta(0) < end_time - start_time <= MAX_DURATION:
        raise ValueError("the estimate must cover at most 10 minutes")

    cost = client.metadata.get_cost(
        dataset=DATASET,
        symbols=[symbol],
        schema=SCHEMA,
        stype_in=stype_in,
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
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--symbol", help="one option contract raw symbol")
    target.add_argument("--root", choices=["NVDA"], help="NVDA option chain")
    parser.add_argument("--start", required=True, help="ISO 8601 timestamp with timezone")
    parser.add_argument("--end", required=True, help="ISO 8601 timestamp with timezone")
    args = parser.parse_args()
    api_key = os.environ.get("DATABENTO_API_KEY", "")
    if not api_key:
        parser.error("DATABENTO_API_KEY is missing from this shell")
    if not (api_key.startswith("db-") and len(api_key) == 32):
        parser.error("DATABENTO_API_KEY must start with db- and contain 32 characters; check for spaces or placeholder text")
    # Validate locally before creating an authenticated client.
    symbol = "NVDA.OPT" if args.root else args.symbol
    stype_in = "parent" if args.root else "raw_symbol"
    try:
        if not timedelta(0) < parse_utc(args.end) - parse_utc(args.start) <= MAX_DURATION:
            raise ValueError("the estimate must cover at most 10 minutes")
        import databento as db
        from databento.common.error import BentoClientError
    except (ValueError, ImportError) as exc:
        parser.error(str(exc))
    try:
        amount = estimate(db.Historical(), symbol, args.start, args.end, stype_in)
    except BentoClientError as exc:
        if "401" in str(exc) or "auth_authentication_failed" in str(exc):
            parser.error("Databento rejected this key (401). Copy an active historical API key from the portal into this shell, then retry. Do not share the key.")
        raise
    print(f"Estimated cost: ${amount:.4f} for up to {MAX_RECORDS} records")
    if args.root:
        print("This estimate covers only the first 1,000 records of the NVDA chain.")
    print(f"Configured estimate ceiling: ${MAX_ESTIMATED_USD:.2f}")
    print("Status: within estimate ceiling" if amount <= MAX_ESTIMATED_USD
          else "Status: over estimate ceiling")
    print("No market data was downloaded.")


if __name__ == "__main__":
    main()
