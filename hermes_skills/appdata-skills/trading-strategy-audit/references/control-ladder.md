# The control ladder: how a ledger of "edges" collapses

Apply these in order. Each rung is cheap and each one has removed most of the population in practice. Report
the surviving count after every rung — the funnel is the finding, not any single t-statistic.

## 0. Establish the population and its provenance

- Count advertised strategies, then count **distinct return series**: hash each strategy's
  `(entry_ts, exit_ts, round(net_pct,6), symbol)` sequence. Duplicate ids under different names are common
  (four exact pairs found in one 231-strategy ledger). Any "N independent strategies" figure and every
  multiple-testing correction built on it is wrong until deduped.
- Before believing any statistic, grep the ledger for **arithmetic impossibilities**: `net_pct <= -100` on an
  unlevered long, `entry_px`/`exit_px` null, `hold_days` null, `cost_bps_rt` null. These are data defects, not
  outliers, and a negative product from one of them turns period compounding into a **complex number**
  (`(1+r)**(1/years)` over a negative product) — guard with `if factor <= 0: skip/flag`.

## 1. Overlapping windows (the biggest single inflator)

A rule that re-enters before the previous trade exits produces heavily overlapping observations, and the plain
t-statistic treats them as independent. Greedy non-overlap filter:

```python
trades.sort(key=lambda t: t["entry_ts"])
out, last_exit = [], ""
for t in trades:
    if t["entry_ts"] >= last_exit:
        out.append(t); last_exit = max(last_exit, t["exit_ts"])
```

Measured inflation on fixed-hold rules: 14–21x overlap, and t collapsing from 14.5 to 2.7 (or 10.4 to 1.4).
Also check whether the rule is secretly **one instrument** — a "cross-sectional" claim measured on three symbols
is a directional bet, and the overlap ratio is a symptom worth printing next to every result.

## 2. Price identity (side-aware)

For every trade with prices, compare the recorded return against the prices:

```python
implied = side_sign * (exit_px / entry_px - 1) * 100      # side_sign: LONG=+1, SHORT=-1
passes  = abs(implied - gross_pct) <= max(0.05, abs(gross_pct) * 0.02)
```

Report the pass fraction per strategy. 100% is normal for a real ledger; 6.6% means the price column and the
P&L column describe different things. **Passing identity is necessary, not sufficient** — a strategy can pass
100% and still die at rung 3.

## 3. Multiple testing

Bonferroni over the number of distinct series tested: per-test alpha `0.05/N`, threshold `z = Φ⁻¹(1-alpha/2)`
(≈3.69 for N=219). Report both "t≥2 nominally" and "clears Bonferroni" — the gap is usually 6x.

## 4. Chronological out-of-sample split

Split each strategy's non-overlapping trades 70/30 **by time**, recompute t on both halves. Verdict:
`OOS-OK` = held-out t ≥ 2 with positive mean; `WEAK` = t ≥ 1; `DEAD` = otherwise. A tiny held-out n (under ~20)
means untestable, not passing — say so instead of counting it.

## 5. Universe audit (survivorship)

List the distinct symbols per strategy from its own trades. A rule labelled cross-sectional that trades
AAPL/MSFT/NVDA over decades was selected with hindsight; its t cannot separate rule from universe choice.
Quantify the premium by running the same rule family on honest 10–15 name panels and comparing medians
(measured: median t 2.68 broad vs 4.04 narrow → **+1.36 t-points of hindsight**).

## 6. Cost normalisation

Never compare `net_pct` across strategies before checking `cost_bps_rt`: a single ledger commonly mixes
0–60 bps and nulls (a 6,000x spread), so cross-strategy rankings compare different accounting. Re-price every
trade to one convention per asset class (e.g. equity/ETF 10 bps, crypto 40, commodity/futures 8, bond 6, FX 4)
from `gross_pct`, then re-rank. Crypto t-stats that survive at 0 bps routinely die at 40.

## 7. Evidence quality (can it be tested at all?)

Classify every strategy: **VERIFIABLE** = prices AND hold_days on ≥99% of trades AND a single cost value;
**PARTIAL** = prices on ≥50%; **UNVERIFIABLE** = otherwise. Report strategy counts and trade share per class.
A typical audit leaves about a quarter of the ledger verifiable, and the verifiable subset is often made
entirely of single-instrument rules — state that, because it bounds every "portfolio" claim.

## 8. Buy-and-hold control (the benchmark that decides it)

For any long-only directional rule, compare compounded non-overlapping returns against holding the SAME
instrument over the SAME first-entry→last-exit window, using the ledger's own prices:

```python
bh_cagr   = (last_exit_px / first_entry_px) ** (1 / years) - 1
strat_cagr = prod(1 + r/100 for r in net_returns) ** (1 / years) - 1   # guard negative products
excess_pp  = 100 * (strat_cagr - bh_cagr)
```

