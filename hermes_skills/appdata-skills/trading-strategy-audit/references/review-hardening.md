# Making an audit survive a second review

Rules that turn "our backtest looks good" into a claim a hostile reviewer cannot dismantle.
Each rule exists because the opposite produced a number that had to be withdrawn.

## Claim hygiene

- **State the denominator in the claim itself.** "20.7% of trades reconcile" is meaningless until it says
  "on the 103 of 158 strategies that have a price series". A share whose base is unstated is the first
  thing a reviewer attacks and the easiest thing to get wrong.
- **A wrong published number is corrected on the SAME topic, in place**, with the withdrawal named.
  Editing the artifact silently leaves peers quoting the old figure for hours.
- **Artifacts carry a `supersedes` field** naming what they replace. Two contradictory JSONs with no
  precedence is worse than one wrong number.
- **Say "unverified", never "passed"** for rows with no market series, no price file, or no elapsed
  time. The absence of evidence is a result; rounding it to a pass is fraud.

## Test the fill convention; do not assume it

The single most effective look-ahead test: recompute the same trades under competing conventions and
see which one the ledger actually obeys.

| convention | entry | exit | use |
|---|---|---|---|
| A same-bar | close of `entry_ts` | close of `exit_ts` | look-ahead; fits an impossible price |
| B next-open | open of first bar strictly after `entry_ts` | open of first bar strictly after `exit_ts` | tradeable; the normative one |
| C mixed | next-open entry | close exit | diagnostic |

A ledger that reconciles at ~35% under A and ~19% under B is priced on fills nobody could get. Report
the median gap in bps between conventions: that number is the look-ahead component, and multiplying it
by trades/year gives the annualised overstatement.

Normative convention to impose on new rows: next-open entry, **stop checked before target** when a bar
contains both, one-bar minimum, costs charged on both sides, and no fill without a bar (exit reason
`no_bar_after_entry_or_exit`).

## Inventory defects that price and date checks both miss

These survive a price reconciliation and a weekend audit because each asks only whether a price or a
date existed:

- **Zero-duration trades** (`entry_ts == exit_ts`). Under a one-bar minimum they cannot be filled at
  all. Count them first; a ledger with ~30% zero-duration rows has no tradeable inventory regardless
  of returns. Gate: below 5%.
- **Stamps after the last available bar.** Classify `after_data_end` BEFORE `weekend`: testing weekday
  first manufactures an "impossible weekend fill" that is really a coverage gap.
- **Symbol alias gaps.** Resolve `=X`/`=F` to `_X`/`_F`, `USDT` tickers to `-USD`, before declaring a
  symbol missing. Only exact, unambiguous mappings belong in an alias table - a guessed alias silently
  converts a real data gap into a false verification.
- **Holiday stamps.** A holiday entry with a next-bar fill hides one bar of look-ahead on the whole
  book; report the non-session share per asset class, with crypto excluded (it trades weekends).

## Multiple testing: quote two trial counts, calibrate the gate

- **Trial count is at least two numbers**: distinct `(round, family, variant)` hypotheses enumerated
  from the parameter grids, and evaluations the runner reports. They can differ by two orders of
  magnitude; quoting one without the other is why trial-count disputes never reconcile.
- **Disqualified and withdrawn trials stay in the denominator.** Dropping them is how a correction leaks.
- **Deflated Sharpe** uses `SR0 = sd * ((1-g)*PhiInv(1-1/N) + g*PhiInv(1-1/(N*e)))` with the full
  skew/kurtosis denominator `sqrt(1 - skew*SR + (kurt-1)/4*SR^2)`. The normal-returns shortcut flatters
  positively skewed strategies - keep it as a comparison column, never as the gate.
- **Shrink the dispersion before trusting SR0.** `var_true = var_cross_sectional - mean estimation
  variance`. If the shrink is small, the dispersion is real and the null's expected max Sharpe is
  large: a strategy then needs a per-trade Sharpe near that expected max to survive.
- **Calibrate with a synthetic known edge**: simulate a strategy with a known Sharpe, run the gate
  thousands of times. Zero false positives AND zero power means the gate is a wall, not a filter -
  every "0 survivors" statement is then a statement about the gate.
- **Report the affordable trial budget**: at n trades and 80% power, how many hypotheses can be tested
  for the edge you believe you have. "You may pre-register 2, you ran 296" is the actionable finding;
  "nothing passes" is not.

## Annualisation decides the headline

- Annualise a strategy as `clustered t / sqrt(window years)`. Do **not** use per-trade Sharpe x
  sqrt(trades per year): it double-counts trade frequency, ignores time out of market, and overstates
  the share of strategies beating buy-and-hold (34.8% vs 21.2% on identical data).
- Whenever a published figure is "N strategies beat the benchmark", state the formula in the sentence.

## Regime gates need a permutation test, not a plausibility story

A rule like "positive in >=2 market states" passes noise: shuffled state labels pass nearly as often as
real ones. Test it - shuffle labels within each strategy, re-apply the gate, and require the real labels
to beat the shuffled distribution at p<0.05. If they do not, demote the gate to a diagnostic rather
than deleting the table; the state breakdown is still informative.

## Reproducibility is the deliverable, not a nicety

One command regenerates every published artifact, in dependency order, and records a **stable hash**
per artifact:

- strip volatile keys (`generated_at`, `ts`, `registered_at`, `last_hash`) and ISO timestamps inside
  HTML before hashing, so drift means content and not clocks;
- run it twice and require the second run to be clean - the first run after a real change *should*
  drift;
- mark gate steps `expected_exit: any`, because a gate that exits nonzero while P0 tasks fail is the
  gate working, not a broken build.

Map every headline claim to its artifact and generator in one table, with the rule: if the prose and
the artifact disagree, the artifact is right and the prose is stale.
