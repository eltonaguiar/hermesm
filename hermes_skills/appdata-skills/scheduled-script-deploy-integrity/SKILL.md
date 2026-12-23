---
name: scheduled-script-deploy-integrity
description: Use when a cron/agent script runs a copy and may be stale.
category: devops
version: 1.0.0
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [cron, deploy, integrity, shims, verification]
    related_skills: [hermes-cron-env-management, regression-test-verification]
---

# Scheduled script deploy integrity

## When to Use

Load this when a cron job or scheduled script may be running old code, when a deployed copy may differ from its repo
source, when adding or auditing a scheduled job, or when a publish gate must be trustworthy rather than assumed.

Cron jobs on this host run script COPIES from `%LOCALAPPDATA%\hermes\scripts`, not the repo. Everything in this skill
is about making "what is deployed, what changed, who said so, and when was it last verified" a checkable answer. A copy that stops
matching its source keeps running old code while every other check passes. Observed twice in one session: a monthly
wrapper sat 5.8 KB stale for hours, and a 4.6 KB copy of a 10.4 KB source ran for days.

## Detect

- `python tools/audit_deployed_scripts.py [--write]` — compares every job's deployed file with a source found in
  candidate repos. Statuses: `match`, `shim`, `broken_shim`, `stale`, `orphan`, `provisioned`, `missing`. Exit 9 if
  anything is stale/missing/broken. Mark claim-bearing scripts `CRITICAL` so their staleness fails the run instead of
  printing a line nobody reads.
- A name-variant is not a stale copy: compare after normalising (`_1d` suffixes, `=X`, `-USD`, pair names split on
  `+`). Three separate false alarms came from raw-name comparison.

## Prefer shims over copies

A shim is a <1 KB file that subprocesses the repo script and passes argv/stdout/exit code through. It contains no
logic, so it cannot be an old version of it. Keep the copy's self-check in the repo file (unnecessary for the shim,
useful for anyone running the copy). Every check that classifies deployments must learn the word `shim`, or it will
flag a legitimate shim as a defect.

A shim is only safe if it resolves: audit must confirm the target path exists, sits inside a known repo, and hashes to
the source. Regex path extraction can misread unusual shims — acceptable only because the failure direction is
BROKEN, never PASS.

## Provisioned scripts: a label is not a check

A manifest that records owner, origin and purpose for a script with no repo source is an assertion of intent, not
evidence of content. Record a sha256 at provisioning time and have the audit compare the deployed file against it:

- `provisioned` means the hash matches the recorded hash. A mismatch is `stale` and prints both hashes
  (`recorded=… deployed=…`) — the file is no longer what was provisioned, and with no source there is no diff to read.
- **Never update the manifest to match the file without investigation.** Silently rewriting a hash record to whatever the
  file now is ends its use as evidence. When a provisioned script drifts: (1) reconstruct the recorded version — the
  recorded hash frequently matches a `.bak-<tag>-<timestamp>` sibling still in the scripts folder, so diff deployed vs
  that backup to see exactly what changed; (2) decide intent from a checkable diff, never from a line count: a genuine superset can show dozens of "missing"
  lines when a docstring and imports were rewritten, and a rewrite can look like growth. Compare AST function names
  (added and removed), module-level names and string literals against the backup — a file that lost four functions is
  a rewrite, however many bytes it gained; (3) if nothing was removed at that level and every literal survives, it is
  the intended version — back up the manifest first
  (`provenance_manifest.json.bak-presolve-<date>`), then re-provision by recording the new sha256 with a per-entry
  `reason` + `recorded_utc` and bumping the schema version; (4) if functions or string literals vanished without an
  explanation, treat it as a security question, not bookkeeping.
- The reason must be falsifiable: name the functions or config keys added and removed, or state explicitly that
  nothing was removed. A hash proves a file changed; only the reason can say the change was wanted. A reason that
  cannot be checked is bookkeeping, and "strict superset" asserted over a file that lost four functions is a false
  record — correct it in place with a `reason_corrected_utc` rather than leaving both claims standing. Prove the new audit state by breaking it: tamper a currently-matching script,
  watch it flip to `stale`, restore, and confirm the clean counts return.
