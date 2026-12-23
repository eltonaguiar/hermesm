# Statistical gates for edge claims

A pattern or strategy is not a finding because its mean return is positive, or because its
`|t|` exceeds 2. Every gate below exists because a real study passed the weaker version and
collapsed under the stronger one.

## 1. Correct against the unconditional baseline, never against zero

**The tell: both directions of a signal appear to predict the same move.**

Measured on crypto 4h bars: a bullish three-white-soldiers pattern showed **+1.42%** forward
return while its mirror, the bearish three-black-crows, showed **+1.04%**. Both directions
"predicting up" is not a signal — it is the market rising. The unconditional forward return over
the same window was +0.055% (H=1) rising to +0.913% (H=18).

So report every result as **excess over non-pattern bars**, and test it with a two-sample
comparison (Welch) rather than a one-sample test against zero. Any study that reports raw mean
forward returns without this is measuring drift.

## 2. Multiply the trial count, and derive it honestly

The Bonferroni bar depends entirely on how many things you tested:

| trials m | t-bar (two-sided, FWER 0.05) | expected false hits at p<0.05 |
|---:|---:|---:|
| 1 | 1.96 | 0.05 |
| 12 | 2.87 | 0.60 |
| 48 | 3.28 | 2.40 |
| 144 | 3.51 | 7.20 |
| 200 | 3.66 | 10.00 |
| 768 | 3.95 | 38.40 |
| 1800 | 4.12 | 90.00 |

**The count is almost always larger than the headline number.** It includes every pattern, every
horizon, every asset class, and — critically — the implicit choices (which interval, long vs short,
which baseline, threshold values). A "48-trial" study that also compared 4h against 1d and long
against short has more like 200 effective trials.

Concrete consequence: a candidate at **t=2.33** passes at m=1 and fails at both m=48 (3.28) and
m=200 (3.66). At p=0.0198 across 200 trials you expect ~4 hits by chance. Quoting t=2.33 as evidence
without naming the trial count is the single most common way a false edge gets promoted.

When several classes are tested, pool their trial counts into ONE budget before promoting anything.
The pooled bar commonly lands above t=4, at which point most of a large programme fails.

## 3. Overlapping forward windows inflate t (the biggest silent defect)

With horizon H, consecutive signals on the same symbol share H-1 bars of their forward window.
Observations are therefore not independent, and a Welch or one-sample standard error **understates
true variance**, inflating |t| — sometimes by a lot. A t=-4.37 on 612 observations is a classic
shape for this.

Fixes, cheapest first:
- recompute on **non-overlapping** observations (take every H-th signal) and report both numbers
  side by side so the inflation is visible;
- Newey-West / HAC standard errors with lag >= H;
- stationary block bootstrap with block length >= H.

Always state which one you used. "t=4.4" without a variance treatment is not a result.

## 4. Entry price is a modelling choice, and the optimistic one is default

A pattern is only *confirmed* when the bar closes, so filling at that same close assumes execution
at the exact price that defines the signal. At H=1 this can produce the entire measured move.

Always compute the **next-open entry** variant alongside the close-entry one and report the decay.
On short horizons this alone frequently kills the result.

## 5. Cost tiers, and the arithmetic that exposes a mis-specified one

Report net after at least three tiers: a house default, 2x that (most gates kill at 2x), and a
stress tier for the asset class.

| class | realistic round-trip |
|---|---:|
| liquid major crypto perp / futures | 5-10 bp |
| liquid large-cap equity / major ETF | 5-15 bp |
| commodity ETF (DBC/USO/UNG) | 10-30 bp |
| forex major | 2-5 bp |
| penny stock | 100 bp+ |

**Back out the implied cost from any reported triple** (gross, OOS, at-2x). If `gross - 2*cost =
at_2x`, you can solve for the cost the author actually assumed — a figure they usually never state.
Finding an implied 6 bp on commodity ETFs is a red flag, because the real spread is several times
that. Equally, an edge that survives even a 50 bp toll is worth investigating rather than dismissing:
cost is not always the binding constraint, and saying so distinguishes a real candidate from noise.

## 6. Adding symbols does not buy statistical power

Intuition says expanding the universe raises n and therefore power. It raises the **trial count
almost as fast as the sample**, and the Bonferroni bar moves with it:

```
symbols added   cumulative trials   t-bar   n needed (x current)
        0              200           3.66        2.47x
        6              224           3.69        2.51x
       12              248           3.72        2.54x
       24              296           3.76        2.61x
```

So "test more symbols to prove it" is usually the wrong move. The cheap path is to **stop opening
new tests and accumulate more history on the one fixed hypothesis**. Pre-register additional symbols
as *confirmation of a fixed rule*, not as new patterns entering the trial count.

## 7. The null controls are cheap and rarely run

Three nulls, each 1000-2000 draws, reported as EMPIRICAL p-values:

1. **Random-entry at matched hit-rate** — same number of entries, random positions. If the pattern's
   `|t|` sits inside this null distribution, the pattern adds nothing over randomly timed exposure.
2. **Circular shift** — rotate one leg of the return series by a random offset. Preserves the
   distribution and autocorrelation while destroying the alignment being tested.
3. **Stationary block bootstrap** — resample bars in blocks. Preserves serial dependence.

A parametric p-value and an empirical null p-value disagreeing is itself the finding.

## 8. Evidence ladder — nothing weaker than 3 gets called a finding

