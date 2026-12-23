# Building the proof harness without lying to yourself

Once you move from auditing to *running* a candidate, you write the proof code yourself. The traps below each silently convert a DEAD strategy into a PASS (or the reverse). Check every one before you accept any verdict.

## 1. Shuffle control — direction matters

The gate is: real strategy beats ~95% of permuted-price variants. If permuted data matches or beats the real one, the signal carries no exploitable structure (or the pipeline leaks).

```python
ok = pct_shuffled_beating_real <= 0.05   # PASS
# NOT: ok = pct_shuffled_beating_real > 0.05
```

Sanity: if `real_sharpe` is *below* `shuffled_mean_sharpe`, your ranking adds nothing over random selection — say so in the write-up; that is a finding, not a bug in the shuffler.

**Exposure control — required for any strategy that is flat part of the time.** A long/flat overlay has two sources of return that must be separated: it is out of the market some fraction of days (**exposure**), which by itself changes both return and volatility, and it is out of the market on *particular* days because of a signal (**timing**). Hold the same number of long days per leg, placed uniformly at random, redrawn ~200 times:

```python
n_long = int((w > 0).sum())
arr = np.zeros(len(idx)); arr[rng.choice(len(idx), n_long, replace=False)] = 1.0
```

If random placement reaches the real Sharpe, the result is exposure, not timing. Measured on a vol-scaled multi-asset trend: real **0.749** against equal-weight buy-and-hold **0.643** — which reads like a win — while the exposure control reached 0.587 mean (**p = 0.070**) and the permutation control 0.807 mean (**p = 0.665**). The shuffled mean *beating* the real signal is the same verdict as above: no exploitable structure, and the entire apparent advantage was diversification plus being out of the market during declines. Without this control the 0.749-vs-0.643 gap gets published as a timing edge.

## 2. Regime split — price vs SMA, never a moving average of returns

`rolling(200).mean()` applied to a **return** series gives a mean return (~0.0005), so `ret > sma(ret)` just selects up-days. Symptom: regime annualised means of ±120%, i.e. 5-sigma from the overall mean.

```python
df = pd.DataFrame({"r": returns, "px": bench_prices}).dropna()
sma = df["px"].rolling(200).mean()          # price level
df.loc[df["px"] > sma, "r"]                 # uptrend
```

Acceptance check: every regime `ann_mean` must sit inside roughly the full-period return ± 3× annual volatility. Anything near ±100% is the bug above.

## 3. Monte Carlo must test EXCESS, not absolute return

A bootstrap over the strategy's own returns answers "does it make money" — which almost any long-biased strategy does. The gate is "does it beat its benchmark", so bootstrap the **excess** series:

```python
bootstrap_ci(strategy_returns - benchmark_returns.reindex(strategy_returns.index).fillna(0))
```

Watch for the tell: absolute bootstrap 99% positive and excluding zero, while excess is negative. Absolute-only gating rubber-stamps beta.

## 4. Deflated Sharpe needs a per-period input and an honest trial count

Use the **non-annualised** Sharpe (annual / sqrt(252)) as the input; feeding an annualised Sharpe inflates the statistic by ~15×. And the trial count must be the project-wide estimate, not 1 for the current run — a single run's deflated Sharpe against itself is meaningless.

## 5. Drawdown / guardrails must compound, not sum percentages

A "trailing drawdown" or "daily loss" guardrail computed as a running **sum of `pnl_pct`** is in percentage-points, not equity: `+50%` then `−50%` sums to 0 (dd = 0) while the account is actually at −25%. Thresholds like "halt at 10% DD / pause at 3% daily loss" are then mis-scaled versus a real prop-firm account. Compute on the equity curve:

```python
equity = (1 + pnl_pct / 100).cumprod()          # per-trade % → equity
dd = (equity / equity.cummax() - 1).min()       # negative fraction, e.g. -0.25
```

Also drop the **forming** bar (the still-open interval) before generating entries — trading its mutating close is intra-bar lookahead. Verify the fix with a test that feeds `+50%, −50%` and asserts the drawdown is ~25%, not 0.

## 6. Walk-forward — purge/embargo, and why the frozen-parameter mode is the permissive one

Walk-forward answers "would I have known to use this at the time", which a single full-window backtest never does. There are two modes and they test different things. **Run both, and never let a Mode A pass stand on its own as evidence.**

