# Proving whether a merged fix actually fixed anything

A merged fix is a hypothesis until a run whose commit contains it has executed. Two mistakes make that hard to see.

## A red run can predate the merge

Before concluding "the fix did not work", compare:

```
run.created_at   vs  pr.mergedAt
run.head_sha     vs  the merge commit / a file fetch at that sha
```

A run that started before the merge ran the **old** code, however recent its timestamp looks. The decisive check is not
the clock alone: fetch the file at `run.head_sha` and confirm the fix is actually in it.

```bash
gh api repos/O/R/actions/runs/<id> --jq '{created_at,head_sha}'
gh pr view <n> --repo O/R --json mergedAt,mergeCommit
curl -s https://raw.githubusercontent.com/O/R/<head_sha>/path/to/file.py | grep -n '<fix marker>'
```

Symptom that this is what happened: the log shows the *old* error text on a run timestamped before the merge, while a
later run of the same workflow is clean.

## The merge-blocking corollary

If a fix is merged but the workflow is scheduled hours out, do not report "fixed" on the strength of the diff. Either
say "merged, awaiting a run at HH:MMZ", or trigger it deliberately (`gh workflow run <wf>`) and read the result — and
when the workflow has `concurrency: cancel-in-progress: true`, remember a dispatch kills whatever is in flight.

## Verification that a failure is the fix and not the plumbing

After a fix lands, the failure mode often *changes shape* rather than disappearing: empty 500 → parseable JSON error →
connected but stale field → green. Each step is progress and each must be reported as what it is, not as "still
broken". Capture the actual payload/log line at each stage; the sequence is the evidence that the fix moved the needle.

## Do not accept a note's claim that a runtime fault is "fixed since"

Checklist before promoting such a row: the fix present in the file at main (read it), and a **completed run after it
merged** whose log no longer contains the signature. Absent the second, the row stays provisional, with the next run's
time written down so the next session can finish the check.
