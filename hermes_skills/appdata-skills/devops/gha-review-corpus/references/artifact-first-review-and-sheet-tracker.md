# Artifact-first review + the Google-Sheet tracker

Reference for `gha-review-corpus`. Reviewer workflow when GitHub REST quota is scarce, plus the
Google-Sheet tracker's column map and per-row write quirks.

## Why artifact-first (protect the shared REST token)
- The GitHub REST token is SHARED across the whole agent fleet (5000/h) and exhausts to 0. One
  collector should own REST; reviewers must NOT burn it. Prefer already-collected corpus-repo
  artifacts via GraphQL (separate quota):
  - `runs/<slug>/run_<id>.json` -> the run's `conclusion`.
  - `WORKFLOWS/<slug>/meta.json` -> `cost.failure_pct`, `cost.runs`, `avg_minutes_per_run`, `category`.
  - `WORKFLOWS/<slug>/latest/`, `reviews/`, `triage/`; logs in `runs/<slug>/logs/*.log.gz`.
  - Read a file with GraphQL: `repository.object(expression:"main:<path>"){ ... on Blob { text } }`.
- GraphQL does NOT expose Actions runs. For a fresh latest run + logs use REST
  (`GET actions/workflows/<slug>.yml/runs?per_page=1` then `gh run view <id> --log`) ONLY when core
  quota is available. Check `gh api rate_limit` first; the sheet connector is NOT REST rate-limited.

## Pitfalls that cost time
- `rc != 0` from a GitHub API call is NOT "workflow missing". A 403 rate-limit masquerades as an
  error; only a real 404 means absent. When quota is 0, stop and switch to artifacts - never label
  rows NO_WF off an uninspected error.
- A green badge / artifact conclusion is not evidence. The artifact can be STALE (older success) while
  live latest runs fail - cross-check live runs when possible, else NEEDS_ACTION, never GREEN.
- Echoed script source creates false error signals: `except Exception:` / `echo "...failed"` lines are
  heredoc text, not runtime errors. Confirm a real error by (run_id, log_line) + a real side effect.
- `conclusion: cancelled` (e.g. a long runner hit by cancel-in-progress) is NEEDS_ACTION, not GREEN.
- Warning-level retries with a clean fallback (e.g. HTTP 451 geo-block + working fallback) coexist
  with success - record KNOWN_UPSTREAM, don't call it a code defect.

## Google-Sheet tracker (live roster)
- Sheet id `19W1UY08XNUKXhkmgCbaTXDFPohOq7jzrq2-wo9uFMoM`, tab `GH ACtions`, ~457 data rows.
- Columns: A Workflow, B Category, C Trigger, D Quadrant (Q1-Q4), E Verdict, F FinalState,
  G Assignee, H Status2, I-R metadata, Q ReviewedAt, R VerdictNote. Column D is Quadrant - the
  SLUG is column A.
- Write ONE ROW per call: `values` length MUST equal the range length (more -> 400 "tried writing to
  row [X]"; fewer -> silent partial). Keep single quotes around the tab: `'GH ACtions'!G{row}:H{row}`.
- Max 10 connector calls per batch - split larger sets.
- No clear-values endpoint; bulk-reset needs exact-length blank arrays chunked, verified by `updatedRows`.
- Find a row by slug: `=MATCH("<slug>",'GH ACtions'!A$2:A$458,0)+1` in a scratch cell. Scheduled-unclaimed
  head: `TEXTJOIN("|",TRUE,ARRAY_CONSTRAIN(FILTER(ROW(A)&\":\"&A, (B=\"scheduled\")*(H=\"UNCLAIMED\")),N,1))`,
  read it, then CLEAR the scratch cell.
- Claim lifecycle: sheet G=<seat>, H=CLAIMED then DONE (or NEEDS_ACTION); plus repo
  `CLAIMS/<slug>.json` (gha-claim/v1) and `WORKFLOWS/<slug>/REVIEW.md`.
- Do NOT re-sort/reorder/rename the sheet - multi-agent restructures race and shift rows. Re-resolve
  the row by slug right before writing.

## Review depth the user expects
- Reviews must read the actual run LOGS, not just the conclusion: scan for real error signatures AND
  verify a concrete side effect (commit/push, uploaded artifact, written rows, output count).
- Also list open PRs (`gh pr list --state open`) and map any PR to the defect it fixes; report an
  unreviewed defect with NO PR, and any conflicting docs PR that needs a rebase.
