"""Quote 20 prior NVDA contract windows using free metadata requests only."""

import os
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

from .cost import (CONTRACT_SYMBOL, DATASET, MAX_ESTIMATED_USD,
                   MAX_RECORDS, SCHEMA, estimate)

TOTAL_ESTIMATE_CEILING = Decimal("2.00")
EASTERN = ZoneInfo("America/New_York")


def prior_weekdays(as_of: date, count: int = 20) -> tuple[date, ...]:
    days = []
    current = as_of - timedelta(days=1)
    while len(days) < count:
        if current.weekday() < 5:
            days.append(current)
        current -= timedelta(days=1)
    return tuple(reversed(days))


def market_open_window(day: date) -> tuple[str, str]:
    opening = datetime.combine(day, time(9, 30), tzinfo=EASTERN)
    return (opening.astimezone(timezone.utc).isoformat(),
            (opening + timedelta(minutes=10)).astimezone(timezone.utc).isoformat())


def main() -> None:
    key = os.environ.get("DATABENTO_API_KEY", "")
    if not (key.startswith("db-") and len(key) == 32):
        raise SystemExit("Set a valid DATABENTO_API_KEY in this shell.")

    import databento as db

    client = db.Historical()
    total = Decimal(0)
    acceptable = True
    print("Date (New York) | records | estimated USD")
    for day in prior_weekdays(date(2026, 11, 25)):
        start, end = market_open_window(day)
        count = client.metadata.get_record_count(
            dataset=DATASET, symbols=[CONTRACT_SYMBOL], schema=SCHEMA,
            stype_in="raw_symbol", start=start, end=end)
        cost = estimate(client, CONTRACT_SYMBOL, start, end)
        total += cost
        acceptable &= count <= MAX_RECORDS and cost <= MAX_ESTIMATED_USD
        print(f"{day.isoformat()} | {count} | ${cost:.4f}")
    print(f"Total estimated cost for 20 windows: ${total:.4f}")
    print(f"Within $2.00 batch ceiling and per-window limits: "
          f"{'yes' if acceptable and total <= TOTAL_ESTIMATE_CEILING else 'no'}")
    print("Metadata quote only. No historical trades were downloaded.")


if __name__ == "__main__":
    main()
