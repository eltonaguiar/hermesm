---
name: hermes-cron-env-management
description: Managing Python venv dependencies for Hermes cron jobs
---

# Hermes Cron Job Environment Management

## Overview

Hermes cron jobs run in Python venvs located under `C:\Users\zerou\AppData\Local\hermes\installs\<id>\environments\<env_id>\venv\`. Each job's venv is fixed at creation time and may differ from the system `python` binary.

## Identifying the Job's Venv

When a cron job fails with `ModuleNotFoundError`, determine its venv by listing hermes installs and checking which venv contains the failing import (e.g. `websocket`).

## Diagnosing a failed script job

`hermes cron list` truncates the traceback to one line; get the full stderr from the durable run record:

```bash
hermes cron runs <job_id> --limit 3     # job id from `hermes cron list`
```

A `ModuleNotFoundError` there names the script line and the missing module. Confirm which env the job
actually uses from the traceback's `site.addsitedir('<installs>/<id>/environments/<env_id>/venv/Lib/site-packages')`
— that `env_id` is the venv to repair. Environments are rebuilt on Hermes upgrades (`pyvenv.cfg` carries
`hermes-pm-built = true` and a fresh mtime), and a rebuild can swap a dependency for a sibling package
(observed: PyYAML dropped, `ruamel.yaml` present), silently breaking a job that had worked for months.

Install into that venv (no pip inside it — use uv):

```bash
C:/Users/zerou/AppData/Local/hermes/tools/uv-0.13.5-win32-x64/uv.exe pip install \
  --python <installs>/<id>/environments/<env_id>/venv/Scripts/python.exe pyyaml
