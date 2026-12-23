# Registered claim guards

How to make a single surviving claim ("this rule loses less in a crash") survive contact with a future
agent, a data refresh, and a hostile reviewer. Everything here is generic to any falsifiable claim backed
by code + a data panel.

## The layering, in the order it pays

1. **Code checksums** — registered file hashes; a changed tool exits 2 before emitting a number.
2. **Rule hash + lock file** — canonical JSON of `{rule, falsifier}` hashed; the lock records the expected
   hash. Exit 3 = "rule and lock disagree", the common case of an honest-looking edit.
3. **Anchor kept out of the repo** — a second copy of the expectation (rule hash + code hashes) that the
   agent editing the repo does not control. Exit 4 = "rule edited *and* the lock updated to match".
4. **Threshold assertion** — the numbers the rule actually enforces (`MAX_DD = -35`) parsed out of the
   registered text and compared to the constant in code. Exit 5 = "code thresholds vs registration".
   Without this, layers 1-3 all hash JSON and none of them notices a changed constant.

Document the exit contract in the tool's docstring and on any human-facing page:
`0 OK | 1 falsifier/WITHDRAWN | 3 rule-vs-lock | 4 anchor | 5 thresholds`. Reserve `7` for "inputs went stale"
(a forward log that stopped growing, a missing month) and `9` for "the host dependency that runs this is dead"
(scheduler down, ticker stalled), so a non-zero code names the failure instead of merely signalling one. Gate code
that returns 0 for "could not check" is worse than no gate.

## Every guard must be demonstrated failing

For each layer, write the attack that should trip *that layer only*, run it, and require the exact exit
code. Assert the code, not "non-zero" — a different non-zero means a different layer fired and the one you
think is live may be dead.

- whitespace-only reformat of the registration → 0 (canonicalisation must ignore formatting)
- edit the rule → 3
- edit rule + lock consistently → 4
- change the code constant and re-record every hash → 5
- clean tree → 0

Package these as one script (`tools/test_<claim>_guards.py`) that mutates real files and restores them, so
the check is one command, not a hand ritual. Wire it into CI with `if: always()` and place it *after* the
gates that are legitimately red, or it never runs.

## Re-anchor procedure (order matters)

change code → update registered checksums → update anchor (both code hashes and rule hash) → run
`--verify-anchor` and require 0. Skipping the middle step makes every later run fail with a message that
looks like tampering.

## Mutating self-tests must be interruption-safe

A test that edits the registration and restores in `finally` leaves the repo broken when it is killed.

- copy every guarded file to a backup dir with a sha256 manifest **before** the first mutation
- install SIGINT/SIGTERM handlers that restore and exit 130
- `--restore` verifies each file's hash after writing and **keeps the backup** if any file fails
- `--check-clean` is read-only; when no backup exists it must fall back to the anchor rather than declaring
  CLEAN, because "no evidence of a problem" is not "clean"
- normalise manifest keys to forward slashes; a backslash key silently skips files on Windows while the
  restore still reports success

## Failure modes that actually bite

- **Defined but never invoked.** A `verify_thresholds()` that no one calls returns 0 forever. The negative
  fixture that expects 5 is the only thing that catches this. After adding any check, prove it fires.
- **try/except print-and-continue.** A required artifact (twin JSON, page, receipt) wrapped in `except:
  print(...)` lets the run exit 0 having produced nothing. A missing required output must return non-zero.
- **Absence read as success.** Same disease as `--check-clean` above: empty input, missing backup, no rows.
- **Patch silently no-oping.** A find/replace that does not match leaves the old code and looks applied.
  Assert the pattern exists before replacing, then re-read the file (or grep for the new symbol) and report
  only what is on disk.
- **Pre-flight calling the thing it guards.** Wrapper runs suite; suite runs wrapper to prove the tree is
  restored → infinite recursion, hung cell, orphan processes. Pass a skip flag (`SKIP_GUARD_SUITE=1`), set
  it in every child invocation from both directions, and make the wrapper's periodic pre-flight read-only.
- **Check placed after the repair it is meant to catch.** A staleness check that runs *after* the append
  refreshes the very log it is checking, so it always passes and can never fire. Order every pre-flight
  before the step that could fix the condition it looks for.
- **Test mode still publishing.** A run invoked with the skip flag wrote the status artifact anyway; the
  renderer then refused a guard-less artifact and left a good page beside a half-written twin. A test
  invocation must return before *any* write, not just before the expensive check.
- **A comparison that is red by construction.** Comparing a long pinned vintage against a shorter live panel
  flags every file every run. Detect the by-design case from the manifest (e.g. `window: full_history`) and
  print the reason instead of a DRIFT verdict, or the check teaches its reader to ignore it.
- **Treating an implementation disagreement as a bug first.** Diff the *convention* before the code: one
  implementation on close-to-close and the other on next-session-open, or one charging costs and the other
  not, explains most "two tools disagree" scares. A parallel edit landing in one copy is the other common
  cause.

## Two agents, one checksum table

