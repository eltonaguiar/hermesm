# Auditing a whole Actions estate (every workflow, not one red run)

For "review every workflow and run in this repo" tasks. These are the traps that produce wrong findings.

## 1. The runs API caps at 1,000 results — a single sample cannot measure coverage

`gh run list --limit 1000` and `GET /actions/runs` return **at most 1,000 runs per query**. On a busy repo that is a few hours, not a day.

Measured on a monorepo with ~400 workflows: **4,848 runs in 24 h** (mean 202/hour, peak 272, quietest hour 150), so a 1,000-run sample covers **21% of a day**. Subtracting the sampled workflow names from the active registry produced "189 workflows have not run in 24 h" — **pure artifact**; every one of the 79 daily-or-faster candidates had run.

Correct methods, cheapest first:
- **Per-workflow**: `GET /actions/workflows/{id}/runs?per_page=1` — one call per workflow, authoritative, ~0.1 s each with a thread pool of 8 (79 calls ≈ 6 s).
- **Windowed totals**: query `created=<start>..<end>` per hour and sum `total_count` to get true volume without pagination.

Never publish "silent / stale / never-run" from a single `--limit` sample. Spot-check two or three of the "silent" set against their own run history before believing the list — one that you recognise as obviously alive is enough to invalidate it.

## 2. `startup_failure` is a different class, and it has no log

A run whose conclusion is `startup_failure` returns `jobs: []` from the API: no job was ever created, so `gh run view --log-failed` gives nothing. Diagnose it by pattern, not by log:
- many *different* workflows failing inside a few minutes = platform/infrastructure, not code;
- confirm by checking each affected workflow's next scheduled run — if all recovered, close it as transient and say so.

Give it its own bucket in any digest; lumping it with `failure` sends people looking for logs that do not exist.

## 3. `cancel-in-progress` diagnoses itself from two numbers

For each cancelled run, compare **inter-run gap** against **run duration**:
- gap < duration → the next run killed the previous one (self-collision);
- the declared `cron` is often not the real cadence — count actual `createdAt` values first (one workflow declared twice-hourly but fired every ~8 min, which is what caused its 6-of-23 cancellation rate).
- a **generic shared group** (e.g. `group: "github-pages"`) means unrelated workflows cancel each other. Grep the group name across `.github/workflows` to size the blast radius (code search: `search/code?q=repo:<r>+"<group>"+path:.github/workflows`).

Fix framing: per-workflow concurrency group, or drop `cancel-in-progress` for deploys; and correct the trigger cadence.

## 4. Two registry classes that hide failures

- **Disabled while red**: a workflow's last run is a failure and its state is `disabled_manually`. Any health check that counts only *active* failures cannot see it. Report these as "switched off rather than fixed".
- **Orphaned producer/consumer**: a tracker active while the workflow that generates its input has been disabled for months — it reports on a frozen set. Pair workflow names by shared prefix/keyword and compare states.

Also useful as a shape statistic: of 184 workflow files fetched, 73 daily, 6 multi-hourly, 49 weekly, 8 monthly, **48 with no schedule at all** (dispatch-only). An "active" flag says nothing about whether a workflow runs on its own.

## 5. Fetch workflow YAML over raw, not the API

Listing `.github/workflows` costs one API call; then read each file from
`https://raw.githubusercontent.com/<owner>/<repo>/main/<path>` (thread pool, ~15 s for 190 files) and regex `cron:` / `workflow_dispatch` / `push:` locally. This avoids per-file API calls and secondary rate limits.

Classify silent workflows by declared cadence before calling anything overdue: daily-or-faster is overdue after 24 h without a run; weekly and monthly are not.

## 6. Timeline before conclusion

A red badge is not current state. For each failure class, resolve:
1. the failing run's `head_sha` and `created_at`;
2. the last commit touching the implicated files;
3. whether the fix **postdates** the last red run;
4. whether CI has run **since** the fix — `GET /actions/workflows/<wf>.yml/runs?per_page=10` sorted newest first.

"Fixed and confirmed by N green runs since" is a far stronger statement than "the fix is committed". Six red CI runs from one test, fixed 17 minutes after the last failure, then 5 consecutive greens: the correct finding is *resolved and verified by CI itself*, not *CI is red*.

