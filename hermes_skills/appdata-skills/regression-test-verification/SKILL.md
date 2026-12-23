---
name: regression-test-verification
description: "Use to prove a regression test catches its defect."
version: 1.0.0
author: Hermes Agent
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [testing, mutation-testing, regression, verification, quality]
    related_skills: [test-driven-development, systematic-debugging, requesting-code-review]
---

# Regression-Test Verification (Mutation Testing)

## When to Use

- A PR or task card adds or claims a regression test and you must confirm it actually pins the defect.
- Auditing a gate/test suite to decide which tests are real and which are decorative.
- Someone asserts "the test passes" and you need evidence the test *can* fail.
- A test must prove it reads the REAL committed artifact (not a fixture), or dual ports of one gate
  (JS + Python) must be proven parameter-identical — see `references/real-artifact-and-parity-tests.md`.
- A script claims silence unless something is wrong, or claims an endpoint is reachable/keyless, and you must prove
  that claim rather than trust the docstring — see `references/silence-and-behavioural-contracts.md`.
- You are about to trust a *suite* of guards (a daily contract, a deploy audit, a consistency check) and want the
  sweep that proves each one still fails when broken, run unattended and recorded — see
  `references/guard-sweep-harness.md`.
- The guard is over a *published artifact* (a page, a verdict file, a memo) and you must decide what it should read —
  bytes, shape, or the claims themselves — see `references/artifact-integrity-witnesses.md`.

This is the reverse of TDD: TDD writes the test before the code; here the code and test already exist and you prove the test still has teeth.

## Core Principle

A test that cannot fail protects nothing. Passing on the fixed code is necessary but NOT sufficient — the evidence is the **fail on the unfixed code**. If a test passes with the fix removed, it is decorative (or aimed at the wrong file), and the green you saw means nothing.

## Procedure

1. **Baseline.** Run the suite on the current/fixed code and record the exact item counts (e.g. `pytest -q tests/test_X.py`). The collected count must be greater than zero — see pitfall 1. This is your "fixed" green to return to.
2. **Find the real target.** Read the test's `import` / `from ... import` lines to determine which module it actually executes. Do NOT trust the file named in the task, commit message, or PR title (pitfall 2). The mutation must hit the module the test imports.
3. **Mutate.** Revert the target file to its pre-fix state, e.g. `git checkout <fix>^ -- <target>`, or make the minimal change that removes the fix. Touch only the target.
4. **Re-run.** The test must now fail (or error), ideally on the assertion that names the defect. If it still passes, the target is wrong or the test is decorative — stop and re-examine, do not record it as caught.
5. **Restore.** Return the target to the fixed state and re-run; it must return to green. Leave the working tree clean.
6. **Verdict per test.** Record `CAUGHT` (fails unfixed, passes fixed) or `NOT-CAUGHT` (passes both ways). An honest NOT-CAUGHT is a finding, not a failure.

## Attribution: prove the failure is yours before fixing it

A test failing after your change is not evidence your change caused it. Attribute first, or you will chase a
pre-existing red and report a regression that never existed.

1. **Stash and re-run.** `git stash push -m tmp && <runner> <failing file> ; git stash pop`. Identical failure on the
   clean tree means pre-existing: say so, card it separately, and do not count it against your patch. Record both
   runs (the counts, not the prose) in the artifact.
2. **Get a runnable tree when the local clone is empty or stale.** `git ls-files` returning nothing on a checked-out
   directory means there is no commit to test against. Shallow-sparse clone instead of a full one:
   `git clone --depth 1 --filter=blob:none --sparse <url> <dir>`, then
   `git sparse-checkout set tools tests config docs`, then `git sparse-checkout add <pkg>` for every package the
   import graph needs (`ModuleNotFoundError: No module named 'X'` at collection is the signal that the sparse set is
   too narrow, not that the code is broken).
3. **Charge collection errors to the clone, not the fix.** A sparse tree cannot run an entire large suite; report
   the exact files that DID run and state that full-suite green is unproven until CI runs on the patched commit.
