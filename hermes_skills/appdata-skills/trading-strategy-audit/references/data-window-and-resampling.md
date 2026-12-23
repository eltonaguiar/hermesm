# Data window, point-in-time universe, and resampling

Depth for the two questions that decide whether a backtest number means anything: *when does the data start* and
*is the significance real*. Both have produced claim-ending findings; both are cheap to check and easy to forget.

## 1. Ask when the data starts, before believing any window

A backtest's "window" is usually just where the price panel begins. If the panel starts later than the instrument's
history, the test silently excludes every earlier crash — and those are often the regimes where the rule fails.

- Print `first_date`/`last_date` per symbol for the panel the monitor actually reads, and compare against the monitor's
declared window ("250 months"). A 250-month window over a panel starting 2005 is a 22-year test, not a 30-year one.
- Say **data coverage** and **first signal** separately. A rule needing a 12-month warm-up starts trading a year after
the data does; printing only one of the two invites the reader to conflate a data boundary with a test period.
- Re-fetch full history for the same universe, re-run the identical rule, and report both windows side by side. In one
audit the drawdown claim read −22.6% on the 2005+ panel and −52.1% on 1994+, i.e. the protective property vanished
outside the shorter window (worst stretch 2000-03..2002-12, including a year where the rule lost 28.4% while SPY lost
11.8%).
- Check whether two data paths in the same repo disagree about how much history exists. A ledger that carries trades
back to 1981 while the monitor's panel starts 2005 means the shallow path was used for the claim, not that deep data is
unavailable.
- Pin the vintage you measured: copy the exact input files into the repo with a sha256 manifest, and have the report
carry both the pinned window and a drift line against the live source. A number whose inputs live in a directory other
agents rewrite is not reproducible.

## 2. Point-in-time universe

- The universe **selection date** is the bias, not whether every symbol has history. Sectors and index ETFs launched in
the late 1990s are unremarkable; a universe chosen in 2026 from names known to have survived is the problem.
- Re-run on the earlier panel with the symbols that existed then. Report per-universe t-statistics rather than a single
verdict: a rule can clear on the wide panel and fail on the narrow one.
- Expect this test to withdraw claims. It is the one control that converts "in-sample survivor" into "survivor under the
conditions that existed".

## 3. Resampling: two arithmetic errors that both look confident

**Compare the bootstrap to the null, not to the observed statistic.** Compute the bootstrap distribution of the mean and
count the fraction ≤ 0 (double it for two-sided). Comparing `|b| >= |observed|` returns ≈0.5 for every strategy by
construction, which reads as "everything fails".

**Ensure the draw count can resolve the threshold.** With `B` draws the smallest attainable non-zero p is `1/B`. Against a
Bonferroni alpha of 0.05/231 = 2.16e-4, B must exceed ~4,600 or "p = 0" means "below resolution", not "significant".
Use ≥ 20,000 draws and state `1/B < alpha` in the artifact.

```python
import random, statistics as st

def block_means(xs, B=20000, L=None):
    n = len(xs); L = L or max(2, int(round(n ** 0.5)))   # preserve local autocorrelation
    out = []
    for _ in range(B):
        s = []
        while len(s) < n:
            q = random.randrange(n); s.extend(xs[(q + i) % n] for i in range(L))
        out.append(st.mean(s[:n]))
    return sorted(out)

bm = block_means(rets)
p1 = sum(1 for b in bm if b <= 0) / len(bm)      # null comparison
p2 = min(1.0, 2 * min(p1, 1 - p1))
```

## 4. Overlap correction: watch the direction

Report **both** the plain per-trade t and the non-overlap t. Overlapping trades inflate significance, so the non-overlap t
should fall. If it *rises*, the retained non-overlapping subset is unrepresentative — fewer, better trades — and the
strategy is method-dependent, not stronger. In one audit a survivor's t went 2.77 → 3.80 under non-overlap and 2.77-ish
under a block bootstrap with p≈0.009: the resample had promoted it, and only reporting both numbers exposed that.

## 5. Turning this into gates

- Every published figure carries: window (dates + months), execution convention, cost basis, and the panel's provenance
hash. A figure without its window is not a result.
- Register falsifiers as thresholds that a machine checks: an absolute drawdown veto, a relative rule, a cadence-family
robustness veto. State which window the veto is evaluated on — a 35% drawdown veto that only ever sees a panel starting
in 2005 is a veto with a blind spot exactly where it matters.
- When a control changes the answer, propagate the new state into the single machine-readable verdict file and let the
human document point at it rather than restating the numbers. Prose restating a number is the most common way a
withdrawn claim keeps circulating.
