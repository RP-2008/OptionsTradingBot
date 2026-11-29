"""Summarize the local NVDA sample without making an API request."""

from .cost import SAMPLE_PATH


def main() -> None:
    if not SAMPLE_PATH.is_file():
        raise SystemExit(f"No sample at {SAMPLE_PATH}. Run the bounded download first.")

    import databento as db

    trades = db.DBNStore.from_file(SAMPLE_PATH).to_df()
    print(f"Records: {len(trades)}")
    if trades.empty:
        print("The sample contains no trade records.")
        return

    print(f"First receipt: {trades.index.min()}")
    print(f"Last receipt: {trades.index.max()}")
    print(f"Elapsed time: {trades.index.max() - trades.index.min()}")
    print(f"Distinct contracts: {trades['symbol'].nunique()}")
    print(f"Total contracts traded in sample: {trades['size'].sum()}")
    print(f"Largest print in sample: {trades['size'].max()} contracts")
    print("Most represented contracts by print count:")
    for symbol, count in trades["symbol"].value_counts().head(5).items():
        print(f"  {symbol}: {count}")
    if len(trades) == 1000:
        print("Record cap reached. This sample does not cover the full ten-minute window.")
    print("Counts describe this capped sample only; no historical rarity ranking was computed.")


if __name__ == "__main__":
    main()