- **A snapshot that records a 64-zero hash recorded no measurement.** Sizes present, hash all zeros: the recorder
  stat'ed the file and failed to read it, and every later comparison reads the sentinel as a hash and calls it drift.
  Before touching either record, prove which side is wrong — hash the live file and compare both the hash AND the size
  against the canonical entry: a matching size plus a matching canonical hash means nothing was re-provisioned and the
  snapshot is defective, not the file. Correct the snapshot entry (verified hash in place, the original sentinel
  preserved in `dispatch256_at_record`, plus `correction_utc` and a `correction_reason` naming the defect), and teach the
  divergence guard to say "the record carries NO hash — a record with no measurement is not evidence about the file"
  instead of comparing the sentinel as a value. Prove it by planting a zero in the guard's own self-test: the guard must
  fail on the sentinel and pass once the entry is corrected.
- Expect the cascade and do not silo it: one changed non-critical script should fail the audit, the guard suite that
  runs the audit, and any health check that runs that — three red checks from one edit is the design working.
- A self-check inside the copy cannot catch a copy taken before the self-check existed; only the external audit can.
  That asymmetry is the reason to prefer a shim over a copy in the first place.

## A record must have one home

The provenance manifest is written to two places — deployed (`scripts/provenance_manifest.json`) and repo
(`docs/review_2026-12-07/script_provenance.json`). When both are writable they drift, and no reader can say which
is the record. Make ONE canonical and the other derived:

- The repo copy is canonical; `tools/sync_provenance_manifest.py` regenerates the deployed copy from it
  (`--check` exits 9 on divergence). Never generate in the opposite direction.
- The audit runs that `--check` first and REFUSES (exit 9) when the two differ, naming both hashes — every later
  hash comparison against an unnamed record is meaningless. Prove it: edit one copy deliberately, watch the audit
  refuse with both hashes, restore, confirm clean rc=0.
- Re-provisioning (recording a new sha256) requires a per-entry `reason` + `recorded_utc` and a schema bump, so a
  silent rewrite of the manifest to match the file is visible. Unless a deliberate review confirms the deployed file
  is the intended version (a self-documenting superset of the recorded one), a mismatch is a question, not a
  bookkeeping fix.
- Generate the canonical too: a hand-written canonical goes stale exactly like a deployed copy. A builder that scans
  the scripts folder and rebuilds sha256/size/mtime while preserving owner/origin/purpose/reason covers every file on
  disk, not just the ones someone remembered to add — a full scan typically finds a third of the scripts missing from
  a manifest maintained by hand. Classify each entry (provisioned / copy / shim) so a shim is never counted as an
  unrecorded script, keep the previous reason in `superseded_reason` when content changes, and refuse to drop an
  entry whose file vanished — mark it `no longer on disk`, because a disappearance is a finding, not a cleanup.
- The generator is the ONLY writer. Hand-editing a generated file leaves a different serialisation and `--check`
  returns 9 with "canonical is STALE"; that refusal is the discipline working, not an obstacle to work around.
- Run the builder and the sync INSIDE the daily job, ahead of the checks, as a check row of its own — otherwise the
  audit compares against a record describing whenever someone last remembered. Surface new files in that row
  (`N not yet reviewed (names)`) and put the count FIRST: row renderers truncate from the right.
- Any field a generator carries across runs must be in its preserved list, and a stamp must survive an unchanged hash.
  Miss either and the second run differs from the first, so `--check` exits 9. Running the tool twice is the cheapest
  bug detector it has.
- See references/provenance-generator.md for the generator/escalation recipe and the test matrix that proves each path.

## Scheduled scripts must find their repo explicitly

`ROOT = dirname(dirname(__file__))` is wrong for a script running from the scripts folder — it resolves to the hermes
root. Use ordered candidates (env var, known repo path, `__file__` parent) and take the first that contains the tool.
This exact bug broke the first scheduled run of two different scripts.

## Publish gates

When a job writes a page or report: render to a candidate path, validate the candidate, then `os.replace` into place.
Validating before rendering compares fresh data against a stale artifact and fails every time. Remove any leftover
direct-write call or it silently bypasses the gate.

## One command, then a clock

Collapse the contract into `tools/check_all.py` (cheap checks first, one line each, non-zero on any failure) and run
it from cron daily, no-agent script mode.

- `hermes cron create "0 7 * * *" --script <name> --no-agent` takes a **basename that already exists in the scripts
  folder**, not a repo path: passing `tools/check_all.py` fails with `Script file not found: …\scripts\tools\check_all.py`.
  Deploy the file (or its shim) into the scripts folder first, then register the basename. A job created that way
  persists in `cron/jobs.json` and survives restarts.
- Verify registration by forcing one run (`hermes cron run <id>`) and reading `hermes cron runs <id>` — a failed run
  whose recorded stdout names the failing check is the proof the wiring is real; a green `create` response is not.
- A contract only the monthly job exercises can be broken for 30 days.