**Mode A — frozen parameters.** With no sweeps there is nothing to fit, so the only question left is temporal stability: does the sign of net expectancy hold fold by fold? This is the **weakest of the controls**, because it asks only whether the sign held, never whether the sign beat luck. Measured directly: 2 of 42 cells survived Mode A, and **both were cells the permutation and random-entry controls had already killed** — one was the single worst cell of 29 in the random-entry control. A gate that resurrects refuted cells is worse than no gate, because it manufactures a survivor list. Run all four controls together.

**Mode B — fitted parameters.** Fit a small bracket grid on each train window by net expectancy, apply the winner untouched to the next window. This is the real overfitting test, and the number to report is the **train→test collapse rate**: of the folds profitable in-sample, what fraction lost money out of sample. One measured run: **33 train-positive folds, 24 collapses (73%), out-of-sample positive rate 28.6% — worse than a coin flip.** Fitting TP/SL on the scoring window had *negative* predictive value for the following window. Report the collapse count, not the winning cell.

Splits must be **sequential and expanding**: fold *k* trains on everything before its test window and never sees it. No shuffling, no k-fold on a time series.

```python
PURGE_BARS, EMBARGO_FRAC = 48, 0.01            # 48 = the longest max_bars in the grid
train_stop = max(1, train_end - PURGE_BARS)    # purge
lo = test_start + int(train_stop * EMBARGO_FRAC)  # embargo
```

- **Purge** the last `max_bars` of each train window: a trade opened near the end of train can close inside test, so its label overlaps the scoring set.
- **Embargo** ~1% of the train length off the front of test, so features estimated on late-train bars cannot price early-test entries.
- Indicators may be computed on the **full** series and then sliced per fold. That is not leakage — a causal indicator at bar *i* uses only bars ≤ *i* — and recomputing per fold only burns warmup and emits `NaN` signal at each fold start.

Two reporting traps: **pooling per-fold means weighted by fold n** lets a single 5-trade fold dominate the pooled figure, so always show the per-fold table too; and a cell can be 3-of-4 folds positive on 43 trades and still be worse than random — which is exactly why fold positivity alone is not a gate.

### The fold count is itself a free parameter, and it writes the survivor list

Varying **only** the number of folds — identical data, costs, strategies and window — moved the survivor count from six to zero:

| folds | survivors of 42 |
|---:|---:|
| **3** | **6** |
| 4 | 2 |
| 5 | 2 |
| 6 | 3 |
| 8 | 1 |
| **10** | **0** |

A researcher who tries 3 folds and stops finds six significant strategies; one who pre-registers 10 finds none. Same experiment. Two mechanisms push survivors up at low fold counts, and neither is a bug:

- **Fragmentation.** 10 folds over 2,000 daily bars gives ~160-bar test windows. These signals fire rarely, so several cells scored a single fold at n = 5–6 and were excluded by an `n ≥ 20` rule. The strictest partition therefore *discards* evidence instead of testing it.
- **Denominator size.** At 3 folds, "60% of folds positive" is two of three coin flips. The gate is looser purely because the denominator is smaller.

So pre-register the fold count before looking, publish the whole sensitivity curve rather than the split that produced survivors, and quote the **strictest** partition as the claim — it is the only one that cannot be chosen after seeing the result. Every split claim carries `folds`, `split_basis`, `test_window_bars`, `purge_bars`, `embargo_frac`; and name the basis, because a trade-count split is a stability check rather than a calendar regime test, and a symbol split is not a regime test either.

## 7. Overlay claims — test on top, and decompose the Sharpe gain

A doctrine claim like "volatility scaling is free alpha, it improves Sharpe by 0.3+ for any momentum strategy" is testable and is usually untested. Test it **on top of the strategies it claims to help**, not on a bare price series, and split the resulting Sharpe change into numerator and denominator.

Measured on four strategies over 22.9 years at a 10% target, 20-day window, turnover charged at 5 bps per side: **0 of 4 reached +0.30 at either a 1.0 or 2.0 leverage cap.** The best gain (+0.128) was on **buy-and-hold** — the one strategy with no timing signal — while the two that genuinely add timing value got *worse* (−0.03 to −0.10).

The mechanism generalises: **vol targeting is itself a trend overlay.** Stacked on a trend or momentum signal it double-counts the same information and pays turnover twice for it, so "for any momentum strategy" is precisely backwards. Where Sharpe rises it is because realised volatility fell (18.6% → 10.2%) while CAGR usually falls with it under a no-leverage cap — that is risk management, and it belongs in the risk section, not the return section.

Always charge the **turnover of rescaling**: a daily scaling factor is a trade a day, and most published vol-scaling results omit it.

