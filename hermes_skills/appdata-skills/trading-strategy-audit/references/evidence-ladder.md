# The evidence ladder: controls that kill false edges

Apply these in order. Each rung is cheap; each one kills a class of strategy. Report the
survivor count at every rung — the ladder itself is the finding, not the final number.

## 1. Overlapping windows (the biggest single inflator)

A strategy that opens a new position every bar while holding for N bars produces ~N× more
trades than independent observations. Recompute t on a greedy non-overlap pass:

```python
trades.sort(key=lambda x: x["entry_ts"])
out, last_exit = [], ""
for x in trades:
    if x["entry_ts"] >= last_exit:
        out.append(x)
        last_exit = max(last_exit, x["exit_ts"])
```

Measured on a real ledger: one 21-day-hold crypto rule went from t=14.49 (n=1,859) to
t=2.71 (n=127) — a 14.6× overlap factor. Report `overlap_ratio = n_overlap / n_nonoverlap`
beside every t-stat so a reader can see the inflation.

**Tell:** the same symbol, a constant `hold_days`, and a t-stat above ~8. Also check
`entry_ts == signal_ts` on 100% of rows — legitimate only if the signal uses data through
the prior close and the fill is that day's close (MOC). Say which, or the backtest is
look-ahead.

## 2. Duplicate series

Hash the trade sequence and group strategies:

```python
h = hashlib.sha1("|".join(f"{x['entry_ts']}:{x['exit_ts']}:{round(x['net_pct'],6)}:{x['symbol']}"
                          for x in tr).encode()).hexdigest()[:12]
```

Identical hashes are the same strategy under two ids. This matters twice: it shrinks the
true population, and every multiple-testing correction built on the inflated count is too
lenient.

## 3. Multiple testing

Bonferroni over the number of *distinct* series tested: `alpha_i = 0.05 / N`, converting to
a t-threshold with the normal quantile (~3.69 for N=219). Anything that looked good at t≥2
usually does not clear it. Report both counts (nominal survivors, corrected survivors).

## 4. Chronological out-of-sample split

Greedy 70/30 by time on the non-overlapping set; recompute t on the tail. Kill criteria:
OOS t < 1 is DEAD, 1–2 is WEAK, ≥2 with positive mean is the only thing worth carrying
forward. A strategy whose in-sample edge vanishes in the tail is a curve fit.

## 5. Universe / survivorship

The control almost nobody runs. List the symbols each strategy actually trades:

- 3 hand-picked names over a 40-year window is **hindsight universe selection**, not a
  cross-sectional rule. A "cross-sectional momentum" strategy trading only the three
  biggest winners of the sample period cannot separate rule from name choice.
- Control experiment: same rule on an honest 10–15 name liquid panel. Measured
  survivorship premium: broad-panel median t=2.68 vs hand-picked median t=4.04 → **+1.36
t-points is the price of choosing the names**.

## 6. Cost-basis normalisation

Ledgers routinely mix 0 bps, 4 bps, 10 bps and 40 bps rows in one file. Rank nothing on
`net_pct` until every row is charged the same convention (equity/ETF 10, crypto 40,
futures 8, bond 6, FX 4 bps round-trip). Two checks that catch real defects:

- count trades with `net_pct <= -100` — impossible for an unlevered long, and they break
  compounding (a negative product makes CAGR complex)
- a row whose `cost_bps_rt` is null must be treated as *undeclared*, never as zero

## 7. Evidence completeness (classify before testing)

Per strategy, score: prices present on ≥99% of trades, `hold_days` present, a single cost
value. Verdict per row — VERIFIABLE / PARTIAL / UNVERIFIABLE. Measured on a 231-strategy
ledger: 39 verifiable (25% of trades), 163 partial, 29 with no prices at all. A strategy
with no `entry_px`/`exit_px` cannot be run through the price-identity test at all, so it is
*unverifiable*, not "thin" — those are different verdicts and only one of them is honest.

## 8. Buy-and-hold benchmark

For any long-only single-instrument rule, compound the trades and compare with holding the
same symbol over the same first-entry..last-exit window, using the ledger's own prices.
Measured on 77 single-instrument strategies: **63 lost to buy-and-hold**, median −4.0 pp of
CAGR per year. This one rung invalidates most of a typical strategy book.

Watch the flattering cases:

- short-volatility on VXX/UVXY "beats" a benchmark that decays 38–73%/yr by construction.
  Losing 3%/yr while holding nothing that decays is not skill — it is the instrument's
  amortisation showing through.
- "best leg per symbol" de-duplication flatters a repeated symbol (SPY booked three times:
  best-leg −0.953% vs average −2.832%, a 1.9 pp optical gain). De-duplicate by averaging.

## 9. Price basis must be declared in-band

Determine which panel the ledger was actually built from by comparing `entry_px` to both
panels on the same date: median discrepancy 0.116% against **raw/unadjusted** versus 8.86%
against adjusted means the ledger is raw. Consequences:

- a gate that reconciles against adjusted prices will fail a raw ledger — that is a basis
  mismatch, not a data gap; fix by reconciling on the same basis or rebuilding on total
  return, never by lowering the gate
- raw prices exclude dividends: 15.1% of trades in one ledger sat on dates where the two
  bases differed by >10%, so every long hold understated total return

Nothing in a ledger file usually states its basis. That single missing field is why two
competent agents reconcile the same data differently — write it into the artifact.

## 10. Replication on clean data

Before blaming the ledger, re-run the rule family on independent clean data (adjusted
closes, fixed liquid universe, monthly rebalance) with the same 70/30 split. If momentum
and simple timing rules also fail there — measured: best-of-24 parameterisation kept +2.9 pp
in-sample but only +0.9 pp OOS, and SMA200 / buy-dip / vol-target all landed at or below
SPY's Sharpe — then the conclusion is about the strategy family, not the data hygiene.

Always check the winner's own OOS split when you chose it as the best of N configurations:
picking the max of many tries *is* the bias you are measuring.

## Reporting shape

- Table of the counts at every rung, not prose: `231 → 227 distinct → 59 at t≥2 → 9 after
  Bonferroni → 5 OOS → 1 after universe control`.
- One-line verdict per strategy, and an explicit "gate BLOCKED, 0 proven, no capital" banner
  until a forward trade has actually closed.
- Keep corrections visible: when a later control overturns an earlier claim of yours, write
  the correction into the artifact rather than silently reissuing the number.
