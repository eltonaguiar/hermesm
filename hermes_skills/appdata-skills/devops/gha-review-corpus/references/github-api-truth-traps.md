# GitHub API truth traps

Every item here produced a confidently wrong number or a wrong "the deploy failed" claim in a real
review. Read the trap, then the command that avoids it.

## 1. `total_count` ignores the `status` filter

`/repos/R/actions/runs?status=in_progress&per_page=1` reported `total_count: 67` while the same filter
with `per_page=100` listed **17** runs. The filtered LIST is the truth; `total_count` on this endpoint is
not filtered. Never quote it as backlog size — page the list and count.

## 2. A `queued` run can be an uncancellable orphan

Four runs read `status: queued` for ~44 h with **zero jobs**; `POST /actions/runs/{id}/cancel` answered
**409 "Cannot cancel a workflow run that has not been queued yet"**, and all four workflows had run
successfully many times since. Treat a queued run as real only when jobs are attached AND its age is
plausible for that workflow; otherwise it is an orphan record that keeps every queue metric nonzero
forever. Probe: `gh api repos/R/actions/runs/<id>/jobs` — `[]` plus a stale `created_at` is the tell.

## 3. The contents API truncates above 1 MB — a 0-byte read is not an empty file

```
GET /repos/R/contents/audit_dashboard/index.html
  size      = 1458586
  encoding  = "none"      <-- base64 expected
  content   = ""          <-- decodes to zero bytes
GET /repos/R/contents/.../competition-slim.json   (743 KB)
  encoding  = "base64"    content len = 1007505
```

Above 1 MB the response is internally inconsistent: `size` is truthful, `encoding` is not `base64`, and
`content` is empty. Decoding it yields a string that looks exactly like a committed empty file whose own
`size` contradicts it. This misreported a working deploy as a failed publish — two large files "differed"
from the live site only because the "local" bytes were empty.

Fetch real bytes instead:

```
https://raw.githubusercontent.com/<owner>/<repo>/<ref>/<path>
gh api repos/R/git/blobs/<sha> --jq '.content' | base64 -d
```

Rule: any hash/size comparison on a repo file goes through raw or blobs, never through `/contents`.
A `size` in the response is the only trustworthy field there.

## 4. `?workflow_id=` on `/actions/runs` is ignored

`/repos/R/actions/runs?workflow_id=<id>` returns a repo-wide snapshot. Per-workflow counts must come from
`/repos/R/actions/workflows/<id>/runs?per_page=N`, one call per workflow, or from a page of repo-wide runs
that you group by `workflow_id` yourself.

## 5. Compare like with like: branch and event class

A record of "last run on main" compared against "newest run of any kind" reports false staleness. A
`pull_request`-only gate legitimately has no main-branch run since it was last dispatched manually; its
newer runs are on PR heads, which is a different population, not a lag. Before calling a record stale:

```
gh api repos/R/actions/runs?branch=main&per_page=100   # main-only window, group by workflow_id
```

Same rule for verification after a merge: a merge-triggered run can be **cancelled by a newer push**. The
successor commit's green run proves "a tree containing the merge passes" — say that, and do not claim the
merge commit's own run was green when it was cancelled.

## 6. Offline consumer index (no API quota)

To answer "does anything read this artefact" without spending REST calls, keep a code-only sparse clone
and grep it:

```
git clone --depth 1 --filter=blob:none --no-checkout <url> <dir>
git -C <dir> sparse-checkout init --cone
git -C <dir> sparse-checkout set tools audit_trail alpha_engine scripts
# 3.2k files / ~47 MB / ~27 s; blobs fetch on demand
git -C <dir> checkout main
```

Three rules make the resulting number trustworthy:

1. **Exclude artefacts the workflow uploads to a site.** A deploy workflow "wrote" 196 files and 58 looked
   unread — they were HTML/JSON pushed over FTP, consumed by browsers. Restrict the candidate set to
   `git add`-ed data paths that the same YAML does not also `put`/`curl -T`.
2. **Test the directory, not only the basename.** A loader can read a folder wholesale (`iterdir`, a source
   list of `dir/<name>_picks.json`). Grep for the parent directory too — a basename-only pass reported 40
   orphaned producers that collapsed to 1 once directory-level loaders were counted.
3. **Exclude the producer from its own search.** Its own `git add <path>` line matches the basename, so a
   naive "does anything mention this file" test marks every producer consumed.

State the scope of any negative ("not found in the paths I hold"), and cross-check a single suspect with the
search API before publishing it.

## 7. Default page size silently truncates a list — "absent" from one call is not absent

`gh api repos/OWNER/REPO/actions/secrets` returns **30 items per page** while the same response's
`total_count` reports the real total (99 here). Reading `.secrets[].name` from that unpaginated call drops 69
entries, so a secret that exists looks missing and the verdict inverts. Measured case: the list appeared to
lack `TORONTOEVENT_DB_USER` / `TORONTOEVENT_DB_PASS`, which does exist and was written
`2026-12-11T14:59:15Z` — the "missing secret" hypothesis was one flag away from being published as fact.

Rule: pass `?per_page=100` (or `--paginate`) on every list endpoint, then assert `listed == total_count`
and copy that pair into the evidence. Same trap on `/pulls/<n>/reviews`, `/issues/<n>/comments`,
`/actions/runs`, `/actions/workflows` and any `gh ... list` output that can exceed 30. A dedupe count
built on a truncated list is wrong by exactly the truncated amount, and it will be wrong in the direction
that makes a clean repo look broken.

## 8. When REST quota is 0

`gh api /rate_limit` reports `core.remaining`. At 0, every `gh api` call returns 403 with a request id and
timestamp; `gh run view` fails the same way. Do not fabricate a citation: a run page's summary ("Success,
2 jobs completed") is not a log line, and the corpus rubric requires a cited log line. Either wait for the
reset or record the finding as pending and say so. The job-log page lazy-loads its log through an
authenticated fetch and often renders only a 60-line shell in a headless browser, so it is not a reliable
quota-free substitute for the log API.
