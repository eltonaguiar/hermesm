# Strategy Implementation Verification

## When to Use

Use when auditing a strategy's claimed performance statistics against the underlying implementation to confirm numbers are bona fide.

## Verification Recipe

1. **Check for pinned ledger**: Verify that the strategy's results include a pinned ledger JSON with actual trade entries (non-empty `trades` array). A pinned ledger is one committed to the branch alongside the strategy code.

2. **Inspect result JSONs**: Examine all result JSON artifacts. If result JSONs contain empty `trades` arrays, the headline statistics (sample size, mean return, t-statistic, profit factor, Sharpe ratio) derived from those JSONs are unverified.

3. **Inspect strategy code**: Confirm that the strategy source files are tracked (committed) on the branch, not listed as untracked. Untracked source files may have never been executed with the claimed parameters.

4. **Compute from closed rows**: When statistics are reported, ensure they are computed exclusively from closed trade rows, not from all trades including open or window-end positions.

5. **Gate compliance**: Do not relax evaluation gates (sample size thresholds, t-statistic boundaries, profit factor requirements) to accommodate unverified counts. Data acquisition and forward validation are the proper unblocking paths.

## Output

- **Verification passes**: Strategy statistics are confirmed against a pinned ledger; the strategy may proceed to gate evaluation.
- **Verification fails**: Strategy statistics are unverified; mark the strategy as data-deficient and pursue data acquisition or forward validation rather than relaxing evaluation gates.

## Name vs code: restart the named rule AND re-partition the implemented one

Measured on a hub row filed as `sector_relative_strength` (SPDR sector rotation) but coded as
"long QQQ when its 63-trading-day return beats SPY's, else long SPY":

- Rebuilding the code reproduced **328 of 405 published trades exactly** (same symbol, same
  `net_pct` to 1e-4). The other **77 were all SPY**, 1993-01..1999-05, before QQQ existed: the
  pick fell back to the market and those rows are SPY buy-and-hold. They averaged **+1.3902
  %/mo** and carried the headline to t **3.76**; the rule's own trades are mean 0.8823 %, t
  **2.84** - below the 3.69 selection bar the row was credited with - and excess vs SPY
  +0.2491 %/mo at t 1.60.
- So the audit step is **partitioning**, not relabelling: for every published trade ask "could
  this rule have taken it?" (was the other instrument listed? was the signal computable?), then
  report mean/t on the rule's own subset beside the published figure. A fallback-to-market tail
  is not evidence for a relative-strength rule.
- Restarting the *named* rule for real (nine original Select Sector SPDRs, 63d ranking, 21d
  hold, top 1-3 equal weight, next-open execution, 10 bps) gave **no excess over SPY in any of
  the six pre-declared cells** (excess t -0.74 to -1.56) and none over the equal-weight sector
  basket (t -0.88 to -1.78). Publish the whole grid and the cost sweep so a negative cannot be
  read as a cherry-picked cell; a restart that kills the name is a result.
- Exclude later-inception sector funds (XLRE 2015, XLC 2018) and say why: including them
  shortens the common panel and silently changes the universe mid-sample.

## Shared registration files are merge hotspots

A concurrent seat's merge resolved a pre-registration JSON to an older draft and silently undid
**two** landed registrations at once. Green CI missed it: the failing job stopped at an earlier
unrelated step, so every later step (including the new drift gate) was `skipped`, and the Pages
build shipped the reverted file.

- Land a field-level assertion gate with the fix (`--check` reading candidate name/status,
  restated numbers, blocker states, surviving-ids list) and run it against a **fresh checkout of
  `origin/main`** after every merge, not only in the worktree where it was written.
- After pushing, compare **served** bytes with `git show origin/main:<path>` (normalising line
  endings); a 200 with matching length is not proof the right revision is live.
- A page-count gate may compare rendered pills against an **export** while another file is the
  ledger of record. When they disagree, move the export toward the ledger, never the page toward
  the export - otherwise the gate goes green against stale data and deploys stay blocked.
