# Settling a disputed verdict from the run log

When two committed reviews disagree, the run badge cannot break the tie — only a quoted log line can. This is
the procedure for turning `verdict_disputed` into a settled verdict, and the catalogue of things that look like
failures in a log but are not.

## Step 0 — resolve slug to workflow id, never to a path

`GET /repos/{o}/{r}/actions/workflows?per_page=100&page=N` returns `{total_count, workflows[{id, path, state}]}`.
That list is the only trustworthy slug→id map:

- **Page until `len(fetched) == total_count`.** A 435-workflow repo is 5 pages. Stopping at page 2 made every
  lookup report "not found in Actions", which reads exactly like *deleted or disabled*. Assert the count.
- **The path is case-sensitive.** A slug is lowercased while the file is not
  (`rapid-validation-CLAUDECODE_Feb152026.yml`), and `.../workflows/rapid-validation-claudecode_feb152026.yml/runs`
  returns **404**. Match `basename(path).lower() == f"{slug}.yml".lower()` against the list instead.
- Then address runs by **`workflow_id`**, not by the `.yml` path.

## Step 1 — pick the run you are judging

Newest *completed* `event=schedule` run on `main`. Two traps:

- **`conclusion: null` means in flight, not broken.** Its `/logs` endpoint returns a body that is not a zip — that
  is an unfinished run, not corruption. Stop calling the log corrupt after the second identical failure.
- **Check the workflow's own duration history before calling a run stuck.** Runs of 35–60 minutes are ordinary for
  a heavy engine; a run 50 minutes in with `updated_at` frozen near `run_started_at` is normal. If the newest run is
  in flight, judge the last completed one and say so in the review.

## Step 2 — the false-positive catalogue

These patterns make a healthy run look dead. Each one has a discriminator that settles it.

| looks like a failure | what it actually is | discriminator |
|---|---|---|
| `echo "::error::..."` / `print(f"::error ...")` inside a `##[group]Run` block | the guard's **source** being echoed | did the same run reach a commit or a write? |
| `# "...No module named 'x'"` | a **comment** documenting an already-fixed bug | `Collecting x` / `Using cached x-…whl` + a commit |
| `0) echo "::notice ...";; 2) echo "::error ...";;` | **case arms** of a shell script, all printed | the one `##[notice]`/`##[error]` line the step actually emitted |
| `\|\| { echo "::error::failed after N attempts"; exit 1; }` | a retry guard, never taken | run `conclusion`, and the commit that followed |
| `Failed to push ... (safe_push exhausted its budget)` | guard text; the push retried and landed | presence of `[main <sha>]` |

A reviewer who greps `::error` and counts hits will invert these. The rule: **an `::error` line is a failure only
when the run's own conclusion, or the absence of its product, says so.**

## Step 3 — the mirror image: green but empty

Look for the product, not the absence of errors:

- `Synced 0 active picks` / `Wrote 0 resolved picks` / `signals=0 saved=0` after a scan that saw real input → the
  pipeline is empty. `SILENT_FAILURE` when that is the whole deliverable; `MASKED` when a sibling component keeps
  the job green.
- `not found — skipping (opt-in sidecar)` / `skipped` → the step that gives the workflow its name never ran.
- A traceback caught by a runner (`result = run_func()` inside a `try`) → one analysis module produced nothing while
  the job stayed green. `MASKED`, and name the module.
- `DB sync failed: (1064, ...)` beside `Complete: N trades` → partial write. Name which counter is zero.

A scanner that prints `scanned=66 signals=0 saved=0` is an **honest zero** and can be `GREEN_VERIFIED` — the
finding is the ratio, not the verdict. Distinguish "looked and found nothing" from "never looked".

## Step 4 — products that are not commits

Artifact uploads are the deliverable for timing/digest workflows:

```
Artifact <name>.zip successfully finalized. Artifact ID <id>
Artifact <name> has been successfully uploaded! Final size is 6041 bytes.
```

A commit-based heuristic (`commits == 0 → no-op`) marks these as nothing-happened. Check artifact lines before
concluding a run produced nothing, and say `artifact` rather than `commit` in the evidence.

## Step 5 — stale evidence loses to newer run ids

A `REVIEW-EVIDENCE-*.md` file is not authoritative because of its name. Files can cite **older** runs than a later
review of the same workflow — one cited 48163899979 while the current run was 48419198014, another cited 48169651935
against 48424557588. Both were `SILENT_FAILURE` from the stale run and `GREEN_VERIFIED` once the newer run was read.

> **Compare run ids, not file mtimes and not filenames.** Run ids grow monotonically, so the larger id is the newer
evidence. A verdict built on the older id is a false regression and should be reversed in place, with the old run
id named in the review.

## Step 6 — fill verdict-less claims with explicit precedence

Claims keep arriving `status=done` with no verdict (peers create them faster than they evidence them). Choose the
review to inherit from, in this order:

1. authored by the same seat that holds the claim,
2. cites a run id,
3. more quoted log evidence (count backticks and `##[error]`/`##[notice]` occurrences),
4. longer.

Record `backfill_note` saying which rule won. If the candidate reviews disagree, set `verdict_disputed: true` and
write `verdict_alternatives[]` with each candidate's verdict, source path, quote count and whether it cites a run —
**never silently pick one**. Silent picks are how the corpus acquires verdicts nobody can defend.

## Step 7 — write it

Claim fields: `verdict`, `evidence` (path to the review), `verdict_disputed: false`,
`verdict_adjudicated_by`, `verdict_adjudicated_at`, `run_ids`, and
`verdict_adjudication: {run_id, log_line, method}`.

Review file: the verdict, **why the competing verdict is wrong**, and the quoted deciding line. State when the
right answer is neither of the two disputed tokens (`RED` vs `SILENT_FAILURE` resolved to `MASKED` because the job
was green and the product partly there).

## Mechanical classification is triage, never the verdict

A regex over (commits, write lines, fail markers) is useful for ranking candidates and useless for deciding. Used
as a decider it called runs `GREEN` that carried a live `TypeError` and a SQL `1064`, and counted guard-source
echoes as failures on six others. Use the counts to choose what to read; decide by reading the line, and quote it.
