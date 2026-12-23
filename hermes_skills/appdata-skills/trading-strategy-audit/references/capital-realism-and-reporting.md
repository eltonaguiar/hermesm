# Capital realism, out-of-sample traps, and fundability reporting

Depth for audits whose headline is an annualised return or a go/no-go allocation call.
Load this whenever you are about to quote a `strat_ann_pct` or answer "is anything worth money?".

## Annualised returns: divide by concurrency or the number is fiction

Vintage-cohort compounding (equal-weight the trades entered on each date, then compound the
cohorts) is the documented method in these hubs — and it still overstates badly, because it
gives every overlapping cohort the full portfolio. A 21-day-hold strategy with near-daily
entries runs 12-21 concurrent legs; the stored figure counts the same capital dozens of times.

Recompute with a capital-scaled daily NAV:

- for each trade, accrue `net_pct / hold_days` into every calendar day between entry and exit;
- each day's portfolio return = equal-weight mean across the legs active that day;
- compound those daily returns and annualise with 365.25/days;
- report average and max concurrent legs next to the result.

Measured scale of the error: one 21-day crypto rule stored **205,978%/yr**; capital-scaled it is
**34.6%/yr** at ~12.5 average concurrent legs — a ~6,000x overstatement. Even low-concurrency
rows (2-3 legs) overstate 1.8-2.5x. Treat any stored `strat_ann_pct` above ~200%/yr as a
capital-overlap artifact until proven otherwise.

Compute the annualisation yourself and compare. If stored values reproduce under the documented
method, the arithmetic is right and the *definition* is the defect: report "parity OK, definition
overstates" rather than "drift".

## DSR on blended trades hides a dead out-of-sample half

A row can score DSR 1.000 on its full trade list and be ELIMINATED, because DSR blends in-sample
and out-of-sample returns while the elimination note is driven by the holdout alone (observed:
+1.83%/trade in-sample collapsing to -0.25%/trade after the split, DSR still 1.000).

- Before quoting any DSR rank, read the row's `status`, `status_note`, and `oos` block. An
  ELIMINATED row outranks its score, never the reverse.
- Report DSR at several trial counts — class N, then fixed 46 / 100 / 1000 — and show which rows
  survive each. A pass set of 8 at class N, 1 at N=46, 0 at N=100 is an artifact of tiny class
  trial counts, not an edge.
- A high per-trade t with a negative compounded NAV means the mean rides a few tail winners;
  compounding is the honest test of capturability.

## IS/OOS partitions: compare the parts to the trade count, never to `required_n`

A row carries a trade count (`evidence.n`) and, often, a second split object (`oos.is_n`, `oos.n`).
The only valid consistency check is `is_n + oos_n == evidence.n`.

- **Never test the parts against `required_n`** — that is a target sample size, not a count of trades.
  A report that does so produces ~99% "violations" (observed "137 of 138") which are pure artifacts
  and must be withdrawn. Measured correctly the same hub has 68 of 138 rows with a real gap (up to
  ~21 trades).
- Rows can carry TWO partitions with different cutoffs; check which one every downstream gate reads.
  A ranking that mixes them is unreliable even when each partition is internally clean.

## "Enterable now" is not the same claim as "passes the evidence gates"

Static gates (n >= threshold, OOS n, cost floor, resolvable code) answer "is this measurable?", not
"should a position be opened today?". A live-stance gate is a separate input: a row whose rule is
flat (price below its trend filter, no signal) is not enterable no matter how clean its evidence is.

- Report both numbers explicitly: "N rows pass the static evidence gate; M have a live entry signal".
  A bare "0 enterable" and a bare "14 enterable" can both be wrong if the definition is unstated.
- When a reviewer flags the claim, check what they actually recomputed before correcting the page —
  a child may have scored a tautological "stance gate" that filters nothing.

## Prediction-feed audits (win-rate claims)

Recompute from the raw status mix, never from a summary line:

- `wins / (wins + losses)` on resolved picks only, and state the ACTIVE/open count separately —
  a feed that is ~97% ACTIVE has almost no resolved evidence.
- Binomial test vs 0.50 per source and per bucket with n >= 100; report z and p.
- Split by source: an aggregate hides opposite-signed feeds (observed aggregate 41.5%, z = -51,
  composed of one +63% source and two 13-23% sources).
- Count `no_pnl` resolved rows — a win/loss label with no P&L behind it is label-only evidence.
- Placeholder zeros: columns stored `NOT NULL DEFAULT 0` make unresolved picks look like flat
  results. Report the zero share and use median and p10/p90, not the raw mean, which a handful
  of outliers can carry (raw +19%/pick vs cleaned median -0.19%).
- Report the history span; under ~1 year, call every verdict provisional.
- State whether "win" is direction-only or net of costs. At a 26 bp round turn, a median near
  zero is a losing strategy.

## Reporting: ELI5 above the table, verdict with the best rows

Standing preference for budget/cost/strategy pages:

- Put a plain-language section **above** any budget or cost table, explaining each column in
  words with one worked example in dollars. Say explicitly that "cost per pick" is the measured
  expected loss (position size x per-pick expectancy), **not** the trading fee.
- Answer the reader's real question — "are even the best strategies worth money?" — with a table
  of the best rows against the same gates that produced the verdict, one bullet per row on its
  specific failure. Never make the reader infer it from an aggregate.
- Close with what evidence would upgrade a row (e.g. the first 60-100 live trades) and its cost
  (paper trading, zero).
- Keep the page reproducible: recompute at build time, name the artifacts, and state that an
  unreproducible number means the page is wrong, not the scripts.