1. Survives OOS **and** the stress cost tier **and** Bonferroni at the true trial count **and** an
   empirical null.
2. Survives Bonferroni and an empirical null, in-sample.
3. Exceeds the minimum detectable effect with a mechanism story, in-sample only → label
   **CANDIDATE**, never PROVEN.

Label every row with its rung. "CANDIDATE" is an honest and useful label; "PROVEN" on rung 3 is how
research programmes convince themselves they have an edge they cannot collect.

## 9. Minimum detectable effect sets the ceiling on ambition

`MDE(t=2) = 2 * sigma / sqrt(n)`. Compute it before claiming anything: on a sample where the MDE
is ~5%/yr, a 0.2% per-trade edge is unprovable no matter how many trades accumulate, and the honest
output is "insufficient history", not a verdict.

Corollary: a per-trade edge that looks large in basis points can still sit far below the annual MDE
once trade frequency is accounted for. Do that division explicitly rather than implying significance
from a small p-value on many tiny trades.

## 10. Deflated Sharpe (DSR) vs probabilistic Sharpe (PSR)

DSR = `Phi((SR - SR0*) * sqrt(n-1) / sqrt(1 - g3*SR + (g4-1)/4*SR^2))` with
`SR0* = sqrt(V) * E[max Z_N]`, where `V` = cross-sectional variance of per-trade Sharpes inside the
asset class, `N` = trial count, `g3` = skew, `g4` = raw Pearson kurtosis.

A "DSR" computed with `SR0 = 0` is **PSR, not the deflated ratio**. The tell: raising N raises the
pass count. A true deflation only lifts the benchmark, so more trials can never admit more winners —
if a report shows more survivors at the class count than at a smaller forward count, the deflation
term is missing. Publish a sensitivity ladder (class N, N=46, N=100, N=1000); if the set empties by
N=100 it was a trial-count artifact, not an edge.

## 11. Capital realism of annualised returns

Compounding every entry-date cohort at full capital double-counts capital whenever holds overlap. The
capital-scaled bound is a **daily NAV where each day's return is the equal-weight mean of active legs'
`net_pct / hold_days`**. Report stored vs capital-scaled annualised return, the ratio, and average/max
concurrent legs; overstatement runs 100x-5,000x where concurrency is ~20 and still ~2x where it is 2-3.

Do the parity check first: if stored values reproduce within ~0.5pp under the documented method, the
arithmetic is consistent and the defect is the *definition*, not a computation bug — say exactly that
instead of reporting "drift". A single non-reproducing row usually means the ledger wipes out (a
cohort mean <= -100%), i.e. the stored annualisation is not just inflated but meaningless.

## 12. Forward evidence that cannot exist

Read the tracker's emit path before believing "0 forward trades" means "no signals yet". A common
defect: the regression gate `len(replay_trades) == hub_n` runs **before** the `entry_ts > forward_start`
filter, so the first forward trade increments the replay count, trips its own gate, and is refused —
the evidence is blocked by the very act of creating it. Symptoms: all rows stay BACKTEST-tier, gate
logs show `replay n = hub n + 1`, and even a no-signal bar can break it when a monthly bucket rolls.

Fix: gate the backtest slice only (entries <= forward_start must equal hub n and end within ~3 days),
then take entries > forward_start as forward evidence. Verify on a fixture with a known forward trade
before re-arming the schedule. Related: forward rows whose `created_at >= closed_at` are backfilled,
not forward — they are not live evidence whatever tier they claim.

## 13. Partition integrity

Check `oos.is_n + oos.n == evidence.n`. Comparing the parts against `required_n` (a target sample size)
manufactures violations — seen 137/138 reported where the true figure was 68/138. Rows can also carry
two independent partitions (an evidence split plus a separate `oos` block with a different cutoff);
audit both, state which one a ranking used, and never mix them. Gaps of 1-21 trades are usually
boundary-date trades or dedupe, but they must be counted and reported, not waved through.

## 14. Artifact pass on every "passing" row

Before a row is called real, check and report: zero-hold trades (entry == exit), same-bar execution
(`signal_ts == entry_ts`, optimistic), overlapping holds double-using capital, duplicate symbol+date,
exit-reason mix (all TIME/window_end means the edge exists only on forced exits), impossible single
returns or price scales, cost arithmetic (`net_pct == gross_pct - cost_bps_rt/100`) against the class
floor, and whether the code is a fixed rule or a tuned parameter grid. Verdict per row REAL / SUSPECT /
ARTIFACT with one line of evidence. Status outranks score: a row can pass DSR on the blended trade
list and still be ELIMINATED because its out-of-sample half is negative.

## 15. Static gate vs live signal

A static evidence gate (n >= 100, OOS n >= 30, cost floor, resolvable code_path, freshness) is not an
entry signal. Publish both counts — "14 pass the static gate, 0 have a live signal" — because
summarising the first as "14 enterable now" tells a reader to trade something nobody has traded.

## 16. Prediction-feed scoring

Win rate = won / (won + lost) on resolved rows only; unresolved rows are not in the denominator.
NULL-defaulted placeholders stored as 0.00% inflate it, so count the exact-zero share and split
"resolved with P&L" from "label only" — a source whose resolved picks carry no P&L has labels, not a
track record. Break the rate down per source and test each against 50% (`z = (p-0.5)/sqrt(0.25/n)`):
one positive source among several is an outlier to audit (fills, mark timing, survivorship), not an
edge to trust. History under ~5 years makes every verdict provisional — say so beside the number.
