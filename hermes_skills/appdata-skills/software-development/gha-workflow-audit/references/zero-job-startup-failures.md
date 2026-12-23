# Zero-job and startup failures

A run with `0` jobs and `conclusion: failure` is not automatically "the runner never picked it up".
Identify which of two shapes it is before adjudicating, because the fixes differ.

## Shape 1 — unparseable workflow at that commit (the usual cause of a "storm")

Tell-tale: the run's `name` is the workflow's **file path** (`.github/workflows/x.yml`) instead of the
workflow's `name:` field, and `path` points at the same file.

```bash
gh api repos/O/R/actions/runs/<id> --jq '{name,path,event,head_sha,conclusion}'
gh api repos/O/R/actions/runs/<id>/jobs --jq .total_count          # 0

git fetch origin <head_sha> --depth=1
git show <head_sha>:<path> | grep -nE '^(<<<<<<<|=======|>>>>>>>)' # conflict markers
git show origin/main:<path> | python -c 'import sys,yaml; print(len(yaml.safe_load(sys.stdin)["jobs"]))'
```

Cause: a push carrying **unresolved merge-conflict markers**. GitHub cannot parse the file, so it
creates a doomed run per affected workflow. One such branch push therefore produces dozens of
failures that all share one `head_sha` — a "push storm". Before blaming a workflow, group the failures
by `head_branch`/`head_sha`; if they collapse to one sha, it is the commit, not the workflows.

## Shape 2 — real trigger/skip problem

Jobs exist but were skipped by `if:` conditions. Inspect `.jobs[]` on the run; that is not zero-job
and must not be filed as a startup failure.

## Evidence required to close a storm row as transient

All of these, not one:

- the failing runs are `event: push`, same `head_branch` and usually the same `head_sha`;
- the file parses on the default branch (1+ jobs, zero conflict markers);
- every scheduled run of that workflow succeeded both before and after the storm;
- the cron has not come due since the storm — say that explicitly instead of implying a green cron
  proves recovery.

Keep the residual hazard visible: a branch still pointing at the broken sha will re-break the same
workflows on the next push or when a PR is opened from it. Deleting a branch is an owner decision —
flag it, do not act.

## The guard-window trap

A "zero-job guard reports 0 of N" is **not** evidence about older runs. In a busy repo 100 runs can
span single-digit minutes, so N=300 is under half an hour. Compute the actual window
(`oldest.created_at .. newest.created_at` across the window size) before quoting a guard result, and
never let a clean guard be the reason a day-old storm row is closed — the parse evidence closes it.

This also applies to briefs that hand you a rationale: verify the stated reason ("guard says 0/300")
against the window before adopting it into the verdict; adopting an unverified rationale writes a
wrong reason into the tracker permanently.

## Row hygiene when bulk-closing

Read each row's existing note before writing a verdict. Other agents record findings the new verdict
may not address (runtime headroom, known-cost notes, prior root causes). Carry those forward in the
rewritten note, and change only the column your evidence actually overturns.
