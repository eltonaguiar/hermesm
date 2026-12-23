# False-success classes: what a green run hides, and how to prove it

The badge and the commit both answer "did something happen". Neither answers "did every step that matters run, and did its
result get used". These recur, ordered by how often they fool a reviewer who reads only the conclusion.

## 1. `continue-on-error: true` on a write or resolve step
A DB push or outcome resolver marked `continue-on-error` cannot fail the job. The scanner still commits its JSON, so the
commit line looks like proof of health. Count `continue-on-error` occurrences before judging; going 2 -> 0 is the fix.

## 2. `git add <artifact> || true`
Masks a missing artifact behind a shell short-circuit. Grep for `|| true` next to `git add`. The honest fix is an explicit
`::warning title=<wf>::artifact <name> missing`, not `exit 1`, when an empty run legitimately produces nothing.

## 3. A gate reading the wrong field
A threshold comparing a 0-1 field to a 0-100 value (or reading `win_rate` where rows expose `win_rate_pct`) fires on every
row or on none while the job stays green. Read the gate's own verdict line, never the conclusion, whenever the workflow's
product IS a verdict (breaker, tribunal, audit, freshness threshold).

## 4. Comments and dead strings that read like live code
Inside `##[group]Run` blocks the shell echoes the whole script: comments describing a past bug, the SOURCE of a guard
(`print(f'::error::...')`, `echo "::error::..."`, `0) ... ;; 2) ... ;;` case arms). Grepping `::error` counts these and
produces a false RED. An executed failure has no quoting layer and is followed by a non-zero exit or a missing product.

## 5. Products delivered as artifacts, not commits
Upload-only jobs (`Artifact ... successfully uploaded`) have no commit by design; a commit-based heuristic calls them
no-ops. Check the artifact line before concluding "nothing produced".

## 6. Empty-run vs broken-run
`Wrote 0 picks` after enumerating N symbols is an honest zero. The distinguisher is whether the log shows the input set
being enumerated. Do not downgrade a scanner for a legitimate zero, and do not accept a zero when the enumeration is gone.

## 7. Structurally unprovable from logs
A client that prints nothing on success (`lftp`) with cleanup wrapped in `|| echo` leaves you able to prove silence only.
Say INSUFFICIENT_EVIDENCE and name the missing check (verify the remote file's size and timestamp after upload) rather
than inventing a verdict.

## 8. Stale evidence outranking fresh evidence
Two reviews disagree and the older wins because it was read first. Compare RUN IDS, not file mtimes: a review citing an
older run than a later review cannot outrank it. Re-adjudicate from the newest completed run and record both ids.

## 9. Run still in flight
A schedule run with `conclusion: null` has no log zip (download returns a non-zip). Check the workflow's own duration
history before calling it stuck - a 35-60 minute job is slow, not hung - and adjudicate from the last COMPLETED run while
stating which run the verdict describes.

## The rule that covers all nine
A commit or a written file proves the PRODUCER ran; it never proves the consumers did. For any workflow with more than one
write path, read each step's outcome. Three verdicts in one sweep were wrong for exactly this reason - the commit was real
every time, and the failing step sat next to it under `continue-on-error` or behind `|| true`.
