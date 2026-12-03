"""Quote complete all-symbol OPRA scans using free metadata only.

No roots are entered and no time-series records are requested. The daily bar
quote covers one UTC day; the other quotes cover one window of up to ten minutes.
"""

import argparse
import os
from dataclasses import dataclass
from datetime import datetime, time, timedelta, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

from .cost import DATASET, parse_utc

MAX_WINDOW = timedelta(minutes=10)
SCHEMAS = ("ohlcv-1d", "ohlcv-1m", "trades", "tcbbo")
REFERENCE_CEILING_USD = Decimal("0.25")


@dataclass(frozen=True)
class BroadQuote:
    schema: str
    start: str
    end: str
    estimated_usd: Decimal
    records: int


def quote_all_symbols(client: object, start: str, end: str) -> tuple[BroadQuote, ...]:
    beginning, ending = parse_utc(start), parse_utc(end)
    if not timedelta(0) < ending - beginning <= MAX_WINDOW:
        raise ValueError("the intraday scan window must be positive and at most ten minutes")
    day = beginning.astimezone(ZoneInfo("America/New_York")).date()
    midnight = datetime.combine(day, time.min, tzinfo=timezone.utc)
    periods = {"ohlcv-1d": (midnight, midnight + timedelta(days=1))}
    periods.update({schema: (beginning, ending) for schema in SCHEMAS[1:]})
    results = []
    for schema in SCHEMAS:
        period_start, period_end = periods[schema]
        params = dict(dataset=DATASET, symbols="ALL_SYMBOLS", schema=schema,
                      start=period_start.isoformat(), end=period_end.isoformat())
        # No `limit`: this prices the whole requested scope, not a cheap prefix.
        amount = Decimal(str(client.metadata.get_cost(**params)))
        count = client.metadata.get_record_count(**params)
        if not amount.is_finite() or amount < 0:
            raise ValueError(f"invalid {schema} cost estimate")
        if isinstance(count, bool) or not isinstance(count, int) or count < 0:
            raise ValueError(f"invalid {schema} record count")
        results.append(BroadQuote(schema, params["start"], params["end"], amount, count))
    return tuple(results)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", required=True, help="intraday ISO 8601 time with timezone")
    parser.add_argument("--end", required=True, help="at most ten minutes after start")
    args = parser.parse_args()
    try:
        if not timedelta(0) < parse_utc(args.end) - parse_utc(args.start) <= MAX_WINDOW:
            raise ValueError("the intraday scan window must be positive and at most ten minutes")
    except ValueError as exc:
        parser.error(str(exc))
    key = os.environ.get("DATABENTO_API_KEY", "")
    if not (key.startswith("db-") and len(key) == 32):
        parser.error("set a valid DATABENTO_API_KEY in this shell; never paste it here")
    import databento as db

    rows = quote_all_symbols(db.Historical(), args.start, args.end)
    print("Schema | scope | full records | full estimated cost | under $0.25")
    for row in rows:
        print(f"{row.schema} | {row.start} to {row.end} | {row.records} | "
              f"${row.estimated_usd:.4f} | "
              f"{'yes' if row.estimated_usd <= REFERENCE_CEILING_USD else 'no'}")
    print("Metadata only; no market data downloaded or historical credits used.")
    print("Each quote covers only the stated day or short window; a multi-day "
          "reference and any follow-up detail requests need separate budgeting.")


if __name__ == "__main__":
    main()