4. **Disable, do not abandon, a plugin that aborts collection.** A pytest plugin registering a duplicate option
   (`argparse.ArgumentError: argument --browser: conflicting option string`) kills the run before any test executes.
   The robust fix is `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1` in the child env (no name guessing, core pytest plus the
   test's own `import yaml` still work); `-p no:<plugin>` is the narrow form when you know which plugin collides.
5. **Pick the interpreter that already has the deps before building a workaround.** A bundled agent python may lack
   `yaml`/`pytest` while a plain interpreter on the same box (`%LOCALAPPDATA%\Programs\Python\Python3xx\python.exe`)
   has both — probe `-c "import yaml, pytest; print(pytest.__version__)"` per candidate and use the real runner, because
   a shim-based run is a weaker claim than a real pytest run. Keep popping `PYTHONPATH`/`PYTHONHOME` either way.
6. **Check the remote's CI before the local stash when the checkout may be behind.**
   `gh run list --branch main --workflow "<failing workflow>"` then grep the same failing node id out of
   `gh run view <id> --log-failed`: if main is red on the *identical* assertion, the PR inherited a pre-existing
   failure and the fix belongs on main, not in the PR branch. This is faster and more authoritative than the local
   stash when your clone lags origin, and it stops you "fixing" a test that is already correct on the tip.
   A downstream gating job (a coverage ratchet, a summary step) that fails only because an upstream shard failed
   carries no independent signal — read its log for the `if [ "$upstream" != success ]; then exit 1` shape before
   treating it as a second, separate failure.

## Proving a RELAXED gate still has teeth

When the fix is a **loosening** (the assertion widened to admit a second legitimate shape), reverting it proves the old
test, not the new one. Answer "did the relaxation make this a rubber stamp?" with a **mutation matrix**: every
legitimate shape as an accept case, every wrong shape — including the dead form the fix replaced — as a reject case,
each labelled with its predicted verdict, verdict taken over the whole matrix ("6/6 as predicted").

- **An expect-PASS mutation must apply every part of the legitimate shape** — a half-applied mutation fails and looks
  like a test defect, not a typo.
- **A stub named after an installed package shadows it**: a `pytest.py` written into the sandbox makes `python -m
  pytest` collect zero items and exit 0 — plausible green. Print the real version before trusting any run there.
- Restore and assert **byte-equality** with the saved original, and state that the repo test itself is still unpinned
  (card the follow-up to make the matrix permanent).

Full matrix, measured counts and the reporting template: `references/relaxed-gate-mutation-matrix.md`.

### Retargeting a guard's CONFIG is a relaxation — prove it with the guard's own self-test

When the wrong half is a guard's *configuration* (a manifest entry, an allowlist, a path mapping) rather
than its code, the fix edits data and any green run afterwards proves nothing. Use the guard's own
`--self-test` on both sides: `rc 1 -> rc 0` shows the finding went away, and the self-test still
reporting reverted / regressed / deleted fixtures as caught is what shows you retargeted a
mis-specified entry instead of weakening the guard. A green checker alone is exactly what a weakened
guard also looks like.

Prove where the token actually lives before retargeting: `git log -S '<token>' <ref> -- <path>`
returning **no commits** means it was never at that path, and `git grep '<token>' <ref>` names the
file that owns it. A checker keyed on `(id, path)` pairs cannot express one fix that spans two files —
add a second entry rather than moving the first, and keep the tokens that genuinely are in the
original file.

## When a regression gate REFUSES, diff the ledger before widening the tolerance

A red gate on a replay/backtest comparison tempts the cheapest fix: raise the tolerance until it passes. Do not — a
tolerance is the only thing separating a correct reconstruction from a mis-reconstructed rule, and widening it converts
one red run into permanent blindness.

1. **Compare rows, not aggregates.** Key both ledgers on the identity fields (`symbol`, `entry_ts`, `exit_ts`) and
   count exact matches, then list only the rows whose value differs. The shape of that list names the cause: identical
   population with every differing row sharing one attribute (e.g. *all* `exit_reason == STOP`) is a mechanical
   convention difference, not noise. Measured: 218/218 rows matched on identity, 204 matched on value, and all 14
   differences were stop exits where the reference ledger's fill was worse.
2. **Treat any non-zero delta as mechanical, and check its scale only to rule out sampling.** A deterministic replay of
   the same bars must reproduce the ledger to the last decimal. Compute sd/√n as a sanity check (measured: per-trade sd
   8pp at n=218 → SE 0.54pp, so a 0.05pp "drift" is 0.1 SE and could never be sampling) — the conclusion is that
   *something in the fill or price convention differs*, never that the tolerance is too tight.
3. **Read the reference implementation for the exit-fill rule.** The divergence is usually one branch the port dropped:
   the reference fills a bar that gaps through a stop at `min(stop, open)` (and a gap through a target at
   `max(target, open)`), while the port fills at the stop level itself, overstating every gapped exit.
4. **Fix the mechanism, keep the tolerance.** Require exact agreement afterwards and quote it (`218/218 rows identical`,
   `mean delta +0.0000`, `pf delta +0.0000`) rather than "now passes".
5. **Prove the untouched tolerance still bites** with a negative control: re-run the same tool with a parameter perturbed
   enough to be a real regression (e.g. cost doubled → mean 1.2423 vs 1.3423) and require it to still refuse. Without
   this step "it passes now" could mean you disabled the gate.

## A gate's test fixture goes stale the moment the tool grows a required block

When a tool starts validating a new required field and one test fixture lacks it, decide which side is stale before
editing: run the tool's own checker against the shipped data (`--check`) — if production data passes, the fixture is the
stale side and the fix belongs in the test.

- **Never hard-code the derived values into the fixture.** Call the tool's own derivation function
  (`fh.derive(test, declared_at=...)`) so the fixture is stamped exactly the way the registry is; a literal date or
  number drifts the next time the tool's constants change and re-reds the suite.
- Give the fixture every input the derivation needs (`forward_start`, the gate thresholds) — a derivation that raises
  on a missing input reads as a fixture bug, not as the gate working.
- Require the previously-red file to go fully green and quote the counts (measured: `1 failed, 22 passed` → `23 passed`),
  and state in the artifact why the test side was the correct side.

## A guard that flags a documented deliberate pattern: exempt at the site, then prove it with the guard's scanner

A CI-blocking guard can be right in principle and wrong on one file: the pattern it greps is genuinely present, but
something in that file makes it safe (a private cache directory, an already-normalised value, a fixture). Decide by
reading the flagged file's own docstring for the design statement before touching either side.

- **Read the guard's exemption mechanism before editing the code it flags.** Self-built linters usually ship an inline
  marker (`# panel-filename-ok: <why>` on the line or within a few lines) plus a whole-file allowlist, and the guard's
  own test file is the spec — a passing case named `test_inline_marker_exempts_with_reason` tells you the exact syntax
  and that a bare marker without a reason is rejected.
- **Prefer the marker over the allowlist, and both over a code rewrite.** The allowlist silences an entire file; a
  rewrite changes working behaviour to satisfy a regex. When the log line reads
  `Left contains one more item: '<path>:<line> … sym.replace("=", "_") …'`, the honest fix is to record *why* the
  pattern is safe at that site.
- **Prove it with the guard's own scanner, not by re-reading the regex.** Copy the guard module and both versions of
  the flagged file into scratch, import the guard (`importlib` or `sys.path.insert`) and call its `scan_file` on each:
  expect `VIOLATION` with an empty reason before, and exempt-with-your-reason after. That is the exact computation the
  failing test performs, it needs no clone and no CI round trip, and the alternative is waiting ~10 min per attempt on
  a green-gated repo.
- **State the expected delta so the validating run can be graded.** "The push should drop this test from failing to
  passing; the remaining failure is a separate stale artifact" — a reader can then tell a partial fix from a wrong
  one, and a run that still shows the same count is evidence the marker did not take effect.

## Running the sweep unattended

Hand-proving guards does not survive the week. A sweep that breaks N guards, requires each to fail, restores byte-for-byte
and re-runs green is the durable form — and it has its own failure modes, all observed:

1. **NO-OP is a distinct failure from SURVIVED.** If the mutation's literal wasn't found, the file is unchanged, the guard
   passes, and an honest-looking run reports "guard survived" while the test never ran. Compare the sha256 before and
   after every mutation and report `NO-OP` as a failure, never as a pass. A harness whose edits stop matching is a harness
   that has quietly become a rubber stamp.
2. **Mutate data, not a peer's source text.** A case that rewrote a deployed script was undone mid-run by another agent's
   redeploy and reported SURVIVED against a healthy guard; a case that edited a checker's own table stopped matching after
   someone reworded it. Prefer parking a data file (`os.replace` aside, restore in `finally`) or building the case's own
   fixture — a shim plus a manifest entry — so no concurrent edit can erase the mutation.
3. **Record the expected exit code per case.** A guard that fires for the wrong reason looks identical to one that fires
   for the right reason. Store `expected_rc` next to `mutated_rc` and `restored_rc` so the matrix distinguishes
   "caught correctly" from "caught by accident".
4. **Only a full sweep writes the matrix.** A `--only <case>` run used by the harness's own self-test overwrote the last
   full record with "1 of 1" — gate the write on the full run, or pass an explicit output path.
5. **Meta-test the harness: disable one guard and require SURVIVED.** Patch the guard under test to `return 0` at entry,
   run the case, require the sweep to report SURVIVED and exit non-zero, restore, require green. Without this, a sweep can
   report 10 of 10 while a guard has been reduced to a stub.
6. **Schedule the sweep outside the daily gate.** It mutates live files, so running it inside the contract it audits
   races every peer editing the same tree; run weekly, keep the fast self-test (which restores immediately) in the
   daily job.
7. **Mutate a sandbox copy, not the live file, when several agents share the tree.** Backup-and-restore is not safe
   there: a restore can revert a peer's write, and a run killed between write and restore leaves the mutation behind.
   Measured: an in-place harness that restored in `finally` left 64-zero placeholder hashes in three evidence files
   across interrupted runs, and its "concurrent write" detection could not tell its own leftover from a peer's edit.
   Build a temp root containing only the files the guard reads plus a one-guard spec, run the checker with a
   `--root`/`--spec` override, require green there, mutate there, require red, then rebuild it and require green.
   Copying tens of MB per case is cheap next to the 30-60 s the in-place version spent, and it makes the harness
   parallel-safe. Have it print whether any live file changed while it ran, as the tripwire for the old approach.
7. **Record the clean baseline per case; an already-red guard proves nothing.** Print all three of
   `clean_before`, `mutated_rc`, `restored_rc` and treat a non-zero `clean_before` as its own verdict — STATE-RED, not
   PASS and not SURVIVED. A sweep reported "caught" for a case whose baseline was already 9 (a peer's file lacked a
   reason) and again for one whose baseline was 4 (the live anchor was stale): in both, the mutation changed nothing
   observable and the honest reading is "the tree needs attention before this case can be judged". The three states are
   SURVIVED (guard blind), NO-OP (harness did not apply), STATE-RED (guard already failing) — never collapse them into one
   red line, because each sends you to a different place.

The case table, restore contract and matrix schema: `references/guard-sweep-harness.md`.

## Pitfalls

- **Never read and write the same file in one expression.** `open(path, "w", newline="\n").write(mut(open(path).read()))`
  truncates the file when the object is created — before the argument expression reads it — so the mutator receives an
  empty string, the guard is handed an empty program that exits 0, and the case reports SURVIVED while proving nothing.
  Measured: three sweep cases silently tested `/dev/null`, and one of them deleted a live registration file the restore
  step had already captured. Read into a variable, then open for write, then write; and fail the case outright when the
  mutated content is empty (`if not out: raise`), because an empty file is a harness bug, never a resilient guard.
- **A guard proven against fabricated trees is not proof about the live tree.** A daily row that exercises an anchor/lock
  checker on a sandbox copy can pass 6/6 while the real files fail the same checker — measured: a monitor file drifted
  8bad0dfa vs an anchored 85be09e5 and nothing scheduled ever ran the live invocation (`--verify-anchor`), so the drift
  stayed invisible for hours while the suite stayed green. Before trusting a guard, ask *what it reads* when the job
  runs: if the answer is a temp copy or a fixture, the guard protects the fixture. Add the live invocation to the
  scheduled contract, and when a guard ships as a separate mode/flag, call it in the mutation case with that flag — the
  default run may deliberately skip it.

- **A count without its denominator hides everything the predicate cannot see.** A queue that matches
  `reason.startswith("not yet reviewed")` reported a clean zero while 27 entries had an *empty* reason — the check
  measured its own vocabulary, not the state, and the number looked like success. Any "N found" line must also print
  the population it was drawn from and reconcile (`matched + unmatched == total`), and the predicate must include the
  absence case (`not value.strip()`) alongside the placeholder. When a check's number is unexpectedly good, count the
  complement before believing it; two checks asking different questions of the same data is how the gap surfaced.

- **A probe that accepts "any answer" passes while the thing it tests is closed.** A liveness helper written as
  `urlopen(base + path)` returning true on *any* response, or written `status < 500`, reports health for an endpoint
  that answers 401 to every caller — and for a router whose `/` serves a UI page while `/v1/models` is refused, the
  permissive check passes on the wrong path entirely. Assert the exact status (200) **and** the exact path/payload the
  claim names; a 401/403 is evidence of the opposite of liveness for a caller that has no credential. Measured: a
  planted "keyless, calls :31415/v1/models" line passed the first version and failed the strict one with the real code.
- **A dependency stubbed into a namespace is not stubbed if the module does its own import.** Running a script's
  source with `exec(src, {"subprocess": stub})` still hits the real library, because the file's own `import subprocess`
  rebinds the name onto the module namespace and shadows the injected value. The test then exercises live I/O while
  looking like a hermetic stub — measured as a "silent fleet" case that failed against the real GitHub API and nearly
  sent me debugging the script. Substitute the module for the duration instead
  (`real = sys.modules["subprocess"]; sys.modules["subprocess"] = stub; try: ... finally: sys.modules["subprocess"] = real`),
  and the same for any `import x as y` the script performs, including nested ones: a fake `paho.mqtt.client` only works
  when `paho`, `paho.mqtt` and `paho.mqtt.client` all exist in `sys.modules`.
- **A vendor driver's own refusal is the best fake driver — and the batch it aborts is silent.** When a library
  rejects an input outright (`pymysql` raises `ValueError: nan can not be used with MySQL` for a non-finite float),
  stub that one module with a fake that enforces the same refusal and records the params it accepted: the fixed code
  must run clean, and the pre-fix code must fail with that exact message. That pair, both directions, is the whole
  proof; a green run alone only proves the fix does not crash. Assert the **row count** too, not just exit 0 — a
  writer that wraps its whole insert loop in `try/except` prints one generic warning and saves *nothing* while the job
  stays green, so "exit 0" and "0 rows written" look identical. Measured shape: 3 picks in, `Saved 0` out, run green,
  tracking table empty for weeks. Sanitize at the boundary (nan/±inf/`"nan"` strings/numpy scalars → NULL) rather than
  per-field, and keep a per-row guard so one surprise field cannot drop the other rows.
- **Prefer loading the script in-process (`importlib.util.spec_from_file_location` + `sys.modules` stubs) to spawning
  it.** Same hermeticity, no interpreter/quoting layer. When the sandbox refuses to start child processes at all
  (`PermissionError: [WinError 5]` from `CreateProcess`, including for `git`), skip *only* the git-based negative
  control with an explicit reason and run that control by hand outside the suite — never let the blocked spawn turn
  into an untested primary case, and never record the skip as a pass.
- **Stubbing a path predicate is not stubbing the file it guards.** Replacing `os.path.isfile` to return True leaves
  the following `open(path)` reading the real filesystem and raising `FileNotFoundError`. Build the real directory tree
  in a tmpdir and stub only the genuinely external part (the network call), or stub the open as well and say so.
- **A silence contract has two directions and only one is usually tested.** "Prints nothing on a healthy run" is
  satisfied by a script that prints nothing ever — including one that crashed, one whose input vanished, and one whose
  alert branch was deleted. Pair every silence assertion with a speech assertion on a stubbed failure: healthy input →
  empty stdout and exit 0; failing input → the specific alert text and the propagated non-zero exit. See
  `references/silence-and-behavioural-contracts.md` for the per-class harness and the mutation that proves it.

- **An exit code of 0 is not proof the test ran.** A pytest/unittest-style test file with no `if __name__ == "__main__"` runner exits 0 when invoked as `python test_X.py` — it imports the module, executes zero tests, and stops. Always run under the suite's real runner (`pytest -q <file>`), and confirm the reported collected/`passed` count matches the number of test functions that exist. A "0 passed / 0 collected" result masquerading as green is a vacuous pass and invalidates the whole mutation run.
- **A test class appended below an existing `if __name__ == "__main__": unittest.main()` is never collected.**
  The module body executes top to bottom, so the runner fires and exits before the appended class is defined — measured:
  a suite that should have been 20 tests reported `Ran 17 tests` with the three new cases simply absent, and selecting
  them by name produced `unittest.loader._FailedTest` instead of a normal failure. Insert new cases *above* the runner
  block (split the file at the `__main__` marker, reassemble), then assert the reported count equals old-count + new-cases.
  Capture trap in the same run: `unittest` writes its report to **stderr**, so reading only stdout made a full 20-test run
  look like it produced nothing — concatenate both streams and grep `^Ran ` and `^OK|^FAILED`.
- **In a delta check, the artefact must exist at the range start.** A deletion/removal guard compares `base..head`; a file
  created *and* deleted inside that one range nets to "never existed" and is correctly reported clean, so a fixture that
  writes the file, deletes it and expects a violation proves nothing (measured: my case failed against a correct fix, not
  against a broken one). Commit the file first, pass *that* commit as the base, and keep the create-then-delete case as a
  separate accept fixture if the topology matters.
- **A range diff between two commits that diverged invents deletions.** `git diff --diff-filter=D base head` (two-dot)
  lists every path present in base and absent in head — including paths the base branch added *after* the fork point, so a
  PR that touched nothing reads as data loss. Resolve `git merge-base base head` and diff from there; when it cannot be
  computed (shallow checkout, rewritten base) fail closed with a remedy instead of passing. Two cheap oracles to separate
  "the PR deleted it" from "base added it later": GitHub's compare endpoint is three-dot (`removed` statuses for
  `base...head`), and `git log base..head -- <path>` being empty proves neither branch has a commit touching the path.
  Size a CI fetch from the observed divergence (`behind_by` from the same compare call) and prefer a deepen-until-reachable
  loop of depths over one fixed depth — measured: depth 10 was short for a 23-behind PR, 50 resolved it, 79-behind needed
  100, and the worst case in one backlog was 1607.
