# Pick-source provenance — which signal sources can even evidence edge

A trading repo's pick table usually unions several engines. Before ranking or quoting any of them,
qualify the source on two axes: **is it resolved?** and **does it carry P&L?** A source can be huge,
confident and unquotable at the same time.

## The two-axis test

```sql
-- per source: volume, resolution, win rate, P&L coverage
SELECT source,
       count(*)                            AS picks,
       sum(status IN ('WON','LOST'))       AS resolved,
       sum(status='WON')                   AS won,
       sum(pnl_pct IS NULL)                AS no_pnl
FROM picks GROUP BY source;
```

Rules that follow, in order:

1. **P&L coverage gates everything.** `resolved > 0 AND no_pnl = 0` is the only shape that supports a
   claim about expectancy. A source with 16k resolved rows and zero P&L columns can report a 40% win
   rate and still tell you nothing — wins and losses are unweighted, so a 90%-win/90%-loss mix is
   indistinguishable from a good system.
2. **Unresolved volume is not activity.** A source contributing millions of `ACTIVE` rows with zero
   resolutions is a firehose, not a track record. Exclude it from headline counts; state separately
   that N% of "active picks" come from a source with no resolution history, or the number misleads.
3. **Rank by expectancy among qualifying sources, not by win rate across all of them.** Quote
   `win%`, `mean_pct`, `resolved` and `P&L coverage %` together, always with the window. A 62.7%
   win rate at +2.33% mean over 36k resolutions and a 13.6% win rate at -0.62% over 2k are both
   findings; a 40% win rate with no P&L is not.
4. **Fresh wins can be a batch artefact.** A dozen positions flipping to `WON` on one timestamp, from
   one source, all the same direction, with null P&L, is a candle/market-wide event or a bulk status
   update — not twelve independent successes. Check the timestamps before counting them.

## Marks: never fabricate a price for a symbol that has none

When refreshing open positions against market data:

- **Filter to real tickers before fetching.** Synthetic rows live in the same table as tickers —
  currency baskets (`USD basket (EUR GBP AUD ...)`), spreads, ratio series, index constructions.
  Match `^[A-Z]{1,6}([.\-][A-Z]{1,3})?$` and leave everything else untouched.
- **A non-ticker keeps its stored values and is flagged unpriced**, and unpriced rows are excluded
  from the summary mean/winner counts. Assigning them a mark (or computing P&L off a bogus fetch)
  silently corrupts the mean.
- **Recompute P&L from entry and mark, with the direction sign** (`SHORT` inverts). Do not carry a
  stale `pnl_pct` forward while updating only the mark; the two drift apart and the page shows a
  number no arithmetic supports.
- **Record `as_of` and the mark date on every refresh**, and bump the data schema version when the
  shape changes, so a reader can tell a refreshed file from a stale one.

## The page must carry the gate verdict

If the repo's own gate is BLOCKED (or zero strategies are proven), every picks page that renders
those picks must say so in the same view — a red line above the table, not a footnote. A page that
shows nine open positions with P&L but omits "gate BLOCKED, 0 proven, paper only" implies validation
the data does not support, and that is the failure the audit exists to prevent.

## Reporting shape

    source            picks      resolved   won    win%   mean%   P&L cov%
    <qualifying>      ...        ...        ...    ...    ...     100
    <unquotable>      ...        0          —      —      —       —

State the window, state the coverage, and say explicitly which sources were excluded and why. A
table without a coverage column invites exactly the wrong conclusion.
