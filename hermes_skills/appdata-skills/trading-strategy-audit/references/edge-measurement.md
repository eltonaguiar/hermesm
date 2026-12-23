# Edge measurement — the ways a return number lies

Read before quoting any excess figure, survivor count, or "beats benchmark" claim. Every rule here
came from a measurement that passed its own arithmetic check and still said the wrong thing.

## 1. Compare additively, never by compounding a trade sequence

`row_return = sum(net_pct) / years`, never `prod(1 + net_pct/100) ** (1/years) - 1`.

**Why:** compounding a long trade sequence explodes. A 4,412-trade row compounds to +204,848 %/yr —
an arithmetic fact that makes every high-turnover strategy "win" by construction. When comparing
against a single buy-and-hold, both sides must be on the same additive basis or the comparison
measures turnover, not skill. The same trap yields three answers from one trade set: 37 %/yr
fixed-notional, 141 %/yr sequential compounding, 591 %/yr naive per-trade — the sign of the
conclusion flips between them.

## 2. Benchmark against the row's OWN universe

Equal-weight buy-and-hold of the exact symbols the strategy traded, over the same entry-to-exit window.

**Why:** cluster-t and profit factor answer "is this different from zero", not "is this beta".
Strategies with strong t-stats repeatedly turned out to be index exposure or hindsight universe
selection — a ledger trading exactly the three best large caps of the period, whose signal then
*destroyed* 11 pp/yr against simply holding those three. Compute it for the whole population, not a
sample: on 163 rows, 123 (75.5 %) failed to beat their own buy-and-hold, EQUITY at 30/32.

Expect the test to look harsh on equity — the benchmark is a buy-and-hold through a full bull run that
a strategy can only sample. That is the correct counterfactual, not a flaw.

## 3. Reject excess that survives only against a collapsed benchmark

Gate on `hurdle = max(benchmark, cash)`. A strategy with a negative annualized return can NEVER be
credited with positive excess.

**Why:** benchmarks drift to near zero or below, and then any loser looks like alpha. Measured on a
live hub: of 84 rows with positive excess, 33 (39.3 %) cleared a benchmark under 2 %/yr, and 11 showed
positive excess while *losing money* — one at −7.00 %/yr against a −23.90 %/yr benchmark, credited
+16.80 pp of "excess". Class medians showed the asymmetry: BOND −0.40 %/yr and FOREX −0.30 %/yr against
CRYPTO +55.80 %. Verdicts across classes are then not comparable.

## 4. Count effective independent trials, not the easy number

For a deflated-Sharpe or Bonferroni denominator, dedupe on `(family, params_hash)` and verify the hash
chain before quoting the count.

**Why:** three denominators, three different wrong answers. Survivor rows under-count — that is the
file-drawer error the correction exists to fix. A raw append-only log over-penalises differently: it
counts re-registrations of the same evidence payload as new trials. A "strategies × variants"
multiplication is worse when the grid never produced those variants — it inflates the hurdle against
trials that never ran. Measured collapse on one registry: 536 rows → 110 distinct payloads (4.87×),
and at that N exactly one strategy survived instead of zero.

**Consequence to state plainly:** the headline flips between "zero survivors" and "one survivor blocked
on sample size" purely on this choice. Publish the sensitivity band across the candidate counts so the
choice is visible, and say which one the gate actually uses.

## 5. Name what you excluded from the test

Every filter emits a census: loaded, skipped-old-schema, skipped-no-prices, skipped-too-short,
parse-error — with the skipped IDs.

**Why:** silent exclusion hides defects. Dropping 26 ledgers that used an older date-field name hid a
10× cost mismatch inside one of them, and a narrow ledger set found 3 duplicate pairs where the full
set found 4. A test that reports "checked N" without skip reasons cannot be audited.

## 6. State the annualization basis; default to median; flag sign-flips

Print median-basis, calendar-day and entry-date figures per row. Flag `METHOD_DEPENDENT` when the sign
flips between bases.

**Why:** the spread between bases reached 37× on a single row — larger than the claimed edge itself.
A mean-versus-median gap of 2–3× on every crypto row is common. A "daily average × 252" basis assumes
daily deployment and grossly overstates any strategy that trades a few times a year; only total/years
is meaningful there.

## 7. Assert the cost deduction equals the declared cost

For each trade: `gross_pct - net_pct == cost_bps_rt / 100` in percentage points. Classify the ratio —
1.0 = round-trip charged once, 2.0 = per-side charged twice (consistent, but the field name lies),
anything else = defect.

**Why:** mixed conventions make net returns incomparable across rows, which contaminates every ranking.
Found: one ledger declaring 25 bp and charging 8 bp on all 518 trades (undercharging 3×), others
declaring a round-trip rate while charging both sides. Keep magnitude outliers separate from unit
failures — a buy-and-hold row legitimately reaching +1,318 % is not a units bug.

## Order of operations

Run 7 and 5 first (cheap, mechanical, no new infrastructure), then 1 and 2 (they disqualify most of the
population), then 3, then 4 (which only matters for survivors). Doing the statistical apparatus first
hardens gates for rows a passive comparison would already reject.
