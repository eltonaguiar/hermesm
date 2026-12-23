# Invisible failure signatures

Four defect classes where a run reports success (or failure) while the evidence says the opposite. Each has a
detection step and a confirmation step; none is visible from a run conclusion.

## 1. Zero-job runs — the class no log method can see

A workflow file that cannot be parsed still produces a run. GitHub creates it, parses nothing, executes nothing,
and marks the run `failure` with **no jobs**. There is no job log, so log tails, `--log-failed`, and stored gzip
logs all return nothing and look clean.

**Detect:** `GET /actions/runs/{id}/jobs` and read `total_count`. `0` means the file was never executed.
A snapshot-based check only sees runs the corpus already collected, so a live zero-job run can appear between
snapshots — an API-side scan (list recent runs, take the failures, ask each for its job count) is the only
complete detector. Bound it (`--pages`, `--max-job-lookups`) and give it exit codes 0 clean / 1 findings /
2 could-not-evaluate, so an unreachable API never reads as clean.

**Causes seen:** nested conflict markers (two `<<<<<<<` openers, two closers) and a duplicated YAML key in the
same mapping. Both arrive through a merge step. Confirm by `git show <sha>:<file>` + `yaml.safe_load` — a parse
error names the line.

**Dispatch constraint:** `workflow_dispatch` is resolved against the **default branch**. A brand-new workflow
cannot be dispatched from its feature branch (`HTTP 404 ... not found on the default branch`), so it cannot be
validated pre-merge. Merge, dispatch on the default branch, and say so — do not relabel a branch run as post-merge.

## 2. Reading the log: the annotation and the echo

- `::warning` / `::error` written by the workflow are rendered by the runner as `##[warning]` / `##[error]`.
  Grepping a downloaded log for the literal `::warning` finds nothing even when the warning fired.
- A `run:` block appears twice: once as the shell echoing the script (lines prefixed with an ANSI escape such as
  `^[[36;1m`), once as real output. Filter echo lines out before concluding anything — a warning echoed inside a
  script body is not evidence the warning was emitted.
- Step output is concatenated per step, not per job order; the last lines of `--log` can belong to a cleanup step.
  Ask `/runs/{id}/jobs` which step failed, then read that step.

## 3. Masking shapes: `|| echo "<reassuring message>"`

The dangerous mask is not `|| true`. It is a fallback that prints the message the **success** path would print:

```bash
python tracker.py || echo "No active picks to track"
```

If `tracker.py` already prints that line and exits 0 when there is genuinely nothing to do, the `||` branch can
**only** fire on a crash — and then it reports success with a reassuring message. A pipeline that stopped working
becomes indistinguishable from one with an empty queue.

**Check before removing:** find the script's own empty-case print and its exit code. If it exits 0 on empty, the
`||` is a pure mask and deleting it is safe; if it exits non-zero on empty, replace with an explicit branch, not
deletion. Then validate with a real run and quote the line the **script** printed.

**Leave alone:** `cp ... 2>/dev/null || true` (the file may legitimately not exist yet) and notification posts
(`curl ... || true`) — those mask an optional-file or notification path, not a data path.

`continue-on-error: true` on a data step is the same defect in YAML form; `grep -c` them per workflow and rank
candidates by count, but read the failing step before removing one — unmasking a currently-failing step turns the
workflow red, which is correct but needs the diagnosis attached.

## 4. Empty producer / threshold above the attainable range

A scanner whose floor sits above the model's own ceiling emits nothing forever while reporting success. Signature:
0 picks, max observed score < floor, and a model whose own test metrics show zero precision/recall at the chosen
operating point.

**Diagnose from the run's own output**, not from the code: the printed candidate table gives the observed maximum,
the header gives the threshold, and each filter step can be evaluated by hand (`sell_threshold = max(t - 0.05, 0.15)`
empty → relative floor `<floor>` empty → `return []`).

**Beware the fix that re-broke it:** a fallback threshold can be "raised" above the ceiling it was meant to rescue.
Look for a comment recording an earlier occurrence ("0 picks for N days") — recurrence is strong evidence of the
class.

**Fix shape:** do not silently lower a threshold — that is an owner decision with money implications. Make the
emptiness legible instead: emit a warning naming the threshold, the floor and the observed maximum, and persist
`top_probability` / `relative_floor` / `empty_reason` into the producer's output file so every consumer can tell
"nothing qualified" from "producer healthy".

## 5. A retry loop that falls through

```bash
for i in 1 2 3 4 5; do
  bash .github/scripts/safe_push.sh && break
  echo "Push attempt $i failed, retrying..."
  sleep $((i * 3))
done
```

After five failures the loop ends with the exit status of the last `sleep` — **0** — so the step goes green and the
work it was trying to push is discarded. The retry succeeding is what hides it: a loop that recovers on attempt 2
looks exactly like a loop that always works.

**Detect:** grep for `&& break` inside a `for`/`while` with no failure path after the loop, and count how many
workflows share the body. One instance is a bug; dozens of near-identical bodies are a class, and the count is a
floor (a pattern match is not a proven defect — read one before claiming the population).

**Confirm with a stub, since CI cannot produce the failure:** extract the loop into a temp script with a
`fake_push.sh` that always exits 1. The old shape exits **0**; the fixed shape exits **1**. That reproduction is
the evidence, and it is stronger than a green run — the old form cannot fail, so no green run ever showed it.

**Fix:** a flag (`pushed=0`), `if cmd; then pushed=1; break; fi` inside the loop, and after it
`if [ "${pushed:-0}" -ne 1 ]; then echo "::error::…"; exit 1; fi` naming what was lost. Say plainly that the
failure path was proven by the stub rather than by a red run.

## Waiting on runs without killing the session

Polling inside one code cell for more than a few minutes kills the interpreter and loses state. Sleep in
foreground slices of ~180-240 s per cell and re-check; a 5-minute cell that polls is a guaranteed timeout.
