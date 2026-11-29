"""Summarize the local NVDA sample without making an API request."""

import argparse

from .cost import CONTRACT_SAMPLE_PATH, SAMPLE_PATH


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--contract", action="store_true", help="inspect the saved $160 call interval")
    args = parser.parse_args()
    sample_path = CONTRACT_SAMPLE_PATH if args.contract else SAMPLE_PATH
    if not sample_path.is_file():
        raise SystemExit(f"No sample at {sample_path}. Run the bounded download first.")

    import databento as db

    trades = db.DBNStore.from_file(sample_path).to_df()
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
    by_contract = trades.groupby("symbol")["size"].agg(["count", "sum"])
    print("Largest prints in the saved sample:")
    for receipt_time, trade in trades.nlargest(5, "size").iterrows():
        contract = trade["symbol"]
        observed = by_contract.loc[contract]
        print(f"  {receipt_time} | {contract} | {trade['size']} contracts | "
              f"{observed['count']} prints and {observed['sum']} contracts "
              "for this contract in the saved sample")
    if len(trades) == 1000:
        print("Record cap reached. This sample does not cover the full ten-minute window.")
    print("Counts describe this capped sample only; no historical rarity ranking was computed.")


if __name__ == "__main__":
    main()
