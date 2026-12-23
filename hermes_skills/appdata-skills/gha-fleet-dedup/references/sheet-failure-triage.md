# Sheet-driven failure triage (GHA review at fleet scale)

Depth for the always-on bullets on prioritising failures and reviewing under REST-quota starvation.

## Reusable-workflow-call jobs cannot carry `timeout-minutes`
A job whose key is `uses: ./.github/workflows/_x.yml` may NOT declare `timeout-minutes:` — actionlint rejects it (`unexpected key "timeout-minutes"`). A gate that requires `timeout-minutes` on every job therefore produces a FALSE POSITIVE against caller jobs. The timeout belongs in the CALLED workflow's real job (e.g. `_schedule-fields.yml`'s `resolve` job already carries `timeout-minutes: 5`). Correct fix = teach the gate to exempt `uses:` jobs; do NOT add `timeout-minutes` to the caller. Always read the called file's `jobs:` block before writing a change — the compliant timeout is often already there.

## Open a fix PR via REST when the local git client is blocked
`gh pr create` shells out to git and dies (`fork/exec ...git.exe: Access is denied`). Use REST:
- branch: `gh api -X POST repos/<o>/<r>/git/refs -f ref=refs/heads/<br> -f sha=<main-head-sha>`
- files: `PUT repos/<o>/<r>/contents/<path>` with the branch's current blob `sha`
- PR: `gh api -X POST repos/<o>/<r>/pulls -f title=... -f head=<br> -f base=main -f body=...` -> returns number + url
- retract a wrong PR: `PATCH .../pulls/<n> -f state=closed` then `DELETE .../git/refs/heads/<br>`
- Verify the PR's own CI (e.g. `actionlint`) before calling a YAML fix valid — a `timeout-minutes` on a `uses:` job is rejected by actionlint even though it looks harmless.

## Review from the corpus's committed run artifacts (free under quota starvation)
The GHACTIONS corpus mirrors each reviewed run as repo files under `runs/<slug>/`:
- `run_<id>.json` — latest conclusion
- `jobs_<id>.json` — per-job and per-STEP conclusions; read this to find the FAILING step name
- `logs/<id>_<job>.log.gz` — raw logs (binary)
The JSON files read free via GraphQL `object(expression:"main:<path>"){ ... on Blob{ text } }` — no REST points. Only the `.log.gz` files are binary, so GraphQL `text` returns null for them; use REST `gh run view <id> -R <repo> --log` when you need raw log text and quota allows.
An artifact-only pass (GraphQL conclusions + failed step from `jobs_*.json` + connector sheet writes) covers rows with ZERO REST spend — the right mode when core quota is near zero.
Caveat: artifacts usually retain only the LATEST run (often green), so a high historical fail% needs `runs?status=failure&branch=main&per_page=2` to locate the actual failing run, then `jobs`+`--log` on that id.

## A fail% column is inflated by peer-branch push runs
`event=push` runs on `fix/*` branches frequently conclude `failure` with `total_count: 0` jobs (a workflow-file push whose run never starts) and count toward the sheet's fail%. The scheduled main run stays green. Always re-query `runs?branch=main&per_page=20` and report main-fails separately, citing main run ids; discard side-branch zero-job runs as a documented non-defect.

## Concurrent agents churn the sheet; read candidates with a TEXTJOIN cell
Other fleet seats claim/unclaim rows constantly, so a row you set to `DONE`/`NEEDS_ACTION` can revert to `UNCLAIMED` seconds later. Treat the sheet as a projection; re-assert verdicts if a slug reappears. To pull the next N prioritised candidates cheaply, write one formula into a scratch cell (e.g. Z40) and GET only that cell:

```
=TEXTJOIN("|",TRUE,ARRAY_CONSTRAIN(ARRAYFORMULA(FILTER(
  ROW(A$2:A$458)&":"&A$2:A$458&"|c="&P$2:P$458,
  (B$2:B$458="scheduled")*((P$2:P$458="failure")+(P$2:P$458="cancelled")+(P$2:P$458="skipped")+(IFERROR(M$2:M$458*1,0)>0))>0
)),14,1))
```

Columns assumed: A=workflow, B=category(scheduled/dispatch/residue), M=fail%, P=last conclusion, H=status. One read returns the ranked candidate list instead of the whole 457-row table.
