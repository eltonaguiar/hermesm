# Masked step failures: green runs that contain errors

## The mechanism

A `run:` step's exit status is the **last** command's exit code. Without `set -e`
(`set -o pipefail` for pipes), an earlier failing command leaves the step green.
The runner still emits a `##[error]` annotation for it.

GitHub then records, for that step:

```
conclusion: success
outcome:    None
```

and the job and run conclude success. **No API field exposes the failure.** Not
`conclusion`, not `outcome`, not the job summary. Verified repeatedly: a step whose
log ends `##[error]Process completed with exit code 1.` reports success on every field.

## Rules

1. **Never propose a detector keyed on `step.conclusion == "failure"` or `== "timed_out"`.**
   For this class the step's own conclusion is success, so the detector cannot fire. It will
   report `0 findings` across every workflow and look like coverage. A structured field that
   always returns zero is worse than absent — a reader sees "0 masked step failures" and believes it.

2. **If a structured detector reports zero while a text scan reports several, it is dead, not clean.**
   Treat the disagreement as the finding, and retire or redefine the structured detector rather than
trusting its zero.

3. **The only detector for this class is a text scan of the step log.** Keep it, and budget for it:
it is the sole signal that exists.

4. **The text scan needs a content guard, because log-reporting workflows are self-referential.**
   A digest/monitor/auditor workflow whose job is to read other runs' logs will *print* the markers
it found. Those lines look identical to real runner markers. Skip a hit when:
   - the line ends with a backtick or sits inside a markdown fence (a quoted string, not an annotation), or
   - it carries a reporter prefix such as `file.txt: ##[error]...`, or
   - the emitting workflow's declared purpose is to scan or summarise other runs' logs.

5. **Do not try to discriminate by line position.** Real markers sit *mid-log*, not at the step end,
   because the workflow keeps running after the failing command. A "marker must be the last line"
   heuristic fails on genuine cases.

6. **Check the step's own summary before inventing a detector.** If a step's log shows a report
   being published (e.g. a status file written as `YELLOW`) while the step reads green, downstream
   consumers are reading a report from a step the platform says passed.

## The fix belongs in the workflow, not the auditor

The audit finding is the symptom. The disease is the `run:` block. Two shapes:

```yaml
# expects its commands to matter
run: |
  set -euo pipefail
  ...

# genuinely tolerates a failure — say so, in the log
run: |
  cmd || { echo "::warning::cmd failed ($?), continuing: optional enrichment"; true; }
```

Never blanket-`set -e` a workflow. A deliberate continuation must emit `::warning::` (or
`::notice::`) so the log records the intent, and a hard requirement must exit non-zero.

## Classify continuations instead of printing them

`except Exception as e: print(f"[{name}] ERROR: {e}")` records a failure as activity. It is
indistinguishable from a strategy that ran and produced nothing, and the `finally` block that
records timings will count it as having run.

Publish an outcome record instead:

```json
"strategy_outcomes": {"<name>": {"ran": true, "raised": "NameError", "signals": 0}},
"strategies_raised": 10
```

Classify the exception: `NameError`/`AttributeError` are **code defects** and belong in the
artifact as such; a data-shaped `KeyError` is noise. One aggregate counter (`strategies_raised`)
surfaces a whole class on day one; a per-line print into a multi-megabyte log surfaces nothing.

## Intentional red

Some workflows must fail red because an external grant is missing (channel permissions, a token
scope) and the repo cannot close the gap. Those carry a documented reason in their header but
appear in a census identically to a broken workflow. Ask for a machine-readable marker
(`# ci-intentional-red: <reason>`) that the auditor turns into its own INFO class, so a documented
red stops competing with a real one and travels with its reason.

## Verify the fix is in the tree the run checked out

A run that *starts* before a fix commit carries the pre-fix tree even if it finishes after. Proving
"this run exercises the fix" needs both halves:

1. `repos/{owner}/{repo}/actions/runs/{id}` → `.head_sha`
2. `repos/{owner}/{repo}/contents/{path}?ref={head_sha}` → 200 means the file exists at that ref

A 404 means that run is still the old code. Never cite a run's log as evidence for a *new* script
unless the file is present at its head sha.

## Reporting shape

State the class, the count, and the split: real / false-positive / intentional-or-transient /
untested. A bare "N findings" overstates. When the split is 6 real and 1 reporter artefact, say
so in one line, then give the tally table.
