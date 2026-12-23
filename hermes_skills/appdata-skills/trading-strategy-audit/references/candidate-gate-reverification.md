# Re-measuring a strategy candidate against the hub entry gate

Use when a review artifact claims "candidate X passes/fails the gate". The job is to
rebuild the candidate independently and check the filed figures, not to re-read the
author's prose. Exit criterion: a script that reproduces (or refutes) every filed
number and a JSON artifact that pins the evidence by hash.

## Read the gate out of the repo, never out of the card

- `docs/strategy_hub/kyt_preregistrations.json` -> `cost_bps_rt` and `tests[].gate`
  (`min_closed_trades`, `min_net_pct`, `min_pf`, `min_t`).
- `alpha_engine/audit3_tribunal.py` -> `DSR_THRESHOLD` (0.95). Regex it; do not hard-code.
- `min_t` is per-family: 2.2414 for a two-test family, 2.394 for a three-test
  screen, 3.58 for the 146-cell battery. A review that quotes the loosest family
  bar for a candidate outside that family is applying the most generous
  threshold available - state that, then show the candidate fails the stricter
  one too. `NormalDist().inv_cdf(1 - 0.05/(2*N))` gives the bar for N filed tests.

## Rebuild the rule (what actually reproduces the filed numbers)

For the cross-sectional momentum family on `docs/strategy_hub/class_benchmarks/*.csv`:

1. **Calendar = intersection of all panels' dates.** Month-ends = last common date in
   each month. The binding start is the shortest panel (BTC-USD 2014-09-17); the
   first rebalance needs 252 common bars, which lands ~2015-11.
2. **Exclude the final partial month** (data ending mid-month, e.g. 2026-12-04). The
   last complete month-end is the trade's exit date.
3. **Signal** `close[D-21]/close[D-252]-1` read off the common-calendar indices, not
   each panel's own row index. A per-panel 252-row lookback prices different legs on
   different dates and gave t 2.26 on this data versus the correct 1.555 - it is a
   defect, not an alternative convention.
4. **Two cost bases, both legitimate, both must be stated:** trade-level stats subtract
   3 bps from each trade's own return (unit notional), while the portfolio equity
   charges 3 bps on the leg's 0.5 weight (1.5 bps of portfolio). Only the second
   reproduces a -83.64% drawdown; the first gives -84.00%. A drawdown re-derived with
   the wrong base looks like a metric artifact when it is a cost-charging error.
5. **Holdout = last 30% of trades by exit date**, cut pinned (e.g. 2023-08-31). Verify
   the split reproduces the filed in/holdout counts exactly (372/156 here) before
   comparing any statistic.

## DSR: the series is half the statistic

The repo's `deflated_sharpe.py` (`sharpe_variance` + `expected_max_sharpe`) on the
**monthly portfolio returns** (horizon = number of months, N = filed trials) reproduced
0.77132 / 0.50854 / 0.14344 at N = 3/10/146 to five decimals. On a **daily** return
series the same rule gives 0.815 / 0.181 - a different number that supports the same
verdict. Always publish the series, horizon, skew and excess kurtosis beside the DSR;
"DSR 0.98" without them is unreadable, and reviewers swap series without saying so.

## Checks that catch what the card got wrong

- **Sample-window prose.** A card said "2008 and 2020 are not in this candidate's
  sample"; the window ran 2015-12..2026-11, so 2020 was in it and was literally where
  the drawdown bottomed (peak 2017-12-29 -> trough 2020-11-30). Verify the window
  against the rebuilt trade dates, not against the note.
- **Statistic choice near the bar.** The declared per-trade t was 2.214 (fails 2.24 by
  0.026); the same holdout's 39 monthly portfolio returns gave 2.257 (passes by 0.017).
  Report both and refuse the promotion: switching statistics after seeing the result is
  the selection slack the bar exists to prevent. Never argue rounding.
- **Power, computed from the candidate's own dispersion** `n = (t_bar*sd/mean)^2`: at
  sd 11.66% / mean 0.789% the 2.24 bar needs 1,095 trades against 528 observed, and the
  holdout needed ~160 at its own mean/sd and had 156. That single arithmetic turns
  "missed by 0.026" from a near-pass into "one trade short of its own effect size".
- **Robustness of the date grid.** Re-run month-ends from the union calendar mapped to
  the last common trading day; identical figures (528 / t 1.5553 / PF 1.2649 /
  -83.64%) prove the result is not an enumeration artifact.

## Deliverable

Ship three files into `docs/review_<date>/`: the reproducer (`--repo`, `--evidence`,
`--out`; exits 1 on any mismatch), the JSON it writes (gate block, measured block,
per-requirement pass/fail, `reproduction.mismatches`, power, robustness, prose
corrections), and a short MD with the table and corrections. Pin the evidence file by
sha256 - review artifacts are often untracked, so the path alone is not a reference.
Commit on a dated branch; do not push when the parent card says no push.
