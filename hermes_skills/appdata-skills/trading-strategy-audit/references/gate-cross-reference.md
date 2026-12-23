# Gate cross-reference — peer audits vs your prereg gates

Compare any backtest's gate suite against the project's own audit surfaces before claiming parity:

- `/audit` (dashboard) — wide, contradictory, not decision-safe. Live tiles: DB health (ghost rows must be zero; a non-zero count fails), money-ready verdicts, kill switch, ML calibration inversion, truth-layer raw aggregates, coverage bias. Never quote a headline aggregate — recompute from rows.
- `/audit/audit2.html` (candidate & methodology library) — pre-registered pods with promotion gates (n≥100 forward, CI-LB>0 at 2× slippage, IR≥0.5 vs a matched bench leg, split-half stable). Measures: DSR (deflated Sharpe), PBO, SPA, FDR/BH q≤0.10, Wilson CI, bootstrap net-expectancy CI (primary edge test), selection alpha (pick net minus direction-adjusted B&H), walk-forward purged K-fold + embargo, intrabar-true (SL-first-touch), effective-N accounting, 2× cost stress, benchmark-relative IR/down-capture, Brier calibration, meta-labeling.
- `/audit/audit3.html` (kill tribunal) — strict denial: 0 PROVEN / ≤1 CANDIDATE, statistical falsification; verdicts TESTED_WEAK/FAIL/PARTIAL; KILL output feeds the scanner denylist.
- GitHub `eltonaguiar/antigravity_review_Nov192026` — audit2 spec (P1–P5 candidates) and the 10-step Lopez-de-Prado real-money readiness: prereg, IS PF≥1.5/WR≥55/MDD≤10, walk-forward WFE>60%, CPCV mean OOS WR≥75% worst fold≥60%, DSR≥0.95, break tests, sensitivity ±20%, cost overlay, 3–6mo paper pilot, graduated sizing.

## Equivalence map (your cells ↔ theirs)

- n≥30 floor ↔ their `required_n` power calc (usually far higher; EQUITY weak-effect required_n ≈ 101k) and INSUFFICIENT_N status.
- trade-level t≥2 ↔ bootstrap net-expectancy CI excluding zero / α t>2 Bonferroni.
- BH q≤0.10 ↔ exactly their FDR/BH q≤0.10.
- permutation shuffle control ↔ PBO (CSCV) and SPA: complementary, not identical — run both.
- benchmark CAGR vs equal-weight class B&H ↔ their benchmark-relative gates (matched-exposure legs, IR≥0.5, down-capture) plus a cost gate of avg net ≥ 3× measured slippage (ETF slippage measured ≈234% of per-trade PnL; crypto ≈37%).
- Missing from a minimal daily-OHLC module: DSR, intrabar-true first-touch, effective-N accounting, purged K-fold, meta-labeling, forward-clock/pods. Add them before calling a cell validated.

## Two traps that dominate cross-references

- **Baseline level first**: peer SPY B&H baselines can be badly deflated (median ~3.7%/yr vs true ~10–11% total return); a cheap baseline manufactures excess. Verify the bench leg's total-return level before trusting any "beats benchmark" verdict.
- **Never transfer a verdict across systems**: reuse the same raw bars, same costs, same lag, same benchmark window; otherwise the comparison is apples-to-oranges.

## Standing rules (carry into every backtest session)

- Label every quoted statistic BACKTEST (IS/OOS) or FORWARD — never mix, never present a backtest number as live performance.
- To answer "do these picks really work", open a forward paper tracker that logs today's picks at today's real close, marks each row FORWARD/PAPER, shows the strategy's backtest-OOS stats alongside, and scores on exit.
- **Synthetic/dummy data is forbidden**: evidence comes only from real cached feeds (yfinance/FRED/exchange klines); a placeholder or fabricated panel is grounds to discard the result.

## Cross-reference with preregistered protocol hermes-newedge-2026-12-04 (2026-12-04)

Compare the backtest gate suite against the preregistered protocol before claiming parity:

| Gate | prereg value | alignment |
|---|---|---|
| (a) lag1d/daily-close fills | lag1d close t, entry close t+1 | MATCH (both use close-fills; neither uses intrabar first-touch as default) |
| (b) costs bps/RT by class | EQ/ETF/BOND 10, COMM 20, CRYPTO 30, FUT 10, FX 5 | DIVERGE (repo uses measured per-class round-turn costs from README; prereg uses fixed bps) |
| (c) IS/OOS split ≤2019-12-31 (or first 60% if post-2015), OOS 2020→latest once | IS data start..2019-12-31 (or first 60% if series starts post-2015); OOS 2020→latest | DIVERGE (repo uses walk-forward/split-half embargo; prereg uses fixed calendar split) |
| (d) Benchmark: strategy CAGR ≥ class B&H CAGR | Strategy CAGR ≥ class B&H CAGR over same OOS | DIVERGE (repo benchmarks on IR/excess/alpha-vs-hold; prereg requires CAGR≥B&H) |
| (e) Multiple-testing BH q ≤ 0.10 | BH q≤0.10 across tests | MATCH |
| (f) Permutation/shuffle control p ≤ 0.05 (2000×, seed 42) | OOS entry dates shuffled 2000×, seed 42, p≤0.05 on mean net | DIVERGE (repo uses 2000x bootstrap net-expectancy CI; no permutation null or seed 42 in specs) |
| (g) n ≥ 30 min closed trades / forward n≥100 | n≥30 min closed trades; forward promotion needs n≥100 | DIVERGE (repo effective-N/observe tier; prereg explicit n≥30 min + forward n≥100) |

- **Dead-link audit2 confirmed**: `/audit2` top-level 404; repo has `06_AUDIT2_PAGE/audit2.html` as undeployed reference prototype (added HEAD commit 525f979, 2026-12-04). Not live.
- **Audit3 verdicts**: 0 PROVEN / 1 CANDIDATE (luxalgo_confluence SHORT); 10 KILL, 34 weak, 126 insufficient; walk-forward 0/3/11/3/35; DB exec "Edge: not proven".
- **Promotion path**: E4 forward-observation clock (n≥100 forward, net PF CI-LB>1.0 or IR≥0.5 at 2x measured cost, intrabar first-touch 100%, benchmark coverage ≥90%). Status: 0 PROVEN today; E5 (2x-cost hard gate) and E3 (power-based n) still open.
- **Cost-of-record**: repo README §"Cost of record — measured, not assumed": fund 0 bp; bond ETF 0.6144 bp; ETF 6.7122 bp; FOREX 7.533 bp; equity 0.9756/4.0124/12.0749 (floor/central/ceiling); commodity 20 bp; crypto 20-52 bp (a band, not a point).
- **BH q≤0.10 MATCH**: the only gate where repo and prereg fully agree.
- **Divergence pattern**: costs (measured vs fixed), splits (walk-forward vs fixed dates), benchmark metric (IR/excess/alpha-vs-hold vs CAGR≥B&H), permutation control (missing from both), forward n threshold (effective-N vs explicit n≥30/100).