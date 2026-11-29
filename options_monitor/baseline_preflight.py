"""Quote or download 20 prior NVDA contract windows under a fixed budget."""

import argparse
import json
import os
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

from .cost import (CONTRACT_SYMBOL, DATASET, MAX_ESTIMATED_USD,
                   MAX_RECORDS, SCHEMA, estimate)

TOTAL_ESTIMATE_CEILING = Decimal("2.00")
EASTERN = ZoneInfo("America/New_York")
BASELINE_DIR = Path("data/nvda_call_baseline")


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
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--download", action="store_true",
                        help="download only after all 20 metadata checks pass")
    args = parser.parse_args()
    key = os.environ.get("DATABENTO_API_KEY", "")
    if not (key.startswith("db-") and len(key) == 32):
        raise SystemExit("Set a valid DATABENTO_API_KEY in this shell.")

    import databento as db

    client = db.Historical()
    total = Decimal(0)
    acceptable = True
    quotes = []
    print("Date (New York) | records | estimated USD")
    for day in prior_weekdays(date(2026, 11, 25)):
        start, end = market_open_window(day)
        count = client.metadata.get_record_count(
            dataset=DATASET, symbols=[CONTRACT_SYMBOL], schema=SCHEMA,
            stype_in="raw_symbol", start=start, end=end)
        cost = estimate(client, CONTRACT_SYMBOL, start, end)
        total += cost
        acceptable &= count <= MAX_RECORDS and cost <= MAX_ESTIMATED_USD
        quotes.append((day, start, end, count, cost))
        print(f"{day.isoformat()} | {count} | ${cost:.4f}")
    print(f"Total estimated cost for 20 windows: ${total:.4f}")
    print(f"Within $2.00 batch ceiling and per-window limits: "
          f"{'yes' if acceptable and total <= TOTAL_ESTIMATE_CEILING else 'no'}")
    if not args.download:
        print("Metadata quote only. No historical trades were downloaded.")
        return
    if not acceptable or total > TOTAL_ESTIMATE_CEILING:
        raise SystemExit("Budget or record cap exceeded. No downloads started.")

    BASELINE_DIR.mkdir(parents=True, exist_ok=True)
    for day, start, end, count, _ in quotes:
        if count == 0:
            continue
        destination = BASELINE_DIR / f"{day:%Y%m%d}.dbn.zst"
        if destination.exists():
            print(f"Existing file, skipped: {destination}")
            continue
        temporary = BASELINE_DIR / f"{day:%Y%m%d}.partial.dbn.zst"
        if temporary.exists():
            raise SystemExit(f"Partial file present: {temporary}. Inspect it before retrying.")
        try:
            client.timeseries.get_range(
                dataset=DATASET, symbols=[CONTRACT_SYMBOL], schema=SCHEMA,
                stype_in="raw_symbol", start=start, end=end,
                limit=MAX_RECORDS, path=temporary)
            temporary.replace(destination)
        except Exception:
            temporary.unlink(missing_ok=True)
            raise
        print(f"Saved: {destination}")

    manifest = BASELINE_DIR / "manifest.json"
    temporary_manifest = BASELINE_DIR / "manifest.partial.json"
    temporary_manifest.write_text(json.dumps({
        "symbol": CONTRACT_SYMBOL,
        "schema": SCHEMA,
        "windows": [{"date": str(day), "start": start, "end": end,
                     "estimated_records": count, "estimated_cost_usd": str(cost)}
                    for day, start, end, count, cost in quotes],
    }, indent=2) + "\n")
    temporary_manifest.replace(manifest)
    print(f"Saved manifest: {manifest}")


if __name__ == "__main__":
    main()
