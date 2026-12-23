# Log-first review: the conclusion is not the evidence

## The rule

In a repo whose workflows swallow errors, **the run conclusion is a poor proxy for health**. Measured on a
435-workflow repo: of 862 extracted findings, **834 (97%) sat inside runs that concluded `success`**.
A red/green census therefore reports hundreds of "OK" workflows while hundreds of `No module named …`,
`401/403`, `missing_file` and `asset_class_mismatch` failures are silently skipped every day.

Review in this order: **log text -> job conclusion -> run conclusion**. Never the reverse.

## What to grep the log for

    ##[error]
    ModuleNotFoundError / No module named X         -> missing pip dep, or repo package not on sys.path
    AssertionError / SystemExit: refusing to ...    -> a gate said no; read the gate's own message
    HTTP Error 40[134]                              -> credential, endpoint moved, or wrong asset class
    No such file ... <name>.json                    -> producer/consumer ordering, or wrong path
    SKIPPED on the step the cron exists for         -> a cadence guard that no longer matches the cron

A green run with a swallowed ImportError is not evidence. The check after a fix is **absence of the error
line in the next run's log**, not a green conclusion.

## Two failure classes worth naming

- **`continue-on-error` / `|| true` / `2>/dev/null || true`** — an install or gate that fails silently.
  Rate by risk: a step that PRODUCES data with no downstream gate is HIGH; everything else is not.
- **cron vs code-gate drift** — a schedule fires at `40 2 * * *` while the step's own guard tests
  `hour==02 && minute<5`, so the branch is unreachable and every run takes the default path. Compare the
  cron's literal minute against the numbers in the guard; a retrain/refresh branch that never runs is
  invisible in any pass/fail census.

## Never diagnose from a log you did not re-verify against current main

A CI log is a claim about the commit it ran on, not about `main` now. Before acting on one:

1. sparse-clone current main (below) and run the failing test/step locally;
2. only if it still fails, diagnose;
3. if it passes, the red run is a **stale branch** — it needs a rebase, not a fix. Otherwise you "fix" a
   defect that no longer exists and the "one fix unblocks N PRs" claim turns out false.

Corollary: several red runs can fail on the SAME test because each branch is behind main. Group failures by
failing test name first — that collapses N branches into one root cause, or into zero if main already fixed it.

## Sparse clone: the practical way into a 400+ workflow repo

A full `git clone --depth 1` of a large monorepo times out (300 s+) on this host; a blobless sparse clone
takes ~12 s and is enough for workflow/tool review:

    git clone --depth 1 --filter=blob:none --sparse https://github.com/OWNER/REPO.git <dir>
    git -C <dir> sparse-checkout set .github/workflows tests tools alpha_engine docs theory_lab
    python -m pytest tests/<the failing test>.py -q --no-header

Re-run `sparse-checkout set ...` with more paths when a test imports a directory you left out — the error
names the missing file. Keep this clone separate from any shared tree: shared trees pick up other agents'
uncommitted edits, and a commit made there silently carries their work into your branch. Stage explicit
paths, never `git add -A`, and re-check `git show --stat HEAD` before opening a PR.

## When the REST quota is gone

    gh api rate_limit   -> resources.core.remaining    (the Actions API lives here)
                        -> resources.graphql.remaining (separate budget)

- `core 0/5000` does **not** mean GitHub is unreachable. GraphQL still answers PR lists, check rollups and
  `mergeable`; `git push` does not consume REST quota at all, so branches still land.
- GraphQL has **no Actions log API** — logs are REST-only. When core is exhausted and logs are what you
  need, read them through the authenticated browser (`worthlesspieceofshitbrowser`, section "Reading GitHub
  Actions logs").
- `gh pr create` can fail with `fork/exec ...git.exe: Access is denied`. Create the PR through the API:

      gh api -X POST repos/OWNER/REPO/pulls --input payload.json    # {title, head, base, body}

- Query runs by workflow **id**, not by file path: `gh run list --workflow <file>.yml` can return `[]` for a
  workflow that has plenty of runs, which reads as "never ran".

## PR mergeability is asynchronous and oscillates

`mergeable` returns `unknown` while GitHub computes it, and flips `true -> unknown -> true` between polls.
Poll 3-5 times a few seconds apart and act only on `mergeable == true && mergeable_state == clean`. Merge
sequentially and re-check after each: every merge moves `main` and turns the siblings `CONFLICTING` — that
is expected, and their rebase is a separate task, not a failed merge.

Branch protection may be **disabled** (`GET /branches/main/protection` -> 404). When it is, nothing but
discipline stops a red PR from merging — state that instead of assuming checks gate merges.

## Action-pin floors

Workflow pins are held to a fleet floor (`tests/test_action_pin_baseline.py` -> `MIN_MAJOR`). Raising the
floor turns every file still on the old major into a repo-wide red that blocks all PRs. When that test is
red, fix the offending files; when a stale branch is red for it, the branch needs a rebase. Run the test
locally against main before either conclusion.

## Job-level silent failures the tracker can hide

`steps_failed` in a tracker row is usually an INTEGER COUNT where `0` means "none failed", not an empty
list. Filtering `steps_failed != ''` therefore matches every successful job and invents thousands of
"silent successes". Use `CAST(steps_failed AS INTEGER) > 0 AND conclusion = 'success'`.
