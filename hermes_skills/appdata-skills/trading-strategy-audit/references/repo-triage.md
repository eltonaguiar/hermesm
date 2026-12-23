# Triaging a third-party "AI trading" repo

Run these three probes before auditing anything inside someone else's "AI trading" project. A research-terminal
README, a six-figure star count and a published arXiv paper are not evidence of a strategy; these settle what the repo
actually is, cheaply, and each result belongs in the report as a finding.

## 1. Count the tests

```python
len(list(root.rglob("test_*.py")))            # plus *.test.ts / *.spec.ts
```

Zero tests at 100k+ stars is common. CI that builds and publishes is not CI that tests behaviour, so say which one the
repo has instead of repeating "well maintained".

## 2. Grep for a backtester before believing any performance claim

```bash
grep -ril -E 'backtest|back-test|walk-forward|out-of-sample|deflated|pbo' --include='*.py' --include='*.ts' .
```

If the only hit for the performance vocabulary is `sharpe` inside a risk-statistics module, the repo answers questions
about markets — it does not test a strategy, and it has no numbers you are allowed to repeat. Same test for `Ledoit`,
`permutation`, `deflated`: present means someone thought about estimation risk; absent means marketing.

## 3. Read the platform gate in the package manifest

`npm view <pkg> version` failing with `Unsupported platform … wanted {"os":"darwin","linux"}` (`EBADPLATFORM`) means
the package is Linux/macOS only. On a Windows host it cannot install at all: plan the Linux box instead of debugging
npm a second time. Check `engines.node` at the same time — a package demanding node >=22 on a node 18 host is the same
kind of dead end. Practical split: send the *run* task to the Linux host, keep the *reading* task local.

## Mine it for the testable pieces instead of dismissing it

The compute layer is usually the only part with real content. In one 126k-star TypeScript research terminal the two
files worth keeping were:

- an allocator (`optimize.ts`): closed-form Ledoit–Wolf shrinkage, then long-only minimum-variance / maximum-Sharpe /
  risk-parity plus efficient-frontier points, weights capped and summing to 1;
- a statistics module (`risk.ts`): simple daily returns, volatility x sqrt(sessions), historical 1-day VaR and expected
  shortfall stated as positive losses, Sortino on downside deviation, Calmar, drawdown with peak/trough/recovery dates.

Port the one that matters to Python, run it on real bars, and report its number next to the repo's claim. Measured on
six liquid ETFs (SPY QQQ IWM TLT GLD EFA), daily closes 2018-01-02 to 2025-12-30, 2,009 returns, annualised by 252,
shrinkage lambda 0.0112:

| allocator | CAGR | vol | Sharpe |
|---|---|---|---|
| risk parity | 9.78% | 11.22% | 0.87 |
| equal weight | 11.66% | 13.96% | 0.84 |

The optimiser was correct and stable and bought +0.03 Sharpe for −1.9 points of CAGR. That is a risk-management tool,
not an edge — report it that way and do not promote it to a strategy.

## Two data-integrity guards worth stealing from that class of code

- **Split artifact.** A one-day fall past −45% in adjusted closes is more likely an unadjusted split than a return.
  Flag and exclude it instead of letting it become a −45% "downside day" in every statistic.
- **Null with the reason.** When a statistic has fewer observations than its floor (volatility 20, VaR 100, expected
  shortfall 250, beta 60), return null plus the reason rather than a number. A Sharpe on 8 returns is not a small
  Sharpe, it is not a Sharpe.

## A capped solver matters

A naive `SLSQP` min-variance run started from equal weights returned the equal-weight point unchanged — a
non-convergence that reads exactly like a result. Cap the weights, use a solver that reports success, and sanity-check
that the answer is not your starting vector.