**Test the construction the claim is actually about, not a degenerate version of it.** Refuting a published multi-asset, vol-scaled result with a single-asset binary switch is an unfair test, and the error lands in whichever direction is convenient. A 12-month time-series momentum rule implemented as on/off on one index scored Sharpe 0.604 against buy-and-hold 0.620 — which reads as "TSMOM does not beat buy-and-hold" — but the cited result is 58 futures, vol-scaled per leg and equal-weighted. Built that way on eight liquid ETFs it was **0.749 against 0.643**. State which construction you tested; if it is narrower than the claim, report it as untested rather than refuted. The mirror trap also applies: a published result that survives a *proper* construction still has to clear the exposure and permutation controls before it counts (§1), and in that same eight-ETF test it did not — 0.749 was exposure and diversification, with permuted prices scoring higher still.

## 8. Exit geometry — a bracket cannot create an edge, and the required n follows

Before asking whether a strategy is significant, ask whether its exit structure is *arithmetically capable* of profit. For a driftless walk the probability of touching the take-profit before the stop is exactly `p_TP = sl/(tp+sl)`, and the stop is touched with `p_SL = tp/(tp+sl)`. So gross expectancy is

```
E[R] = p_TP·(tp/sl) − p_SL = [b/(a+b)]·(a/b) − [a/(a+b)] = a/(a+b) − a/(a+b) = 0
```

**Identically zero, for every bracket.** Verify it numerically across a grid before trusting any of it — 16 combinations all returned `0.000000R`. Add friction and every bracket is negative. The consequence reframes the whole exercise: *a bracket is where profit is collected, never where it is made*, so a profitable bracket system is profitable only because its **entries** are right more often than geometry implies. A bracket "tuned" to a good result has found a favourable sample, not an edge.

### Diagnose zero take-profits with three numbers, not the win rate

| cause | test | fix |
|---|---|---|
| **unreachable** | `P(touch any barrier within hold)` low (`≈ 2·(1−Φ(d/(atr·√H)))` per side, combined) | widen hold or tighten bracket |
| **unbalanced** | `P(TP exit) = p_TP·P(touch)` below ~20% | change the payoff ratio |
| **direction wrong** | observed TP count vs `P(TP exit)·n`, binomially tested | the signal, not the bracket |

Only the first is fixed by touching the bracket. Measured case: 27 live trades, 0 take-profits. 6 were unreachable, **27 of 27** were negative-expectancy at their own implied hit rates, and predicted `P(TP exit)` averaged 0.269 → ~7.3 targets expected, 0 observed, two-sided binomial **p = 0.0003**. Naming that "unreachable brackets" would have sent the next session to widen targets and lose the same money for a different reason.

### The required edge, and why `n ≥ 100` is not the villain

```
required_win_rate = (1 + cost) / (1 + tp/sl)
required_edge     = required_win_rate − sl/(tp+sl)  =  cost / (1 + tp/sl)
```

So a bracket's **break-even** edge is always below the round-trip cost (0.02–0.17 pp for a 26 bps cost across sane ratios). Verifying a break-even margin needs 1.2–28 million trades — which is why that number sounds absurd, and why it is useless as an argument: nothing earns a living at break-even. Compute the requirement for a *useful* edge instead, at the strategy's measured per-trade dispersion (19.6 bps here, on a 1.5:1 bracket):

| target net | win rate needed | edge over geometry | trades to verify |
|---|---:|---:|---:|
| 0 bps (break-even) | 40.45% | +0.26 pp | unreachable |
| **+5 bps** | 45.12% | **+4.93 pp** | **121** |
| +10 bps | 49.79% | +9.61 pp | 31 |
| +20 bps | 59.14% | +18.95 pp | 8 |

**`n ≥ 100` is approximately right for detecting a 5 bps edge** — keep the gate, and stop treating it as arbitrary. What is brutal is the edge: friction must be paid out of a margin geometry hands you at exactly zero, so +5 bps/trade demands beating random by ~4.9 percentage points of win rate. Quote that requirement, not the sample-size complaint.

And use the same arithmetic in the other direction: a **large** effect needs almost no sample. Pooled live books at mean −31.7 bps and σ 19.6 bps gave t = −8.4, p = 6.7×10⁻⁹, **required n = 3**. Describing 27 trades as "too small a sample to judge" would have been a way of not saying they lost.

### When a guard refuses 100% of candidates

