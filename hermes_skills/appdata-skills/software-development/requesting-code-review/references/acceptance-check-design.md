# Designing acceptance checks that cannot be gamed

A gate is only as good as the cheapest way to satisfy it without fixing the defect. These are the
shapes that get gamed in practice, and the replacement for each.

## 1. Grep the code -> run the code

A check that looks for a literal string is defeated by a rename or a reformat, and stays green while
the defect survives.

- Bad: `assert "out[:MAX_VARIANTS]" not in source` -> renaming to `out[:LIMIT]` passes.
- Better: parse the file with `ast`, find the function, reject any sliced `return` inside it.
- Best: import the module and assert the behaviour — a 30-combination grid returns 30 variants, all
  unique. Both layers together catch the reformat *and* the semantic regression.

Same rule for presence checks: "file exists" and "field is non-null on row 0" are not evidence. Require
the field on every row that should have it, and recompute two or three of them from source.

## 2. Never trust a report you did not compute

A generated JSON can be edited to say whatever the check wants. If the gate reads
`report["undated"] == 0`, the fix is one keystroke in the report.

Recompute from the raw input inside the check: count duplicates, undated rows, span violations, or the
missing-field set directly from the source data, then require the report to agree with the recount.
Two numbers that must agree is a real test; one number that must equal a constant is a formality.

## 3. Do not read fields out of a file another process owns

Writing derived columns back into a file that a generator rebuilds means the next rebuild silently
drops them and the check regresses with no code change. Observed: a builder wrote three columns into a
hub JSON, a concurrent page regeneration dropped them, and the gate went red on a later run with
nothing in the diff to explain it.

Rule: each tool owns its artifact. The gate reads the artifact the producing tool owns, and a generator
that consumes it must join at build time rather than persist the join.

## 4. Order classification tests so a gap cannot masquerade

When a check buckets rows, test the "cannot be evaluated" condition first. A stamp dated after the last
available bar is a data-coverage gap; testing weekday first turned it into an "impossible weekend fill"
and produced a headline that had to be withdrawn. Cheap, permanent, and invisible until someone reads
the partial output of a failed run.

## 5. Print the evidence with the verdict

`PASS` / `FAIL` alone cannot be reviewed. Every check emits the value that decided it (`undated=1752
dups=2306 | quarantine=(1752, 2306) | report=(0, 0)`), so a reader can tell a genuine pass from a check
that stopped evaluating. A check that returns early on a missing file must say which file.

## 6. Separate "gate blocked" from "build broken"

A fail-closed gate is supposed to exit nonzero while known-bad work exists. In any pipeline or manifest
that runs gates alongside generators, mark gate steps `expected_exit: any` and record both the exit code
and the artifact hash; otherwise every run reports a failure that is the gate doing its job, and the real
failures get ignored.

## 7. Statistical and aggregate gates need two-sided calibration

A threshold gate can be wrong in both directions:

- **False positives**: feed it pure noise and count passes. A gate that passes noise has no
  discriminating power.
- **Power**: feed it a synthetic input with a known, real effect and require it to pass. A gate that
  rejects a known-good synthetic is a wall, not a filter — and every "nothing qualifies" statement is
  then a statement about the gate.

Run thousands of draws of each, publish both rates, and if power is near zero say so instead of
reporting the rejections as findings. The companion check for bucketed gates: shuffle the bucket labels
within each unit and re-apply the rule; if shuffled labels pass nearly as often, demote the rule to a
diagnostic.

## 8. Reproduce, then prove the reproduction is stable

One command rebuilds every artifact in dependency order and records a **stable hash** per artifact:
strip volatile keys (`generated_at`, `ts`, `last_hash`) and ISO timestamps embedded in HTML before
hashing. Run it twice; the first run after a real change *should* drift, the second must not. A manifest
that shows zero drift on both runs is either not hashing content or not regenerating it.

## 9. Prove the gate by making it fail, not by reading it

A gate that has never been observed failing is untested code. Build an adversarial table of
`(attack -> expected exit code)`, run it on every change, and treat a row that returns the *clean* code as
a finding about the gate, not about the system:

```
clean tree                         -> 0
reformat only                      -> 0
rule edited                        -> 3
rule + lock edited consistently    -> 4
code threshold changed, hashes re-recorded -> 5
```

Two failure shapes this catches that normal review does not: a check **defined but never called** from
`main()` (it reads correctly, imports fine, and returns clean forever), and a check whose failure branch
is unreachable because an earlier layer already exits.

## 10. Put the check before the thing that would repair the condition

A check placed *after* the mutation it is meant to catch can never fire: the same run refreshes the state
and then reports it healthy. Observed shape: a staleness check on an append-only log ran after the append,
so a stale log was extended and the check passed.

Rules of thumb:

- Order is part of the gate: `verify` -> `mutate` -> `record`, never `mutate` -> `verify`.
- If the guard's job is "this never happened", it cannot live inside the thing that makes it happen. A
  monthly job cannot detect its own failure to fire; that needs a separate schedule and a separate code
  path.
- When you layer guards, name the remaining single point of failure explicitly (usually the scheduler or
  the wrapper that launches them) rather than implying coverage you do not have.

## 11. Absence of evidence is not a pass

A check that treats "nothing to inspect" as clean will pass exactly when its own scaffolding is missing.
Observed shapes: `no backup present -> CLEAN` (after a restore deleted the backup), and an empty
observation file reported as "no violations".

- Every "empty" branch must fall back to a different source of truth (the anchor, the manifest, the raw
  input) and be able to return DIRTY.
- Log what the check inspected (`restored 4 file(s)`, `17 inputs hashed`) so a zero-work path is visible.

## 12. Recovery paths are gates too, and they fail silently

A restore/undo path that reports success while doing nothing is worse than none, because it also destroys
the evidence. Observed: a backup keyed with `/` and restored by looking for `_` wrote nothing on Windows,
printed "restored 0 file(s)", and then cleared the backup directory.

- Verify after restoring: hash each file and compare to the manifest; refuse to clear the backup unless
  every file matched, and exit nonzero on any mismatch.
- Normalise path keys once (`os.sep` -> `/`) and use the same normaliser in save, restore and check.
- Persist the pre-mutation bytes **to disk with a manifest** before mutating, not only in a `finally:`
  block; add signal handlers so a hard kill still restores, and a read-only `--check-clean` mode that the
  production path can call without touching the files.
- Never let a test/mutating mode publish artifacts: return early and say so (`test invocation: twin and
  page not written`) instead of emitting a half-built artifact the next stage must reject.
