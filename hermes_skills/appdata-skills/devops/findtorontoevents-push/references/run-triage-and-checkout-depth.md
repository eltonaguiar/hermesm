# Triage a reported run, and audit checkout depth

## A failure digest entry is a candidate, not a verdict

Between the digest snapshot and your read, the same run can be re-run to `success`, the workflow's
next run can pass, or the cause can be a plain `cancel-in-progress`. Before investing in a cause:

```
gh api "repos/<o>/<r>/actions/runs/<id>" --jq '[.name,.conclusion,.status,.event]|@tsv'
gh api "repos/<o>/<r>/actions/workflows/<file>/runs?per_page=5" \
  --jq '.workflow_runs[]|[.conclusion//"running",.id,.created_at,.event]|@tsv'
```

In one sweep, 5 of 7 digest entries were stale within ~20 minutes: a run re-run to success, a
transient gate that passed on the next tick, a pin floor already fixed on main, and two plain
concurrency cancels. Report the triage per entry (cleared / real-and-fixed / needs-owner) instead of
repeating the digest's framing — a digest that accumulates phantom reds stops being read.

## `success` with an all-zero payload is a false success

Read the suspiciously green STEP's own output, not the job conclusion:

```
gh run view <id> -R <o>/<r> --json jobs   # step-level conclusions
gh run view <id> -R <o>/<r> --log        # then filter to that step's lines
```

A remote scan endpoint answered `{"ok":true,"coins_processed":6,"winners_found":0,"elapsed_sec":0.018,
"fixes_applied":{"real_market_data":true}}`. Six instruments in 18 ms is a cache hit or a stub, not a
scan. Two checks settle it: call the endpoint yourself and read the counts, then read the code path
that produces them (a single cache file shared by two callers, a hard-coded fallback). Fields like
`fixes_applied` / `data_freshness_tracking` are claims inside the payload, not evidence of work.

## `last_scan`-style fields are not a liveness clock

A field named `last_scan` / `last_updated` may only advance when a row is *inserted*, so a healthy
scanner with zero winners looks frozen for hours while its runs are green. Before calling a writer
stalled, read the run's own work output (`Pairs scanned: 113`, `Elapsed: 8.72s`, `Resolved: 2 signals`)
and the row counts. If the scan ran, the frozen field is a naming defect worth one line — not an
outage, and not a fix.

## Auditing `fetch-depth: 0`

Usually the cheapest CI win available, with two traps.

**Trap 1 — the grep.** Only these need history:

```
git log | git rev-list | git merge-base | git describe | git tag | git blame
git diff <base>..<head> | git rev-parse HEAD~
```

`git diff --cached` and `git diff --staged` are **index-only** and are NOT history use. A naive grep
flags them and mislabels dozens of commit-and-push workflows that only run `git diff --cached --quiet`.

**Trap 2 — the invariant test.** Grep `tests/` for the workflow filename before changing depth: one
suite asserted `fetch-depth: 0` outright, so the "obviously safe" file could not be touched, and
changing it would have been a regression rather than a win.

Rules that survive both traps:

- **Keep PR-diff jobs at `fetch-depth: 0`** — a secret scanner's pull-request job needs the base..head
  range. Only the scheduled / tree-scan job can be bounded: gitleaks `git -n 30` needs ~100 commits,
  and the on-disk tree scan is unaffected because checkout materialises the tree at any depth.
- **Bounded, not zero:** `100` for a commit-walking scan, `1` for a workflow that needs only the tree.
- **`filter: blob:none` is orthogonal to depth** — it is not a history consumer; it does not block you.
- **Measure what you are removing** from the run's step timings (`Checkout = 2.00 min` at depth 0 on a
  ~3.7 GiB repo) and quote it: these workflows run daily, so the saving recurs.

## Verify a depth change after merging

A PR whose diff is only `.github/workflows/**` triggers none of the gated workflows, so it lands with
zero checks and no CI evidence. After merging, assert both sides per file:

```
gh api "repos/<o>/<r>/contents/<path>?ref=main" --jq .content | base64 -d | grep -c 'fetch-depth: 1'
```

New value present **and** old value gone — a partial application looks identical to a full one in a
summary diff. Then say in the report that CI could not exercise the change, so a later failure is not
mistaken for an unexplained regression.