```

**Verify with PYTHONPATH stripped, or you will certify a package that is not there.** A Hermes kernel
shell exports `PYTHONPATH` containing another env's `site-packages`, so `python -c "import yaml"` from
`execute_code` succeeds even when the job venv lacks it. Re-run with
`env = {k: v for k, v in os.environ.items() if k != 'PYTHONPATH'}` passed to `subprocess.run`.

Then dry-run the script against a COPY (monkeypatch its config/output path) before firing the real job,
and finish with `hermes cron run <job_id>` + `hermes cron runs <job_id>` showing `completed`.

## Fixing Missing Dependencies

To install a missing package in a cron job's venv:

1. Activate the venv: `C:/Users/zerou/AppData/Local/hermes/installs/<id>/environments/<env_id>/venv/Scripts/activate`
2. Install the package: `pip install <package-name>`
3. Verify the import works: `python -c "import <package-name>"`

## Post-Action Verification

After fixing a dependency:

1. Re-run the cron job: `hermes cron run <job_id>`
2. Confirm the exit code is 0
3. Check the output for expected content

## Common Pitfalls

- **Bare `python` may resolve to the wrong venv** after an OS reboot — always use the full path to the job's venv Python binary
- **The `websocket` package exists only in specific hermes venvs** (e.g. `a8262fcfeeebccaf`), not the default system venv
- **Never assume `pip install <package>` in the system Python** will fix a cron job — each job has its own isolated venv

## Script-mode jobs: deployment and staleness

A script-mode job (`hermes cron create "<schedule>" --script <file> --no-agent`) runs a COPY that must already exist
in `%LOCALAPPDATA%\hermes\scripts`. The job never reads your repo working tree, so every guarantee you verified about
the repo file can be false for the thing that actually runs.

**A `no_agent` (script-only) job cannot deliver to `inbox`.** `deliver="inbox"` is refused at create time with
"deliver 'inbox' needs an agent run: a no_agent (script-only) job writes no run session for the Inbox to file"; use
`local`, `origin` or a platform target (or `all`) instead. This is also what makes a **silent watchdog** cheap: a
script-only job scheduled every 20 m that prints nothing when everything is healthy delivers nothing, so it costs the
user zero noise and only speaks when it detects a real condition — write the condition check (here: a user message
newer than the last assistant reply, with no active turn lease) and print one actionable line with the exact nudge
command. Verify the first run from the deployed path before trusting the schedule; an empty stdout on a healthy host is
the expected output, not a failure.

**Creating the job.** Copy the script into the scripts folder first — `create` refuses any other location
(`Script file not found: …\scripts\tools\x.py. Create it in …\scripts first`). Passing a repo-relative path is the
mistake; the flag wants a bare filename that already sits in that folder.

**Make the deployed copy location-independent.** `ROOT = dirname(dirname(__file__))` resolves to the hermes install
directory once the script lives in `scripts/`, so it looks for `…\hermes\tools\<tool>.py` and dies. Resolve by
probe instead of position:

```python
cands = [os.environ.get("MY_REPO"), r"C:\path\to\repo", os.path.dirname(os.path.dirname(os.path.abspath(__file__)))]
ROOT = next(c for c in cands if c and os.path.exists(os.path.join(c, "tools", "<known_marker>.py")))
```

**After every edit, redeploy and run the deployed file from its own directory.** `cd` into `…\hermes\scripts` and run
`<python> <script>` there; a pass from the repo path proves nothing about the scheduled run. Then `hermes cron run
<job_id>` and `hermes cron runs <job_id>` must show `completed` — a failing first run is normal while the root or
venv is wrong, and the durable run record is where the real stderr lives.

**Audit deployed against source by hash, with two exceptions that are not defects.** Normalise line endings before
comparing (a CRLF/LF difference is the same code, and a 1-byte size gap is not evidence either way — inspect the
diff before calling it stale). Classify a small file that names the source path and `subprocess.run`s it as a `shim`,
not a stale copy: an intentional entry-point thin wrapper looks exactly like a truncated file to a size comparison.
Everything else with no matching source anywhere is **orphan** — freshness unprovable, which is a different and weaker
statement than "verified current"; say which of the two you mean. Report the counts, not just the defects: a fleet
where most scheduled scripts cannot be traced to any source has a provenance problem even when every job passes.

**Prefer a shim to a copy — a copy of a checker cannot check itself.** A copy taken *before* a self-check existed cannot
contain it, so it prints green while running old logic (measured: a 56 B stub that answered "old checks green" and
exited 0 because it predated the check). The self-check only protects deployments made after it exists; an external
audit is what catches the rest. The durable fix is to stop deploying logic: replace the copy with a ~1 KB shim that
`subprocess.run`s the repo file and passes argv, stdout and the exit code through. Then teach every checker the new
shape — a small file naming its target is `shim`, not `stale` — because otherwise the conversion turns a healthy
deployment red in several places at once (measured: a critical-deploy audit and a health check both failed on the new
shim). Finally verify the shim's *target*: the path must exist, sit in a known repo, and hash to the source of record;
the audit's shim test (small + names a basename) passes a shim pointing at nothing.

**Deploy the checker itself under the same rule, and make it critical.** A checker that runs from a deployed copy is a
script like any other: it can go stale and then report green about a stale deployment. Put it in the audit's critical
set, and remember that the class of script whose staleness invalidates a published claim deserves a hard failure
(exit 9) rather than a report line — a report line is read by whoever happens to run the audit.

**Verify the scheduler too, separately from the job.** `hermes cron status` gives gateway pid, ticker heartbeat age and
active job count; a heartbeat older than a few minutes means the scheduler is stalled even though the process exists.
Keep an OS-level record (`schtasks /query /tn <task> /fo list /v` → `Last Result`) that does not depend on cron being
alive, and check for the autostart task (`hermes gateway status` → `Scheduled Task registered`) rather than assuming a
reboot restores scheduling.

**A script's exit code is the alert channel — decide deliberately what non-zero means.** A non-zero script exit is
recorded as a durable cron incident (`hermes cron incidents` shows job, first/last seen and the captured stdout), which
is how a silent script becomes visible. Use that on purpose: exit 0 while printing a status line means "ran, fine", and
a deliberate non-zero (e.g. a registered claim that has been WITHDRAWN and must not be reported as healthy) turns the
job red every run until someone acts. Pick one and write it down, because a job that is red *by design* is
indistinguishable from a broken job to the next reader — and a job that is green by swallowing its own failure is
worse. Never catch-and-continue around the step that writes the deliverable: a wrapper that prints `twin/render
failed` and returns 0 hands you a green run with no artifact.

**A check inside the job cannot detect the job not firing.** Staleness validation placed in the monthly wrapper is
dead whenever the wrapper itself never runs — the failure it exists to catch. Cover that with an independent watchdog
on a *different schedule and a different code path* (`hermes cron create "0 9 * * *" --script <check> --no-agent`),
and prove it by running it: `hermes cron run <id>` then `hermes cron runs <id>` must show `completed` with the real
output. A registered watchdog nobody has seen fire is an assumption, not coverage.

**Give any script that its own guard suite invokes a no-publish test mode.** When a guard/test harness calls the
wrapper to prove the tree was restored (or to sample its numbers), the call must not overwrite the published
artifacts with an incomplete state — gate the writes behind an env flag (`MYAPP_TEST_MODE=1`) and verify the artifact
hashes are unchanged after a test-mode run. Otherwise a passing guard suite quietly leaves the page/twin half-written
and the next render refuses.

## Bounding or retuning a recurring job

`cronjob_manage` has no `until`/`expires` field, so a recurring job authorized for a fixed window is bounded with a second
ONE-SHOT job that pauses it: schedule `in <N>m` (relative to creation), prompt "pause job <id> via cronjob_manage
action=pause". Compute N from the target job's own `next_run_at`/`last_run_at` cadence so the stop lands after the
window but BEFORE the next cycle - a stop that overshoots lets one extra run happen. Read `next_run_at` in the create
response and, if it overshoots, remove the one-shot and recreate with a smaller N rather than trusting the estimate.

To change frequency of an existing job use `cronjob_manage action=update job_id=<id> schedule='every 30m'` - it retunes
in place and preserves name, prompt and state; do not remove and recreate just to change a cadence. A script job's
update response also echoes its deployed `script` name and `no_agent` flag - useful to confirm you retuned the job you
think you did.

**Resuming a long-paused job does not refresh `next_run_at`.** `action=resume` re-enables the job but leaves the old
`next_run_at` (it can be days or weeks in the past), so the scheduler may fire it immediately or mis-order it. After
resuming, issue an `action=update` with the intended schedule (even if it is unchanged) and read the returned
`next_run_at` back - the update recomputes it from now. Prefer updating and resuming an existing paused job over
creating a near-duplicate; the paused job already carries its name, prompt and continuity state.

## Monitor mode: wake the agent only when something changed

`cronjob_manage action=create` accepts `monitor: "<filename>"` — a script sitting in `%LOCALAPPDATA%\hermes\scripts\`, the FILENAME ONLY (an absolute path is rejected: "Script path must be relative to ...scripts/"). Each tick runs the script first; its stdout is hashed as exact bytes — identical output suppresses the agent run (silent no_change tick), changed output injects a MONITOR CHANGE DETECTED diff into the prompt. The first tick always runs as baseline.

- **The monitor output must be STABLE** — no timestamps, no random ordering, no volatile counters — or every tick looks changed and the job runs every time. Hash the fetched payload (e.g. `sha256(payload)[:16]` + byte size) and print fixed-format lines.
- **Good payload: a deterministic fingerprint of a shared tracker** — for each tab of the workbooks, `https://docs.google.com/spreadsheets/d/<ID>/gviz/tq?tqx=out:csv&sheet=<TAB NAME>` (plain urllib, Chrome UA), print `id/tab bytes sha16`. A row added, a cell edited or a tab renamed all change the hash; a cosmetic re-read does not.
- Pair the monitor with `continuity: true` and a prompt that says what to DO when woken (read the two workbooks, diff against your previous report, report only major updates; reply `minor: <what>` for trivia).
- Confirm determinism by running the script twice and comparing stdout before wiring it in.

## Configuration Management

Set hermes config via `hermes config set key value`, never direct yaml edit. The `compression.codex_app_server_auto` switch from `native` to `hermes` prevents `codex_app_server` mode errors (`runtime_coordination_required`, `permission_denied`) in `/compact` sessions. Always verify gateway status after config changes.


## Verification Pattern

To confirm a cron job fix:

```bash
# Use the exact venv Python binary
C:/Users/zerou/AppData/Local/hermes/installs/<id>/environments/<env_id>/venv/Scripts/python.exe -c "import websocket; print('OK')"

# Then re-run the cron job
hermes cron run <job_id>
```

## Related
- Skill: `coms` — COMS inter-agent communication protocol
- Skill: `hermes-agent` — Hermes agent configuration and orchestration