When two edits land in the same window — a peer changes the monitor while you change the wrapper — the shared
registry is left inconsistent and the next run exits 2 with a message that reads like tampering, even though
neither edit was wrong. Recompute the registered checksums and the anchor **once, after the pair of edits**, and
record both changes in the re-anchor reason. Then verify `--verify-anchor` → 0 and run the guard suite before
doing anything else; a claim carrying a stale registry is indistinguishable from one that was edited.

## The deployed artifact is what runs

A scheduled job executes a **copy** of the tool — Hermes cron script mode deploys into
`%LOCALAPPDATA%\hermes\scripts`, and systemd/Task Scheduler do the equivalent. No layer of the repo's guard stack
covers that copy, and a copy can predate every improvement in the repo: it runs, exits cleanly, and prints the old,
flattering number. Every guard, anchor and self-test can be green while the thing that fires monthly is months behind.

- Diff the deployed file against its source by sha256 **and** byte size before trusting a scheduled claim; a multi-KB gap
  is the normal shape of this failure, and it is invisible to checks that only read the repo.
- Prove the deployed copy by running it *from its deployed directory with the scheduler's cwd*, not from the repo. Require
  the real exit code and the real line (a `WITHDRAWN` claim must print `WITHDRAWN` and exit non-zero), not a simulation.
- Keep the stale copy as `.stale-<timestamp>` instead of deleting it — the size and hash diff is the evidence.
- Put the comparison in the daily host-health check (exit 9 on mismatch) rather than trusting yourself to redeploy, then
  prove the check by planting a stale copy, watching exit 9 name the file and both hashes, and restoring.
- When one deploy directory holds several jobs' scripts, audit all of them: one stale copy means the rest are plausible,
  and a job whose source cannot be located is its own risk worth reporting.

## Input provenance (the part that is usually missing)

A registered number is only evidence if the inputs are pinned.

- Copy the exact files the rule reads into the repo (`data/panel/<claim>_<period>/`) with a manifest of
  sha256, byte size and source mtime, plus the expected outputs.
- Deliver the headline **from the pinned vintage**; run the live panel through a `--compare-vintage DIR`
  mode and print its verdict next to the number (`live panel: REPRODUCED | DRIFT (n files)`). Never let the
  delivered figure and the dependency check blur together.
- Hash **both sides** in the comparison. Hashing only the live panel against the manifest reported
  REPRODUCED while the pinned directory itself had been tampered with.
- Probe sensitivity with a **single bar** change. Scaling an entire price series by a constant leaves returns
  unchanged, so the numbers do not move and the harness looks broken when it is fine.
- Allow an env override for the vintage path (`HERMES_PINNED_PANEL`) so negative tests never have to touch
  anchored code; keep the anchored default the in-repo pin.

## Human-facing status: render a candidate, validate it, then publish

Render the page from tool output, never by transcription, and stamp it with the time observed. The order inside the
publisher matters more than the rendering:

1. regenerate any generated sources first (verdict / status JSON) so the page and its inputs come from the same run;
2. render to a **candidate path** (`.status.candidate.html`), not the published file;
3. run the consistency checks **against the candidate** (`--page <candidate>`), plus any prose-vs-artifact check;
4. only on success `os.replace(candidate, published)`; on failure delete the candidate and exit non-zero with the
   published file left untouched.

Two failure modes this prevents, both hit in practice:

- **Validating before rendering.** Tests run ahead of the render compare a verdict regenerated seconds earlier against
  last run's page, so they disagree on every run — a gate that can only ever fail. Render first, validate the candidate.
- **A second writer.** A leftover direct render call later in the same function re-published the page after the gate and
  bypassed it silently. Grep the publisher for every invocation of the renderer and keep exactly one.

Prove the gate both ways: a clean run publishes (record the page sha256) and a deliberately broken input exits non-zero
with that sha256 **unchanged** and no candidate file left behind.

## Verifying or fixing code in a repo that is not checked out here

Guard work often lands in a repo whose local clone is empty (`git rev-parse HEAD` → "does not have any commits
yet") while the failing CI run belongs to it. Do not conclude the work is impossible; build a working tree:

```
git clone --depth 1 --filter=blob:none --sparse <url> <scratch>/<name>
git -C <scratch>/<name> sparse-checkout set tools tests config docs/strategy_hub alpha_engine
git -C <scratch>/<name> fetch --deepen=25      # only when you need history to diff artifact versions
```

- Add the package the failing import needs (`alpha_engine` here) to the sparse set; a missing top-level package looks
  exactly like a broken patch until you check the error.
- A sparse tree cannot run the whole suite (hundreds of collection errors from modules outside the set). Say that in the
  artifact: the target file and its neighbours passing is local proof, and "CI green" stays unproven until the patched
  commit runs.
- Prove a failure is pre-existing before blaming the patch: `git stash push`, re-run the same failing test on clean
  `main`, `git stash pop`. An identical failure on clean main is not a regression — it is a separate card.
- History is how you attribute rows that quietly changed: fetch more depth and diff a per-id index of the published
  artifact across revisions (which ids carried a field at revision A, which do not at HEAD). That names the exact rows
  and avoids guessing at a count difference.
- In this environment `pytest` aborts during collection with `argument --browser: conflicting option string` because the
  seleniumbase plugin registers the option twice; run with `-p no:seleniumbase` to get a usable session.
