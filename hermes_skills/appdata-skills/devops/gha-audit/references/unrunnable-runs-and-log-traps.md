# Runs you cannot see, and logs that mislead when you can

Most review methods assume a failing run has a log. Two classes break that, and a third set of reading habits makes
correct logs say the wrong thing.

## A run with no jobs has no logs

GitHub creates a run for a workflow file it cannot parse, executes nothing, and marks it `failure` with
`total_count: 0` jobs. Every log-based method is blind: `gh run view --log-failed` returns **0 lines**, the stored
gzip log tree has no entry, and the run looks like an ordinary failure you have not got round to reading.

Causes observed, all arriving through a merge step: **nested conflict markers** (two `<<<<<<< HEAD` in a row, then two
`=======` and two closers) and a **duplicated YAML key** (`PYTHONPATH` twice in `env:` — the file's own comment recorded
that GitHub "refused to start any job").

- **Detect by counting jobs, not by reading logs**: `GET /actions/runs/{id}/jobs` and check `total_count == 0` for every
  failing run in the window. A run id is the only handle a zero-job run gives you.
- **One commit can break many files at once.** Seven workflows in a four-minute window pointed at the same sha, carrying
  87 marker lines between them; the corpus had recorded them as seven separate defects. Always group zero-job failures
  by `head_sha` and report an incident, not a backlog.
- **Parse every workflow file, don't regex it.** `yaml.safe_load` on `.github/workflows/*.yml` fails at the marker line
  and tells you which file is dead; a marker grep does not distinguish a structural marker from one quoted inside a
  string value.
- **A file can be broken only at one commit.** Diff the parse result at the failing sha against `main` before reporting a
  live defect: all nine such files parsed on `main`, so the correct claim was "broken at that commit, repaired since".
- Run the check against the **API**, not only against stored snapshots — a snapshot-based check only sees runs the
  corpus already collected, which is exactly the runs someone was looking at.

## Reading a log correctly

- **`::warning` / `::error` render as `##[warning]` / `##[error]`.** A grep for the literal `::warning` finds nothing and
  reads as "the step never warned". Grep for the rendered form, or for the message text.
- **An ANSI-prefixed line is the runner echoing the command it is about to run**, not output. Lines beginning
  `^[[36;1m` (or `\x1b[36;1m`) are source text; filtering them out is what separates "the script printed this" from
  "the script contains this". This misread produced two false defect reports — the caution exists for `if [...]` blocks
  in a `run:` body, where the echoed script contains the very `::error::` you are hunting.
- **`gh run view --log` concatenates steps; it does not preserve boundaries.** A tail of the output is often the
  *checkout* step's post-section, not the step that failed. Ask `actions/runs/{id}/jobs` which step concluded
  `failure`, then read that step name only.
- **`per_page=100` is a page cap, not a delivery count.** A workflow running 150 times a day cannot show more than 100
  runs in one page; "delivered 98 in 24h" was a measurement of the cap. Page until the count stops growing, or state the
  window you actually asked for.

## The latest failing run is not the run a verdict cites

A verdict names the run that shows the mechanism. The most recent failure is often an unrelated startup failure that
hides it — nine defect rows last failed with zero jobs while every one of their reviews cited a run **with** jobs and a
quoted line.

- Before reclassifying rows by "latest failure", read the note. Sorting rows by latest-failure job count corrupted five
  correct verdicts in a dry run and was caught only because the notes were read first.
- When the note and the run disagree, the note wins until you can point at a log line that contradicts its citation.

## A step that runs on every trigger can fail for one trigger's reason

`if: always()` on a reporting step makes it execute for deploy, resolve and dispatch runs too. A condition only the
scanning trigger can cause — data staleness — then reddens **all** 176 runs/day, including the 24 that cannot affect it.

- **Scope the verdict to the trigger that is accountable**: pass `github.event.schedule` into the step and fail only on
  the scanning cron, warning elsewhere. One step can legitimately have several triggers; its assertion cannot.
- **Prove it per trigger**, not once: extract the step's script and run it against a stale payload with each schedule
  string, asserting exit 1 for the scanning cron and 0 for the rest.

## When a fix looks broken, suspect the test harness first

A behavioural test of an inline script extracted by regex grabbed the **wrong step's** Python (an earlier `python3 -c`
in the same file) and left shell `\"` escapes in place, so all four cases "failed" and the patch looked wrong when the
test was.

- Assert the harness extracted what you think: a marker string from the intended block, and that the script compiles.
- Unescape the shell layer (`\"` → `"`) before running an embedded script; `SyntaxError: unexpected character after line
  continuation character` means you skipped that step, not that the workflow is broken.

## Empty success: a green run with an empty artifact is indistinguishable from a healthy one

A producer that exits 0 having written `picks: []` reports success. Record the reason **in the artifact**, not only in
the log: a `top_probability`, a `floor`, an `empty_reason` field lets every consumer tell "nothing qualified" from "the
scanner is healthy".

- Check the threshold against the **observed distribution** before believing the worker is broken: a threshold of 0.65
  against a maximum score of 0.474 can never fire, and neither can a fallback floor of 0.50. State both numbers
  (threshold, observed max) in the warning.
- When a guard was added to fix "zero output for N days" and the guard's own floor was later raised above the ceiling,
  the regression is in the constant, not the code path — grep the fix's comment for the day count it was written to
  prevent.
