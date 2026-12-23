# Quoting a win rate, and marking open positions

Two claim-hygiene checks that decide whether a picks table says anything at all. Run both before
reporting a strategy, a source, or a book as working.

## 1. Per-source P&L coverage decides whether a win rate means anything

An aggregator table can carry `resolved`, `won`, `lost` and a `mean_pct` per source while some sources
never populate P&L. Group by source and compute coverage before any ranking:

    resolved_n, ${'won'}, win% = won/resolved, mean_pct, pnl_coverage = (resolved - no_pnl)/resolved

A measured example of the shape (different data will give different numbers — the point is the pattern):

| source | resolved | win% | mean % | P&L coverage |
|---|---|---|---|---|
| A | 36,378 | 62.7 | +2.33 | 100% |
| B | 16,573 | 40.6 | — | 0% |
| C | 6,336 | 25.8 | -0.30 | 100% |
| D | 2,112 | 13.6 | -0.62 | 100% |

Three rules that follow:

- **A source with 0% P&L coverage cannot be valued.** Its "wins" have no size, so it cannot rank. Source B
  above also produced the freshest entries on the page — twelve simultaneous `WON` rows at one timestamp.
  Recency and frequency look like quality; without P&L they are just noise with better timestamps.
- **Never quote an aggregate "active picks" total without resolving it.** One source can contribute
  millions of `ACTIVE` rows with zero resolutions ever; in the example, 3.36M of a 3.4M active count came
  from a source that had never resolved a single pick. Report resolved counts, and say plainly that the
  active figure is dominated by an unresolved source.
- **One positive source is not an edge.** With three of four sources negative-to-flat, the honest headline
  is "one source shows a positive mean and 100% P&L coverage; the rest do not", never "the system wins
  62% of the time".

## 2. Mark open positions and report stop distance, not only P&L

A book can look "only −3%" while every position is through its risk limit. Recompute both.

1. **Re-mark from a real price source and record the mark date.** Daily closes are enough; store
   `mark_px` + `mark_date` per row so the reader can see how stale the mark is.
2. **Exempt non-ticker rows instead of inventing a mark.** A synthetic basket (`"USD basket (EUR GBP AUD …)"`)
   has no ticker; a loose `yfinance.Ticker(<label>)` call can still return *something* and silently produce
   a fake P&L. Gate on a strict symbol regex (`^[A-Z]{1,6}([.\-][A-Z]{1,3})?$`), mark those rows
   `priced: false`, and exclude them from summary statistics.
3. **Compute the stop from volatility at entry, then compare.** `stop = entry - 2*ATR14` (long) and
   `target = entry + 3*ATR14`; a row is breached when `mark <= stop`. Report the breached set by name.
   Measured: five of six calendar-long positions were through their stops while the mean was "only" −2.8%,
   which is the finding a P&L-only table hides.
4. **A commit message is not the payload.** If a change claims "2xATR stops and 3xATR targets", open the
   JSON: `stop: null` on every row means the risk limits do not exist yet.

## 3. Forward-test books need a "did anything fire" check

A forward test showing zero open positions is ambiguous: the runner may have failed, or no signal may have
fired. Disambiguate by recomputing the entry rule on the same bars since `forward_start`:

- Implement the rule with explicit, documented conventions (EMA/SMA window, ATR window, lookback, hold,
  stop multiple) and say in the artifact that the conventions are your reading of the rule name when the
  runner's parameters are not on disk.
- Report `signals_fired_since_forward_start` per symbol. Zero signal means "no opportunity", not "broken"
  — a materially different thing to report.
- Context matters: breakout rules are silent in a falling market while calendar-long books bleed. State the
  market backdrop next to the zero, so nobody reads a quiet runner as a working edge.