A gate that refuses everything may be broken or may be correct — distinguish them by solving for what a candidate *would* need, not by loosening it. Here the identity guarantees every bracket fails an expectancy test unless the entry supplies an edge, so a 21-of-21 refusal rate was the honest state of a repo with no demonstrated edge. The general rule: a guard must accept a **supplied** claim (measured hit rate, measured dispersion) and reject only the shortfall; if nothing can pass even in principle, the guard has no passing path and that is a finding about the candidates, not a bug in the guard.

## 9. Gate branches that can never fire, and quantities that lie in the log

- **Test that every gate branch can actually trip.** A `MAX_REQUIRED_EDGE_PP = 0.05` ceiling looked like a safety valve and was unreachable: since `required_edge = cost/(1+tp/sl)`, it is bounded above by the cost (0.26 pp) for every bracket, so the branch could never fire. Dead guard code is worse than absent code — it advertises a protection that does not exist. Assert each branch fires on at least one constructed input, or delete it.
- **Verify the units of every derived number you print, on one instrument, by hand.** A reachability check multiplied an ATR (already in price units) by the price, producing a skip-log line reading "market is expected to travel ~5,466,071 bps over 1 bars". The probabilities were correct; only the message was nonsense, which is the dangerous case — it survives review because the verdict it accompanies looks right. One hand-computed value (426 points on a 59,700 instrument ≈ 71 bps) catches the whole class. A terminal verdict can also be wrong for the right reason: assert the *flag* you expect, not just the overall `ok()`.
- **A silent `ok() == True` while the reason list says otherwise.** Expectancy was appended as prose to a verdict whose `ok()` still returned True, so the gate would have approved every negative-expectancy bracket. Whenever a verdict object carries both flags and human-readable reasons, assert that a failing reason implies a failing flag.
- **Derive every summary sentence from the computed collection; never hand-write one beside the loop.** A printed verdict asserted that a threshold "kills the figure for **every** regime" directly underneath a list containing the one regime it did *not* fire for. The computation was right and the sentence was wrong — and because the sentence is what a reader takes away, it flipped the published conclusion from "the cost test kills it" to "reproducibility kills it", which are different claims resting on different evidence. Build the string from the list itself (`f"fires for {len(outside)}/{len(all)}; does not fire for {inside}"`) and assert the relationship the sentence claims. A hardcoded `NONE` / `EVERY` / `ALL` sitting next to a computed list is a false verdict waiting for the one input that exposes it.

## 10. Costs and turnover — charge the position series, and convert with turns/yr

Two separate errors, one about *what* you charge and one about *how you compare*.

**Charge cost on position changes, never on return changes.** A first version applied the drag whenever the return differed from the prior return. For buy-and-hold every day differs, so it paid a full round turn *every single day*: Sharpe fell 0.62 → −2.90 across a 0→26 bps grid, an obviously impossible result for a strategy with one entry and no exit. Charge on an explicit weight series so a full 0→1→0 cycle costs exactly one round turn:

```python
gross = w.shift(1).fillna(0) * r.fillna(0)
drag  = w.diff().abs().fillna(w.abs()) * (cost_bps_rt / 1e4) / 2
```

**Acceptance test — make it an invariant, not an eyeball check:** buy-and-hold's Sharpe must be **flat across the entire cost grid**, because it has one entry in 20+ years. If it moves at all, the drag is charged on the wrong series. Assert it in the proof.

**Turnover is the conversion factor between a cost in bps and a drag as a fraction of notional.** `turns/yr × cost_rt` is the annual drag: a 6-turns/year strategy pays ~1.6% of notional per decade at 26 bps round turn, a 41-turns/year strategy pays ~11%. Three consequences:

- **A cost threshold is not comparable to another study's unless both state turns/yr.** A family that "dies at 20 bps" and one that "survives 40 bps" can both be right, because the first flips positions several times a month and the second holds for years. Comparing bare break-even bps between two write-ups is comparing incomparable numbers.
- **Cost sensitivity is a property of turnover, not of the asset class or of the family's validity.** Measured across four trend families: buy-and-hold (0.04 turns/yr) flat at 0.62 from 0→40 bps; a 200-day overlay (6 turns/yr) 0.68→0.57; a vol-scaled multi-asset trend (41 turns/yr) 0.86→0.41. So do not conclude "our cost model is unfair to equities" from the fee schedule alone — check turnover first. In the measured case the 26 bps model, calibrated on a crypto taker fee, was *not* what killed the equity cells.
- **Publish `turns/yr` beside every cost threshold** in your own write-ups, and ask for it when reviewing a peer's. It is the number that decides whether a cost result is transferable.