- **A standalone runner must exit nonzero on failure, or its PASS lines are decoration.** Some gate tests are deliberately executed as scripts by CI (`python tests/test_x.py`), outside pytest's accounting — a hand-rolled `cases()` runner printing `name PASS|FAIL` is fine only if it ends with `sys.exit(0 if ok else 1)` and is driven by `if __name__ == "__main__"`. Grep for both before accepting the output: a runner that prints FAIL and exits 0 turns every regression case into a no-op while the job stays green. Also confirm the `try/finally` (if any) wraps only monkeypatching, never the assertions.
- **A suite that pins its parameters is blind to live-config drift by design.** Tests that freeze a params cache to a fixture ("deterministic regardless of what is in the live config") are correct for rule semantics and structurally unable to notice a threshold key disappearing from the real config. That needs a separate one-line key-presence assertion — `assert "threshold_key" in get_params()` — and it must be repeated per port, not assumed to travel with the fix.
- **The file the prose names is not the file the test imports.** A change that touches a mirror/duplicate `A.py` while the test imports `B.py` means reverting `A.py` changes nothing and the test falsely stays green. Grep the test's import lines first and mutate the imported module; only if the test imports several, mutate each and record which one actually flips the verdict. When the canonical implementation has more than one port (a JS evaluator plus two Python mirrors is common), enumerate the ports first and record which one each test file and each parity workflow actually executes: greping one workflow's `paths:` filter tells you which port is measured, and a second port can carry the same gate with zero tests while a differently-named job appears to cover it. Coverage on one port says nothing about the others, and the unmeasured port is where drift lives.
- **A check that exists is not a check that runs.** A verify/assert helper can be defined, correct, reviewed, and never called from the code path that matters — it returns nothing forever and every green you see is unrelated to it. Grep for the call site, not just the definition (`grep -n "verify_thresholds("`, and confirm the hit is inside the executed path, not the definition line); the negative fixture that expects the failure is the only thing that proves wiring. Same for the *runner*: CI may execute a deployed copy of the script rather than the repo file, so diff deployed against source by hash before trusting a scheduled or CI-invoked pass.
- **Order the check before the repair it is meant to catch.** A staleness/consistency check placed *after* the step that refreshes the state it inspects will always pass, because the run just fixed the condition. Walk the sequence and put every pre-flight ahead of any step that can heal the thing being measured; then induce the stale state and confirm the check fires before the healing step runs.
- **Validate the candidate, then publish atomically — the mirror image of the rule above.** A validator run *before* the artifact is (re)generated compares a fresh source-of-record against the previously published artifact and fails on every legitimate run; one run *after* the write cannot unpublish a bad page. Both orders are unusable. Render to a temp path, validate that path against the source of record, then `os.replace(tmp, published)`; on failure delete the candidate and exit non-zero with the published artifact untouched. Prove it by breaking the source once, re-running, and hashing the published file before and after — identical, or the gate does not hold.
- **A check that skips when the claim is absent is a rubber stamp.** An assertion shaped `if "gate BLOCKED" in doc: assert source says BLOCKED` passes silently once the document stops making the claim — mutating the doc to say "gate OPEN" returned OK. When the source of record asserts a fact, the derived document must **state** it: assert presence *and* agreement, in both directions (missing claim fails, contradicting claim fails).
- **A repaired gate must be proven under the caller's real invocation, not only the unit suite.** The suite builds
  full local repos; CI checks out shallow. A fix that resolves a merge base and falls back to `skipped` when it cannot
  compute one passes every unit test and then returns exit 0 for **every** PR in a `fetch-depth: 1` job — a guard
  disabled by its own fix. Before trusting a range/fetch-sensitive patch, reproduce the caller's environment (clone
  `--depth N --branch <head>`, fetch the base at `--depth N`) and require the catching case to still fire; require the
  uncomputable case to exit non-zero with a remedy, never 0. Rule of thumb: any fallback in a gate whose effect is
  "pass" needs its own failing fixture, or it is a silent off-switch.
