"""Describe contract-window maxima from locally saved NVDA historical files."""

import json
from decimal import Decimal

from .baseline_preflight import BASELINE_DIR
from .cost import CONTRACT_SAMPLE_PATH, CONTRACT_SYMBOL


def main() -> None:
    manifest_path = BASELINE_DIR / "manifest.json"
    if not manifest_path.is_file() or not CONTRACT_SAMPLE_PATH.is_file():
        raise SystemExit("Download the baseline and target contract window first.")
    manifest = json.loads(manifest_path.read_text())
    if manifest["symbol"] != CONTRACT_SYMBOL or len(manifest["windows"]) != 20:
        raise SystemExit("Unexpected historical manifest.")

    import databento as db

    target = db.DBNStore.from_file(CONTRACT_SAMPLE_PATH).to_df()
    if len(target) != 185:
        raise SystemExit("Target file differs from the checked 185-record window.")
    target_max = int(target["size"].max())
    target_volume = int(target["size"].sum())
    exceed_size = 0
    exceed_volume = 0
    zero_days = 0
    for window in manifest["windows"]:
        count = window["estimated_records"]
        if count == 0:
            zero_days += 1
            max_size = 0
            volume = 0
        else:
            path = BASELINE_DIR / f"{window['date'].replace('-', '')}.dbn.zst"
            if not path.is_file():
                raise SystemExit(f"Missing historical file: {path}")
            frame = db.DBNStore.from_file(path).to_df()
            if len(frame) != count:
                raise SystemExit(f"Count mismatch for {window['date']}: "
                                 f"file {len(frame)}, metadata {count}")
            max_size = int(frame["size"].max())
            volume = int(frame["size"].sum())
        exceed_size += max_size >= target_max
        exceed_volume += volume >= target_volume
        print(f"{window['date']}: {count} prints, largest {max_size}, volume {volume}")

    print(f"Target: {len(target)} prints, largest {target_max}, volume {target_volume}")
    print(f"Earlier window maxima at least {target_max}: {exceed_size}/20")
    print(f"Earlier window volumes at least {target_volume}: {exceed_volume}/20")
    print(f"Smoothed size exceedance fraction: "
          f"{(Decimal(exceed_size + 1) / 21):.4f}")
    print(f"Smoothed volume exceedance fraction: "
          f"{(Decimal(exceed_volume + 1) / 21):.4f}")
    print(f"Zero-record weekdays requiring listing/feed verification: {zero_days}")
    print("Descriptive contract-window comparison only. Trade condition, revisions, "
          "quote-side eligibility, and root-wide activity are not validated.")


if __name__ == "__main__":
    main()
