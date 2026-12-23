---
name: forward-trade-recorder
description: Maintain forward-trade recorders for registered hub tests.
version: 1.0.0
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [forward-trade, recorder, plumbing, strategy-hub, cron]
    related_skills: [strategy-hub-maintenance, kanban-board-ops, coms]
---

# Forward-trade recorder maintenance

## When to Use

A registered forward test (prereg_forward_5survivors, prereg_remaining_three, etc.) names a forward log file but nothing under `tools/` writes it. An agent-prompt job can return success having written nothing, and every claim resting on that file inherits that weakness. Use this skill when a forward registration exists without a script writer: write the recorder, validate its output, patch the plumbing check, schedule it on cron, and record the artifact under `docs/`.

## Core pattern (mirrors record_hrv_forward.py)

1. **Read the registration.** Load `docs/strategy_hub/prereg_forward_5survivors.json` (or equivalent). Extract the declared rules: strategy ids, cost basis, required_n, cadence, and the pinned panel/universe definition. Do not hardcode a second universe — a missing registered universe is an error, not a fallback.
2. **Write `tools/record_forward_five.py`** (or the strategy-specific equivalent) on this pattern:
   - **Out-of-sample by construction**: a trade/entry counts only if its date is on or after the registration date; entries before registration are legacy, kept as history, never counted as live.
   - **Append-only**: an entry already in the log is never rewritten; only new keys are added.
   - **Per-symbol input hashes**: one sha256 per input file, not one combined digest — a reader must know which input moved.
   - **Writer attribution**: every new entry records `writer: tools/record_forward_five.py` and `observed_utc`.
   - **Scope marking**: when the computed rule is measured on a proxy panel (e.g. ETFs instead of the registered equity names), state `scope=PROXY` in the entry itself — never present proxy output as the registered universe.
   - **Refuse, never fabricate**: candidates whose rule cannot be computed from the available inputs (wrong universe width, no machine-readable definition, fill-time ledger dates) are refused by name with a reason. Refusals are reported, never silent.
   - **Silent when nothing new**: if no new entry exists for this `as_of`, print "nothing new for this as_of" and exit 0.
   - **Disappearing trade = failure**: if an entry in the log is absent from the source, the source was rebuilt differently — exit 9 (record and ledger disagree).
   - **Stale source warning**: if the source file has not been regenerated in >45 days, print a WARNING — "no new trades" looks identical to "a quiet strategy."
