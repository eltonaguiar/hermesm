# Evidence scorecard — publishing numbers a reviewer can recompute

Purpose: when a review demands "prove it with stats, not narrative", the
deliverable is a generated page + machine-readable JSON whose every figure is
recomputed from the published artifacts, plus a gate-by-gate scorecard.

## Inputs (all already in the published tree)

| File | Carries |
|---|---|
| `trade_log.csv` | one row per closed trade: row_id, symbol, side, entry/exit utc, hold_days, gross_pct, net_pct, cost_bps_rt, exit_reason, tier, stamp_kind, entry_px, exit_px |
| `strategies.json` | per-strategy headline: n_closed_trades, mean_net_pct_per_trade, t, pf, ann_pct_per_year, benchmark, oos_* / holdout_* |
| `strategies_hub.json` | row status, code_path, falsifier_state, asset_class, status_counts, class_performance |
| `audit_summary.json` | baseline_beat / baseline_board_rows, duplicate_trades, price_checked / price_unreconciled, audit3_verdicts |
| `state.json` | forward_validated, live_capital, per-class verdicts |
| `forward_progress.json` | pre-registered forward tests |

## Computations that actually change a conclusion

- **Duplicate inflation.** Signature = (row_id, symbol, entry_utc, exit_utc, side,
  entry_px, exit_px, net_pct). Report BOTH the excess count (`sum(count-1)`) and
  the number of rows sharing a signature — they differ by ~2x and reviewers ask.
- **Stamp quality.** Share of rows with `stamp_kind == date_only` and share with
  `hold_days == 0`. These decide whether look-ahead can even be tested; a
  date-only row can neither prove nor disprove intra-bar cheating.
- **Tier split.** Count of `LIVE_PAPER` / `PAPER_FORWARD` vs `BACKTEST`. A hub
  calling itself 296 strategies with 12 live rows is a backtest library, and the
  split must be printed next to the counts.
- **Distribution, not just the mean.** Mean, median, sd, win rate, profit factor,
  min/max trade. A mean of +1.08% with a median of +0.0003% and sd 12% is a
  fat-tailed distribution, not an edge; say so in the same sentence.
- **Day-block bootstrap** for the CI on the mean: group net_pct by exit date,
  resample DAYS with replacement (not trades), 1-2k iterations.
- **Deflated Sharpe without scipy.** `statistics.NormalDist()` gives `inv_cdf` and
  `cdf`. SR per trade = mean/sd; SR0 = sqrt(1/n) * ((1-g)*inv_cdf(1-1/N) +
  g*inv_cdf(1-1/(N*e))) with g = 0.5772; DSR = cdf((SR-SR0)*sqrt(n-1) /
  sqrt(1 - skew*SR + (kurt-1)/4*SR^2)). Compute at the widest trial count claimed
  AND a narrower one — the registry usually disputes its own N.
- **Concentration.** Top 5% of trades by size as a share of gross profit. If that
  is large, the "edge" is a handful of trades.
- **Cost sanity.** Median and p75 of `cost_bps_rt` against the realistic
  assumption the review uses (26 bp; 40 bp crypto). Understated costs are a
  present-tense defect, not a future modelling gap — quote the ratio.

## Compounding a per-trade ledger is usually UNDEFINED — test before plotting

Multiply `(1 + net_pct/100)` in exit order and check the result. A single trade
below -100% makes equity cross zero and every later figure meaningless; a
+1318% trade makes it explode. When that happens, do not publish an equity curve
and do not report "CAGR" — publish the reason ("7 trades lose more than their
notional, so the curve crosses zero") and state that position sizing is absent
from the ledger. That sentence is stronger evidence than a fabricated chart.

## Time-to-verdict: require >=2 distinct emission days

Group live/paper rows by strategy; a rate computed from rows that all landed on a
single calendar day is not a rate, it is a batch. Extrapolating 3 trades in 1 day
to "n=100 in 33 days" is exactly the false precision a reviewer will attack.
Report "single batch — no rate" until two distinct emission days exist, then
publish days-to-n beside the test and retire any test that cannot finish inside
the review cycle.

## Scorecard shape (the page reviewers actually re-check)

One row per criterion: `#`, criterion, status, computed evidence, next action.
Statuses are exactly `PASS` / `FAIL` / `NOT WIRED` — `NOT WIRED` means the
artifact does not even carry the field (e.g. `ann_method` null on every row), and
it must never be rendered as PASS just because nothing contradicts it.

Criteria worth scoring (adapt names to the repo):
forward ledger records trades; capital-scaled annualization stated per row;
DSR>=0.95 at the honest trial count and PBO computed; duplicates <1% and price
reproduction <1%; UTC stamps in the forward cohort; median net beats realistic
cost; excess-vs-benchmark CI excluding zero; zero unparsed falsifiers; every
CANDIDATE has a runnable code_path; one canonical class vocabulary; top-5%
concentration <50%; active hub size capped; trial registry published.

Every claim a reviewer makes gets graded the same way on the response page:
`CONFIRMED` / `PARTLY` / `REFUTED` / `NOT PROVEN`, with the reviewer's number
quoted, the recomputed number beside it, and the artifact link. A refuted claim
is published, not softened: credibility comes from grading honestly in both
directions.

## Generator conventions

- Stdlib only (`csv`, `json`, `math`, `statistics`, `random`, `html`) so the
  script reruns on any interpreter; no pandas/scipy dependency.
- Never `str.format()` a template that contains CSS — use `{{TOKEN}}` placeholders
  and a replace loop, then assert no `{{[A-Z0-9_]+}}` survives.
- Emit the stats JSON beside the page; it is what a reviewer diffs week to week.
- Print a one-line summary (`wrote docs/x.html N chars | pass=1 fail=11 not_wired=5`)
  so a rerun is self-verifying.
- After generating, strip tags and read the rendered text as prose before
  publishing — structural checks pass happily on a page full of placeholders.
