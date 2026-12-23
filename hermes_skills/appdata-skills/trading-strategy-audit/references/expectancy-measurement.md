# Measuring expectancy so a number means something

Any claim of the form "strategy X makes N% per trade" must survive these six tests before it is
reported. Each one has caught a real false positive in a live closed-pick book.

## 1. Dedupe to one row per (symbol, direction, date)

Emitters re-fire the same signal many times a day. Raw rows therefore over-count one decision.

- Group by `(symbol, direction, DATE(created_at))`, keep one, report **raw n vs deduped n side by side**.
- A picks-per-unique-day ratio above ~1.5 means the raw aggregate is inflating both n and mean.
- Worked example: a confluence strategy showed `+0.329%/trade` on 485 raw rows; at 21 picks per
  unique day it deduped from 5,433 to 4,330 and the mean fell to `+0.016%`, with a **negative**
  trimmed mean and `-1.05%` median. The "edge" was one trade counted 21 times.
- Same failure falsified a COT-positioning claim: 38 signals from 6 unique release weeks (6.33x).
  Whenever a strategy ingests periodic releases, check signals-per-release rather than signals-per-day.

## 2. Report median and trimmed mean, never the mean alone

A mean with a negative median is a lottery, not an edge.

- Compute `mean`, `median`, and a trimmed mean dropping the top 1% of trades.
- Worked example: a 435-trade forward cohort showed `+0.158%` mean but `-1.160%` median. Trimming
  the top 1% gave `+0.021%`; trimming the top 5% gave `-0.192%`. Five trades out of 435 supplied
  **97.5%** of the entire profit, and the median said so the whole time.
- Rule: if the trimmed mean is not comfortably positive, there is no edge regardless of the headline.

## 3. Split-half out-of-sample

Sort deduped rows by `created_at`, split at the midpoint, report mean + trimmed mean per half.

- Stability is the signal: `+0.846% / +0.831%` deserves another test; `-0.569% / +0.378%` is noise
  with a good average.
- If the halves straddle zero, the strategy failed this test regardless of the pooled number.

## 4. Concentration and implausible win rates

Report distinct symbols and the top symbol's share of deduped rows.

- One symbol above ~30% of rows is a position, not a strategy.
- **A win rate above ~90% on a directional strategy means the losers are not being recorded**
  (censored resolution, missing close, TP-only bookkeeping) until proven otherwise. Observed: a
  cohort with 99.3% wins across both halves had `symbols = 1 (AAPL 100%)` — a data defect presented
  as the best result in the book.
- Sanity-check horizon (`closed_at - created_at`). Seconds is an artefact; a median of weeks is
  tradeable and reduces effective independence below the raw n.

## 5. Exclude undated rows and count them

`created_at IS NULL` rows cannot participate in split-half, sequencing or regime work.

- Report how many were dropped. One source contributing hundreds of undated rows can carry an
  entire "best cohort" (observed: 340 of 340 undated in one source; 294 of 297 in another).
- Never let undated rows into a time-ordered statistic, and never quote their mean as evidence.

## 6. Cost per asset class, stated out loud

| class | reasonable round-trip assumption |
|---|---|
| equity / ETF | 8 bps |
| futures | 2-4 bps (commission + one tick) |
| FX | 2 bps optimistic; retail spreads are wider and erase thin edges |
| crypto | 10-20 bps depending on venue and size |
| prediction market | fee + spread, usually in cents not bps |

Report mean net of the assumption and, for thin edges, the cost level at which the edge dies.

## Beta control for anything long-biased

A long-only strategy in a rising market produces the signature of edge before any selection exists.

- Subtract the same-day mean PnL of the whole asset class from each trade (crude single-factor
  adjustment, needs no price series), then re-report mean/median/trimmed and win rate.
- Observed: a crypto cohort's raw `+1.939%` fell to `+0.898%` once the same-day class mean
  (`+0.341%`) was removed, while its win rate *rose* to 63.7% — roughly half beta, half selection,
  which is a materially different claim from the headline.
- A cohort whose entire window is one regime (weeks, not years) is unproven; say so.

## Cross-check the PnL column's coverage first

Before ranking strategies in a class, print total rows, non-null PnL rows and the null share per
category. Observed coverage gaps: FX 64.7% null, commodity 60.9%, equity 43.2%, crypto 36.0%, and
one class at 100% null. When most of a class never resolves, every measurable subset is a biased
minority and no ranking in that class is trustworthy either way — report that before the rankings.

## Verifying an edge claim that arrives from someone else

A number handed to you — by a subagent, a model panel, a dashboard, or a prior session — is a claim,
not a measurement. Two cheap checks catch most of them before they reach the user.

- **Recompute one figure against the file it cites.** If the source says `Sharpe 9.91`, open the
  metrics file; a real case reported `Sharpe 9.91` against a `baseline_metrics.json` that held
  `0.051`, with 29% win rate. Nothing else in that report needed reading to know it was unverified.
- **Reject category errors instead of arguing with them.** A measurement tool graded as a strategy
  (an overfitting/PBO calculator rated `MEASURED-EDGE`/`NO-EDGE`), or a results ledger graded as an
  edge, means the audit was never performed. Those verdicts are not wrong in degree, they are wrong
  in kind — discard the whole report rather than salvaging its tables.
- **Ask what the winner count is worth.** A claimed edge with `n < 30` after dedupe is UNINFORMATIVE
  whatever the mean says, and a strategy whose entire history is one regime is unproven however
  clean its halves look.
- **State the tier when reporting.** Discovery-tier (in-sample, deduped, split-half positive) is not
  confirmatory. Say "candidate", name the kill rule, and do not upgrade the word until forward rows
  exist.

## Verdict vocabulary

- **EDGE** — positive after costs, trimmed mean positive, both halves positive, concentration fine.
- **NO-EDGE** — any of the above fails.
- **UNINFORMATIVE** — deduped n < 30, or the PnL column is mostly null for that class.
- **ARTEFACT** — mechanical explanation found (over-emission, single symbol, ~100% win rate,
  TP-only resolution, undated rows).

## Reporting shape

One table per asset class: cohort, raw n, deduped n, win%, mean, median, trimmed, half1, half2, net of
costs, verdict. Then one "what would kill this" line per survivor. Lead with the failing number, not
the best-looking one: the reader is making a capital decision, and a discovery-tier number presented
as edge is the expensive error.
