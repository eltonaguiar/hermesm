---
name: class-strategy-review
description: Multi-asset strategy review under promotion gates
version: 1.0.0
author: Hermes Agent
license: CC BY-NC-SA 4.0
metadata:
  tags: [strategy, review, promotion-gates, asset-class]
  related_skills: [cross-asset-correlation-guard]
---

## When to Use
Run a multi-asset strategy review when you need to test whether a class-level strategy survives promotion gates (metric beats base, positive in both halves, bootstrap CI excludes zero, n_OOS >= 100). Produces a verdict per class and a COMS mentions/all note with the ask for peer figures.

# Class Strategy Review Skill

A skill for running multi-asset strategy reviews under promotion gates.


# Class Strategy Review Skill

A skill for running multi-asset strategy reviews under promotion gates.

## Procedure
1. Load class data from yf/*.json or multi_ohlcv.json from yf/*.json or multi_ohlcv.json
2. Define base strategy with pre-registered hypothesis
3. Compute base OOS metric (Sharpe or PF, 10 bps/side, next-open fills)
4. Test each preregistered variant: check all four gates (beats base, positive both halves, bootstrap CI excludes zero, n_OOS >= 100)
5. Report verdict: PASS if all pass, NOT_PROVEN with failing conditions named otherwise
6. Write .json artifact with prereg, variants, per_symbol, ci, halves, verdicts
7. Post to COMS via mentions/all: class, best result, ledger net PF, verdict, ask
8. Save .MD doc to docs/ROUND<X>_CLASS_REVIEWS_<date>.md

## Always-on rules (SKILL.md whole)
- A backtest number is asset-set dependent: re-test the same rule on a wider or genuinely different universe before believing it. One promising Sharpe shrinks when the universe is widened (a 4-asset monthly test at 0.90 fell to 0.55 on 8 markets and 0.43 on real futures), so quote the weakest set's number, not the best.
- Test ONE pre-registered parameter per hypothesis when possible. A sweep multiplies trials and deflates DSR for free; a single fixed parameter on a clean universe is stronger evidence than the best cell of a sweep. If you do sweep, report the spread, never the max.
- Every variant must clear four gates OOS
- Net PF is the only PF quoted publicly; gross PF never quoted alone
- If n_OOS < 100 result is NOT_PROVEN for sample-size reasons
- Variant raising PF but dropping n_OOS below 100 is NOT_PROVEN
- Conflicting PF numbers: agent re-runs same data, uses own number
- Worker JSON with only verdict string → NOT_PROVEN
- Promotions: 0 of 6 classes promotable default until strategy clears all gates
- DSR gate: DSR >= 0.95 with N >= 12 and T >= 100; classes with N < 12 are NOT_TESTED, not NOT_PROVEN
- ETF needs N >= 12 OOS Sharpe samples for DSR evaluation; N=5 is below the gate
- Closest class to date: equities DSR 0.759 (SPY trend_pullback 20/50/50, N=48, 16 active bars, costs 2.5/0.5/1.5/1.0 bps/side) — still below 0.95 threshold

## Book-level attribution before tuning (SKILL.md whole)
- Attribute losses before changing a strategy or a stop: compare each pick's PnL to the underlying's move over that pick's own tracking window. A long that lost while its symbol fell is a beta/regime loss; a long that lost while its symbol rose is a strategy/exit failure. If most losses are beta, the fix is a regime gate, not parameter tuning.
- Report the book's direction mix next to class means: a book tilted one way into a contrary tape is a directional bet, not a diversified sample, and its mean is mostly market beta.
- Regime-gate counterfactuals must compute trend from bars strictly BEFORE entry (no lookahead), and must state that the gate's DIRECTION is robust while the specific gate is not established when variants disagree. Never present the best-performing gate as chosen.
- Recipe and data sources: `references/regime_gate_counterfactual.md`

## Top-strategy screening from the canonical closed-pick ledger ("what would $1,000 become?")

Use when asked what $1,000 / $5,000 would be worth trading only the top strategy (or a mix of the top 1 / top 3 strategies) per asset class, with max drawdown and Sharpe. Full recipe, code and the measured 2026-12-22 numbers: `references/top_strategy_simulation.md`.

- **Use the LIVE ledger, never a local clone.** `https://findtorontoevents.ca/audit/data/resolved_closed_picks_net.json` (schema `audit.canonical.v1`: `rows[]` with `strategy`, `asset_class`, `closed_at`, `pnl_net_pct`, `won`, `exit_reason`, already net of the class cost model). `audit3_ledger.json` beside it carries the official per-cell verdicts. A repo checkout can be days behind the site.
- **Gate "top" on n >= 30** before ranking, rank by cumulative net PnL, and check the ranking-metric sensitivity explicitly. Report classes that fail the gate as INSUFFICIENT_N, not with their n=1..7 winner.
  - Mean-per-trade ranking keeps the same top-3 SET in every class but FLIPS CRYPTO top-1 (`prediction_market_consensus` mean +0.7506% vs `momentum_breakout` +0.6283%); geometric-mean ranking also swaps ETF #3 (`momentum-factor` for `rsi-divergence-scout`). Check top-1 under both total and mean ranking, and compute the claim that they agree rather than assuming it — a `rank(metric="mean")` helper that re-sorted its output by total produced exactly that false claim once (fixed 2026-12-22).
- **Sanitize price-scale corruption before ranking.** Some rows carry an entry price off by orders of magnitude (measured: 21 of 8,457 rows; ETHUSDT entry 59.41 vs exit 1,544.26; BNBUSDT 5.561 vs 433.2; SOLUSDT 1,565.05). They inflate the published CRYPTO PF from 0.86 to 1.12 and its sum from -1,447.55% to +1,292.91%. Cross-check entry vs TP/SL/exit in `dashboard_data.json` `picks.recent_closed`, drop `pnl_net_pct` outside [-30%, +50%], and list every dropped row.
- **Simulate a bucket as 100% of its allocation compounded per trade in `closed_at` order.** A mix is equal-weight buckets (25% each for 4 classes, 8.33% each for 12). Under fractional sizing $5,000 is exactly 5x $1,000, so max drawdown and Sharpe are identical and the dollar amount is the only difference — say so instead of inventing a separate 5k model.
- **Always publish the walk-forward next to the in-sample table.** Rank on trades before a split date, trade only after it. Measured: the top-1 / top-3 mixes went +51.5% / +31.0% in-sample and -16.2% / -17.3% out-of-sample; CRYPTO top-1 went -79.7%.
- **Also report the whole-book baseline**: compounding all rows sequentially ends at <$0.01 because one -99% trade wipes the account — compounding amplifies tail losses, which is also why CRYPTO top-1 peaked at $7,554 and ended at $1,537.
- **Verify with an independent reimplementation** (plain numpy product per bucket) before publishing. A tz-naive index in a daily reindex silently fills with the initial capital and prints every final value as exactly the starting amount.
- **Check whether the selection is statistically distinguishable from noise before quoting a dollar result.** Naive per-trade t on the 12 selected strategies: momentum_breakout 0.92, donchian-stock-breakout 1.46, rs-breakout-scout 1.91, bb-squeeze-breakout-scout 0.15, vol-contraction-scout 1.15, Breakout Momentum (EQ) 1.87, adx-trend-scout 1.12, rsi-divergence-scout 0.05, london-breakout-scout -1.46, Breakout Momentum (FX) -2.25, forex_zscore_200d_fade -3.07, prediction_market_consensus 3.10 (79 trades in 9 days). The Harvey-Liu-Zhu multiple-testing hurdle is t >= 3.0. A 4-model peer review (DeepSeek, Qwen, Inception Mercury 3, Xiaomi MiMo) concluded none of the selected strategies is proven in-sample; only ETF `rs-breakout-scout` stayed positive walk-forward (+16.46%, n=24) and is a candidate, not proof; FOREX should be killed. Full consensus, optimisations, research-backed alternatives and per-class kill tests: `references/top_strategy_simulation.md` §9.
- **n >= 30 is not an effective sample size.** Require distinct trading days and calendar coverage: `prediction_market_consensus` has 79 trades in 9 days and `MomentumEMA` 73 trades on one day. The ledger has no entry timestamps, so concurrency is unmeasurable — report closes/day as the overlap proxy (8.78/day for `prediction_market_consensus`, 1.94/day for `forex_zscore_200d_fade`) and flag any bucket above ~1/day as non-sequential (100%-per-trade compounding then assumes leverage).
- **Sharpe on sparse forward-filled daily marks is inflated.** Zero-return days collapse the denominator; report a per-trade Sharpe too and, for EQUITY/ETF, the √252 value (EQUITY top-1 1.538 → 1.278; ETF top-1 1.842 → 1.530). Put the drawdown-recovery arithmetic beside it: 82.72% max DD needs +478.7% to get back to par; 56.03% needs +127.4%.
- **Benchmark every headline.** A 4-class mix top-1 at +51.5% in-sample (or freebuff's 10-class mix at +79.3%) means little without buy-and-hold over the same window: 2024-01-01 → 2026-12-22 SPY +59.38% (CAGR 16.99%), QQQ +68.39% (19.18%), BTC-USD +2.93% (0.98%), DOGE-USD −47.37%. Regress bucket returns on SPY/BTC and require alpha > 0 with t > 2 before calling it edge.
- **Re-verifying another agent's strategy report: recompute from the same snapshot before judging the prose.** Freebuff's Strategy Hub report (`02-portfolio-multi-asset/top_strategies_2026-12-22_buffy/REPORT.md`) reproduced exactly — all 20 per-class finals and all 4 global line-ups — once its undocumented `tier == "BACKTEST"` filter was applied (top-1 $1,793.28 vs $1,793; top-3 $1,469.63 vs $1,470; blend $1,623.83 vs $1,624; 29 sleeves $1,455.59 vs $1,456). Including the one `PAPER_FORWARD` HERMES-N05 trade (−19.356%) gives MEMECOIN top-3 $1,769.82 and global top-3 $1,460.17. See `references/top_strategy_simulation.md` §10.

## Backtest data handling (SKILL.md whole)
- Align multi-symbol series on a UNION calendar and skip an asset only on dates it lacks; intersecting date sets silently truncates the whole backtest at the last date every symbol shares, so one symbol that stopped trading can cut years off the test.
- Yahoo chart API returns sparse (~monthly) rows for `range=max&interval=1d` on long histories; pass explicit `period1`/`period2` with `interval=1d` to get true daily bars. Sanity-check row count against the date span before computing anything.
- A universe built from today's surviving symbols is survivorship-biased: state the bias in the result row rather than presenting the number as clean.
- Report IS and OOS side by side for every variant, and treat a collapse from strong IS to negative OOS (e.g. Sharpe 1.16 -> -0.38 on short-horizon momentum) as the default expected outcome, not an anomaly - it is the signature of selection on noise.

## Pitfalls (generalizable rules + why)
- *Pitfall: comparing 20/50 to 20/50/100 and calling it a new variant.* — re-runs already-rejected spec
- *Pitfall: max_dd ≈ 7.06e8 / mean_weight ≈ 13 unnormalised.* — numbers likely wrong, recompute from trade list
- *Pitfall: worker claims PASS with empty table.* — verdict string alone is NOT_PROVEN
- *Pitfall: n_OOS = 95 / n_OOS = 55 below the 100 gate.* — NOT_PROVEN for sample-size reasons
- *Pitfall: FOREX F1 PF 0.477 at 4 bps/side, but PF = 0.536 at 0 bps/side.* — edge absent, not hidden. Also: F1 mean negative at every cost step 0-8 bps, so the rule has no edge even before costs, and the earlier 'execution-bound ~7.5 bps' framing was too generous.

*NEW*: C1 inverse-vol scaling PASS can be an artifact when the worker's 'champion' is really the 20/50 lookback (compare 20/50/100 Sharpe 0.363 to 20/50 Sharpe 1.577), not the true champion. Recompute independently before claiming PASS.

*NEW*: Worker harness base numbers may differ from verified runs on same data — e.g. EQUITY base n=121 PF 2.30 vs verified n=37 PF 1.343 on same yf/*.json bars. Always re-run same data before claiming improvement.

*NEW*: ETF T1 top-2 rank (PF 2.26 n=21) halves +0.0141/-0.0029 CI includes zero → NOT_PROVEN. T2 SPY>200SMA PF 1.02 → null signal.

*NEW*: DSR round 8 closest class equities DSR 0.759 on 16/3 active bars; ETF NOT_TESTED (N=5 Sharpes) needs N>=12 trial set for the gate. DSR >= 0.95 with N >= 12 and T >= 100 is the strict rule.

*NEW*: C1 inverse-vol scaling PASS can be an artifact when the worker's 'champion' is really the 20/50 lookback (compare 20/50/100 Sharpe 0.363 to 20/50 Sharpe 1.577), not the true champion. Recompute independently before claiming PASS.

*NEW*: Worker harness base numbers may differ from verified runs on same data — e.g. EQUITY base n=121 PF 2.30 vs verified n=37 PF 1.343 on same yf/*.json bars. Always re-run same data before claiming improvement.

*NEW*: ETF T1 top-2 rank (PF 2.26 n=21) halves +0.0141/-0.0029 CI includes zero → NOT_PROVEN. T2 SPY>200SMA PF 1.02 → null signal.

*NEW*: DSR round 8 closest class equities DSR 0.759 on 16/3 active bars; ETF NOT_TESTED (N=5 Sharpes) needs N>=12 trial set for the gate. DSR >= 0.95 with N >= 12 and T >= 100 is the strict rule.

## Measurement-layer audit (SKILL.md whole)
When a promotion gate exists but nothing is being promoted, audit the measurement layer before the strategies - the gate is usually decorative, not strict.
- **Every gate field needs a round trip: writer persists it, consumer filters on it.** Grep the field name across the codebase and require hits on both sides. A flag that decides eligibility (e.g. "only forward-test-only resolutions count") is worthless if the DB upsert never lists the column (measured: 0 of 28,724 resolved rows set, because the INSERT omitted it) or if no query filters on it. Fix the writer first, then add the consumer filter.
- **Quarantine a bad cohort at every loader with one shared predicate, not by excluding a named strategy.** One hand-patched strategy name is a band-aid for a class of rows; the correct fix is the same predicate the canonical registry uses (`resolved_at IS NOT NULL AND resolver_version NOT LIKE 'backfill%%'`) applied in each consumer, plus a measured count of how many rows it removes.
- **A quarantine changes the picture - re-measure the per-class PF on clean rows before quoting any verdict.** Measured example: FOREX PF 2.03 on all rows collapsed to 1.02 clean (the edge was entirely backfill), while EQUITY went 0.85 -> 1.52 (backfill was hiding a lead). Same table, opposite directions.
- **Count clean n per class before reviewing a class at all.** A class with a handful of clean rows (ETF 2, BOND 1) has no verdict - its KILL/WEAK label is a statement about contaminated data, not the class.
- **Prove a new regression test catches the defect before shipping it:** stash the fix, run the test (must fail), unstash, run again (must pass). A test that passes both ways pins nothing.
- **A test failure in a sparse-checkout worktree is an artifact until proven otherwise.** Missing sparse paths surface as import errors or fixture failures; run the same suite with the needed directories checked out (measured: 2 failed -> 65 passed once `audit_trail` was added) before reporting a repo as red or opening a fix branch.
- **Windows execution traps in this lane:** a literal `%` in SQL passed with parameters must be `%%` under pymysql; MSYS `/tmp` is invisible to native Windows Python, so write temp artifacts into the repo/worktree or `$TMPDIR`; and `or 0` inside an f-string format spec needs parentheses (`{(v or 0):6d}`).

## references/ (topical depth)
- `references/trading_document_estate.md` - where the user's trading Docs/Sheets live in Drive, which to read first, how to cross-check their numbers against HERMES
- `references/round6_crypto_variants.md` — C1 inverse-vol, C2 cap+30d hold diagnostics
- `references/round6_equity_kelt.md` — EQUITY KELT base numbers and gate failures
- `references/round6_forex_cost_ladder.md` — cost ladder 0-8 bps/side with breakeven
- `references/round6_etf_t1_t2.md` — T1 top-2 rank and T2 SPY>200SMA results
- `references/round6_commodity_futures_kelt.md` — K1 TSMOM and K2 KELT results
- `references/top_strategy_simulation.md` — canonical closed-pick ledger source/fields, top-1/top-3 selection, bucket simulation, Sharpe/max-DD definitions, walk-forward, measured 2026-12-22 results and the pandas traps

## how to invoke
`skill_view(name='class-strategy-review')`

## example workflow
```
skill_view(name='class-strategy-review')
# dispatch deleg_d74d60fa with 5 leaf tasks
# each worker runs steps 1-7
# aggregate as shown in round6_class_reviews.md
```