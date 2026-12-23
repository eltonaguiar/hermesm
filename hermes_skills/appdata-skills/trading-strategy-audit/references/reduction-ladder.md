# The reduction ladder: from "N strategies" to what survives

A repo that advertises hundreds of strategies is advertising *trials*, not edges. Apply these
controls in order and report the count that survives each rung. The funnel is the deliverable;
any single t-statistic quoted before the last rung is a claim you will have to retract.

Run them cheapest-first. Each rung is one script over the trade ledger (`all_trades_canonical.json`
or equivalent), and any rung can be re-run by a reader who doubts you.

## Step 0 — is there any data at all?

Before designing a forward test, confirm a price panel exists that can produce a *fresh* bar:

```
glob **/*.csv, **/*.parquet under the repo   -> expect per-symbol OHLC files
ls data/cache/<panel>                        -> the path the strategy metadata declares
```

A hub whose `data_source` says `daily OHLC panel` or `yfinance` while the directory is empty means
the backtest could not be re-run today. That is a **data blocker, not a statistical one** — say so
plainly, because "the strategy is unproven" and "we cannot even take a new bar" send the operator to
completely different fixes. Rebuild the panel for the union universe (auto_adjust, no dividends) and
require one known backtest row to reproduce (`entry_px`/`exit_px` within tolerance) before counting
any forward observation.

## Step 1 — dedupe identical return series

Ids are not ideas. Hash the trade sequence and group:

```python
h = sha1("|".join(f"{t.entry_ts}:{t.exit_ts}:{round(t.net_pct,6)}:{t.symbol}" for t in trades).encode()).hexdigest()
```

Identical hashes are one strategy wearing two ids (`FOO-BREAK` = `KYT-03`, and so on). Every
multiple-testing correction built on the id count is too lenient by exactly the number of duplicates.

## Step 2 — price identity (necessary, not sufficient)

Recompute gross from the prices the row carries, side-aware:

```python
implied = side_sign * (exit_px / entry_px - 1) * 100      # side_sign = +1 long, -1 short
ok = abs(implied - gross_pct) <= max(0.05, abs(gross_pct) * 0.02)
```

Report the pass fraction. In one measured ledger a strategy reconciled on 6.6% of 4,412 trades — a
void row whose headline was +3.7%. **A 100% pass does not rescue a strategy**: one that passed
identity on every trade still fell from t=5.92 to t=1.37 once overlapping windows were removed.
Identity proves the arithmetic, never the significance.

## Step 3 — non-overlapping trades (the biggest single correction)

A strategy trading a fixed hold on one instrument generates massively overlapping observations:
1,859 trades over 12 years with a 21-day hold is ~8–9 concurrent positions, not 1,859 independent bets.
Greedy filter:

```python
out, last_exit = [], ""
for t in sorted(trades, key=lambda x: x.entry_ts):
    if t.entry_ts >= last_exit:            # accept only when the previous position is closed
        out.append(t); last_exit = max(last_exit, t.exit_ts)
```

Report `overlap_factor = n_overlap / n_nonoverlap` and the t on the filtered series. Measured: overlap
factors of 14.1×, 14.6× and 20.9× took t from 14.49 → 2.71, 14.14 → 3.28 and 10.35 → 1.36. A t near 14
on a single instrument with a fixed hold is almost always this artifact — and if the per-trade mean is
high enough to compound to a triple-digit annual return on one asset, suspect that the signal and the
fill share one bar (check `signal_ts == entry_ts` and state it explicitly in any write-up).

## Step 4 — multiple testing

Rank only distinct series, and correct for the number of tests actually run:

```python
bonf_alpha = 0.05 / n_distinct
z_threshold = NormalDist().inv_cdf(1 - bonf_alpha / 2)     # 219 tests -> t ~ 3.69
```

Measured shrink: 59 strategies at nominal n≥50 & t≥2 → 9 after 219 tests. Report both numbers; the
second is the one that means anything.

## Step 5 — chronological out-of-sample split

On the non-overlapping series, split by time (70/30) and compute t and mean on each half. A survivor
needs the *held-out* half to keep t≥2 with a positive mean.

```
IN  t / mean   vs   OOS t / mean      ->  OOS-OK | WEAK (t<2) | DEAD (t<1)
```

Measured: an entire crypto breakout family died here (OOS t = 0.86, 0.98, 1.23) while equity
trend/momentum held. A family that passes identity and in-sample t but fails this rung is one market
episode, not an edge. Small held-out n is itself a verdict — "OOS-OK on 8 trades" is not usable and
should be excluded, not celebrated.

## Step 6 — universe control (survivorship)

Look at **what the strategy traded**, not just how well. A `cross-sectional momentum` rule on three
symbols is not cross-sectional — it is a bet on those three names, chosen with hindsight if they are
the sample period's winners.

Control by comparing the same rule family on a broad panel against the narrow version:

```
rule family, 10-15 name ETF / sector / spread panels   -> median t 2.68
same family, 3-5 hand-picked names                     -> median t 4.04
survivorship premium                                   -> +1.36 t-points
```

That gap is the price of choosing the universe after the fact, and it is why a t≈5 on three mega-cap
winners is weaker evidence than a t≈2.7 on a sector panel. **A rule that only works on a
hindsight-selected universe is demoted to unverifiable, not published as the best candidate.**

## Reporting shape

Lead with the funnel as counts, then the survivors with their objections attached:

```
advertised 231 -> distinct 227 -> n>=50 & t>=2: 59 -> Bonferroni: 9 -> OOS: 5 -> universe: 1
```

Then the single honest sentence: what the evidence supports at the strength it actually has
("ETF/sector momentum runs at about t~2.7 on an honest panel") rather than at the strength the best
cell suggests. Name each survivor's open objection (cost, slippage, small held-out n, proxy rule) next
to the number — an objection recorded beside the candidate survives review; one omitted comes back as
a retraction.

## Pre-registration is the only forward test

Surviving every rung above is still not proof; it is permission to start a forward clock. Pre-register
before the first live bar: rule verbatim, exact symbol list, horizon, cost basis, `required_n`, the
falsifier with a number, and a withdrawal condition ("if the first 24 forward trades average below X,
the registration is withdrawn" rather than defended). Write it to a file under the strategy hub so the
forward clock has something to be measured against.