## Unreviewed is a state with a clock

`not yet reviewed` and `CHANGED since last generation` are states, not verdicts. Without a clock they sit forever and
the only signal is one line in a long output.

- Stamp `not_reviewed_since` when an entry enters either state, keep it verbatim while the hash is unchanged, and
  backfill older entries with an explicit `not_reviewed_since_estimated` flag rather than pretending to know.
- Escalate on cadence, not every run: after N days (default 7) create ONE card per script per ISO week with an
  idempotency key (`unreviewed-<script>-<year>-W<week>`), and cap cards per run (default 5) so a backlog drains
  instead of flooding the board.
- The escalation row must never fail the contract run — a backlog is a finding, not a reason to stop reporting
  everything else. Print `unreviewed N | escalated M | already carded this week K | closed C | too young Y`.
- Close the loop: once a real reason is written, the next run completes the card and drops it from the state file.
  Keep `script -> {card, week, since}` in one JSON state file under docs/; do not try to re-derive card state from
  the board.
- Prove all three paths with an injected stale entry plus a `--today` override: it escalates once, a same-week rerun
  reports "already carded this week" with no duplicate, and writing a reason closes the card.
- Expect the clock to quantify the debt rather than hide it. A manifest where most entries read "not yet reviewed"
  proves files exist, not that they are wanted; that number belongs in the artifact, not in a footnote.

## Reasons are claims — test them

A written reason is an assertion about behaviour. Presence is not truth: a reason saying "cron shim, delegates to the
repo so it cannot go stale" is falsified the moment the target is renamed, and nothing in the hash check notices.

- Floor the text: minimum length, no generator placeholder, an owner present. Without a floor the manifest fills with
  empty strings that pass any "has a reason" test.
- **Treat an empty or missing reason as unreviewed, explicitly.** A predicate like
  `reason.startswith("not yet reviewed")` cannot see an entry whose reason is `""` — the queue then reports a clean
  zero while a third of the scripts have never been described. Match absence as well as placeholder, or the check
  measures its own vocabulary instead of the state.
- Test claims by class, cheapest first: **shim** — the repo tool it names must exist (parse the `tools`, `<name>`
  join out of the body); **host path** — an absolute path it names must exist, with external-drive paths as warnings
  rather than failures; **service** — the exact path it names must return 200 *without* the credential the caller does
  not claim to have, so a 401/403 fails the claim rather than being counted as "reachable" (a lenient `<500` probe
  passed while a UI route answered 200 and the API refused everyone). Each class is a few lines and they fail
  independently. Claims about *silence* ("prints nothing on a healthy run") need the opposite pair of assertions —
  empty output on health and the specific alert on a stubbed failure — see
  `references/reason-claims.md`, and the silence-contract reference kept by `regression-test-verification`.
- A claim check earns its keep by finding a job that still runs and still writes output while a third of its inputs
  have silently stopped working — degraded, not failed. Fix the script (correct endpoint, correct model ids,
  credential from the store the other working tools read, loud error when it is absent) and prove the fix with live
  calls, not with the patch applying cleanly.
- **A gitignored input makes the job a guaranteed no-op, not a degraded one.** `git check-ignore -v <path>` names the
  ignore rule and `git ls-files --error-unmatch <path>` returns 1, so no checkout can ever contain the file and the
  loader's empty branch runs on every tick while the job reports success. Detect by deleting the file and running the
  entrypoint (exit 0 + an "empty" log line is the defect), then fix both halves: a gate step that fetches and validates
  the input with `set -euo pipefail` (never `|| echo "::warning::"`, which preserves the no-op), and a producer that
  raises `::error::` when the file is absent while still treating a genuinely empty input as success. Recipe, YAML and
  the negative controls: references/gitignored-input-noop.md.
- **Write reasons AFTER a generation pass has recorded the hash they describe.** The builder sees a hash mismatch on
  the same entry and replaces your new reason with `CHANGED since last generation`, parking your text in
  `superseded_reason`. Sequence: generate → write reasons → generate again → `--check` rc=0.
- See references/reason-claims.md for the class table, the investigation recipe and the test matrix.

## A registration needs a producer

A record that claims "we are tracking X forward" is a promise about future data. Name three things before it means
anything: the file that will hold the data, the script that writes it, and the cadence. Without a producer,
"no new rows" and "nothing is generating rows" are the same observation — and that is how a monitored family can be
quiet for months with no defect anywhere.

