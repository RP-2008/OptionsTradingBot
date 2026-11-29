# Automatic market scan with a hard data budget

The user never supplies roots. The first stage asks for **all-symbol** OPRA
aggregate bars and discovers traded contracts from the returned records.
The data budget is a gate, not an assumed price. The preflight quotes the full
all-symbol query before any market-data download.

## Stage 0: quote the proposed scopes

`python -m options_monitor.broad_preflight --start START --end END` makes only
Databento metadata requests. It quotes and counts a complete `ohlcv-1d` day,
plus complete `ohlcv-1m`, `trades` and `tcbbo` requests for a window of up to
ten minutes. It never sets `limit=1000`, which would make a huge query look
cheap by pricing only its first records. It never downloads data.

Do not start a scan until the full query, reference history and expected
follow-up requests fit a locked budget. A conservative initial working ceiling
is $0.25 per all-symbol day and $2 for a bounded historical pilot, with no
automatic paid requests yet. These are software guards, not expected prices.
Actual charges can differ from estimates and repeat streaming can bill again.

## Stage 1: broad discovery

If the full daily aggregate quote is affordable, request and cache one day of
`ohlcv-1d` bars across `ALL_SYMBOLS`. Group option symbols automatically by
their OCC parent root. Compare per-contract and per-root volume with earlier
complete sessions selected as of the decision. Keep active-day-only ranks
explicitly preliminary until point-in-time listing and complete zero-volume
windows are available. Bars are emitted only when trades occur; absence of a
bar cannot by itself prove zero activity or feed coverage.

The first version is an **end-of-day candidate screen**. The pure
`options_monitor.eod_screen.screen_daily_bars` function already accepts cached
daily bars for all contracts, discovers roots from OCC symbols and ranks each
root against its 20 most recent **active** days. It retains unsupported roots
and caps the detail candidate list. These ranks are preliminary: missing
zero-trade days and listing status have not been reconciled. The screen cannot find an
individual unusual print that leaves no unusual aggregate volume. A short
all-symbol `ohlcv-1m` scan would provide earlier volume-based screening only
if its independently quoted full cost and rights fit the budget. Neither bar
schema contains each print or a verified trade side.

## Stage 2: bounded detail

For a small deterministic set of screen-selected contracts, quote a short
historical `tcbbo` detail request per contract. Require a full-interval record
count, a per-request ceiling, a pilot total ceiling and a missing-file guard
before any download. Cache each DBN file. Do not infer verified initiator,
original trade condition, or correction linkage from TCBBO quote location.
The current NVDA sample fails the correction-aware alert capability gate.

## Stage 3: evaluation and live feasibility

The user's eventual goal is a live, whole-market scan. The first release can
be end-of-day. Live OPRA coverage has a separate subscription, bandwidth and
uninterrupted-ingest problem; a low-cost historical aggregate screen does not
resolve it.

Measure false negatives of the aggregate screen using an entitled, bounded
trade-tape reference. A guarantee to see every unusual print requires reading
the complete eligible trade universe; a cheap coarse screen cannot provide
that guarantee. Quote the full all-symbol `trades`/`tcbbo` scope and establish
feed identities, coverage and entitlement before enabling broad alerts. Live
OPRA is a separate subscription question. Keep alerts research-only; no
execution path is part of this project.
