# Automatic market scan with a hard data budget

The user never supplies roots. The first stage must discover activity across
the market, subject to an explicit data budget. Databento's complete all-symbol
OPRA quotes on November 25, 2026 show that its historical bars are too costly
for the initial $125-credit whole-market pilot. The preflight remains useful as
a metadata-only price check; it does not authorize a download.

## Stage 0: quote the proposed scopes

`python -m options_monitor.broad_preflight --start START --end END` makes only
Databento metadata requests. It quotes and counts a complete `ohlcv-1d` day,
plus complete `ohlcv-1m`, `trades` and `tcbbo` requests for a window of up to
ten minutes. It never sets `limit=1000`, which would make a huge query look
cheap by pricing only its first records. It never downloads data.

The user's complete-scope estimates for November 25, 2026 were:

| Schema | Scope | Records | Estimated USD |
| --- | --- | ---: | ---: |
| `ohlcv-1d` | UTC day | 1,448,648 | $45.3317 |
| `ohlcv-1m` | 14:30–14:40 UTC | 402,499 | $5.8777 |
| `trades` | 14:30–14:40 UTC | 867,914 | $10.8637 |
| `tcbbo` | 14:30–14:40 UTC | 867,914 | $13.5796 |

At the daily-bar quote, 20 similarly priced days would be about $906.63,
before detail requests. This extrapolation is illustrative, not a 20-day quote.
The $0.25/day and $2/pilot ceilings therefore block all four proposed scopes.
Keep automatic paid requests disabled. Repeat historical downloads may bill
again and actual charges can differ from metadata estimates.

## Stage 1: broad discovery

Integrate a provider that explicitly permits automated access to an all-symbol
daily options volume report at a price compatible with the budget. It must
include the underlying/root and session date; contract-level fields improve
the shortlist but are not required for a root-level screen. Preserve source,
report timestamp, product coverage and completeness. Rank roots from the full
report automatically against prior complete sessions, then select a small
deterministic shortlist. Until an allowed report and actual sample have been
validated, there is **no connected automatic market-wide discovery feed**.

OCC publishes a potentially useful root-volume report, but its website terms
bar automated access and impose an age requirement. Do not build an OCC
scraper or instruct an underage user to access that service. Cboe's historical
all-symbol report covers Cboe exchanges, not the entire options market, so it
cannot by itself establish full-market root volumes. Check a prospective
provider's scope, price and permitted use before integration.

The provider-neutral offline module `options_monitor.market_volume` accepts
normalized rows `session_date,root,volume`. It ranks every root present on the
target day against earlier active days, without an entered root list, and
retains roots with too little history as unsupported. It makes no network
request and cannot certify that an input CSV covers the whole market. A future
source-specific importer must validate report date, product coverage,
completeness and use rights before this can support an automatic scan.

The first version is an **end-of-day candidate screen**. The pure
`options_monitor.eod_screen.screen_daily_bars` function already accepts cached
daily bars for all contracts, discovers roots from OCC symbols and ranks each
root against its 20 most recent **active** days. It retains unsupported roots
and caps the detail candidate list. These ranks are preliminary: missing
zero-trade days and listing status have not been reconciled. The screen cannot find an
individual unusual print that leaves no unusual aggregate volume. A short
all-symbol `ohlcv-1m` scan also exceeds the pilot ceiling at the quoted scope.
Neither bar schema contains each print or a verified trade side. The existing
screen is an offline component; it does not justify buying the quoted bars.

## Stage 2: bounded detail

For a small deterministic set of screen-selected contracts, quote a short
historical `tcbbo` detail request per contract. Require a full-interval record
count, a per-request ceiling, a pilot total ceiling and a missing-file guard
before any download. Cache each DBN file. Do not infer verified initiator,
original trade condition, or correction linkage from TCBBO quote location.
The current NVDA sample fails the correction-aware alert capability gate.
If the broad report identifies only roots, discover contracts within each
shortlisted root by a separately quoted, bounded request. Do not assume every
large print appears among roots with unusual daily volume.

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
