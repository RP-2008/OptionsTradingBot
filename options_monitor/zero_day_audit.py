"""Check free Databento metadata for the three zero-record reference days."""

import os
from datetime import date, timedelta

from .cost import CONTRACT_SYMBOL, DATASET

ZERO_DAYS = (date(2026, 10, 29), date(2026, 10, 30), date(2026, 11, 2))
CONTROL_DAYS = (date(2026, 10, 28), date(2026, 11, 3))


def mapping_covers_day(result: dict, day: date) -> bool:
    return any(
        date.fromisoformat(mapping["d0"]) <= day < date.fromisoformat(mapping["d1"])
        for mapping in result.get("result", {}).get(CONTRACT_SYMBOL, [])
    )


def main() -> None:
    key = os.environ.get("DATABENTO_API_KEY", "")
    if not (key.startswith("db-") and len(key) == 32):
        raise SystemExit("Set a valid DATABENTO_API_KEY in this shell.")

    import databento as db

    client = db.Historical()
    days = tuple(sorted(ZERO_DAYS + CONTROL_DAYS))
    conditions = client.metadata.get_dataset_condition(
        dataset=DATASET, start_date=str(days[0]), end_date=str(days[-1]))
    by_date = {row["date"]: row for row in conditions}
    print("Date | recorded prints | OPRA dataset condition | symbol mapping | vintage")
    for day in days:
        resolution = client.symbology.resolve(
            dataset=DATASET, symbols=[CONTRACT_SYMBOL],
            stype_in="raw_symbol", stype_out="instrument_id",
            start_date=str(day), end_date=str(day + timedelta(days=1)))
        condition = by_date.get(str(day), {})
        print(f"{day} | {'zero' if day in ZERO_DAYS else 'positive control'} | "
              f"{condition.get('condition', 'unknown')} | "
              f"{'present' if mapping_covers_day(resolution, day) else 'unresolved'} | "
              f"{condition.get('last_modified_date') or 'unknown'}")
    print("Dataset condition applies to the whole OPRA day. A symbol mapping "
          "and available day do not independently prove every second of "
          "contract-level coverage. Keep zero windows provisional.")
    print("Only metadata and symbology were requested. No trade download.")


if __name__ == "__main__":
    main()
