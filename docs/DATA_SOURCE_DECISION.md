# All-market options data source decision (November 29, 2026)

The end-of-day pilot needs an automatically retrievable report that covers all
US-listed option underlyings, carries daily volume and a session date, and is
permitted for this user's research application. A root-level report can only
nominate roots for later contract detail. It cannot detect every unusual print.
Do not put licensed market data, API credentials, or exports in Git.

| Candidate | Coverage and price | Decision for this pilot |
| --- | --- | --- |
| Databento OPRA all-symbol daily bars | User's full-day quote: $45.3317 for November 25, 2026; a similarly priced 20-day reference would be about $906.63 | Budget gate rejects the broad download. Retain narrow, quoted detail only after a shortlist exists. |
| OCC public trade-volume download | Daily root-level report, but OCC's website terms prohibit automated systems and require adult eligibility | No automated OCC access. Do not build a scraper or direct this user to obtain an account. |
| Cboe historical options data | All symbols **across Cboe exchanges**, rather than all US options venues | Insufficient alone to claim market-wide volume anomalies. |
| Massive Options Starter flat files | Advertises OPRA all-market daily option bars at $29/month with two years of history, typically available the following day at 11 a.m. ET; free Basic excludes flat files | A technical fit for an eligible account holder, but its individual terms require age 18. No signup, purchase, credential integration, or user action is proposed here. |
| UF library OptionMetrics via WRDS | UF's Business Library lists OptionMetrics via WRDS; WRDS describes US-listed options daily volume fields. Its public catalog labels IvyDB US as updated annually | Possible academic **historical evaluation** dataset if the user's own UF access and research use are permitted. Not a demonstrated next-day automated feed. |

Sources: [OCC volume layout](https://www.theocc.com/getcontentasset/0b90023b-ebfe-4d5c-8b44-047091fcf6f5/dfc3d011-8f63-43f6-9ed8-4b444333a1d0/http-volume-record-layout.pdf),
[OCC website terms](https://www.theocc.com/specialpages/legal/terms-and-conditions),
[Cboe historical options data](https://www.cboe.com/us/options/market_statistics/historical_data/),
[Massive day aggregates](https://massive.com/docs/flat-files/options/day-aggregates),
[Massive individual terms](https://massive.com/legal/individuals-terms-of-service),
[UF Business Library databases](https://businesslibrary.uflib.ufl.edu/az.php),
[WRDS OptionMetrics catalog](https://wrds-www.wharton.upenn.edu/pages/about/data-vendors/optionmetrics/).

## Implementation gate

1. Obtain a documented, authorized source with a sample file, supported access
   method, costs, and acceptable use for automated personal research.
2. Validate actual report columns, all-venue product coverage, unique symbol
   identities, session date, delivery time, and completeness on several days.
3. Write a source-specific importer to the normalized
   `session_date,root,volume` interface. Keep unknown or missing rows distinct
   from certified zero-volume observations.
4. Evaluate the screen's shortlist recall against a separately entitled
   trade-level sample before calling it an anomaly detector.
5. Quote and cap any Databento contract-level follow-up; do not infer a
   correction-aware alert from the existing NVDA TCBBO sample.

One useful institutional question, without purchasing anything: does UF grant
undergraduate research access to OptionMetrics via WRDS, how recent is its
daily volume table, and does the academic license permit this type of offline
analysis and local export? The annual catalog update makes a timely EOD feed
uncertain. The project can continue with synthetic and authorized local files
while that is clarified.
