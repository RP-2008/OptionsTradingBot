"""Free metadata-only OPRA preflight for a few explicitly named option roots.

This command never requests time-series records or spends historical data
credits. A capped estimate is not the cost of a complete option chain.
"""

import argparse
import os
import re
from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal
from typing import Iterable

from .cost import DATASET, MAX_RECORDS, SCHEMA, parse_utc

MAX_ROOTS = 3
MAX_DURATION = timedelta(minutes=10)


@dataclass(frozen=True)
class RootPreflight:
    root: str
    capped_estimate_usd: Decimal
    full_record_count: int
    cap_covers_interval: bool


def validate_roots(roots: Iterable[str]) -> tuple[str, ...]:
    chosen = tuple(roots)
    if not 1 <= len(chosen) <= MAX_ROOTS:
        raise ValueError(f"provide one to {MAX_ROOTS} explicit roots")
    if len(set(chosen)) != len(chosen):
        raise ValueError("duplicate root")
    if any(not isinstance(root, str) or
           re.fullmatch(r"[A-Z0-9.]{1,6}", root) is None for root in chosen):
        raise ValueError("roots must be uppercase option parent symbols, at most six characters")
    return chosen


def preflight(client: object, roots: Iterable[str], start: str,
              end: str) -> tuple[RootPreflight, ...]:
    chosen = validate_roots(roots)
    start_time, end_time = parse_utc(start), parse_utc(end)
    if not timedelta(0) < end_time - start_time <= MAX_DURATION:
        raise ValueError("preflight window must be positive and at most ten minutes")
    results = []
    for root in chosen:
        params = dict(dataset=DATASET, symbols=[f"{root}.OPT"], schema=SCHEMA,
                      stype_in="parent", start=start_time.isoformat(),
                      end=end_time.isoformat())
        cost = Decimal(str(client.metadata.get_cost(**params, limit=MAX_RECORDS)))
        if not cost.is_finite() or cost < 0:
            raise ValueError("invalid provider cost estimate")
        count = client.metadata.get_record_count(**params)
        if isinstance(count, bool) or not isinstance(count, int) or count < 0:
            raise ValueError("invalid provider record count")
        results.append(RootPreflight(root, cost, count, count <= MAX_RECORDS))
    return tuple(results)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--roots", nargs="+", required=True,
                        help="one to three explicit option roots, e.g. AAPL AMD NVDA")
    parser.add_argument("--start", required=True, help="ISO 8601 UTC timestamp")
    parser.add_argument("--end", required=True, help="ISO 8601 UTC timestamp")
    args = parser.parse_args()
    try:
        validate_roots(args.roots)
        if not timedelta(0) < parse_utc(args.end) - parse_utc(args.start) <= MAX_DURATION:
            raise ValueError("preflight window must be positive and at most ten minutes")
    except ValueError as exc:
        parser.error(str(exc))
    key = os.environ.get("DATABENTO_API_KEY", "")
    if not (key.startswith("db-") and len(key) == 32):
        parser.error("set a valid DATABENTO_API_KEY in this shell; never paste it here")
    import databento as db

    rows = preflight(db.Historical(), args.roots, args.start, args.end)
    print("Root | first 1,000-record estimate | full-window record count | cap complete")
    for row in rows:
        print(f"{row.root} | ${row.capped_estimate_usd:.4f} | "
              f"{row.full_record_count} | {'yes' if row.cap_covers_interval else 'no'}")
    print("Metadata only. No market data downloaded or historical data credits used.")
    print("The estimate applies to the first 1,000 records per root, not an entire "
          "chain when the full count exceeds that cap.")


if __name__ == "__main__":
    main()
