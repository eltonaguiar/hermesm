# Registered-claim guard stack

How to turn one analytical claim into something a machine can refute, and how to prove the refutation
machinery actually runs. Built for a momentum/drawdown claim on the antigravity review repo; the shape
transfers to any "this rule beats that benchmark" claim that has to survive being checked by someone else.

## Layers and what each one catches

| layer | file | catches |
|---|---|---|
| rule + falsifier text | `docs/strategy_hub/prereg_<claim>.json` | the human-readable statement of what would refute it |
| lock | `prereg_<claim>.lock.json` | rule edited without updating the lock (exit 3) |
| anchor | `prereg_<claim>.anchor.json` (+ a copy outside the repo) | rule AND lock edited together, and code swapped (exit 4) |
| thresholds | `THRESHOLDS` dict inside the monitor | the number that decides WITHDRAWN changed in code only (exit 5) |
| numbers | cron wrapper | the monthly run refusing to emit anything when a layer is red |

Exit-code contract (keep it stable, it is the API):
`0` OK · `1` falsifier alert / WITHDRAWN · `3` rule vs lock · `4` anchor mismatch · `5` code thresholds vs registration.

**Order matters: check the anchor BEFORE the lock.** A lock failure exits 3 and masks the anchor verdict,
so a consistent rule+lock rewrite reports "rule edited" instead of "anchor mismatch". Write the anchor check
first in the entrypoint and test that a consistent rewrite returns 4, not 3.

## Re-anchor procedure (any deliberate code change)

1. change the code
2. re-pin the code sha256 inside the prereg's `monitor.checksums`
3. re-pin `code_sha256` AND `rule_hash` in the anchor, with a `re_anchor_reason`
4. `--verify-anchor` must return 0, and the plain run must still return 0

Skipping step 2 makes the monitor exit on checksum drift; skipping step 3 leaves the anchor red. Both look
like "the guard is broken" and neither is.

## Prove each layer by breaking it (the only real test)

A guard whose only evidence is a green run is untested. Author the attack that SHOULD fire, then assert the
specific exit code:

- whitespace-only reformat of the prereg → must stay 0 (canonicalise before hashing; a re-indent is not an edit)
- edit the rule only → 3
- edit rule AND lock consistently → 4 (this is the case the lock alone cannot see)
- change `THRESHOLDS` and re-record every hash → 5 (this is the case the anchor alone cannot see, because it
  hashes JSON, not the numbers inside the code)
- clean tree → 0, and the wrapper still prints its one-line status

Ship it as ONE script (`tools/test_monitor_guards.py`) that mutates the real files and restores them, so a
future agent re-verifies in one command instead of hand-editing five files again.

## A mutating self-test must survive being killed

- Copy the guarded files to `.guard_backup/` with a sha256 manifest BEFORE the first mutation.
- Install `SIGINT`/`SIGTERM` handlers that restore and exit 130; keep the `finally` restore as well.
- `--restore` must verify each file's hash after writing and KEEP the backup if any failed; never report
  success it did not achieve (path-separator mismatch is the classic silent no-op: keys with backslashes,
  lookups with underscores, `restored 0` reported as success).
- `--check-clean` is read-only and must NOT treat "no backup present" as clean — fall back to verifying
  against the anchor and be able to say DIRTY.
- Prove it: launch the suite, kill it mid-run (timing matters — sweep delays until the kill lands after the
  first mutation), then assert `--check-clean` says DIRTY, `--restore` restores and verifies, and the anchor
  returns 0 again.

## A pre-flight that calls the thing it guards is a cycle

The wrapper ran the guard suite, and the suite's last step runs the wrapper to prove the tree is restored:
mutual recursion, a dead cell, runaway child processes, and an interrupted suite that left the
registration edited. Fix with an env flag (`HERMES_SKIP_GUARD_SUITE=1`) set by the caller and honoured by
the callee, in BOTH directions, plus a read-only `--check-clean` mode for the scheduled job so the monthly
run never mutates what it audits.

## Fail loudly when the artefact cannot be produced

Anything that writes the status twin or the page must return non-zero on failure, not `print(exc)` and
continue. A wrapper that exits 0 having written nothing is indistinguishable from success to every cron
dashboard on the machine.

## Make the claim readable, generated from tool output

A machine-checkable claim nobody can read is not evidence. Render a status page from the tools' own output:
`tools/render_momentum_status.py` runs the verification, parses the wrapper's status line and the suite
rows, and refuses to write if any layer returns non-zero (so a stale page cannot advertise a green state it
did not observe). The monthly wrapper writes a JSON twin (status line, guard rows, code hashes, anchor rc)
and then calls the renderer with `--from-json`, which does no subprocess work — that is how the page stays
fresh without re-introducing the wrapper↔suite recursion.

State on the page what the claim is NOT. The surviving claim was drawdown defence (−21.7% vs SPY −50.8%
max DD), never return (CAGR 12.4–12.6% vs SPY 10.8% and drifting between runs on unchanged inputs — see
below), so the page says so in one sentence above the numbers.

## Append-only logs need a correction convention, not rewrites

An append-only monthly log (e.g. `forward_log.jsonl`) records a line per month and never rewrites it. When a window or method change makes an already-recorded month stale, the log must not be edited, and it must not report a permanent DIFFERS warning on every later run (that reads as a defect to the next agent). The convention:

