# The guard-sweep harness

A single script that breaks each guard on purpose, requires the failure, restores, and requires green. It is the
permanent form of the hand-proven mutation. This file is the design contract, not a copy of any one repo's script.

## Case shape

Each case is a function returning `(edits, (check_command, *args))`:

- `edits` is a list of `(path, mutator)` where `mutator` either transforms text (`lambda t: t.replace(...)`) or, for a
  JSON file, mutates the parsed dict;
- a special `("__move__", path)` entry parks a data file aside and restores it from the backup taken by the harness;
- the check is invoked as `<python> <repo>/tools/<check> <args>` with `cwd=<repo>`, so it resolves paths exactly as the
  scheduled job does. Where a guard ships as a separate mode (a `--verify-anchor`-style flag), pass that flag — the
  default run may deliberately skip the branch, and the case will report SURVIVED against a healthy guard.

## What the harness must do per case

1. Run the check **before** mutation and record `clean_before`. A non-zero `clean_before` means the tree is already red —
   the case cannot prove anything. Label that outcome `STATE-RED`, not `PASS` (the guard may be firing for the
   pre-existing reason) and not `SURVIVED` (the guard is not blind) — the tree needs fixing before the case can be judged.
   Measured: a live anchor drifted and every later case against that guard read `clean_before=4`.
2. Apply every edit **read-first**: load the file into a variable, mutate that, then open for write and write it. Never
   `open(path, "w").write(mut(open(path).read()))` — the truncating `open` is evaluated before the read, so the mutator
   sees an empty string, the guard is handed an empty program that exits 0, and the case reports SURVIVED while testing
   nothing. Then assert the file's sha256 actually changed and that the mutated content is non-empty; no change = `NO-OP`,
   empty = harness bug, both failures.
3. Run the check, record `mutated_rc`. Non-zero = caught.
4. Restore every file from bytes saved before the write, delete files the case created, and verify sha256 equals the
   original. A failed restore is a failure of the harness, not a pass.
5. Run the check again and require `restored_rc == 0`.
6. Record `case, tool, expected_rc, clean_before, mutated_rc, restored_rc, caught, restored_ok` into a matrix JSON with
   a `generated_utc` and a `survived` list.

## Case selection

Cover the guards that have actually been wrong, not the ones that are convenient. A useful spread, one per failure class:

| Class | Mutation | Guard |
|---|---|---|
| placeholder | blank a required text field | content floor / reason check |
| dangling reference | point a delegating stub at a non-existent target | reference/claim check |
| undeclared claim | add a script that claims a behaviour with no test | coverage check |
| missing producer | park the file a registration says will be fed | plumbing check |
| wrong shape | append a record violating the registered schema | record validator |
| state violation | set a status that a triggered falsifier forbids | gate/promotion check |
| derived drift | edit the generated artifact by hand | consistency check |
| silent regression | make a nominally-silent script print | behavioural contracts |
| stale deployment | edit a deployed copy away from its manifest hash | deploy audit |

Include the ones with the longest failure history even when they are awkward (anchor/lock/threshold style guards), because
those are the ones that were silently broken before.

## Harness hygiene

- Partial runs (`--only`) must not overwrite the matrix; the last full sweep is the record.
- Meta-test: patch one guard to `return 0` at entry, run its case, require `SURVIVED` + non-zero exit, restore, require
  green. That is the only proof the harness notices a disabled guard.
- Schedule weekly, outside the daily contract, because the harness mutates live files that peers may also be editing.
- Never leave backups behind: assert at the end that no `*.bak*`/`*.mt` files and no created fixtures remain.

## Reporting

Print one line per case with the three return codes and the word `caught`, `SURVIVED` or `STATE-RED`, then a summary
`N of M caught and restored`. Exit non-zero if any case failed, was a NO-OP, was STATE-RED, or failed to restore — and say
which, because they point at different fixes (guard, harness, tree, or filesystem).