Measured shape: 63 of 77 single-instrument strategies lose, median ≈ −4 pp of CAGR per year. **Check what the
benchmark IS before crediting a win**: strategies "beating" VXX/UVXY win because those ETNs decay 38–73% a year
by construction, and one that is LONG the decaying instrument merely loses less. Beating a decaying benchmark is
not alpha.

## 9. Sizing check before calling anything tradeable

Take the surviving candidates and size them so the **worst observed trade** costs a fixed fraction of the book
(2% is a reasonable test). Then compute the expected annual contribution at that size:

```
size = 0.02 / abs(worst_trade_pct)                 # fraction of book
annual_pct = size * mean_pct * trades_per_year
```

A short-volatility rule with +1.0%/trade and a −82% worst trade contributes well under 1%/yr at survivable
size. That number is the answer to "is this a business" — a fat left tail plus a small premium is a carry
trade, and the report should say so rather than call the t-stat an edge.

## 10. Basis, fill convention, block stability

Two metadata facts silently reprice every result, and neither is visible in a t-statistic.

- **Fill timing.** Compare `signal_ts` with `entry_ts` per trade. `signal_ts == entry_ts` on 100% of trades
  means the signal and the fill share a bar: legitimate only if the signal uses data through the PRIOR close
  and the fill is that day's close (MOC), otherwise it is look-ahead. Re-measure at next-open-to-next-open and
  publish both. Measured on one ledger: same-bar close-to-close reconciled 40.1% of trades within 25bps versus
  24.2% at next-open — neither near the 80% a tradeability gate demands, which is itself the finding.
- **Price basis.** Decide whether the ledger is RAW (unadjusted) or ADJUSTED/total-return by comparing sampled
  `entry_px` values against both panels on the same date. Measured: median discrepancy 0.116% against the raw
  panel (57.3% within 25bps) versus 8.857% against the adjusted one (31.2%) — so that ledger was raw, and every
  return in it was price-only. Never infer the basis from the numbers looking plausible; measure it, then state
  it wherever results are quoted, because ~15% of trades can sit on dates where the two bases differ by more
  than 10% (dividends/splits) and multi-period holds then understate total return. Recomputing on the other
  basis may leave the book unchanged in aggregate (median −0.001 pp/trade, rank correlation 0.943) while
  flipping individual rows — report per-strategy deltas, never a single global verdict.
- **Block stability.** Slice each survivor into fixed calendar blocks (3 years works) and print n, mean and t
  per block. A long record with most blocks positive but a newest block at t≈0.7 is a decelerating edge, not a
  stable one. Attach the withdrawal condition to that block ("first N forward trades below X% → withdrawn")
  rather than to the full sample, so the claim degrades on evidence instead of being defended later.

## 11. Re-test the family on clean data, and OOS-split the grid's winner

When the estate's ledger is defective, the question that remains is whether the *rule family* works at all.
Rebuild the test on an independent adjusted panel, fixed liquid universe, no overlap:

- **Cross-sectional momentum, 17 liquid ETFs, monthly rebalance.** A 24-cell grid (lookback 3/6/9/12m x
  top 1/3/5 x SMA filter on/off) had 6 cells beat SPY over 2006-2026; the best read +13.0% vs +10.8% CAGR.
  That best cell held +2.9pp in-sample and **+0.9pp out-of-sample** — inside noise.
- **Classic SPY timing, same data, max 1x exposure.** SMA200 long/flat −3.0pp OOS, buy-dip −3.9pp, vol-target
  −5.1pp on CAGR; Sharpe 0.74–0.80 against SPY's 0.79. Vol-targeting rescales risk (vol 17.1% → 9.9%) at equal
  risk-adjusted return — a sizing choice, not alpha.

Two rules follow. **A parameter grid's best cell must be OOS-split itself**, because the max over N cells is a
selection and its in-sample number is not evidence. And when the same failure reproduces on clean data across
two unrelated families, stop blaming data hygiene — the finding is that the family has no durable edge, which
is a legitimate, publishable result.

## Reporting discipline

- The finding is the **funnel and the failure mode**, e.g. "231 advertised → 227 distinct → 59 nominally
  significant → 9 after multiple testing → 5 after OOS → 1 after universe control → 0 with prices".
- Any page that reports these strategies should print the buy-and-hold benchmark beside each row and bucket it
  `BEATS-BH` / `LOSES-BH` / `UNVERIFIABLE`. If most rows are untestable, that is the headline, not a footnote.
- Never promote a survivor to "edge" on statistics alone; a forward registration with a pre-committed falsifier
  (and a stated withdrawal condition, e.g. "first 24 forward trades below X% → withdrawn") is the only graduation
  path.
- Keep the gate closed while a defect is open. "Passing every control except the one that cannot be run" is
  absence of evidence, not a pass.
