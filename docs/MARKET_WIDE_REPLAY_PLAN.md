# Next milestone: point-in-time multi-root raw replay

The monitor's intended scope is a defined universe of US listed option roots,
not NVDA alone. This milestone runs without a provider or new licensed data.

## Development sequence and ownership

1. **Universe contract (universe agent).** Freeze a session-specific immutable
   root manifest with source, version and publication/effective timestamps.
   At a decision, reject a future or absent manifest and reject messages for
   roots outside the selected universe. A missing root in the tape is not proof
   of zero activity; coverage must be stated separately.
2. **Raw receipt replay (replay agent).** Process an interleaved tape of trades,
   quotes, cancels, gaps and global clock ticks in receipt order. Maintain
   independent execution and quote state by root, derive nonoverlapping
   five-minute episode keys from the session open, and score each covered root
   with its own explicitly supplied earlier-session history. A global close
   returns one candidate batch and explicit per-root coverage. Late linked
   cancels revise only the affected root's episode. Do not invent source IDs.
3. **Independent acceptance checks (validation agent).** Exercise the public
   interfaces with interleaved roots, covered zero activity, an uncovered root,
   an unknown root, future universe publication, cross-root execution-ID
   collision, same-close ranking, a late cancel and receipt-prefix parity.
   Verify expected values independently of the scoring implementation.
4. **Integration (lead).** Connect each complete raw close to the existing
   durable `MarketJournal` and global review allocator. Add an offline CLI
   demonstration, update the README and publish to the existing draft PR.
   Check a clean synthetic run and the full test suite.

## Boundaries and acceptance

The first implementation may support one five-minute interval per session,
with its actual interval start supplied by the session-open clock. It must
reject unsupported multi-window input rather than silently combining windows.
The global close must be one batch, sorted and budgeted after all roots have
been evaluated. A covered root with no trades contributes a genuine zero only
when explicit coverage says the interval was observed. A gap makes that root
uncovered and prevents its scored candidate. Persisted decisions and coverage
must be identical across restart. All identifiers, conditions and quotes are
synthetic in this milestone.

## Later feed qualification

A real market-wide adapter needs entitled data for the chosen universe, a
documented source message and correction identity, condition provenance,
quote clock semantics, contract listing and root mapping, and a way to prove
interval coverage. The saved NVDA TCBBO sample alone lacks several of these
fields. Do not route it into correction-aware alerts or download more data in
this milestone. The configured universe and its size must be explicit before
any costed collection.