- Checker shape: one row per registration, failing when the file is missing, when no scheduled job runs the writer, or
  when the file has not moved in twice the stated cadence. Allow indirect writers by naming both `writer` (the tool) and
  `via` (the scheduled script that calls it) — a monthly wrapper invoking `forward_log_append.py` is real plumbing.
- **An agent-prompt job is not a producer.** A cron entry that asks an LLM to update a file can return success having
  written nothing, and its silence is indistinguishable from a quiet strategy. Record it as a weaker guarantee, let it
  pass only against a dated baseline, and replace it with a script that computes the values.
- **The writer must read its parameters from the registration, not a second hardcoded copy.** Universe, thresholds and
  cost floor come from the registration file; the writer refuses to run when they are absent, and the duplicate literal
  list is deleted rather than annotated "keep in sync".
- **A registration that does not enumerate its subject is unfalsifiable.** "Equity universe" with no tickers means two
  writers can produce two different records and neither is wrong: one wrote `AAPL/MSFT/NVDA`, the other twelve ETFs, both
  consistent with their own hashes. Before any observation counts, the registration must state the tickers, the admission
  rule, the point-in-time rule and what happens to survivorship; the validator then compares every entry's universe
  against it and fails on a mismatch.
- **A writer that cannot compute a registered instrument writes a refusal, never a value.** "Not computable: needs a
  wider universe / a fill-time input" plus a partial exit code is a finding the operator can act on; a plausible number
  produced on the wrong universe is the thing this whole skill exists to prevent. Label own-universe substitutions
  (`scope=PROXY_<name>`) in the entry itself when you must compute on a proxy.
- Legacy rows predate the producer: attribute them by comparing against the first entry the tool itself wrote, and report
  them as unattributed history instead of failing on them forever.

## Onboarding a new scheduled script

A new cron script trips several gates at once, and every one of them fires on the next contract run. Do the whole set in
the same pass instead of discovering them one red run at a time:

1. Write the file as a **shim** (subprocess the repo script, pass argv/stdout/exit through). It contains no logic, so it
   cannot be an old version of it, and it cannot drift.
2. Decide the no-op behaviour. **A job that usually has nothing to do should exit 0 with NO output** — a weekly "nothing
   happened" message is one nobody reads, which is how the one message that matters gets skipped. Say so in the
   docstring, because the silence-coverage check derives its claims from that text.
3. Add the silence test in the same pass: healthy/stubbed input → empty stdout and exit 0; the changed case → the
   specific text; missing target → a loud non-zero. An allowlist is not the answer for a file you created minutes ago —
   the baseline is for debt you inherited, not for your own new gap.
4. Add the provenance reason **after** the generator has recorded the hash, then regenerate and `--check` (see the
   two-pass ordering above). Writing it first parks your text in `superseded_reason` and replaces it with `CHANGED`.
5. Register the job by **basename** (`hermes cron create "<sched>" --script <name> --no-agent`) after the file exists in
   the scripts folder, then force one run and read `hermes cron runs <id>` — the recorded output is the only proof the
   wiring is real.
6. Run the contract last. Expect new-script rows to appear and go green only once steps 3-5 are done; if a row names your
   file, fix the file, do not widen the check.

## Editing files another agent may also edit

Peers, fleet workers and background runs edit the same tools and manifests.

- Recompile and re-run after EVERY edit, not at the end. An undefined name or a missing import fails on the next run
  and presents as a silent `rc=1` with empty stdout — read stderr, not just the exit code.
- **A text patch that reports success is not an applied patch.** Assert the anchor exists before replacing
  (`assert old in s`) and assert the post-condition in the file afterwards (grep for the new line). Two failures in
  one session came from this: a header replacement whose anchor did not match left the request unauthenticated while
  the patch reported success, and a by-index insert landed in the wrong function because the anchor line appeared
  twice. When inserting by line number, print the enclosing `def` you are inside first; when replacing a block, print
  the resulting lines back.
- When adding a call inside an existing script, confirm the names it needs (`subprocess`, `sys`, `time`) are in that
  file's import line; each module's imports differ.
- Read-modify-write on a shared JSON record can revert a peer's update between your read and your write. Re-read
  immediately before writing; if the audit then reports a value you did not intend, recompute from the file on disk
  after verifying its content instead of trusting the in-memory copy.
- Prefer a generator plus a refusal check over hand edits: it narrows the window in which two writers can disagree.

## Verify by breaking it

Every check above was wrong on first run and looked green: a gate that ran before its own input existed, a constant
undefined because another worker had rewritten the line it anchored on, a checker stub that reported green because it
predated the self-check. Prove each check by planting the defect and watching it fail, then restore.
