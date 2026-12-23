# Scrutiny scorecard, trial accounting, CPCV/PBO and the forward-deadlock pattern

Use when asked "do any of these picks pass scrutiny?", "is anything fundable?", or when a hub reports
DSR passers that need auditing.

## 18-gate scorecard

Score every CANDIDATE/ACCUMULATING row against a fixed, published gate set and show the pass count per gate.
All gates are computable from an embedded trade ledger (`evidence.trades[].net_pct`):

| Gate | Threshold |
|---|---|
| sample | n >= 100 |
| mean > cost | mean net % > round-turn cost |
| median > cost | median net % > cost (right-tail guard) |
| bootstrap CI | block bootstrap (block 10, 2000x, percentile) 95% CI of mean excludes 0 |
| PF | >= 1.2 |
| DSR class N | >= 0.95 |
| DSR N=46 | >= 0.95 |
| CPCV p05 | 5th-percentile path mean > 0 across 252 combinatorial splits |
| beats benchmark | excess annualised > 0 |
| drawdown | maxDD <= 25% |
| concentration | top 5% of trades < 50% of gross P&L |
| cohort | single entry-date cohort < 30% of P&L |
| sign stability | first-half and second-half means share a sign |
| regimes | positive mean in >= 2 calendar years |
| pace | <= 24 months to n=100 forward trades at current rate |
| cost honesty | stated cost_bps_rt >= class floor (crypto 40 / equity-etc 30 / fx 25) |
| code | code_path present and resolvable |
| freshness | stale_days <= 30 |

Record **capacity as UNKNOWN** when the hub carries no volume/ADV series. Never score it as a pass.

Report the result as "N of M rows pass all gates; best row X passes K of 18", plus per-gate pass counts, plus a
card per near-miss naming the exact missing gate. A page whose winners list renders empty is the honest output
when nothing clears; say so instead of lowering a threshold.

## Trial accounting — the decisive number

Per-class N ("rows in this asset class with n>=30") rewards keeping the registry small. Establish the honest N
from evidence:

1. Count distinct strategy ids across submission files upstream (`gh api repos/<org>/<repo>/contents/<path>`)
   and across git history (`git log --all -p -- <hub.json> | grep -oE '"id": *"[^"]+"'`).
2. If history shows no churn and the hub equals the union of submissions, the row count IS the registered
   trial count. A 15-of-52 submission sample can already carry ~180 ids.
3. Re-run DSR with that global N and the global cross-sectional Sharpe variance
   (V = var of per-trade Sharpes across all rows; SR0* = sqrt(V) * E[max Z_N]).

Observed shape: 8 passers at per-class N collapse to **0 at N=296** (best survivor 0.40, rest ~0.00) and 0 at
N=1000. Always state that N is a LOWER bound because unlogged parameter sweeps (grid sweeps, agent ta_sweep
files) add trials no artifact enumerates — that gap is the argument for an append-only trial registry.

## CPCV / PBO on an embedded ledger

Split each row's trade sequence into N=10 chronological blocks; enumerate all C(N,k)=252 combinations with
k=5; compute the test-set mean per combination.

- Report the 5th-percentile path and the share of paths <= 0 (path robustness).
- **Do NOT report per-row IS->OOS degradation** from this design: every block appears in half the paths, so the
  IS and OOS medians coincide by construction (delta exactly 0.00 on every row). That metric is an artifact and
  was removed after being caught.
- **PBO across strategies** is the usable number: per combination rank strategies by in-sample mean, check
  where the in-sample winner lands out-of-sample, count bottom-half placements. Gate is < 5%; an observed
  11.1% (28 of 252) is a fail.
- Caveat to publish: this re-splits the embedded series, not engine re-runs, so it tests path robustness, not
  generalization to unseen data.

## DSR pitfalls that change the answer

**The E[max] term is where implementations go wrong.** It is
`E[max Z_N] = (1-g)*Phi^-1(1-1/N) + g*Phi^-1(1-1/(N*e))` with g = 0.5772. A very common bug is using
`(1-g)*z + g*z^2 - g` with `z = Phi^-1(1-1/N)`; that inflates E[max] badly as N grows (observed 4.80 vs the
true 2.87 at N=296) and inflates the pass count (observed 8 passers instead of 3). Validate E[max] three ways
before trusting any DSR number: the formula, a Monte Carlo max of N standard normals (60k draws is enough), and
the order-statistic integral `int_0^inf (1-Phi(x)^N) dx - int_-inf^0 Phi(x)^N dx` (~2s with Simpson on 200k
points). All three should agree within 0.05.

**The pass SET is not stable, only the pass COUNT sometimes is.** Three definitional choices move which rows
pass: (a) trial count N (per-class vs registry vs union); (b) variance V (per-class cross-sectional vs global);
(c) purge accounting in PBO. Observed: class-V gives ET-06 the third slot, global-V gives PC-09 instead, with
exactly 3 passers either way. Report a row as "passing" only if it survives every defensible convention; otherwise
say "2 rows are robust across conventions and both fail other gates" rather than quoting a single pass list.

**Purged CPCV magnitudes are implementation-dependent even when the direction is not.** Four independent
implementations gave 27.0 / 26.98 / 18.65 / 36.84% on the same data with the same stated recipe (differences: which
rows enter the panel, how embargo drops are attributed). Publish the range and the direction (purging raises PBO
1.7x to 3.3x, always above a 5% gate), not a point estimate.

**Dedupe key choice can flip a row's conclusion.** The loose key (symbol+side+entry+exit+entry_px+exit_px+net_pct)
and a stricter key agreed on the decisive rows (ET-06 113 dupes, mean +0.996 -> -0.153; ET-09 113 dupes) but
disagreed wildly on one row (PC-01: 37 dupes loose vs 1 strict, mean +0.433 -> +2.461 vs +0.570). Report the rows
where both keys agree as confirmed; withdraw the ones where they do not.

## Forward ledger deadlock (check before believing "waiting for forward evidence")

A tracker that replays the rule over the whole panel and then asserts `len(trades) == hub_n` BEFORE filtering on
`forward_start` can never emit: the first forward trade raises the count above the frozen n and trips the
regression gate. Observed in both estimators:

- `etf_forward_tracker.py`: gate `n_ok = len(trades) == hub_n` at L431, refusal L433-437, `forward_start`
  filter only at L439-440.
- `eq_forward_tracker.py`: gate at L398/L410, filter at L416.

Fix: apply the regression gate to the backtest slice (entries <= forward_start must equal hub n and end within
~3 days), then take entries > forward_start as forward evidence. Until fixed, "0 forward trades" is a bug, not
a waiting period — and it blocks the last step of any fundability path.
