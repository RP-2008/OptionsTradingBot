# Options Trading Bot

Research prototype for detecting unusual public US options activity across a defined market universe. NVDA is one case study for checking data and methods, not the target universe or a hard-coded watchlist. A synthetic multi-root receipt replay and shared review allocator are now available; no live market-wide feed or verified provider coverage is connected. The code does not place trades.

Run with Python 3.11 or later, without third-party packages.

```sh
python -m options_monitor
python -m options_monitor.journal_demo
python -m options_monitor.market_demo
python -m options_monitor.raw_market_demo
python -m unittest discover -s tests -v
```

The example contains 20 earlier complete sessions with a largest trade of 200 contracts and root volume of 900 contracts per corresponding window. A current window includes a 600-contract trade and 800 other contracts. Its size and volume each rank 1/21, earning one point apiece. Twelve executions are at the ask, four are at the bid, and four are inside the quote; the dominant quote-side share is 12/16. Four of 20 earlier windows have a share at least that large, giving 5/21 and no point. The 600-contract print is canceled after the alert. Corrected volume is 800 and the remaining maximum is 150; the replay emits version 2 of the same episode with status `withdrawn`.

The envelope retains receipt and event clocks, source partition, source message ID, execution reference, and original condition. The fixture covers only a declared simple quote rule. Completeness recovery, review budget allocation and evaluation are subsequent issues described in [the development plan](https://chatgpt.com/library?file_id=libfile_6ab9fe1dc30881919e878a35822f2af6&account_id=personal).

`options_monitor.eligibility.assess_trade` now records size eligibility and observed quote location separately. It certifies an exact bid or ask only with a prior, fresh, valid quote, and gives a reason for stale, tied, inside, outside, wide or missing quotes. `options_monitor.cohorts` selects available, complete earlier windows and computes tie-aware `(k+1)/(n+1)` ranks. Its print comparisons keep exact-series and same-root peers separate, preserve 0DTE, and widen moneyness before DTE bands. Covered zero-volume windows count for volume, while their nonexistent maxima do not. The synthetic replay uses `score_episode` with an explicitly supplied fixture history; the general cohort selector has no real feed adapter yet. A 60-session sensitivity function can be called once such history is available.

## Cross-market coordination

`options_monitor.market.MarketAllocator` accepts scored episodes from any number of roots at a shared decision close. It sorts simultaneous candidates by points, then their smallest qualifying fraction, root and episode key, before enforcing session-wide and per-root review limits. It logs suppression reasons. Revisions of a selected episode retain their original slot; a suppressed episode cannot later take a slot merely because its score changed.

`options_monitor.market_journal.MarketJournal` records each whole close in SQLite, checks that every configured root is explicitly covered or uncovered, and commits decisions with a delivery outbox. An uncovered root cannot submit an active candidate and is never treated as a covered zero; an `incomplete` revision may retract its earlier alert. Restart replays earlier closes under the same immutable root set and budget settings. The bundled `python -m options_monitor.market_demo` scores three synthetic root tapes, ranks their candidates together, restarts, and records a late withdrawal without making a feed request. The journal replays all closes on append and is intended for a small offline fixture.

`options_monitor.universe.UniverseManifest` freezes the session's eligible roots and rejects a future or mismatched manifest. `options_monitor.raw_market_replay.replay_market` processes interleaved synthetic trades, quotes, cancellations, gaps and one global clock in receipt order. It requires an explicit `COVERAGE` declaration per root; absent or gap-affected roots abstain instead of becoming zeros. The current implementation supports only the first five-minute interval, with separate correction and quote state by root. `python -m options_monitor.raw_market_demo` connects that replay to the durable shared-close journal and shows a late revision after restart. The [next milestone plan](docs/MARKET_WIDE_REPLAY_PLAN.md) includes the synthetic acceptance criteria and later feed boundaries.

This is not a claim of verified market coverage. Synthetic `COVERAGE` declarations are test inputs, not proof that OPRA was observed. The earlier single-root `replay` and `Journal` remain fixture-specific; the market journal stores scored closes, not raw OPRA receipts. Actual operation across the market still needs a qualified multi-root feed, a point-in-time contract universe and mapping, source identity and correction linkage, general multi-window state and independent coverage validation. No share, including NVDA, receives a special scoring rule.

## Offline receipt journal

`options_monitor.journal.Journal` stores one source, partition, session and root in a SQLite database. Each append assigns a durable receipt ordinal, replays the accumulated synthetic events in receipt order, and commits new alert revisions to an outbox in the same transaction. A known `(source, partition, session, message ID)` redelivery is ignored only if its contents agree; otherwise it raises an error. Separate message IDs preserve separate prints even when their economic fields match. Cancellation references can arrive before their trade and remain resolved after a process restart. The demo restarts between an active alert and a cancellation and displays the resulting withdrawal.

A late gap or unresolved cancellation adds an `incomplete` revision to an existing episode. The gap remains incomplete until a future recovery mechanism proves coverage; the journal does not silently restore the old alert. A cancellation whose referenced trade later arrives resolves the pending reference without counting that trade.

Outbox rows remain pending until the caller acknowledges `(episode_key, version)`. A future delivery sink must deduplicate by that pair because a crash after delivery but before acknowledgment can cause a retry. This implementation replays the whole journal on each append and is intended for a small offline fixture, not a production throughput target. Use a separate database per scope and retain its WAL files while it is open.

The NVDA TCBBO sample has no original trade ID, original condition, or correction reference. It cannot supply the documented identities required by this journal. No real-data adapter or alert is enabled for that sample, and the demo spends no data credits.

## First provider integration: metadata and offline capability checks

The main path is automatic discovery, with no root list. This full-scope, metadata-only preflight quotes and counts **all symbols** for one daily aggregate-bar query and one short window each of minute bars, trades and TCBBO. It does not download records or use historical data credits:

```sh
python -m options_monitor.broad_preflight \
  --start '2026-11-25T14:30:00Z' --end '2026-11-25T14:40:00Z'
```

The daily quote covers the whole UTC day containing the New York session; the other quotes cover the supplied ten-minute window. None of the quotes uses a record cap, so the numbers describe complete requested scopes. On November 25, 2026, the all-symbol estimates were $45.3317 for one day of daily bars, $5.8777 for ten minutes of minute bars, $10.8637 for trades and $13.5796 for TCBBO. All exceed the pilot's $0.25/day ceiling; **do not download these all-symbol scopes**. Twenty days of daily bars at that same one-day rate would cost about $906.63, an illustration rather than a 20-day quote. See [the automatic scan plan](docs/AUTOMATIC_MARKET_SCAN.md) for the replacement provider boundary and limits.

The offline `options_monitor.eod_screen.screen_daily_bars` function accepts cached daily option bars for every contract without a root list. It automatically derives roots from OCC symbols and produces preliminary volume candidates with explicit active-day support and abstentions. It does not request data or generate correction-aware alerts. The first release targets end-of-day discovery; the eventual goal is live, whole-market monitoring, which needs a separate subscription and verified high-volume feed design.

The new provider-neutral `options_monitor.market_volume` module accepts a normalized CSV with columns `session_date,root,volume` from an **authorized** all-symbol daily report. It discovers roots and ranks each against its earlier active days without a user-maintained watchlist. Run `python -m options_monitor.market_volume --file path/to/normalized.csv --date 2026-11-25` once such a report is available. Missing roots are not treated as zeros. This offline adapter has no provider connection or verified coverage yet. OCC's published report cannot be used as an automated source under its website terms; a permitted, affordable source must be established before an automatic market-wide run.

The [data source decision](docs/DATA_SOURCE_DECISION.md) compares the actual Databento quote with all-market and academic historical alternatives. It records coverage, cost, access restrictions, and the checks needed before connecting a provider. No paid provider is connected or subscribed.

An optional metadata-only diagnostic accepts up to three explicitly named roots. It asks Databento for the cost of **only the first 1,000 TCBBO records** per root and separately counts the whole interval. It does not download records. Metadata, symbology and account requests are free under Databento's current documentation; repeat historical time-series downloads are billed again. This diagnostic reads the API key from the local shell:

```sh
python -m options_monitor.market_preflight --roots AAPL AMD NVDA \
  --start '2026-11-25T14:30:00Z' --end '2026-11-25T14:40:00Z'
```

A root with more than 1,000 records is **truncated by that quoted cap**; the displayed estimate is not the cost of its complete chain or of market-wide monitoring. This command cannot download. A real collection plan must estimate a defined universe, each schema and interval, and total expected usage before requesting any time-series records.

`python -m options_monitor.feed_audit --file path/to/existing.dbn.zst` checks a previously saved local TCBBO capture. Its capability gate distinguishes descriptive print and quote-location counts from correction-aware size/volume and qualified quote-side alerts. Those alerts remain disabled unless source identity, original condition mapping, correction references, quote age and interval coverage have been verified with representative feed fixtures. The current NVDA capture does not satisfy those requirements. No API request is made while reading a local file.

## Databento setup for later data integration

Find your key in the Databento portal's **API keys** page. Set it in your local terminal without putting it in a source file or command history:

```sh
read -rs 'DATABENTO_API_KEY?Databento API key: '
export DATABENTO_API_KEY
printf '\n'
```

The prompt form above is for macOS zsh. In bash, use `read -r -s -p 'Databento API key: ' DATABENTO_API_KEY` followed by `export DATABENTO_API_KEY` and `printf '\n'`. The key lasts only for that shell session. The synthetic replay does not read it or make network requests. Future Databento code should use `databento.Historical()` so the client reads this environment variable. Before any paid historical download, obtain a cost estimate with `Historical.metadata.get_cost` and enforce a small explicit per-request ceiling. Live OPRA access requires its own subscription and entitlement.

To quote the cost of one contract over at most ten minutes, install the Databento Python client locally and run the estimate command in the same terminal where the key is exported:

```sh
python -m pip install databento
python -m options_monitor.cost --symbol 'YOUR_OPTION_CONTRACT_RAW_SYMBOL' \
  --start '2026-11-27T14:30:00Z' --end '2026-11-27T14:40:00Z'
```

Replace the symbol and dates with a real listed contract and historical trading interval. The estimate caps the query at 1,000 records and reports whether it exceeds the proposed $0.50 per-request ceiling. It does not download records or spend historical data credits. The provider may require access to a dataset or schema before it can return an estimate. The actual first data download will be added only with a cost check on the same request parameters.

For the initial NVDA research sample, quote the first 1,000 TCBBO records from the NVDA option chain during the November 25, 2026 market open:

```sh
python -m options_monitor.cost --root NVDA \
  --start '2026-11-25T14:30:00Z' --end '2026-11-25T14:40:00Z'
```

The parent symbol `NVDA.OPT` includes many contracts. A 1,000-record limit can stop well before the ten-minute interval ends. Use the returned symbols and an entitled sample to select individual contracts for later analysis; do not interpret this first limited slice as the full NVDA market.

If the estimate is at or below $0.50, append `--download` to the same NVDA command to save the bounded DBN sample under `data/`. The command checks the estimated cost again before requesting data, uses the same dataset, symbol, schema, times and record limit, and refuses an existing output file. It never adds licensed market data to Git. The actual charge can differ from the estimate because Databento bills the bytes delivered. Keep track of your balance in the Databento portal.

Inspect the saved sample locally without another Databento request or additional data charges:

```sh
python -m options_monitor.inspect_sample
```

This reports the number of records, actual time span, distinct contracts, total contracts, largest trade, and most represented contract symbols. It reports descriptive sample counts only. A capped chain sample cannot establish whether a print is unusual for NVDA.
It also shows the five largest prints and the within-sample print count and volume for each contract, so a contract can be selected for a later complete-window cost quote.

To assess the January 15, 2027 NVDA $160 call identified in the capped sample, quote its full ten-minute record count without downloading more data:

```sh
python -m options_monitor.cost --symbol 'NVDA  270115C00160000' \
  --start '2026-11-25T14:30:00Z' --end '2026-11-25T14:40:00Z' --count
```

The cost estimate remains limited to 1,000 records; the separate metadata count assesses whether that cap would truncate the ten-minute interval. A 20-session baseline and reliable trade classification require additional entitled data and validation.

When the contract's complete-window metadata count is at most 1,000 and its fresh cost estimate remains below $0.50, add `--download` to that same command. This saves the ten-minute contract sample separately from the earlier root sample. Inspect it offline with `python -m options_monitor.inspect_sample --contract`. The command refuses to repeat an existing download and does not make any trading decision.

To estimate the cost of a 20-session reference for this contract, run `python -m options_monitor.baseline_preflight`. It counts and prices one ten-minute market-open window on each preceding weekday using Databento metadata. The script adjusts for the New York daylight-saving time change and makes no data downloads. Check that each date was a regular trading session before treating the corresponding count as a baseline observation. A future download must pass the displayed $2 total ceiling and the $0.50 and 1,000-record per-window limits.

To collect this bounded reference, rerun `python -m options_monitor.baseline_preflight --download`. The script repeats the full 20-day preflight before downloading, refuses costs or counts above the configured limits, stores each window separately, and skips existing files on retry. Then run `python -m options_monitor.baseline_summary` for a descriptive comparison of each earlier window's largest print and total contract volume with the target. Its three zero-record weekdays remain provisional until listing and feed coverage are verified. The output is not a trade signal or an inference of buyer intent.

The size comparison excludes zero-record days because they have no largest print. The volume report shows a 20-weekday calculation and an active-day sensitivity calculation. Neither result is calibrated for choosing a conspicuously large target after observing it.

Run `python -m options_monitor.zero_day_audit` to inspect Databento's free symbology mapping and OPRA day-level data condition for the three zero weekdays and two neighboring dates with trades. The audit makes no market-data download. A day marked available and a resolved symbol support the interpretation of a genuine zero, while those checks alone cannot certify every second of contract-level feed coverage.

Run `python -m options_monitor.feed_audit` to inspect the already saved ten-minute TCBBO contract file. It shows fields, venue IDs, flags, and execution prices relative to the preceding consolidated quote. The report treats quote location as an observation. TCBBO does not supply a verified initiator or quote-last-update age for each snapshot; do not infer intent or an opening position from this report.
With this OPRA sample's original trade condition and trade ID absent, the audit withholds condition-qualified quote-side counts and correction-linked volume. The synthetic alert fixture is not applied to these real records.

If the quote returns `401 auth_authentication_failed`, the key in the shell was rejected by Databento. `Key is set` only confirms that the variable is nonempty. In the Databento portal, open **API keys**, copy an active key, and replace the shell variable without displaying or saving the key:

```bash
read -r -s -p 'Databento API key: ' DATABENTO_API_KEY
printf '\n'
export DATABENTO_API_KEY
python -c 'import os; k=os.environ.get("DATABENTO_API_KEY", ""); print("Format looks valid" if k.startswith("db-") and len(k)==32 else "Check key format")'
```

Then rerun the estimate. If the format looks valid but Databento still returns 401, check that the key is active in the same account. The LibreSSL/urllib3 warning sometimes printed by Apple's Python is separate from the 401 response. Use a current Python installation for later replay work; this cost quote has no dependency on the replay modules.