3. **Write `tools/test_record_forward_five.py`** covering:
   - **append-once**: fresh `--write` on a scratch out file appends computed entries with correct writer + input hashes.
   - **no-append-twice**: second `--write` with same `as_of` adds zero new entries (entry count stable).
   - **unattributed-entry refusal**: `--validate` on a planted entry with no `writer` returns rc=9.
   - **outside-universe-pick refusal**: `--validate` on an entry whose `picks` contain names outside its own `universe` returns rc=9.
   - **refused-candidates-reported**: `--write` reports `REFUSED <sid>` for each uncomputable candidate and exits 4.
   - **provenance and scope refusals** (the ledger-sourced recorder's half of the same standard): a duplicated key, an
     entry with no `ledger_sha256`, and an entry dated before the registration each return rc=9 — an append that cannot
     say where it came from is not a forward record.
   - **no-leak**: the suite asserts the real forward log did not gain any test entry (scratch `--out` only, checked after
     the run) — a test that writes into the record it protects is a defect, not an inconvenience.

   **Every positive case above must be proven able to fail.** The refusals are negative by construction; the append and
   idempotence cases are not, so add a mutation to the guard sweep that deletes the writer field, or makes the containment
   filter a no-op, and require the suite to go red. A recorder suite that has never failed is a suite that cannot detect
   an append losing its provenance.
4. **Patch `tools/check_forward_plumbing.py`**: the `PLUMBING` entry's `writer` must match the script name that `hermes cron list` shows as scheduled — the filename copied to `C:/Users/zerou/AppData/Local/hermes/scripts/` (e.g. `record_forward_five.py`), not the repo tool path (`tools/record_forward_five.py`). The check answers "is anything scheduled writing this file", so a repo-tool name that no job runs reads as `no scheduled job`. When the writer is invoked *by* another scheduled script rather than having its own job, set `writer` to the invoked tool and `via` to that scheduled script (e.g. `writer: forward_log_append.py, via: cron_momentum_drawdown.py`).
5. **Schedule it with a SHIM in the hermes scripts folder, never a copy**: write a ~1 KB delegating shim at `C:/Users/zerou/AppData/Local/hermes/scripts/<name>.py` that resolves the repo target, `sys.exit(8)` printing `target not found` when it is missing, and passes argv/stdout/exit code through; then `hermes cron create '<cron>' --name <job-name> --script <shim-name> --no-agent`. A full copy of the tool is the standing defect this tree keeps finding: peers redeploy it, the copy diverges, the deploy audit flags it, and a peer's copy can overwrite a mutation mid-test. The `--script` parameter takes a filename only — no path, no arguments, so a mode flag like `--write` must be baked into the shim's `subprocess.run([...], )`, not appended to `--script`. Give the shim a written provenance reason and two delegation tests (silent on a no-op run, exit 8 when the target is gone).
6. **Verify plumbing passes**: run `python tools/check_forward_plumbing.py` and confirm `writer_scheduled: true` and `0 problem(s)` for this registration.
7. **Write the artifact** under `docs/review_2026-12-08/` (or current date dir) summarizing: writer script, test results, cron job id, plumbing status, baseline state, registration status line.
8. **Complete the kanban card**: `hermes kanban complete <id> --result "<one line with numbers>"`, then publish COMS and open the next card.

**Shell hygiene (Windows)**

Before spawning `python` or `hermes` via subprocess:

1. Pop `PYTHONPATH` and `PYTHONHOME` from the environment — Hermes's venv leaks them into child processes and Python dies at load with `0xc0000142`.
2. Call Python by absolute path: `C:/Users/zerou/AppData/Local/Programs/Python/Python314/python.exe` — never bare `python` (hits the WindowsApps alias stub).
3. Call `hermes.exe` by absolute path: `C:/Users/zerou/AppData/Local/hermes/bin/hermes.exe` — the `terminal` tool's MSYS bash wrapper is broken at line 77.
4. When `hermes cron create --script` rejects a path, use just the filename — the cron system resolves `--script <name>` to `C:/Users/zerou/AppData/Local/hermes/scripts/<name>`; it does not accept paths or arguments after the name.

```python
import os, subprocess
env = os.environ.copy()
env.pop('PYTHONPATH', None)
env.pop('PYTHONHOME', None)
subprocess.run([r'C:/Users/zerou/AppData/Local/Programs/Python/Python314/python.exe', 'tools/record_forward_five.py', '--write'], cwd=ROOT, env=env)
subprocess.run([r'C:/Users/zerou/AppData/Local/hermes/bin/hermes.exe', 'cron', 'create', '0 9 1 * *', '--name', 'forward-five-recorder', '--script', 'record_forward_five.py', '--no-agent', '--deliver', 'local'], cwd=ROOT, env=env)
```

## Registration satisfiability: audit every gate, not just the one in front of you

A recorder makes a registration measurable; it does not make it satisfiable. Run the rate audit over the whole book:

- **`tools/audit_registration_rates.py`** reads each registration's `required_n` (and `floor` where one is declared) plus the
  canonical ledger, computes trades-per-year per strategy, and prints months-to-gate against the registration's own horizon.
  Wire it into the daily contract, so a NEW impossible gate fails the same day it is filed.
- **Judge a gate by its floor, never by its target.** A registration that evaluates at 15 trades and keeps 40 as the
  full-power target fits its horizon; scoring it against 40 repeats the exact defect the audit exists to find. The
  artifact must expose the floor and the target in separate fields (`gate_months` vs `months_to_required`) — read the
  floor. A summary that summed the target field reported 5 of 5 unreachable where the floor gives 4 of 5, and the extra
  row inflates the finding by a whole registration.
- **Withdrawn candidates are history, not failures.** Print their arithmetic (it is often the evidence for the finding) but
  do not let them turn the row red — the finding is about registrations that are still live.
- Measured on one book: 4 of 5 registrations could not reach their own `required_n` inside the 24-month horizon they set
  (45, 114, 72 and 100 months at their own trade rates), because `required_n` had been copied from each candidate's
  in-sample trade count. The withdrawals were correct AND the gates were unsatisfiable. Write both halves: a reader who
  gets only the first concludes the tests were fair.

Then **thread the finding through every surface that states the outcome**, not just the page you happened to write: the
verdict JSON (through its builder, never by hand), the memo's generated status block, and any summary page. A finding that
lives in one document and not the others is the same duplication this repository keeps producing, and the surface a reader
actually opens will be the one that still carries the old story.

Audit skeleton, power arithmetic and the generated state-page pattern: `references/registration-satisfiability-and-state-pages.md`.

## Pitfalls

- **Read the file before opening it for write, in two statements.** `open(path, "w").write(mut(open(path).read()))`
  evaluates the truncating `open` first, so the mutation receives an empty string: the guard is handed an empty program
  that exits 0, the case reports SURVIVED against healthy code, and the file itself is left empty. This destroyed a
  registration lock file in practice. Bind `src = open(path).read()` then `out = mut(src)` then write, and refuse to test
  a mutation whose output is empty.

- **Assert the diagnostic the check under test emits, never a token two checks share.** The provenance case looked for
  `"ledger_sha256"`, which the generic missing-field assertion also prints — so switching the dedicated provenance check
  off left the test green, and the mutation sweep reported SURVIVED against healthy code. Assert the sentence that only
  that check can produce (`"cannot be traced to the ledger"`). When two checks guard one field, the test must distinguish
  which one ran, not merely that the field was mentioned.
- **A sample-size gate must be time-bounded, or the candidate is parked rather than tested.** Before filing or accepting a
  `required_n`, compute the strategy's own trade rate from ledger history (`len(trades) / years_elapsed`) and state the
  implied calendar time to reach that n. Measured: a candidate averaging 16.8 trades a year against a `required_n` of 40
  implies roughly 2.4 years before the gate can close — the threshold had been copied from a holdout's n without anyone
  doing the division. A gate that cannot close inside a useful horizon is a parked strategy wearing a test's clothes: file
  an evaluation DATE instead (evaluate at N months with whatever non-overlapping trades exist, one extension, then
  withdraw), express the sample requirement as a power statement rather than a hard floor, and let the evaluator refuse
  before that date rather than refusing below the floor for ever. Report the implied years in the artifact and on any
  summary page — the number changes what the operator decides.
- **Every window a falsifier names must exist on its own evaluation date, or it fails for want of data.** The calendar
  arithmetic applies one level down from `required_n`: a rule that judges "the last 20 non-overlapping trades" needs 20
  trades before it can run at all, and at a measured 1.40 trades a month that is 14.3 months — after a 12-month
  evaluation, so the filed rule would have failed H1/H2 at the very moment it was meant to judge the candidate. Before
  filing, compute months-to-window for each window, and when one cannot exist at the primary date, size the primary test
  on the full record (stating the power at the expected n) and make the short window mandatory at the extension. Report
  an absent window as `WINDOW NOT YET AVAILABLE` with the date it appears — never as a fail and never as a pass:
  "fails for want of data" is how a test becomes a lie.
- **A date-driven evaluator needs a clock override, or its tests decay with the calendar.** Give the tool
  `--today YYYY-MM-DD` (or an injected clock) so the suite can exercise both sides of the evaluation boundary: compute
  cases run with the clock past the date, the refusal case runs before it. A test that lets the real `date.today()`
  through silently changes meaning as months pass and eventually fails for no code change — the same defect as a
  hardcoded cutoff date, approached from the other side.
- **A registration can be `runnable: False` for months on an input-format defect — read `blocked_reason`, not the
  count.** The audit line `registry runnable=8/9 blocked=1` reads like a rounding detail; the blocked entry said
  `measurement void: universe recorded as EURUSD..USDCHF (no =X suffix); yfinance returns HTTP 404 'Quote not found'
  for all 6 symbols`, with `family_implemented: True` and `missing_required: []` — nothing was wrong with the code, the
  symbols were unfetchable, and that test had been registered 171 days with `n=0, rate_per_day 0.0`. Print
  `test_id` + `blocked_reason` for every non-runnable entry in the artifact and in any status line: a blocked test is an
  input-format defect, not a slow market — but the repair is a **re-registration, never an in-place edit**. A filed
  test's universe and params are part of its record: rewriting them mid-flight makes the filed measurement post-hoc and
  deletes the evidence the void documents. File `<id>R` with the corrected spelling, `re_registration_of: <id>`,
  `counts_as_new_trial: True` and a written `re_registration_reason`; keep the void row's `measurement_void_reason` and
  leave its `runnable: False` standing. A blocked row that stays blocked *because it was superseded* is a correct state,
  and a verdict must not read it as a repair target — the T1-style line should say `blocked=1 (void history, superseded by
  <id>R)`. When a peer's fix already exists in this shape, confirm it before proposing your own: an in-place edit to a
  filed universe is the one change that cannot be undone from the file alone. Distinguish the three states explicitly — **blocked** (registry says it cannot run),
  **waiting** (runnable, too new), **accumulating** (runnable, producing) — because a pass condition that counts only
  `realized.n` reports all three as the same `0`. When `rate_per_day == 0.0` and `eta_days is None` on a test open ≥30
  days, that is a defect, not "no pace yet".
- **A count typed into generated prose is the same defect as a hardcoded cutoff date.** Writing "28 checks" or "19 guards"
  by hand into a summary page is true on the day it is written and silently wrong after the next check is added. Derive
  every number at render time from the file that owns it; where a number cannot be derived at render time, print the
  requirement and the cadence instead of a figure ("the exact row count is printed by each run"), because an underivable
  number is a guess with a timestamp on it.
- **A sync check that compares two recorded hashes can only ever agree with itself — read the source of record every
  run.** A registry audit reported `registry_in_sync: True` because it compared a stored `registry_sha256` against a
  stored `registry_fte_sha256`, both carried over from the previous run. The source of record had since moved ahead of
  the mirror, so the check kept passing while the mirror lagged — and because the *source* was the one ahead, the
  direction was inverted too. Compute both hashes on the run, name the source explicitly (e.g. `registry_source_fte`),
  and fail when the mirror differs. A mirror rebuilt from a stale copy silently drops fields added on the source,
  including the re-registration reasons that make a retried test honest rather than a quiet retry. Hash **normalised
  content, not raw bytes**: the same registry is LF in git and CRLF in a Windows worktree, so a raw hash reports
  drift for identical text (measured: `abcc33de…` vs `1c601e0a…` for the same content). And when the source cannot be
  read at all, publish **unknown**, not true and not false — a three-way exit code (`0` in sync, `1` drift,
  `2` unavailable) is only useful if the caller keeps it: a multi-command `run: |` step runs under `bash -e` and
  aborts on the first non-zero exit, collapsing "unavailable" into "drift" and handing a foreign repo's outage the
  power to red your own gate.
- **A generated artifact can change schema under its builder mid-edit; accept every spelling and derive prose from the
  numbers.** One audit artifact was regenerated while its consumer was being edited, moving
  `months_to_gate`/`the_finding` to `gate_months`/`status`. The builder's first run emitted a null section — `0 of 5`,
  empty ids — which would have published a finding of zero. Read the alternatives in one place (`gate_months |
  months_to_gate | months_to_required`), compose the finding sentence from the arithmetic when the prose field is
  absent, and assert the section is non-empty before writing it. A null section is a silent retraction of the finding,
  not a failure any gate will notice.
- **The recorder's `--write` flag is required to actually append entries.** Running without `--write` reports what it would do but writes nothing. A cron job created with `--script record_forward_five.py` (no `--write`) runs in report-only mode; either wrap `--write` into a shim script in `hermes/scripts/` or accept report-only cron runs and append manually.
- **The case list must exist once, and be executable.** `tools/recorder_standard.py` holds the standard's case ids with a
  one-line description each; both suites import it, declare `CASES_IMPLEMENTED` from it, and
  `tools/check_recorder_coverage.py` prints a per-case matrix and fails on a case covered by neither suite nor an
  exemption. Do not restate the case ids in this skill or in a second test file — prose points at the list. When a case
  genuinely does not apply to one recorder, record an exemption **backed by an executed behaviour, not a keyword** ("run
  the recorder and require that it prints no REFUSED"; a grep for a capability name fails to notice the same capability
  added under another name) and give it a `written_utc` that ages out — an exemption is a decision with a shelf life. The
  best outcome is that the exemption disappears because the test was finally written: a staleness exemption stood in for
  a recorder with no staleness handling at all.
- **Declare a case only after its assertion exists and can fail.** Writing `CASES_IMPLEMENTED` from memory of what the
  recorder *should* do is how a matrix ends up reporting full coverage over an absent check: the five-survivor validator
  had no duplicate detection at all while its suite declared the `duplication` case. Add the detection, assert it, prove
  the assertion goes red when the detection is removed, and only then declare.
- **The validator's legacy allowance must come from the data, not a literal date.** A cutoff compared against the host
  clock, when the literal sits in the future relative to that clock, classifies every entry — including a deliberately
  planted bad one — as harmless history and the negative test passes while proving nothing. Derive the cutoff from the
  record itself (the first entry this tool wrote) and, when no entry is attributed to the writer at all, treat that
  absence as the finding rather than falling back to a date that forgives everything.
- **A required field's type selects which assertions run.** `hashed = list(raw.keys()) if isinstance(raw, dict) else []`
  makes a string-form digest look like "nothing to verify" and the per-symbol coverage check evaporates. Assert the type
  and fail on it; do not let it choose the checks.
- **A log written by an LLM job is indistinguishable from a quiet strategy.** Nothing under `tools/` writing the file and
  an agent-prompt job named in cron is the weakest state a registration can be in: the job can return success having
  written nothing, and every claim resting on that file inherits the weakness. Until a script writer exists, keep the
  registration in a baseline file with a date and a reason (same clock as any other allowlist) so the gap is a number,
  not a hope — and delete the baseline entry in the same change that lands the writer. If the baseline file is empty `{}`
  (no entry for this registration), there is nothing to delete; the writer landing alone is sufficient for the plumbing check to pass.
- **A harness with passing tests is not a running test — verify something schedules the entrypoint before declaring the clock open.** Pre-registration work can land the screen tool plus its offline suite and still leave the test unwired: nothing in `.github/workflows/` invokes the harness, so the clock silently never opens (measured: a 30-day equity pre-registration had its frozen rule and 30 green tests on main, and zero workflows referenced the tool — the first scheduled run would have been the actual start). After landing any pre-registered harness, grep the workflow tree for the entrypoint name (`git grep <tool> <ref> -- .github/workflows`) and confirm a scheduled job calls it with the correct args before reporting the test as started; a runnable tool with no caller is the same weakness as a registration with no writer.

## Exit codes the recorder uses

| Code | Meaning |
|------|---------|
| 0 | wrote entry or nothing due — all good |
| 4 | some candidates refused (reported, never silent) |
| 8 | panel directory missing |
| 9 | output/record conflict — record and ledger disagree |

## Standing acceptance criteria

- The forward log is appended to by a script the plumbing check can name.
- Both recorder suites implement the standard in `tools/recorder_standard.py`, declare it via `CASES_IMPLEMENTED`, and
  `tools/check_recorder_coverage.py` exits 0 with a per-case matrix — every pair covered, or exempted with the condition
  that makes it inapplicable.
- Tests cover append-once, no-append-twice, duplication, the lost-trade refusal, and the stale-input warning — and every
  positive case is proven to fail by a planted defect, not merely asserted.
- A deliberately disabled guard (mutate one check to return 0 always) makes the job speak.
- A NO-OP mutation is reported as a failure, not a pass, and a case whose guard is ALREADY failing before the mutation
  (clean_before != 0) is reported as STATE-RED rather than as a catch — the tree needs attention before that case proves
  anything.
- The matrix records git-level file hashes before and after so a failed restore is visible.
- The baseline entry is deleted once the writer is scheduled — the check must pass without it.
- The registration's status line states where its numbers now come from.
- The registration's sample-size requirement is time-bounded: either an evaluation date with at most one extension, or a
  recorded reason why `required_n` is the binding constraint and how many years it implies at the strategy's own trade rate.
  Every window the falsifiers name is checked the same way — it must exist on its own evaluation date, or it is reported
  as not yet available with the date it appears rather than as a failure.
- Do not push; the artifact under `docs/` is the deliverable, push is the owning seat's job.