## 7. Read the failing test before trusting the error text

An exception message can be correct while the failure is about **class identity**: a module imported under two names (`cost_gate_validation` vs `tools.cost_gate_validation`) raises an instance that `pytest.raises(OtherModule.MissingCostError)` will not catch, so the traceback shows a perfectly sensible error and the test still fails. When a test fails *while raising the exception it expects*, suspect duplicate module objects (import path mismatch), not the assertion.

## 8. Rank reliability per workflow, over its own last 20 runs

A global sample cannot rank workflows: it is truncated (section 1) and it mixes one incident into every score. Ask each
workflow for its own history instead:

```
GET /actions/runs?per_page=100                     # only to pick which workflows are busy
for the busiest ~25:
  GET /actions/workflows/{id}/runs?per_page=20     # success / failure / cancelled / startup_failure counts
```

Report **counts, not rates**, and name the cause when one incident dominates: a workflow showing 7 failures in 20 runs is
not flaky when all seven belong to two named defects (one fixed, one open). Of 25 busiest workflows, twenty were 20/20 clean
— that is the sentence a reader needs, not a percentage.

## 9. A run queued for hours is usually orphaned, not starved

Signature: a run sits `queued` for hours **while newer runs of the same workflow complete**. Eliminate the causes in this
order before concluding anything:

1. **per-workflow concurrency** — fetch `status=in_progress` and check whether any run shares the group; if the group is
   `workflow + ref` and nothing holds it, concurrency is not the cause;
2. **runner labels** — read `jobs[].labels` across a sample; if every job ran on `ubuntu-latest`, self-hosted availability is
   not the cause, whatever the YAML declares elsewhere;
3. **account-wide starvation** — if other runs are starting now, jobs are being scheduled.

What remains is a stale queue entry left after concurrency churn: it will never start and never be cancelled. It is
harmless to results but poisons any "queue depth" metric and keeps a naive `status=queued` alert permanently red. Report the
run ids and cancel them by id after confirming none awaits an environment approval.

## 10. Ask whether the gate is run at all, not only whether it passes

A repo can ship scripts named `check_*` / `verify_*` / `*_gate` that nothing invokes. Resolve every such script against
three wiring paths and report the ones that fail all three:

1. **invoked by name** in any workflow (substring of the filename in the workflow text);
2. **imported by a test** — pytest exercises it even though no workflow names it;
3. **imported by another tool** — indirect wiring.

If a script's own docstring says it blocks or validates, an unwired one is the finding: *a gate that is never invoked is
documentation with an exit code*. Two kinds of false positive to exclude first: scripts documented as "on demand" / "ops
smoke tool" are intentionally unwired, and scripts without exit codes are inspectors, not gates.

Parse imports before trusting the result — `from tools import pick_rigor_gates` binds `pick_rigor_gates`, not `tools`, and a
capture that only takes the first name after `from`/`import` will report well-tested modules as never exercised. Expand
`from X import a, b as c` into every bound name.

Sparse checkout is enough to run this without cloning the repo:

```
git clone --depth 1 --filter=blob:none --sparse <url> <dir>
git -C <dir> sparse-checkout set tests tools     # ~2k files in 7-8 s
```

## 11. Reproduce a derived artifact before quoting or disputing it

When an audit ends up valuing an artifact (a ledger, a matrix, a scoring file), verify it by reproducing its own content
hash, then its derived fields:

- recompute the digest from source with the generator's exact recipe (field keys, window, dedupe key, rounding, sort,
  separators) — an exact match converts "looks plausible" into "derived from this input";
- re-implement the selection/ranking loop and compare **element by element** against the stored per-item choices, not only the
  totals;
- when a peer's recomputation differs by one item, do not accept "ties" until you count ties: compare the top two scores in
  every split, at the artifact's stored precision. Zero exact and zero near-exact ties means the difference is a parse or
  indexing bug in one reimplementation, and the artifact's own field is authoritative.

Separate the two conclusions in the writeup: *the construction is sound* and *the measure means what you think it means* are
different claims, and an artifact can be perfectly reproducible while its headline number measures something else entirely.
