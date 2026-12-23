# Cancelled runs and CI run storms

A cancelled run produces no verdict, so a repo can look busy and be gating nothing. Measurement routine and fix
ladder, cheapest first.

## 1. Measure the cancelled share

```bash
gh api "repos/{o}/{r}/actions/workflows/{file}/runs?per_page=20&status=completed" \
  --jq '.workflow_runs[] | [.id,.created_at,.conclusion] | @tsv'
gh api "repos/{o}/{r}/actions/runs/{id}/jobs" --jq '.jobs[] | [.name,.conclusion] | @tsv'
```

Report the tally as success / failure / cancelled, and state two derived facts explicitly:

- **cancelled share** — the fraction of commits that got no verdict (a gate shape, not flakiness);
- **leg agreement** — whether a second matrix leg is buying coverage or a second opinion on the same commit.

## 2. Find where the wall clock goes, per leg

`steps[].started_at` / `completed_at` give per-step minutes. The run's contribution is `max(legs)`, not the sum —
parallel legs overlap.

The same suite can take 1.7x longer on one leg purely from runner contention (measured: 6.92 min vs 12.00 min for
the identical 10,362 tests, slowest single test 30.0s vs 46.6s), so never attribute a leg's duration to the
interpreter without checking the same test's own timing on both legs.

## 3. Compare the suite with the merge interval

```bash
gh api "repos/{o}/{r}/commits?per_page=30" --jq '.[].commit.author.date'
```

If the median gap between code commits is shorter than `max(legs)`, cancellations are structural and no trigger
edit fixes them. Quote both numbers.

## 4. Fix ladder

1. **Shorten the slow leg.** Keep one leg serial and authoritative — unchanged semantics for the verdict people
trust — and parallelise the other (`-n auto`). For pytest add `pytest-xdist` to the install line and use
   `--dist loadfile` so a test file stays on one worker; that is what makes tree-walking guards (repo-wide greps,
   filename guards, pythonpath checks) safe to parallelise. Comment the asymmetry: if the parallel leg flakes, the
   serial verdict is unaffected.
2. **Then check path filters** — and verify the claim that bot commits retrigger the suite by listing the files
   each suspect commit touched (`gh api repos/{o}/{r}/commits/{sha} --jq '.files[].filename'`). Commits that only
   write JSON do not match a `*.py` filter; blaming bots without this check yields a plausible, wrong cause.
3. **Pace your own pushes** while a fix is validating, or dispatch the workflow directly for a verdict later
   pushes cannot cancel.

## Pitfalls

- **A cancelled run's steps read `skipped`, not `failed`** — measuring a speedup from one yields nothing. Wait for
  a run that reached the test step.
- **Adding a matrix key renames the job** unless `name:` is pinned; pin
  `name: <stem> (${{ matrix.<the-one-that-matters> }})` in the same edit, then read the job names back from a run.
- **`[skip ci]` absence does not mean the commit retriggers every workflow** — the path filter decides. Check
  files, not commit messages.
- **A cancelled run still burns minutes.** Run-count inflation and minute waste are separate costs; say which one
  a fix addresses.
