# Reviewing a whole workflow estate, and triaging the open-PR backlog

For repos with hundreds of workflow files (a 400+ workflow monorepo is real), where the question is not
"why is this run red" but "what is the state of every job, and what unblocks the merges".

## 1. Build the inventory in one pass, from two sources

REST gives the registry; a shallow clone gives the triggers. The API cannot answer trigger questions and
the clone cannot answer run questions, so you need both.

```bash
# registry (paginate: 100/page, loop until you have total_count)
gh api "repos/$R/actions/workflows?per_page=100&page=$p"
# recent runs (sample; do NOT treat as per-workflow history)
gh api "repos/$R/actions/runs?per_page=100&page=$p"
# triggers, cheaply, without 400 API calls
git clone --depth 1 --filter=blob:none https://github.com/$R repo
# then parse repo/.github/workflows/*.yml for `schedule:`/`cron:`/`workflow_dispatch`
```

Key the join on **`path` or workflow `id`, never on display name** — large repos reuse names across
files, and a name-keyed join silently merges two workflows' histories.

## 2. Do not claim "never ran" from a run-list sample

A repo-wide `actions/runs` listing only covers the most recent N runs. On a 435-workflow estate, 400 runs
covered roughly two days, so **263 workflows had no run in the window while only some had never run at
all** — weekly and monthly crons legitimately fall outside it. Report the honest figure
(`no run in the last N runs`) and resolve the real question per workflow:

```bash
gh run list --workflow FILE --limit 5 --json conclusion,createdAt,event --repo $R
# or: gh api repos/$R/actions/workflows/ID/runs?per_page=1
```

Cheap triage: sample the ambiguous set, then only run per-workflow queries on the P0 subset.

## 3. Classify by automation death, not by redness

The valuable classes, in priority order:

| class | test | why it matters |
|---|---|---|
| scheduled + no run ever | cron present, per-workflow query returns nothing | automation that has never fired; the schedule is decorative |
| scheduled + disabled | `state != active` | someone or GitHub disabled it and nobody noticed |
| impossible / absurd cron | minute field that can never fire, `*/1` across dozens of jobs | runner minutes burned or guarantees never running |
| scheduled + failing | cron present, last conclusion FAILURE | real, but usually obvious |

Also reconcile the registry against the clone: **files on disk < workflows in the API** means workflows were
renamed or deleted while their run history stayed; those need an explicit disposition (delete the workflow
record or restore the file), not silence.

## 4. Triage the PR backlog by failing-check SET, not per PR

Open PRs on a busy repo look like dozens of problems and are usually two. Pull the rollup for each PR and
invert it:

```bash
gh pr view N --repo $R --json mergeable,mergeStateStatus,statusCheckRollup,isDraft
gh api "repos/$R/pulls?state=open&per_page=30" --jq '.[] | "#\(.number) \(.created_at[0:10]) \(.title[0:70])"'
```

Then group PRs by the set of failing check names. Measured on a 27-PR backlog: `test (3.11)` failed on 15
and `test (3.12)` on the same 15 — **one failing pair of tests, not fifteen broken PRs**. Fix the shared
cause and the merges unblock together.

Two traps in this step:

- **`mergeable` is `UNKNOWN` until GitHub computes it.** A gate that treats UNKNOWN as "not ready" reports
  0 mergeable PRs forever. Either force a re-read after activity, or treat UNKNOWN as its own state and
  report it as such.
- **`CONFLICTING`/`DIRTY` is a different queue from `failing checks`.** Keep them apart: one needs a rebase,
  the other needs a code fix, and mixing them produces a "blocked" number that means nothing.

Do not merge on "the PR looks fine" — merge on `mergeable == MERGEABLE AND zero failing checks AND not a draft`.
When nothing satisfies that, the deliverable is the diagnosis of the shared blocker, not a merge.

## 5. Get the failing tests out of the log without drowning in it

`gh run view RUN --log-failed` returns megabytes even when two tests failed (measured 3.9 MB). Store it,
never paste it, and extract only the summary:

```bash
gh run view RUN --repo $R --log-failed > run.log     # keep on disk
# then grep in code, not by eye:
#   'short test summary info', 'FAILED', '^E   ', '= N failed, M passed'
```

Hunt for the `short test summary info` block and the assertion payload: that is what names the defect
("2 failed, 10088 passed" plus the exact assertion listing the offending rows).

## 6. Fan the review out by file batch, not by job

For an estate review, chunk the workflow list into N equal batches (one file per batch, JSON array of
`{file, name, cron, schedule, dispatch, state, last_conclusion}`) and give each reviewer:

- the batch file path and the clone path (they must read YAML locally, not refetch)
- the output path `findings_batch_<n>.jsonl`, one JSON object per line: `file, name, trigger, cron,
  last_conclusion, last_run_at, verdict, evidence, action`
- a verdict enum that forces a decision: `OK | FIX | DISABLE | NEVER_RAN | BROKEN_CRON`
- an API budget (e.g. 4 calls per workflow) and an instruction to write incrementally, so a stall costs one
  batch rather than the round
- read-only on GitHub: no workflow edits, no pushes, no comments

One writer per output file; the parent aggregates and is the only one that touches the repo.
