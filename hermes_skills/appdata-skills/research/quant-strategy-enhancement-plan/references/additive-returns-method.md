# Additive returns method — why compounding fails

## The defect

Compounding a strategy's trade sequence and annualising it produces a fantasy:
- Observed: a 4,412-trade row returns +204,848%/yr by construction
- Every high-turnover row "wins" by construction, regardless of real edge

## The correct method

Use **additive (non-compounded) returns**:
- strategy_additive_pp_yr = sum(net_pct) / years
- Compare against zero baseline (until price feeds connect)
- Compare against equal-weight buy-and-hold of the same universe symbols over the same span (when price data available)

## Annualization basis

Default to **median basis** for annualization. Any row whose sign flips across bases (median / calendar-day / entry-date):
- Stamp METHOD-DEPENDENT
- Bar from promotion
- Observed spread: up to 7.9× across bases (R3-MIMO: 43.4% median vs 140.7% calendar-day vs 344.4% entry-date)

## Reporting

Report margins vs ALL credible benchmarks, not just SPY. Flag if conclusion flips with benchmark choice.

## Double annualisation — the units bug that flips every verdict

The failure mode to watch for once you compare an annualised strategy return against a cumulative basket:

    wrong:  excess = 100 * ((sum(net_pct)/100/years) - basket) / years
    right:  excess = 100 * ( sum(net_pct)/100 - basket ) / years

The wrong form annualises `row_total` and then divides by years a second time while the basket stays
cumulative. It is not a rounding matter: on seven rows it flipped five signs and turned +230 pp/yr into
−876. It is also self-diagnosing — if a peer's figure reproduces exactly from the wrong expression, the
disagreement is over and no appeal to authority is needed. Print `sum(net_pct)`, `years` and `basket`
before you print `excess`, so each unit is visible in the log.

A sibling of this bug: mixing a percent-units strategy return with a fraction-units benchmark. Assert
`abs((gross_pct - net_pct) - cost_bps_rt/100) <= 0.02` across the ledger before comparing anything.

## Window length AND anchor are part of the number

An additive excess figure is meaningless without both. Two audits of the same rows disagreed completely —
+86 pp/yr of excess against −10.97 pp for buy-and-hold — and neither was wrong: one windowed on `entry_ts`
over 24 months, the other on `exit_ts` over 6.

- **Anchor on the EXIT for realised P&L.** Additive returns sum `net_pct`, and a trade belongs to the period
  it CLOSED. An entry-anchored window describes trades *opened* in the period and will disagree with the
  book's realised result whenever holds straddle the boundary.
- **Reproduce before adjudicating.** Each figure reproduced exactly under its own definition; the
  disagreement was a convention, not an error. A convention difference is worth publishing, not a fight.
- **Prefer the exit-anchored recent window as the headline** and keep the longer entry-anchored window as
  context. A recent-window failure is decisive even when the long window passes.

### The boundary trade, and why boundary choice is a fragility test

Day-based (today − 182d) and month-based (last 6 calendar months) lookbacks differ by a few days, and those
days can contain a single large trade. Measured on one row: `+28.86 pp` on 20 trades day-based versus
`+52.92 pp` on 21 month-based — one trade worth `+24.06 pp` crossed the gap.

Report the window definition you used and the count, and when the two definitions disagree, name the trade
that causes it. A result that moves by tens of pp because a cutoff shifted by a week is a concentration
problem wearing a window as a disguise.

### Concentration is read off the window total, not the whole book

Sort the window's trades and report the top-3 sum beside the window total. When that share exceeds ~100%,
the rest of the window is net NEGATIVE and the headline is one or two trades:

    window sum +28.86 pp, top-3 +31.25 pp = 108.3% of the result
    drop the single best trade -> +16.78 pp

Compare against a row with a genuine distribution (7 winners / 11 losers, best +17.25, worst −14.69) whose
negative window is informative. Same headline, opposite reliability.

## Benchmark construction vs benchmark asset

"No price feed" does not mean "no benchmark". Four constructions come from the ledger's own entry/exit
prices and need no external series:

    B1  equal-weight mean of per-symbol buy-and-hold
    B2  median (robust to one explosive name)
    B3  trade-count-weighted mean (weights the names actually traded)
    B4  mean over symbols with >= 5 trades only

A row positive under all four has a construction-robust surplus. Flag SIGN_FLIP when the sign differs across
constructions, and note that a single-symbol row has all four identical by definition — it carries no
construction evidence at all.

Asset-level benchmarks (SPY vs QQQ, which can flip an ETF verdict by several pp) stay UNAVAILABLE when the
series is absent from the repo. Record them as unavailable; do not fabricate.