- **Pin the caller's config in a test, not only the library's logic.** A fix that is correct only because a workflow
  passes `--base`/`--head`, sets `fetch-depth: N`, or exports an env var is one YAML edit away from being undone, and
  the tool's own suite cannot see that edit — every tool case still passes while the caller starves it. Add a second
  small suite that reads the caller's config (parse the workflow YAML: fetch depth, the flags in the invoking step, a
  deepen-until-reachable loop) and asserts the shape the tool needs; then mutate that config back to the old form in a
  temp copy and require the new suite to reject it. Measured: a 5-case YAML suite failed on the pre-fix workflow and
  passed on the fixed one while the 20-case tool suite was green in both — the caller half was the half nothing tested.
  Look steps up by body (`git fetch`, `actions/checkout`, the tool's filename), not by step name, so the same test can
  inspect the old shape; otherwise it fails because a step was renamed and you learn nothing.
- **An additive patch to a generated file does not survive its next generation.** Hand-adding a field (`withdrawn_ids`) to a generated JSON verified fine, then vanished when its generator ran minutes later — and the consumer test went red for a reason nobody connected to the regeneration. Change the generator (or ask its owner to) and re-run; treat generated outputs as build artifacts, never as patch targets.
- **A gate downstream of an early return is bypassed for exactly the rows that take it.** An integrity gate that reads a value computed later in the loop (a restated cost, a normalised series) is unreachable for any row whose earlier step does `continue` — the row keeps its default status and the gate never sees it. This is an ordering bypass, not a wrong condition: fix it by computing the gate's input from the row's own raw fields and running the gate before the step that can skip it. When you move a gate earlier, it must also write everything the later path wrote (status, status_source, note, **and the row's evidence dict**); an early `continue` that skips `row["evidence"] = ev` leaves a blocked row with no reason attached and the test fails on a `KeyError`, not on the status.
- **Prefer the fix that keeps the control test green.** Two candidate fixes for a bypass (block the early-returning rows vs move the gate) are decided by the negative *and* positive fixtures: if blocking the early path also blocks the honest control row, the control test names the correct fix for you.
- **A check that is red by construction is decorative in the other direction.** A comparison that fails on every legitimate run (comparing a long-history pin against a shorter live source) trains its reader to ignore it, which is worse than no check. Detect the by-design case explicitly and print the reason, and keep the genuinely-red path separately provable.
- **`rc != 0` alone is satisfied by a script that died before reaching the branch under test.** A retry/auth
  suite whose assertions are `returncode != 0` plus "the message appears" is the weak/strong pair; drop the message
  assertion and a helper that aborts on its first failed subprocess passes every case. Measured: 20 tests green in
  intent, all failing against the real helper because `var=$(cmd); rc=$?` under `set -euo pipefail` takes the
  substitution's exit status and kills the script before `rc=$?` runs — the retry loop, the auth-abort and the
  fetch-fallback branches were all unreachable, and the failure printed nothing because the captured output was never
  echoed. So: assert the count of attempts (`pushes == MAX_RETRIES`), assert the diagnostic text, and treat a
  non-empty-log requirement as part of the contract. The errexit-safe forms are `var=$(cmd) && rc=0 || rc=$?` and
  `var=$(cmd) || rc=$?`; grep the helper for `=$( ...); ` before believing any retry test.
- **Distinguish a failure from an error.** An error (import crash, missing symbol after revert) is not the same as an assertion failure. A test caught only by crashing on a removed import is weaker evidence than one caught by a specific assertion tripping; note the difference in the verdict.
- **A module that errors at FIXTURE SETUP has not been guarding anything — count setup errors as a dead guard, not as N broken tests.** A fixture that asserts on a literal index (`assert lines[0].strip() == "python3 - <<'PYEOF'", lines[0]`) breaks every test in the module the moment a comment is inserted above that anchor, and pytest reports it as `N errors` with no assertion ever executed. Measured: eight tests had been erroring since the same afternoon while the job headline read `10709 passed … 8 errors`, and the drift they exist to catch had already shipped underneath them. Locate the anchor instead of assuming its position, and keep a uniqueness assertion so the index-free form still fails when the structure disappears entirely:

```python
openers = [i for i, line in enumerate(lines) if line.strip() == "python3 - <<'PYEOF'"]
assert len(openers) == 1, f"expected one heredoc opener, found {len(openers)}"
start = openers[0]
```

  A leading comment does not change what such an assertion means ("the step body is a python3 heredoc"), so repairing the fixture is the correct side — but say so explicitly, because editing a test to go green is the same keystroke as weakening a guard. **Expect the unblocked assertions to start failing:** the point of repairing a fixture is that the guard comes back on, so the first run after the fix is where real drift surfaces. Read those new failures as the fix working, never as damage you caused — in the measured case one of the eight then failed for a genuine reason (a documented sequential-deploy decision reversed by a later perf commit).
- **A blanket "this symbol must not appear in the block" assertion false-positives as unrelated code moves into the same block.** Such a test pins the *only* mechanism that existed when it was written; when a step later runs an independent parallel phase (pre-scanners, HTTP read-backs) alongside the part the rule is about, the ban fires on the newcomer. Before relaxing it, enumerate the properties the assertion protects and check each in the new code — if all survive, rewrite the assertion against the property (bound the fan-out, require the fail-hard exit, scope the ban to the phase) rather than deleting it.
- **Restore before finishing.** A mutation run leaves source reverted. If you do not `git checkout -- <targets>`, you hand off a broken tree, or a dirty status that looks like an unintended change of your own.
- **A test that simulates "the fixture is missing" is not hermetic when the loader has a default path.** `apply(artifact=None)`, `load_valid()`, `json.load(open(default_path()))` — a `None`/absent argument usually means "fall back to the repo file", not "no file". If that file is committed, the test silently asserts against real data and flips pass/fail as the file changes (measured: a case named "no artifact caps CANDIDATE" went red the day the artifact was committed, and green again when a later edit stubbed the loader). Before trusting such a test: grep the loader for its default-path fallback, then run the case twice — once with the repo file present and once with it renamed away — and require the same verdict both times. Fix by stubbing the loader (save, replace, restore in `finally`) or by pointing the documented env override at a path inside the test's tmpdir; never by deleting the committed file.
- **A pre-flight that invokes the thing it guards is a cycle.** Wiring a standalone guard suite in as a wrapper's
  pre-flight, when the suite's own last step runs the wrapper to prove the tree is restored, makes the two call each
  other forever — the symptom is a hung job and a pile of orphaned processes, not an error message. Give the guard
  caller detection (`HERMES_SKIP_<GUARD>=1` set on every child call, honoured at the guard's entry) and make the
  wrapper skip its own pre-flight when that flag is present. Any check whose subject and caller are the same pair of
  scripts needs this switch before it is wired into anything scheduled.
- **A guard that mutates the files it audits must survive being killed.** Restore-in-`finally` does nothing on a
  `SIGTERM`/`proc.kill()`, so a scenario interrupted mid-way leaves the registration edited and every later run red
  for a reason nobody connects to the crash. Persist the pre-mutation bytes plus a sha256 manifest to disk *before*
  the first write, restore in a signal handler as well as `finally`, and add a read-only `--check-clean` that fails
  when any file differs from that manifest. Two rules that get this wrong in opposite directions: an `--restore` that
  reports success without verifying the written hashes (a path/underscore mismatch wrote nothing, silently), and a
  `--check-clean` that treats *no backup present* as clean — absence of a backup is not evidence of a clean tree; fall
  back to an independent check (the anchor/hash of record) instead.
- **No pytest in the interpreter is a constraint to work around, not a reason to skip the proof.** Materialise the
  repo's own files into a scratch tree and drive the test module directly: `importlib.util.spec_from_file_location`
  on the test file, then call every `test_*` function yourself; if the file imports `pytest` only for `approx`, drop in
  a 10-line shim (`class _Approx: __eq__` with rel/abs tolerance) on `sys.path`. Fetch each `ModuleNotFoundError` path
  from the repo and retry — but **stop when the missing module is a whole package** (a top-level dir such as
  `alpha_engine`): that is the import graph, not one file, and chasing it turns a 60-second verification into a clone.
  Record exactly what you ran ("5/5 test functions passed via approx shim, not a pytest run") plus the bounded attempt,
  rather than claiming a suite result you did not produce. The same shape runs module-level probes: import the module,
  build the failing fixture by hand, call the function, print the returned status/source/evidence.
- **Before proposing a test edit, check whether the fix already merged on the tip.** A red branch is frequently a
  *rebase lag*, not a defect: it runs the pre-fix test against post-fix code, so the old assertion judges behaviour the
  tip no longer promises. Discriminate by diffing the test file itself across refs — byte size plus a marker unique to
  the fix (a helper name, a conditional keyword) — and by `git log -- <test file>` on the tip. Measured: two branches
  carried a 16,027 B test with no `declared_events` helper and failed three cases, while `main` and a later branch
  carried 17,359 B with it and that branch's suite was green. The correct prescription is "rebase", and re-applying an
  already-merged test edit counts as a second wrong fix — publish the supersession loudly when your earlier card
  recommend the edit.
- **A pin can be right about the purpose and stale about the mechanism — enumerate the protected properties before deciding
  which side moves.** A guard written against an implementation shape ("no threads", "no retries", "sequential loops")
  goes red the moment someone ships a faster mechanism with the same safety properties, and neither reflex fix is correct:
  reverting the merged perf change throws away a measured win, and bumping the assertion deletes the guard. Instead list
  what the guard exists to protect and check each one against the new code — per-target status objects, a server-side size
  check after every write, an HTTP read-back, a named error, one `sys.exit(1)` when any target failed. If every property
  survived, the **pin** is the stale side: rewrite it against the new mechanism (bound the fan-out, require each phase
  present, require the fail-hard exit, ban the order-destroying variant) and quote the properties in the docstring so the
  next reader knows what it protects. If a property did not survive, the guard was right and the change is the defect.
  Prove the rewritten guard with mutations of the **artifact**, not the test: worker count above the target count, a phase
  removed, the fail-hard exit removed — each must fail the new assertion, and the artifact must be restored hash-identical
  afterwards (measured: 3/3 caught, then 13 passed on the clean tree). Also update the module docstring's stale bullet in
  the same edit; a guard whose prose still claims the old contract re-opens the argument next session.
- **A literal assertion can be the only witness to an invariant a change just broke — read the subject at the
  failing ref before dismissing the test as stale.** A test asserting an exact config string (`if: "always()"`)
  reads like wording-over-property until you fetch the file from the failing ref: on `main` and on sibling
  branches the literal held, and on the one red branch the condition had been widened to
  `always() && steps.X.outcome != 'failure'` — which skips the deploy step exactly when the step above it failed,
  the silent-stale-publish class the workflow's own comment says must never happen. Three raw fetches (base,
  failing head, a sibling branch) settle which side moved, one call each. Dismissing it as stale wording would
  have deleted the only guard on that invariant; the correct output is either "the change regressed the
  invariant" or "the test needs a distinction it cannot express yet (the guard must not block the run vs the
  publish must not happen" — and that second case is a design decision, never a quiet test edit.
- **A test that fails on wording asks which side is right, and `x or 0` on the emitter is usually the answer.**
  When an invariant test ("a missing value must not render as a real one") fails with a plausible number in the
  artifact, read the emitter before the assertion: `float(gate.get("t_min") or 0)` turns an absent hurdle into
  `0.00` — the loosest possible bar, the exact inversion the test names — while the page still carries the correct
  `UNKNOWN` verdict in another cell, so the HTML looks reasonable at a glance. Assert the invariant in the assertion's
  own terms (`need UNKNOWN` present, and the number of `need 0.00` occurrences unchanged) and fix the coercion helper,
  not the test. Also read every assertion in the test, not just the failing one: a refactor that renames an expected
  string in the data but leaves a rendered-text assertion on the old wording produces an assertion that can never
  pass, which reads like a stale test and is really half a rename.
- **Green in your clone is not green on main — reproduce on a detached worktree of the remote tip before diagnosing.**
  A local clone that is behind (or carries an older generator output) can pass the exact test CI fails, which sends you
  hunting a code defect that does not exist or, worse, "fixing" a test that is correct on the tip. Do
  `git fetch origin main --depth 1` then `git worktree add --detach <scratch>/wt_<topic> origin/main`, run the single
  failing node there, and record its exit code. Only that run is evidence about the branch; keep the worktree around so
  the follow-up fix starts from the same bytes. Size the lesson: a clone whose `money_ready_verdict.py` differed by 2 KB
  and whose registry was 18.6 MB stale passed 4/4 while the tip failed 1/1 in 0.75 s.
- **When a rule reports OVER/UNDER on both sides of a small value, look for an unsatisfiable band before choosing a
  number.** A validator with `mapped > cells -> OVER`, `mapped < 2 -> UNDER` and `mapped is None -> ok only when
  cells < 2` has a dead zone at `cells == 1`: no baseline value can be green while the class stays in the map. The fix
  is to remove the class from the map (report it as "unmeasured"), not to pick another number — say which band is
  unsatisfiable and why, or the next session re-tunes it forever.
- **An expected count that no longer matches is a question, not a constant to bump.** When a test asserting
  `published == N` goes red because the artifact changed, decide which side moved before touching either: diff the
  artifact across revisions per id (deepen a shallow clone to get the previous version) and name the exact rows that
  entered or left. If those rows were correctly demoted — missing feed, failed gate, re-scoped universe — update the
  expectation **with the ids and the reason in a comment** so the delta is auditable. If instead a mint/emit step stopped
  running, fix that and leave N alone. Setting N to whatever the pipeline emitted turns the assertion into a rubber
  stamp, and without the ids no reviewer can tell which of those two you did.

- **A copy of the checker is not the checker.** Scheduled jobs execute copies from a deployment folder, and a copy
  taken before a self-check existed cannot contain it: it runs green while executing old logic (measured: a 4.6 KB
  deployed copy against a 10.4 KB source, and a planted 56 B stub that printed "old checks green" and exited 0). Hash
  deployed against source from an *external* audit — a self-check only protects deployments made after it exists — and
  treat any mismatch as a hard failure rather than a report line. The durable fix is to stop deploying logic at all:
  replace the copy with a ~1 KB shim that executes the repo file and passes argv, stdout and the exit code through.
  Then teach every checker the new shape: a small file that names its target is `shim`, not `stale`. Converting without
  that taught shape turns a healthy deployment red in two places at once (measured: both a critical-deploy audit and a
  health check flagged the shim as failing). A shim is only safe if its target resolves — verify the path exists, sits
  inside a known repo, and hashes to the source of record; a shim with a wrong path looks healthy while executing
  nothing.
- **A lookup by raw name reports absence for a name variant.** Three shapes, one bug: `AAPL` in a strategy's symbol list
  against `AAPL_1d.csv` on disk (reported 0/17 covered when coverage was complete), `MOM12` in prose against the canonical
  id `HEN-TAC-EQ-MOM12` (machine lookup found nothing), and manifest keys written with `\` while the restore path expected
  `_` (restore wrote nothing and reported success). Before concluding "missing", normalise both sides: strip known
  suffixes (`_1d`, `=X`, `-USD`, `=F`), split composite names (`A+B`), map abbreviations to canonical ids, and compare
  again. Report the hit as *matched after normalisation* — never as absent, and never as a fresh finding.
- **Consolidate the contract into one command, then schedule it.** With N separate gates, nobody runs them together and
the only thing exercising them may be a monthly job, so the contract can be broken for weeks with nothing noticing
(measured: broken for hours, discovered by accident). Ship a single checker: one named row per gate, cheapest first,
one line each carrying that gate's last output line, `--verbose` printing the failing rows' tails, exit non-zero if any
row fails. Prove isolation by breaking exactly one gate and confirming exactly one row goes red, then schedule the
checker daily in no-agent script mode — "runs when someone remembers" is the failure mode it exists to end.

- **A planted failure that does NOT turn the check red is a defect in the guard, not a success.** When your negative
  test stays green, suspect the mechanisms that make a predicate look at nothing: (a) a cutoff, threshold or "legacy"
  allowance compared against a clock or a value computed elsewhere — one was a literal date that sat in the *future*
  relative to the host clock, so a deliberately planted bad row was classified as harmless history and the test reported
  success; derive such cutoffs from the data itself (the first row/entry the tool wrote) and re-plant the failure;
  (b) a skip that swallows the case being tested, see the next rule. Report the incident in the artifact: a negative test
  that passed once and was then fixed is stronger evidence than one that was never run.
- **A mutation outside the executed path leaves the hammer unswung while the file hash still changes.** Appending an
  unconditional `print("REFUSED")` to a script that ends with `if __name__ == "__main__": raise SystemExit(main())` puts the
  line after the exit: the file differs, so a NO-OP hash check sees a real edit, but the run never prints it and the guard
  stays green — reported as SURVIVED against healthy code. Place the mutation *inside* the executed path (before the
  entrypoint call, or in the function under test) and echo the planted marker once from the command line before trusting the
  case. Same family: patching code that the tool only reaches through a flag (`--verify-anchor`) leaves the default run
  untouched, so the mutation case must pass the same flag the scheduled job does.
- **The mutation must travel the same channel the check reads — a filesystem write is invisible to a check that reads git.**
  A counter built on `git ls-files` ignores untracked files *by design*, so a self-test that merely writes a new file passes
  against a completely broken counter: the check reports the old number and the case reads green. `git init` the fixture,
  configure an identity, commit the base tree, then **commit** the mutation and require exit 1 — and keep the
  untracked-mutation arm as an explicit ACCEPT case (it must stay green), because that asymmetry is the property under test.
  Same family as mutating after an early exit: the bytes changed, the subject never saw them. Recognise the symptom — a new
  self-test whose first CI run fails because the fixture is not a repository is the check proving it reads git.
- **A test that matches a word two checks share cannot tell which one ran.** Disabling a dedicated provenance check left
  its test green because the assertion looked for the field name (`"ledger_sha256"`), which a generic required-fields
  check also printed. Only the mutation exposed it. Assert the sentence unique to the check under test, and when two
  guards cover one field, give them distinguishable diagnostics rather than a shared token.
- **A mention is not a test, and a hand-kept list is not the estate.** A coverage check written
  `if script_name in test_source` counted `inbox.py` as tested because a test for `inbox_dispatch.py` existed — the short
  name is a substring of the long one — so a script with no test at all read as covered while the row stayed green. Match a
  structurally named test (`^def test_<slug>\(`), and derive the population from where the schedule actually lives (the live
  cron/job list), not from a list someone maintains: a new job must enter the check the moment it exists, and a
  deployed-but-never-scheduled script is a separate, informational finding rather than a pass. Tightening either half exposes
  the opposite error — tests that exist under non-slug names (`test_hyper` for `hyper_tick.py`) vanish from the count — so
  rename them in the same pass and reconcile the number before and after (measured: 14 "tested" was really 6, and 13 after the
  renames). For debt you cannot pay now, clock the exemption (added date + reason + expiry) and give only *brand-new* entries a
  short grace window; without one, every newly deployed script fails the day twice — the floor row and the mutation harness's
  reason case — and pushes its author to write a reason under duress.
- **A coverage declaration is a claim, not a capability.** Writing `CASES_IMPLEMENTED = (..., "duplication", ...)` because
  the tool *should* detect duplicates — when its validator has no duplicate check at all — makes the matrix read 16 of 16
  while being wrong in the only direction that matters: reassuring. Declare a case only after the assertion exists and
  fails without the implementation, and add a mutation that removes the detection. Exemptions carry the same hazard one
  step out: "this does not apply to this recorder" is a claim about code that stops being true the moment the capability
  is added, so back each exemption with an **executed probe, not a keyword lookup** — run the tool and assert on what it
  prints ("the recorder emits no REFUSED", "`--help` exposes no ledger surface"); a grep for `CANDIDATES` keeps holding
  after the same capability is added under another name — and stamp it with a review clock. The best outcome is that the
  exemption disappears because the missing test was finally written (a "staleness is covered externally" exemption was
  hiding a recorder with no staleness handling at all). See `references/coverage-inventories.md` for the
  list/declaration/checker/exemption shape and the matrix format.
- **An early `return` inside one branch of a problem-collecting function drops every problem collected before it.** A
  checker that appended an age violation, then returned a freshly-built list from its probe branch, could never age a
  probe-backed exemption out — the violation was computed and thrown away. Build the returned list *from* the accumulated
  one (`probs = list(out)`) and let the self-test's aged case catch the regression; the same shape hides any validation
  that runs before a special-case branch.
- **A fact stored twice is a guard waiting to fail silently.** Every drift found in one long session was the same
  structure: a page vs a verdict file, a deployed script vs its source, a checker vs the check it claims, a manifest vs a
  second manifest, an anchor vs a registration, a documented test standard vs two suites. None was a logic error. The
  durable shape is one writer and N readers plus a check that refuses disagreement and *names both records* — and where
  the record must be renewed (a re-anchor after the old bytes are gone), the renewal needs a stated reason and figures it
  must reproduce, so the act cannot be a silent hash update. A second copy is only acceptable when a test fails the
  moment the copies differ.
- **A guard that only checks a field when it has the expected type silently skips every wrong type.**
  `hashed = list(raw.keys()) if isinstance(raw, dict) else []` followed by `if hashed and ...` turns a combined digest
  (a string) into "nothing to verify" and returns green — measured twice: the validator passed my own writer's
  string-form hash, and its per-symbol coverage check evaporated. When a field is required to be a mapping, a non-mapping
  value is the failure; assert the type, do not let the type select which assertions run.
- **A fixture that puts the signal outside the window tests the window, not the mechanism.** Before touching a tool
  because a new test fails, ask which mechanism the test claims to exercise: a one-name dependency fixture whose only
  winner sat in the first 12 of 60 trades failed the "most recent 20 trades" assertion, and the tool was right. Spread
  the signal through the sample so the assertion that fires is the one you named, and say which mechanism the fixture is
  isolating.

- **A new regression test failing is a claim about the TEST until the fix is ruled out.** Read the subject's own
  `return` statement before re-examining the fix. A scorer that returns `{"score": N, "max": M, "details": {...}}`
  makes `assert out["recovery_pts"]` a `KeyError` (the value lives one level deeper), and
  `sorted((p, str(p.get(k) or "")) for p in picks)` raises `TypeError: '<' not supported between instances of 'dict'
  and 'dict'` because tuple comparison hits element 0 — the pick dict — before the key. Both failures are
  byte-identical in appearance to "the fix did not take". Assert the value where it actually lives
  (`out["details"][...]`) and order with a key function (`sorted(picks, key=lambda p: ...)`), then judge the fix.
  Measured: two false REDs, both mine, before the module was ever suspect.
- **Test time-bounded logic by driving the clock, not by trusting today's date.** When the code under test decides
  something by comparing against `date.today()` — an evaluation date, a legacy cutoff, a retention window — a test that
  lets the real clock through silently changes meaning as the calendar moves: cases that should compute start refusing
  ("not yet due"), and the suite fails months later with no code change behind it. Give the tool an explicit
  `--today`/`--as-of` override (or inject a clock), run the compute cases past the boundary and the refusal case before
  before it, and assert both sides. The override also makes a boundary re-testable on demand instead of exactly once.
- **Simulate the CI runner's local clock, not your laptop's, when the code mixes UTC data with local `datetime.now()`.**
  A fake clock set to the developer's local timezone can produce a negative age (data looks fresh) so the new test passes
  on the UNFIXED code and proves nothing. Inject the two clocks separately — naive `now()` (runner-local; GitHub-hosted
  runners are UTC) and `now(tz)` (UTC) — write one case per machine (UTC runner and local EST), and require the suite to
  FAIL on the unmodified file before counting it caught. Confirm by copying the original files
  (`git show origin/main:<path>`) into a mirror tree with `tests/` and running the same test file there: expect the
  named assertions to fail (measured: 12 failed / 3 passed on old code, 15 passed on fixed).

- **A self-test that exercises a recorder must not write the recorder's real output.** Planted cases run the tool for
  real; if the tool appends to its production log, the fake entries land in the record and the tool then reports its own
  plants as findings (measured: a change-witness accused a config file of chronic undeclared editing that the test itself
  had performed, and the accusation looked exactly like the finding it was built to detect). Give every recorder a
  `--<record>` path override (snapshot, history, output) and have the test pass scratch paths, then assert the real
  record's line count is unchanged across the run. Same family as stubbing a live API: the test's own side effects become
  evidence unless the path is isolated.
- **An exact-string anchor into another agent's file expires the moment they rename or extend it.** Two self-tests went
  red in one night for wording alone: a declared-case tuple gained a member, and a status label was renamed. Match the
  structure instead (regex the `NAME = (...)` assignment and replace the whole literal) or assert the fact the line
  reports (path named, both hashes, `writers=NONE`) rather than the label. A fixture pinned to wording fails on a rename
  and says nothing about whether its subject still works — and its failure reads like a real defect until you open it.
- **A mutation must create a state the subject has never seen.** Re-appending a constant chunk reproduces bytes already
  recorded as a state, so nothing new is issued and the guard is correct to stay quiet — the case then reads as a blind
  guard when it is really a mutation that changed nothing observable. Write a unique marker per run and assert the
  planted edit changed the file's sha before trusting any verdict. NO-OP (the edit did not apply) and NO-NEW-STATE (the
  edit applied but reproduced a known state) send you to different places and both look like SURVIVED.
- **A case that only reaches its assertion in incidental state did not run.** An end-to-end case passed standalone and
  failed inside the daily suite because an earlier row had just healed the tree: the tool returned early ("nothing to
  do") and the comparison the case exists to exercise never executed. Force the precondition the case needs — write the
  stale marker yourself, restore it in `finally` — rather than relying on the tree happening to be in the right state on
  the day.
- **An assertion about state must account for every re-baseline the test itself performed.** A case named "restored
  tree reports no changes" failed because the loop before it had re-baselined the scratch snapshot to the *planted*
  bytes: after restoring the file the tree was legitimately different from that baseline. Re-baseline deliberately
  before asserting silence, and name each assertion after the property it tests rather than the step it follows.
- **A default-shaped value is not a measurement.** A recorder that stat'ed a file but failed to hash it wrote 64 zeros;
  every downstream comparison read zeros as a value, so a cross-record guard called a recorder defect "drift" and an
  unchanged file looked re-provisioned. Recorders must write `null` plus a status on read failure; checkers must treat
  all-zeros, empty and placeholder tokens as *no measurement*, reported separately and never compared as a value — with
  any deliberate exception (a `_at_record` key, a hash chain's genesis `prev_hash`) granted narrowly and tested in both
  directions or it widens silently.
- **A digest identifies bytes, not a file — resolve ownership before accusing.** "The recorded digest is not the live
  file's" means either the recorder measured another file (write-off) or the file was rewritten after the record was
  taken (honest history, old bytes usually still in a `.bak`). Index every digest in the directory and ask which file
  owns it, then let the record timestamp decide: live mtime **after** the record → history; live mtime **before** it →
  the recorder had the right file and measured something else. Measured: three "wrong-file hash" findings were all
  history, and reporting them as fabrication would have been a false accusation against a correct record.
- **A correction must preserve the original as a literal, not by re-reading the field.** Writing
  `preserved = entry[field]; entry[field] = verified` assumes nobody touched `field` in between — a peer had, so the
  "preserved" value became the corrected one and the record then claimed it had always held the new hash, which is
  worse than the defect being fixed. Write the known original literal, re-read after the write and assert it holds what
  you claim, and if the race already happened say so in the correction reason.
- **A witness must be a counter the subject cannot write.** Detection that relies on the recorder's own timestamp or a
  stored copy of a digest fails in both directions (two rewrites in one second defeat `>` on mtime; a second copy of a
  fact drifts). Keep a monotone per-file generation in a file no recorder touches, issue it only for *new* bytes,
  compare counters rather than times or digests, and sync the record before judging — a check can only see a move the
  record holds.

- **Two tests that edit one artifact race each other inside the same suite.** A mutation case that plants an edit and a
  refresh/rebuild row that fires whenever the tree moved will interleave, and the victim fails for a reason that has
  nothing to do with the guard: measured twice in one night (a claim test at 8 of 9 inside the daily, 9 of 10 the same
  way) while both passed standalone. The durable fix is a scratch root per test — the same knob the recorder's
  `--record`/`--snapshot` overrides provide. When a case genuinely must drive the real rebuild, serialise it: a lock file
  the rebuilder honours on entry and breaks after a stale window (so a crashed holder cannot block the suite), plus an
  env flag that lets the lock-holding test's own rebuild ignore the lock — otherwise the lock silently turns the test's
  subject into a no-op and the case "passes" without running.
- **A heartbeat proves the recorder ran, not that it read the published bytes.** Liveness and identity are separate
  questions with opposite failure modes (stopped looking vs looking at the wrong copy), so print them as separate lines
  and record the artifact hashes each observation read. Full treatment in
  `references/artifact-integrity-witnesses.md` ("Liveness is not identity", "Absence is a state").

- **A control must reproduce the defect's SHAPE, not just its class.** A conflict-marker guard whose
  control put the marker on its own line passed cleanly while returning **exit 0 on the real historical
  case**: the markers sat *inside a JSON string value*, so the file parsed and the line-start regex
  (`^<<<<<<<`, `re.M`) never matched — 28 corrupted metadata files had shipped that way. Build each
  control from the incident's actual bytes, and where a file type can never legitimately contain the
  token, match it **anywhere** in that type while keeping the narrower line-start rule for prose (a
  report about the incident legitimately quotes the marker inline; flagging that punishes the
  documentation). Then ship the control *inside CI* as a step that builds the offending tree and
  requires rejection, so the guard cannot silently regress to the generic case.

## Verification Checklist

- [ ] Baseline collected count recorded on fixed code, and it is > 0 items
- [ ] Reported count equals old-count + cases added (a runner above the new class silently swallows them), and both stdout and stderr were read
- [ ] Target file determined from the test's imports, not the task/commit prose
- [ ] Each test re-run after mutation: fails (not vacuous, not an unrelated import crash)
- [ ] Each test re-run after restore: passes
- [ ] Setup errors reported separately from assertion failures — a module whose fixtures error never ran its assertions
- [ ] Fixtures locate their anchor (and assert it is unique) rather than indexing a literal line
- [ ] Working tree clean (only intended artifacts remain)
- [ ] Per-test CAUGHT / NOT-CAUGHT verdict recorded
- [ ] When pytest is unavailable: shim-based run labelled as such (function-level, not a suite result), and any abandoned import-graph chase recorded
- [ ] A relaxed/loosened assertion proven with an accept+reject mutation matrix (all rows as predicted), file restored byte-identical
- [ ] No stub named after an installed package left on the import path; the real runner's version printed before the run
- [ ] A test failing on an exact literal: the subject fetched at base, failing head and a sibling ref, so "the
      test is stale" is a finding rather than an assumption
- [ ] A guard that pins an implementation shape versus a merged change: protected properties enumerated and verified in
      the new code, the guard rewritten against the new mechanism, and the *artifact* mutated to prove it still catches
      unbounded/phase-missing/fail-hard-removed hazards
- [ ] Test file compared branch-vs-main (size + fix marker) and `git log -- <test file>` checked before proposing a test edit
- [ ] Every scheduled/CI-invoked copy hashed against its repo source; a copy predating a self-check is stale, not trusted
- [ ] A fix whose correctness depends on caller config (workflow flags, fetch depth, CLI arguments) has a test asserting that config, plus a mutation that restores the old caller form and requires rejection
- [ ] Every liveness/service assertion names the exact status and path it requires (a 401 or a 200 from a UI route is not proof)
- [ ] Every silence claim paired with a speech assertion on a stubbed failure
- [ ] Each stub verified to actually intercept: substitute the module in `sys.modules`, not a name in a namespace
- [ ] A fake vendor driver reproduces the vendor's own refusal, and the pre-fix code fails against it with that message
- [ ] A writer's test asserts the number of rows/records written, not just exit 0 (a swallowed batch writes none)
- [ ] The whole gate set runs as one command whose rows name their gate, and that command is scheduled
- [ ] Sweep harness (if any): every case records NO-OP separately from SURVIVED, mutates data or its own fixture rather
      than a peer's source text, and only a full run writes the matrix
- [ ] The harness itself is meta-tested (disable one guard → SURVIVED), so a switched-off guard cannot pass unnoticed
- [ ] A mutation's channel matches the check's channel (a git-tracked check needs a *committed* mutation; an untracked
      write must stay green as its own accept case)
- [ ] Every planted failure actually turned its check red; a green negative test was investigated (cutoff/clock, type-skip,
      fixture placement), never recorded as a pass
- [ ] Time-bounded logic exercised through a clock override (`--today`/`--as-of`), with both sides of the boundary
      asserted rather than whichever side the real date happens to be on

## Final Rule

```
Fails unfixed AND passes fixed  -> the test is real
Passes both ways                 -> decorative or wrong file
Exit 0 with nothing collected    -> the run never happened
Relaxed test: N accept + M reject all predicted -> the relaxation kept its teeth
```
