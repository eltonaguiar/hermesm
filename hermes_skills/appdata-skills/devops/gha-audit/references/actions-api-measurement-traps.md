# Actions API — measurement traps and cheap collection

Every number in a GHA audit comes from one of four endpoints. Each has a way of lying to you, and
one cheap collection route that avoids the API entirely.

## 1. Run counts

| query | what you get |
|---|---|
| `/actions/runs?status=in_progress&per_page=1` → `total_count` | **ignores the status filter** — reports all runs. Observed 67 vs 17 actually listed. |
| `/actions/runs?status=in_progress&per_page=100` → array | the truth; count the array |
| `/actions/workflows/{id}/runs?per_page=1` → `total_count` | per-workflow total, unfiltered by time — fine for lifetime counts, useless for "today" |

Rule: never quote `total_count` as a backlog. Pull the array and count it, or filter `created_at`
yourself.

## 2. "queued" is not always a queue

A run can sit at `status: queued` for days with **zero jobs**, while the same workflow runs
successfully many times in the meantime. `POST /actions/runs/{id}/cancel` then returns
`409 Cannot cancel a workflow run that has not been queued yet` — GitHub does not consider it queued
even though it reports so.

Detection: for any suspicious queued run, fetch `/actions/runs/{id}/jobs`. Empty job list + old
`created_at` + newer successful runs of the same workflow = orphan record.

Rule: count a queued run as backlog only when it has jobs attached and its age is plausible for that
workflow; otherwise exclude it and say so.

## 3. Contents API truncates above 1 MB

`GET /repos/{o}/{r}/contents/{path}` returns `content: ""` **and** `encoding: "none"` for files over
~1 MB, while `size` still reports the real byte count — an internally inconsistent response that reads
exactly like a committed empty file.

| path | size | encoding | content |
|---|---|---|---|
| a 1.46 MB html | 1,458,586 | `none` | `""` |
| a 3.92 MB html | 3,921,249 | `none` | `""` |
| a 743 KB json | 743,241 | `base64` | full |

Read large files with `https://raw.githubusercontent.com/{o}/{r}/{ref}/{path}`, or
`/git/blobs/{sha}` (base64). Never conclude "empty file" from a 0-byte contents read.

## 4. Compare like with like

A recorded run is stale only against the latest run **of the same event class**. A `pull_request`-only
gate will show a weeks-old last *main* run while running on every PR — that is not staleness, and
reporting it as such is wrong.

```bash
# latest run per workflow, main only
gh api "/repos/$R/actions/runs?branch=main&per_page=100&page={1..5}" \
  --jq '[.workflow_runs[]|{wf:.workflow_id,id,created_at,conclusion}]'
```

Then compare each stored run id against that map. Differences of hours are a snapshot age; differences
of days on the *same* class are a collection gap.

## 5. A verification run can be cancelled by someone else's push

Triggering a run to prove a fix is not enough: a concurrent push entering the same `concurrency`
group cancels it (`conclusion: cancelled`). Follow the **newest** run whose `head_sha` descends from
your commit, and read its jobs, before claiming the fix is verified. If the newest run is still in
flight when you must report, say "merged, verification in flight" — do not call it green.

## 6. Cheap collection: sparse clone beats N API calls

Refreshing hundreds of workflow files one API call at a time is slow and burns quota. A filtered
sparse clone pulls only `.github/workflows`:

```bash
git clone --depth 1 --filter=blob:none --no-checkout https://github.com/OWNER/REPO.git wf
git -C wf config core.sparseCheckout true
git -C wf config extensions.partialClone origin
git -C wf fetch --depth 1 --filter=blob:none origin main
printf '.github/workflows/*\n' > wf/.git/info/sparse-checkout
git -C wf checkout -q main
```

~400 files in about two seconds. Compare each stored copy byte-for-byte and recompute the git blob
sha as `sha1("blob " + len + "\0" + bytes)` to verify against the API's `.sha` (they must match —
validate the method once before trusting a whole-tree diff).

## 7. When the REST quota is exhausted

`403 API rate limit exceeded` is not a dead end: the run page
`https://github.com/OWNER/REPO/actions/runs/{id}` shows status, job names and conclusions in the DOM,
and `gh run view {id} --log` may still work. Report the exhausted budget with the reset time instead
of retrying the same call.

## 8. Path filters that match nothing are silent

A `paths:` entry whose glob matches no real path behaves exactly like no entry at all — the workflow
simply never runs, and a green run on the commit that *edited the workflow file* tells you nothing.

- Prove a widened filter with a commit that touches **only** the newly-matched path, then require a
  run for that SHA. A commit that also edits the workflow file triggers regardless.
- Check the real tree shape before writing the glob: per-repo directory layouts mean `_state/**` can
  match nothing while `owner/**/_state/**` matches 68 files.