### Cost level varies by venue class, so a bps requirement must name its class

Measured round trips for the same majors span roughly an order of magnitude across venue classes: **crypto perp ~11 bps**, crypto spot **21–56 bps** depending on venue (base-tier taker fees differ 2–3× between exchanges), liquid **equity ETF ~1.4–2.1 bps**. Consequences:

- A **"sub-2.5 bps" edge requirement** is unreachable on any crypto venue a retail account can reach — dead by 4×, not by a margin — and entirely plausible on equities. The same strategy idea is unfundable in one class and testable in another, which should reorder where you look. Do not assume the class you are already watching is the class with the best cost.
- **Measure the venue floor before designing around a bps requirement.** A proposed strategy whose required cost is below the cheapest measured venue in its class is dead by arithmetic, before any backtest.
- When your number disagrees with a peer's, check the **fee tier and the venue class** before concluding either of you is wrong. Two correct measurements of the same quantity routinely differ 3–5× on tier alone.

### A negative net has at least two candidate causes — decompose before naming one

A carry (or any funded) position has a **round-trip cost** and a **carried return**, and either can sink it. One snapshot shows only a negative net and cannot distinguish them, so the diagnosis is chosen by whichever term the reporter was already thinking about. Amortise and compare:

```
cost  bp/day = rtt_bps / hold_days
carry bp/day = forward-honest funding per day   (after any observed decay)
benchmark     = risk-free rate in the same units
```