- **Append a superseding record** keyed by the same `as_of`, carrying `supersedes: true` and a `reason` naming the change (window/method/convention). Idempotent: only one correction per month.
- **`--show` renders the chain**: the original line is marked `[SUPERSEDED by correction]` and the correction prints beneath it with the reason plus the old/new headline numbers, so a reader sees both the original audited value and why it was superseded.
- **`--check` judges staleness against the newest non-supersede record** — a corrected month is resolved, not drift, so the check stays green.
- **Counts exclude corrections**: the wrapper's forward-log month count must count only non-supersede lines, or a correction inflates the month count.
- The original line stays byte-identical in the file — that is the entire point of append-only, and a test should assert it.

## Determinism is part of the claim

If the same inputs produce a different headline number on two runs hours apart, the registration's
credibility is gone regardless of which field moved. Re-run and diff EVERY emitted field; if one differs,
find whether it is wall-clock dependent (an `as_of` default, a synthetic most-recent bar) or a partially
written CSV. Fix, or state precisely which field is legitimately time-dependent and why the falsifier does
not depend on it.

## Publish gate: render a candidate, validate it, then replace

- Validate the CANDIDATE, not the live page: render to `.status.candidate.html`, run the consistency tests
  against that path (`--page <candidate>`), and only `os.replace()` onto the published path when they pass.
  Validating before rendering gives a gate that can only ever fail (a verdict generated seconds earlier always
  disagrees with the older page); validating after publishing cannot un-publish.
- After adding a publish gate, count the renderer invocations in the wrapper. A leftover direct render call
  runs after the gate and re-publishes the unvalidated page, which makes the gate decoration. Assert exactly one.
- Delete the candidate on failure so no later run can publish a stale one by accident.

## A prose check must require the fact, not merely tolerate it

The memo's own precedence rule ("if this disagrees with the verdict file, the file is right") is decoration
until something parses it.

- Fail when the prose OMITS a fact the source of truth asserts, not only when the two disagree. A conditional
  assertion (`if "gate BLOCKED" in memo: compare(...)`) passes when the sentence is deleted or reworded — the
  same misleading document with better grammar. Invert it: when the verdict says BLOCKED / 0 proven / 0 capital /
  0 candidates, the prose must say so.
- Prove both directions: mutate the source (a count 0 -> 2) and mutate the prose (BLOCKED -> OPEN); each must
  fail naming the sentence that disagrees.
- Give the numbers the memo quotes to the test in a parseable form, and keep at most one machine-checkable claim
  per fact so the test stays simple enough to trust.

## One entry point, on a schedule

- Ship a single `check_all.py`: every check in dependency order — deployed self-check first (cheapest), then
  deploy audit, registration guards, verdict consistency, prose consistency, log staleness, scheduler health —
  one line per check with timing, non-zero if any fails, `--verbose` for the failing output. Seven tools nobody
  runs is a rumour; one command is a contract. Put the command at the top of the evidence doc.
- Run it daily as its own no-agent script job. The monthly wrapper is otherwise the only thing exercising the
  stack, so a break can survive up to a month; the daily job's recorded stdout is what names the failing check to
  whoever looks.
- Prove isolation, not just the happy path: break exactly one check and require exactly one failing row.
  `check_all` is also the fastest way to see a single cause behind several red rows (one undeployed wrapper lit
  four of seven) — read the failing set before assuming four defects.

## The checker is a deployed copy too

- A scheduled script lives under `%LOCALAPPDATA%\hermes\scripts` and is a COPY of the repo file, so
  `ROOT = dirname(dirname(__file__))` resolves to the hermes root, not the repo. Resolve as
  `MOMENTUM_REPO` env -> known repo path -> `__file__`, taking the first that actually contains the tool. A
  scheduled script that guesses its root fails on its first real run and reads as a code bug.
- Add the entry point to the deploy audit's critical set, and give it a self-check at process start: compare the
  executing file's sha256 with the repo source, print both sizes and hashes, and exit non-zero BEFORE doing any
  work. Without it a stale wrapper completes a full run of the wrong code and publishes from it.
- Provide an override env var (`HERMES_ALLOW_STALE_DEPLOY=1`) or the self-check blocks every test that plants a
  copy deliberately. Verify all three states: current copy runs, planted copy fails in well under a second with
  both hashes named, override runs past.
- The recursion does not terminate: whoever checks the checker is itself a copy. Stop at the level where a human
  glances at the daily job's recorded result, and say so on the page rather than implying otherwise.

## Two agents, one checksum table

- When a peer edits a file that shares the checksum table (monitor + wrapper + prereg + anchor), re-anchor ONCE
  after the PAIR of edits, not once per agent. An anchor taken mid-sequence records a hash the other edit
  immediately invalidates, and the next run exits "drifted code" on correct work.
- When the file you are patching is being refactored by another agent, compile and run after EVERY insertion.
  A moved helper or an added parameter turns the anchor string into a silent no-op or a NameError inside an
  otherwise green summary; two crashes in a row cost more than the compile check would have.
- Anchor on the CURRENT text before replacing it. The line you planned to anchor on may already carry a peer's
  change, and a patch that matches nothing leaves the tail of the edit referencing names it never defined.
