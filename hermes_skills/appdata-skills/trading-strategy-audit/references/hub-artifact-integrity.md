# Hub artifact integrity

Rules for auditing a *published* strategy hub — a JSON/HTML board of rows carrying evidence — instead of re-running backtests. Every check here runs against the artifact alone, so it works even when you cannot regenerate it.

## 1. Evidence-conditional gates pass vacuously when the evidence is zeroed

A gate written as `if len(trades) < MIN: continue` records **no failure** for the row that lost its trades; `if n < 10: return None` reports nothing degenerate about a row with no trades. So zeroing a row's evidence disables every property check at once, and the row lands in the cheapest possible state (`BLOCKED_ON_DATA`, `pending`) instead of an error.

- **Audit:** for each gate, ask what it does at `n == 0`. "Silently continues" means it cannot detect the failure mode it exists for.
- **Fix shape:** compare against a baseline — the previous commit's artifact — and fail when a row's trade count *falls*, before any property check runs. Property checks are necessary and insufficient; **existence checks come first**.
- **Corollary — status monotonicity:** a terminal status (retired/eliminated-by-operator) must not be downgraded to a pending state by a regeneration. That loss is unrecoverable, because the evidence justifying the terminal status is the same evidence the regen just zeroed.
- The cheapest diagnostic for a whole board: count rows per status before and after a regen. A step from `ELIMINATED` to `BLOCKED_ON_DATA` is data loss, not a status change.

## 2. Deflated Sharpe: the dispersion term is the decision, not the trial count

Two implementations can share an **identical formula** and still disagree 70x on the verdict, because `V` differs:

- `V = 1/n` (per-row sampling variance) is the **lenient** basis: it shrinks as `n` grows, so it rewards sample size twice.
- `V` = cross-sectional variance of the estimated Sharpe ratios **across the trials** is the literature's basis.

`sr0 = bracket(N) * sqrt(V)`, so switching bases multiplies the hurdle by `sqrt(V_new * n)` — which **grows with n** (about 2x at n=150, 4.6x at n=765, 9.7x at n=3400). The rows with the most trades lose the most.

- Never accept a bare DSR. It needs `V`, `n` and the implementation id beside it, or it is unfalsifiable.
- When a board claims a sensitivity study, check **which dimension it varies**. Sweeping the trial count `N` moves DSR by thousandths; swapping `V` moves it by a factor. Sensitising the dimension that does not matter is worse than no sensitivity, because it looks rigorous.
- Demand the cross-basis pair (`dsr_at_v`) beside the trial sweep (`dsr_at_n`).
- A high DSR under `1/n` is not evidence of edge until the cross-sectional basis agrees.

## 3. Benchmark deflation: implied growth is the fingerprint

For every row whose benchmark is annualised over its own window, compute implied total growth `(1 + bench_pct/100) ** years`.

- A **single series stretched across windows it does not cover** yields near-constant implied growth (a tight cluster around the series' actual total return, plus a median that matches it). A genuine per-window benchmark varies.
- **Gate:** reject the publish when the spread of implied growth across rows is near zero. One assertion catches this entire class.
- **Second, independent defect — asset mismatch.** Read the *label*, not only the number: `"TLT buy-and-hold unavailable - SPY used"` means a bond rule is being judged against equities. Count rows per asset class where intended ≠ used, and refuse to emit beats/lags verdicts for them. Restoring the missing panel fixes the window mismatch but leaves the wrong-asset comparison intact.
- A verdict computed against a substitute benchmark should not be published at all; if the label says "unavailable", the verdict is not a verdict.

## 4. Overlap-adjusted t and `n_eff`

Serial entries into the same idea are not independent observations.

- Where a row publishes `t`, check whether a clustered / overlap-adjusted t also exists and which one the ladder actually reads. If it declares its basis in a `t_source` string, hold the published `t` to *that* basis.
- `n_eff` can be 1/3 to 1/14 of `n`. The published `n` then overstates the sample by that factor, and a reader comparing two rows by `n` is comparing the wrong quantity.
- Quote `t_iid` only as an unranked diagnostic. If both `t` and `t_iid` are published, a consumer will print the larger one — label the basis or drop the alias.

## 5. One row, two numbers, no label

The recurring defect class: a page and the hub it cites disagree on the same quantity, or one row carries two fields for it.

- **Before calling either side stale**, check whether they differ on a **basis** (raw vs overlap-adjusted t, trial count, `V` choice, win-rate unit) rather than on a bug. Two implementations of one formula with different `V` are not a contradiction — they are two published conventions, and the defect is that nobody labelled them.
- **Check units across rows.** The same field name can hold a percentage on some rows and a fraction on others (67.5 vs 0.368). A consumer formatting it as a percent is then wrong by 100x on the majority; the fix is to publish one canonical field and label or drop the alias.
- **If the rule is "alias must equal canonical", state the tolerance.** Three-decimal rounding means an exact-equality test silently drops most aliases instead of applying a rule.

## 6. Count the gates that can actually fail

Read the orchestrator and count call sites whose exit status is **used in a decision** versus **discarded**.

- A pipeline with one blocking check and a dozen `run(...)` calls whose booleans are dropped cannot fail on the dropped ones — including the steps that *write the inputs* the blocking check then validates. The gate then defends the output while the input rots.
- **Preferred shape:** refuse before writing, then re-read the shipped artifact from disk and verify it again. A gate that verifies what actually shipped is the only shape that catches writer bugs.
- Watch for `--warn-only` flags and `if: always()` commit steps: they make a red run still publish. A gate that only prints is documentation, not a gate.
- **CI triage:** hand-rolled gate scripts that print `PASS`/`FAIL` per case and `exit 1` emit **no** `FAILED tests/...` line, so pytest-summary triage reports them as "failed for no reason". Read the ~20 lines above `##[error]` before concluding anything, and prefer converting such scripts to a real test module or emitting a greppable failure line.

## 7. Verify a claim about remote state by reading the artifact, not the summary

A "done" summary that says a rule is enforced must be checked against the place the rule would live: grep main for the symbol, read the published field, or read the commit.

- A 404 sweep on every PR and issue usually means the query went to the **wrong repo**, not that they are missing — re-run with an explicit repo and compare inventories across both.
- A described behaviour with no commit, branch or PR is not done; a scratch workspace that vanished is not storage.
- Accept only a handle you can grep: a commit sha on the default branch, or an open PR number.

## 8. Watch for a reader-facing surface disagreeing with the export it cites

Render bugs are a distinct class from data bugs: the hub can be correct while the page shows zeros, or the reverse. Verify end to end by comparing **field by field against the live page** (not the diff), including signs, and then check which repo each side was built from — two repos in one pipeline drift, and a rebuild from the stale side re-breaks a page whose render was just fixed.