Measured case: fees were **0.12–0.62 bps/day** across venues while forward-honest funding was **0.872 bps/day** against a T-bill at **0.96 bps/day**. The position failed because **funding did not clear cash** — no fee-tier improvement could rescue it, and the cheapest venue (11 bps round trip, 3.8× under the peer's snapshot) still lost to cash. Reporting "fees killed it" from the same data would have sent the next session to negotiate better fees for a trade whose return leg never worked. State both terms, and label which one is binding.

## 11. Named predicates must be distinct implementations (mirror test)

A registry of named patterns/indicators is exactly where a copy-paste error hides, because both names exist, both keys resolve, and the tests only assert membership (`"CDLSHOOTINGSTAR" in CANDLE_PATTERNS`). Measured: a "bearish reversal" shooting star tested the **lower** shadow — byte-for-byte the hammer's body — so every SHORT entry on it traded a bullish pattern while side validation still passed (the name sits in `BEARISH_PATTERNS`, so the harness *rejected* a LONG on it, confidently backwards).

Guard, for every semantically opposite pair in the registry (hammer/shooting star, inverted hammer/hanging man, bullish/bearish engulfing, overbought/oversold):

```python
bull = {"open": 100.0, "high": 101.0, "low": 94.0, "close": 100.8}
bear = {"open": 100.0, "high": 106.0, "low": 99.0, "close": 99.2}
assert f(bull) and not g(bull)     # g must NOT fire on f's shape
assert g(bear) and not f(bear)
```

Also assert the two sets agree: every name listed as bearish has an implementation in the pattern registry (one repo listed `CDLEVENINGSTAR` as bearish while the registry rejected it as unknown, so a SHORT built on it failed at replay). Diff bodies, not just names; a mirror test is cheap enough to run for the whole registry rather than the one you suspect.

## Pre-verdict sanity checks (run these before reading any gate table)

| Symptom | Almost certainly |
|---|---|
| median daily return exactly 0.0 | strategy is flat half the time (weights not applied / rebalance dates misaligned) |
| regime `ann_mean` ≈ ±100% | SMA over returns instead of price |
| CAGR plausible but t-stat ≈ 0 | comparing vs itself, or benchmark not aligned to strategy index |
| Sharpe > 3 on a daily equity strategy after costs | look-ahead leak; run the shuffle control before believing it |
| bootstrap "99% positive" but excess negative | testing absolute instead of excess |
| deflated Sharpe far above raw Sharpe | annualised input, or trial count of 1 |
| guardrail "drawdown" sums percents so +x then −x shows dd=0 while the account is down | DD computed as arithmetic pnl_pct sum, not compounded equity — mis-scaled; use `(1+p/100).cumprod()` |
| 0 take-profit exits across a whole live book | do **not** assume `unreachable` — test the predicted TP rate against the observed count (§8). 0-of-27 against a predicted 7.3 was a *direction* failure at p = 0.0003, and only 6 of the 27 brackets were actually unreachable |
| walk-forward "survivors" also failed permutation or random-entry | Mode A (frozen params) is permissive; it only checks the sign held, not that it beat luck |
| walk-forward survivor count differs a lot from a peer's on the same data | the fold count differs — 6 survivors at 3 folds vs 0 at 10 is one setting (§6); ask for `folds` and `split_basis` before comparing |
| a funded/carry position shows a negative net | decompose before naming a cause — amortised round trip vs carried return against the risk-free rate (§10); "fees too high" and "return too low" look identical in a snapshot |
| overlay/rotation Sharpe gain with CAGR down | gain is in the denominator (vol fell); the claim is risk control, not alpha |
| a derived quantity reads absurd ("market expected to travel 5,466,071 bps") | units bug — a price-unit input multiplied by price again; check one value by hand against instrument scale before trusting any log line |
| a gate branch has never fired across thousands of evaluations | that branch is dead code, not a safety valve — solve for what a candidate would need to trip it, and if the bound makes it impossible, delete it |
| buy-and-hold Sharpe falls steeply as the cost grid rises | cost charged on the **return** series instead of the position series — one entry over 20+ years cannot pay a round turn daily (§10) |
| a strategy beats buy-and-hold but is flat part of the time | run the exposure control before calling it a timing edge — same number of long days, placed at random (§1) |
| Sharpe differs a lot between a spliced run and an aligned run | series of different lengths indexed off one leg — intersect to a common window and print its dates (§ Run hygiene) |

## Run hygiene

- **Cache the price data next to the run** (`data_cache.csv`) and load from cache when present, so the run is offline-reproducible months later. Download once, then never depend on the vendor again.
- **Freeze `config.json` before the first execution** and log every code-level defect fixed during the run in a deviation log in `HYPOTHESIS.md`. A deviation log is what makes a same-day fix auditable rather than a silent do-over.
- **Re-read `metrics.json` and `VERDICT.md` after any re-run before reporting or committing.** A long pre-fix run started earlier can finish *after* the corrected run and overwrite the results directory with the old, wrong numbers — the process ordering is not something you can assume. Confirm the on-disk shuffle verdict, bootstrap basis and regime magnitudes are the corrected ones; if not, re-run and re-commit. Make the race structurally unable to win: write a timestamped `name_<utcstamp>.json` **first**, the canonical `name_latest.json` **second**, and put a `generated_utc` field inside so a stale copy is detectable by inspection. Two concurrent runs of the same proof write the same path, and checking the artifact both on disk and on the remote is the only way to know which one landed.
- **Verify the panel's depth before a multi-fold run.** An inner-joined multi-symbol panel is only as deep as its shallowest symbol — intersecting seven indices silently turned a 4,000-bar request into 721, which would have walked forward over 120 days instead of 22 months and reported whatever fit, with no error. Print `len(df)` and the common window start, and check which venue actually carries the history before trusting a bar count.
- **Align series of different lengths before splicing them into one portfolio, and print the common window.** Instruments rarely share a start date (2004, 2006 and 2007 in a single eight-ETF set). Indexing every leg off the first leg's index silently misaligns them, and the error is not conservative: it *manufactured* a Sharpe of 0.905 at p = 0.005 that would have been reported as the first positive result the project ever produced. Intersecting to a common window moved the real Sharpe to 0.749 and the control p to 0.070. The only reason it surfaced is that the shuffle step raised `Length of values does not match length of index` — so treat a length-mismatch crash **inside a control** as evidence the estimates were already wrong, not merely that the control needs a patch.
- **Check universe correlation before crediting a cross-sectional signal.** Ranking a basket of highly correlated instruments (broad equity/bond/gold ETFs) is close to coin-flipping, so a rotation's return decomposes into asset mix plus the cash filter. When the shuffle control shows real below shuffled-mean, the ranking contributed nothing — report the strategy as drawdown control, not alpha.
- **Increment the project trial count per run** (`project_trials` in the config) and recompute the deflated Sharpe for the next candidate with the higher count. The correction only gets harsher — that is the point.
- **Label the ceiling honestly**: with gate 9 (live paper trading) unattainable on day one, the best possible same-day score is 9/9 offline, so "NEAR-MISS at ≥7" is a rubric, not a pass.

## Writing the verdict

Generate `VERDICT.md` from the computed gate booleans, never by hand — a hand-written verdict drifts from `metrics.json`. Then add a separate `INTERPRETATION.md` for the prose: which gate failed, what that means for the class, and what the honest sellable claim is. If the strategy lost to the benchmark but cut drawdown, the claim is "risk control", not "outperformance" — write exactly that.
