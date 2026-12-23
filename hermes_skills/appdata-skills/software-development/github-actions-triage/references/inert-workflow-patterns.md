# Workflows that run and do nothing observable

A workflow can be green, on schedule, and inert. Four patterns account for nearly all of it. Each is
cheap to test and each has produced a real finding; test them before reporting a workflow as working
or before proposing a cadence change.

## 1. A `paths:` filter is a claim that the path can change — verify it is tracked

A gate triggered on `on: pull_request: paths: ['<file>']` fires only if that exact path appears in a
diff. If the path is **gitignored**, it never can (short of a force-add), so the gate is decoration
that reads as protection.

```bash
git check-ignore -v <path>        # non-zero output = the filter can never match
```

Measured on a coverage guard: the guarded file was listed in `.gitignore`, the workflow had **zero
runs in the estate window**, and its last completed run was ~196 days old — not because the check
passed, but because it was never triggered.

- The same test catches a typo'd path, a case mismatch, or a path that only exists on a side branch.
- A CI job cannot read an ignored file either, so **moving the trigger does not fix it**. Either
  un-ignore the path (making the gate real) or move the comparison into the writer that owns the file.
- Do not delete the file to "clean up": it is the record that a control was intended. Correct the
  header, state the two real fixes, and leave the decision to the owner.

## 2. A guard with no input is a standby loop

Check whether a workflow's own precondition can ever be satisfied:

```bash
git cat-file -e origin/main:<input path> && echo present || echo "never on main"
```

Measured on a "watchdog": the step began `if [ ! -f <snapshot> ]; then echo "standby mode"; exit 0; fi`
and that snapshot had **never been committed**, so 48 runs/day printed "standby" and stopped. The
tool it calls existed; only its input did not.

- A workflow whose first act is `exit 0` because its input is absent is indistinguishable, in the run
  list, from one that did work. Say so when reporting health.
- Check for the inverse too: `needs:`/`workflow_run` chains where the producer is itself skipped.

## 3. The failure signal must be able to surface — annotation syntax and self-masking

Two independent ways a real detection stays invisible:

**Annotation syntax.** GitHub parses `::warning::message` and `::error::message`. A space before the
second `::` (`::warning ::message`) makes it plain log text — no annotation, no run-page badge.

```bash
grep -n '::warning :' .github/workflows/*.yml      # any hit is an inert annotation
```

Count both spellings in the same file: a workflow that emitted `::warning ::` was its **only**
annotation string (0 valid, 1 malformed), so its detection could never have surfaced even if it fired.

**Self-masking.** A step that warns and then exits 0, especially with `continue-on-error: true`, cannot
alarm. Measured on the same watchdog: both masks present on one step.

- Treat `continue-on-error: true` on a *detector* (vs a best-effort sidecar) as a design question, not
  a style nit. A detector that cannot fail is a log line, not an alarm.
- When a step's stated job is to warn, the deliverable is a rendered annotation and a non-zero exit,
  not the string `warning` appearing somewhere in the log.

## 4. A cadence is justified by a consumer, not by a name

"Watchdog", "monitor", "audit" and "scanner" describe intent, not readership. Before defending or
raising a frequency, trace the workflow's committed output to a file that reads it.

```python
# 1. what does it commit?
import re
t = open('.github/workflows/<wf>.yml', encoding='utf-8').read()
outs = {tok.strip('\'"') for m in re.finditer(r'git add ([^\n;&|]+)', t) for tok in m.group(1).split()
        if not tok.startswith('-') and not any(c in tok for c in '*?$<>')}
# 2. who reads each basename? index the repo once, then count
index = {p: open(p, encoding='utf-8', errors='replace').read() for p in repo_files}
consumers = {o: [p for p, txt in index.items() if os.path.basename(o) in txt and p != wf_path]
             for o in outs}
```

Filter the noise before reading the numbers: `2>/dev/null` and bare directory paths produce thousands
of false hits (`alpha_engine/data/` matches every path under it). Only *file* basenames give a real
consumer count.

Measured on the >=48-runs/day cohort (18 workflows): two files were rewritten 48x/day and read by
**no file in the repo**, while the two busiest workflows wrote a file with ~4,100 references each.
That split is the whole cadence argument — quote it per workflow rather than arguing about the tier.

- A workflow that commits nothing and writes nothing (its product is log text) has no consumer at all;
  that is fine for a diagnostic, but say so instead of counting it as output.
- The same procedure answers "where does this output go" for any producer, and it is off-line: no API.

## Reporting shape

When any of these fire, report: the pattern, the probe that proves it, the measured magnitude (runs/day,
consumer count, days dark), the one part that is unambiguously a bug and was fixed, and the parts that
are policy decisions you deliberately did not change. Fixing the annotation while documenting the
standby state is the right split; changing a cron cadence unilaterally is not.
