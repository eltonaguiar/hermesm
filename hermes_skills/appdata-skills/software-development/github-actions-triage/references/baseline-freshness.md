# Is a committed CI verdict still true?

A green run, a committed baseline JSON, or a passing parity test is evidence about **one data
snapshot**. When the inputs rotate (a "recent N rows" payload, a rolling sample, a fetched live
feed) the same verdict can be false an hour later while every artifact still says green. Re-derive
before repeating the claim.

## Rule

Before reporting "X is clean / 0 divergences / green" as present truth:

1. Find what the check consumed. If it reads a live or rolling dataset, the committed artifact
   only describes the snapshot it ran on.
2. Re-run the checker yourself against **today's** input, in a clean tree, with the repo's current
   code — not the PR's branch, not the cached copy.
3. Quote the number you got plus the input's size/row count, so the next reader can tell whether
   they are looking at the same snapshot.

## Measured example (what a stale baseline looks like)

A PR shipped `divergent_count: 0` in its parity baseline and its CI artifact agreed (0 of 3,500
rows at 22:57Z). Re-running the same current-main code against the live payload the next session
(28,228,109 B, same 3,500 rows) produced **divergent=67, exit 1**. The payload rotates: the
`trust_score=5` rows that trip the drift were absent at 22:57Z and present later. Nothing in the
repo had changed — only the sample.

Consequences worth stating in the report:
- the committed baseline will be **overwritten with 67** on the next run, so a later "regression"
  is not a regression;
- a check that only fails on some snapshots reads as flaky until someone names the key it depends on.

## Isolating a drift to one key

When a parity/diff count is non-zero, do not speculate about causes — bisect with one edit:

1. Take the failing count (`divergent=67`).
2. Change exactly one parameter/key in the copy that the diff runs against, re-run, and compare
   (`divergent=0`). One such A/B converts "some config drift" into a named key the owner can fix.
3. Report the pair: "before 67, after 0, single change: <key> <old> -> <new>; the other recent fix
   is not implicated."

This also protects the team from "fixing" a working change: in the example above the recently
merged floor fix was innocent, and only the isolation run proved it.

## Green is not the same as executed

A workflow can exit green having run nothing useful. Two checks, both cheap:

- **Which steps ran.** A job that fails at step 8 marks steps 9-10 `skipped`; a run that goes green
  *after* such a fix is proof only if those later steps now read `success`. Pull the jobs payload
  and list every non-success step — `[]` plus the gating step present is the claim you can make.
- **The suite's own totals.** `N passed` without the skipped/deselected counts overstates coverage
  (measured: 9,404 passed with 67 skipped / 87 deselected per leg). Quote all three, and say plainly
  that a skipped test cannot fail, so "green" excludes that subset.

## Pitfalls

- Do not trust a baseline file merely because CI also produced it — CI runs on the same snapshot
  problem; both are one sample.
- Do not report "latent drift" without testing it: a drift that reproduces today is LIVE and will
  fail the next scheduled run; call it live and give the count.
- When the checker writes its own artifact into the repo, note that the next run dirties the tree
  with a new count — a timing field (`runtime_*_sec`) is a separate, permanent churn source.
