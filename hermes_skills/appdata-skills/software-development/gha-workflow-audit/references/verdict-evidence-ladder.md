# Verdict evidence ladder (what actually justifies GREEN / SILENT_FAILURE)

The failure this prevents: a run concludes `success`, the log contains a commit line or a written file, and the workflow
gets GREEN — while the thing it exists to do never happened. Grade from the artefact the workflow is FOR, not from the
badge and not from "something was written".

## The ladder, strongest first

1. **The product exists and its consumer ran.** A commit proves the producer ran. For anything with more than one write
   path (scanner + DB push + resolver + notifier), each path needs its own outcome line. Two real shapes: a gate that
   read `win_rate` while the rows carried `win_rate_pct` and compared it to a 0.45 threshold on a 0–100 field, so it
   reported 0% for everything and never failed; and two steps under `continue-on-error` (a DB push and an outcome
   resolver) whose failures could not reach the conclusion at all.
2. **A counted write.** `upserted N rows`, `wrote 75 owned rows, preserved 74 foreign rows`, `Saved 12 picks`.
3. **A commit subject that carries the numbers** (`48 scanned → 5 active, 15 next-best`). Best-in-class because the
   log line is self-explaining later.
4. **An uploaded artifact.** Valid product, but invisible to any commit-based heuristic — do not call such a job a
   no-op (`Artifact … successfully uploaded! Final size is 6041 bytes`).
5. **The run concluded success.** Weakest. Never sufficient alone.

## Lines that are NOT failures

- **`::error` strings that are the SOURCE of a guard being echoed**, because the step script is printed before it runs.
  Tell them apart by shape: `print(f"::error title=...::...")`, `echo "::error::..."`, or a `case ... in` arm sits inside
  the echoed block; a real one appears as `##[error]` with no surrounding source. Counting `::error` occurrences produces
  false REDs at scale.
- **Comments describing an old bug**, inside a `##[group]Run` block: `# "... No module named 'yfinance'" and then
  exited 1 ...` next to the step that now installs it.
- **A `Traceback` inside a caught call**: the job stays green and the analysis module silently produces nothing. That is
  not a failure of the job, but it IS a defect worth naming.
- **A Retry guard's own message** (`Failed to push ... after 3 attempts`) when a later commit line shows the push landed.

## Verdict vocabulary that keeps the difference visible

- `GREEN_VERIFIED` — product seen.
- `SILENT_FAILURE` — green, product absent or explicitly skipped (`not found - skipping`, `Generated 0 picks` with no
  file).
- `MASKED` — green, and one component is silently dead while another keeps the badge honest (missing ML dependency, a
  missing asset-class module, a swallowed traceback).
- `PARTIAL_PUBLISH` — work done, the publish step failed, job stayed green (`All 8 push attempts failed` logged as
  "non-fatal").
- `INSUFFICIENT_EVIDENCE` — log carries runner boilerplate and no step output. Silence is not health.
- `BY_DESIGN` / `NEVER_RAN` — cannot run: `disabled_manually` in the Actions API, or no workflow record exists at all
  (file removed/retired). Check `state` from the workflows list before grading these; a fleet can show dozens of
  "unclaimed" rows that are unrunnable rather than unreviewed.

## Zero results need a denominator

`0 picks` is an honest zero only if the log names how much was examined (`Scan complete: 0 picks from 40 symbols`).
`Wrote 0 picks` after 20 scanned symbols is GREEN-with-an-honest-zero; the same line with no scan evidence is
SILENT_FAILURE. A regex that flags `0 rows` will also condemn working jobs — one refresh had 274 of its 350 upsert lines
carrying real row counts while a naive scan saw 76 "0 rows" hits.

## Stale evidence loses to fresh runs

When two reviews disagree, compare **run ids**, not file timestamps or who wrote last. A review citing an older run than a
later one is not counter-evidence — two workflows flipped GREEN→ once the newer run was read, and one flipped the other
way after a merged fix. Also re-check the tree before filing a defect: a RED is a statement about a run, not about
`main`, and the guard may already be committed.
