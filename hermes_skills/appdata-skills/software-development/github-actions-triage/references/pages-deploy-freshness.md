# Pages deploy freshness and streak arithmetic

Two checks that are easy to get wrong when reporting CI state, plus the API calls that settle them.

## "Pages is green" ≠ "the site is on the latest commit"

`gh api repos/$R/pages` reports the *service* state (`status: built|errored`, `build_type: legacy|workflow`).
It says nothing about which commit is published. Get the build, then compare its sha with head:

```bash
gh api repos/$R/pages                                   --jq '{status,build_type,html_url}'
gh api repos/$R/pages/builds/latest                     --jq '{status,commit,created_at,error,duration}'
gh api repos/$R/commits/main                            --jq .sha
```

Report three facts separately, because they can disagree: **status** (`built`), **build commit**, **head commit**.
A site whose latest build is an older sha is stale, not broken — say "green but N commits behind" rather
than "deployed".

Derive the deploy cadence from the last few builds instead of assuming push-triggered deploys:

```bash
gh api repos/$R/pages/builds?per_page=5 --jq '.[] | "\(.commit[0:7]) \(.status) \(.created_at)"'
```

A legacy build that lands at :26 every hour is a scheduled/hourly build: head can move several commits past
the published site before the next tick, so "deployed at 23:25, head at 23:51" is expected lag, not a failure.
Do not open an incident for the lag; report it with the cadence.

`gh api repos/$R/compare/<build-sha>...<head-sha>` can 404 depending on direction/branch reachability. The
sha inequality alone proves staleness — the compare call is optional detail, never the gate.

## Failure streaks: define the rule, then report the exceptions to it

Stated rule, applied consistently: **streak = consecutive failures counted from the newest run backwards;
a success, cancellation, skip or timeout stops the count; in-flight runs are skipped, not counted.**

That rule can under-report when a cancellation sits between two failures, so always print the raw shape too:
`streak=2, but 3 of the last 4 completed runs failed`. Neither number is wrong; they answer different questions
("is it failing right now" vs "how flaky is this workflow").

Per-workflow runs need the workflow id — the registry is paginated, so `workflows?per_page=100` silently omits
workflows in a large repo:

```bash
gh workflow list -R $R --all --limit 500               # name -> id
gh api repos/$R/actions/workflows/<id>/runs?per_page=10 --jq '.[] | "\(.created_at) \(.conclusion) \(.head_sha[0:7]) \(.head_branch)"'
gh api "repos/$R/actions/workflows/<id>/runs?branch=main&per_page=3"   # is MAIN itself red, or only a PR branch
```

A green run on a feature branch does **not** clear a main-branch failure. When asked "is CI green", check the
branch the operator cares about: a repo can be green on the PR that fixes a defect and still red on `main`.

## PR check state

`gh pr list --json mergeable,mergeStateStatus,statusCheckRollup` returns `mergeable: UNKNOWN` while GitHub
recomputes (common right after a push). Re-read a few seconds later or via `gh pr view <n>`; record
`UNKNOWN` as "not yet computed", never as "mergeable" or "blocked". Turn `statusCheckRollup` into counts
(success/failure/skipped) and **name the failing check**, not just its count — and check for duplicate job
names across different workflows (a passing `guard` from one workflow can sit next to a failing `guard` from
another, which reads as a contradiction until you name the workflow).
