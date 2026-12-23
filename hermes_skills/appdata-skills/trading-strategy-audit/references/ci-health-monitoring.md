# Keeping the repo's automation healthy after the audit

A failed nightly job silently invalidates the data feeding every verdict. Once the research package exists, close the loop with a health scan plus scheduled follow-ups — otherwise the next audit is re-auditing stale outputs.

## 1. Define "failure" correctly

The only failures that matter are **unresolved**: the *most recent completed run* of a workflow concluded `failure` and no later run of the same workflow succeeded. An old red run followed by a green one is history, not an outage.

```python
completed = sorted(runs, key=lambda r: r["created_at"], reverse=True)
last = next(r for r in completed if r.get("conclusion"))
unresolved = last["conclusion"] == "failure"
```

Treat `cancelled`, `skipped`, `neutral`, `stale` as neutral when counting a consecutive-failure streak — **except** when the *latest completed* run is `skipped`: that workflow is effectively switched off, which is a silent outage, not a pass. Report it as SKIPPED, never as healthy.

Report per workflow: last conclusion, streak length, `last_success_at`, and the failing run URL. A workflow with `last_success_at = None` **and runs present** is never-succeeded — broken by construction, not flaky, and the highest-value fix target.

### Classify every workflow, not just the red ones

`RED_>1` / `RED_1` / `SKIPPED` / `STUCK` (in-flight or queued longer than ~60 min) / `STALE` (no run in >26h, for a repo whose crons run hourly-to-daily) / `ODD` (latest `cancelled` or `timed_out`) / `NO_RUNS_IN_WINDOW` / `OK`. Sort RED first, then SKIPPED and STUCK, so the report opens with whatever blocks the data feeding the verdicts.

### Absence inside a window is not absence

A scan over the last N runs only knows about workflows that ran in that window. Never label one `NEVER_RUN` on that basis — enumerate the repo's definitions first and treat zero runs as **`NO_RUNS_IN_WINDOW`**: unverified, not dead. Getting this wrong invents dozens of phantom outages in a repo with many daily workflows.

```bash
# PAGINATE. This endpoint returns 100 per page and a busy repo has hundreds
# of workflows (366 observed). A single call silently hides two-thirds of them
# and every count derived from it is understated.
for p in 1 2 3 4 5; do
  curl -s "https://api.github.com/repos/<owner>/<repo>/actions/workflows?per_page=100&page=$p&branch=main"
  # stop when a page returns fewer than 100 entries
done
```

The definitions endpoint is also the only way to see a workflow that was committed and never triggered at all — the one case that is genuinely never-run.

### A disabled workflow is an outage with a green history

Each definition carries `state` (`active`, `disabled_manually`, `disabled_inactivity`). A manually disabled workflow **never fires again**, yet GitHub keeps displaying its last successful run — so it appears perfectly healthy in every run-based scan and in the UI. Flag `DISABLED` ahead of everything else and report the state string. This is the failure mode that hides longest, because no red badge ever appears. A disabled workflow is also not evidence the strategy is dead: distinguish "turned off to stop losses" from "turned off to silence failures" before recommending anything.

### A window scan cannot see a run that never finished

Runs are ordered by creation time, so a job that has been sitting in `queued` since months ago never appears in the newest-N window — the same blind spot as workflows, one level down. Query each problem state directly, one call per state:

```bash
for s in action_required cancelled failure neutral queued skipped stale timed_out waiting; do
  curl -s "https://api.github.com/repos/<owner>/<repo>/actions/runs?status=$s&per_page=50&branch=main"
done
```

- `total_count` on these filters **saturates at 2500** — report "2500+", never a precise total.
- A `queued` run older than ~2 hours is a **zombie**: it never acquired a runner. Make a non-zero zombie count fail the scanner's exit code.
- Zombies explain inflated `cancelled`/`skipped` counts: a wedged run holds its concurrency group, so later scheduled runs queue behind a lock that never releases and are eventually cancelled. Workflows look alive while nothing actually runs.
- Likely cause is the runner selector — a workflow using `runs-on: ${{ vars.ACTIONS_RUNNER_LABEL || 'ubuntu-latest' }}` queues forever if that repo variable names a self-hosted runner that is offline or renamed, instead of falling back. Check the variable before blaming the workflow.

Absence of a queued run in the window is not evidence there are none; only the per-state query answers it.

## 2. Fetch without depending on `gh`

If the repo is public, the REST API needs no token and no CLI:

```bash
curl -s "https://api.github.com/repos/<owner>/<repo>/actions/runs?per_page=100&page=1"
curl -s "https://api.github.com/repos/<owner>/<repo>/actions/runs/<RUN_ID>/jobs"   # steps[].name + steps[].conclusion localise the failing step
```

`runs/<id>/jobs` is usually enough to fix a workflow without log download (which needs auth). Check `private` on `repos/<owner>/<repo>` before assuming unauthenticated access.

Make the scanner's **exit code 1 when anything is unresolved** so it doubles as a CI/watchdog gate.

### Guard the quota or the scan lies

The 60 req/hr anonymous budget is shared with every other agent on the host, so it runs out mid-session. If the run fetch 403s, the scanner sees zero runs and will happily report every workflow as `NO_RUNS_IN_WINDOW` — a fabricated total outage (or, read charitably, a false green). Check `/rate_limit` before scanning and exit with a distinct code plus an explicit `RATE_LIMITED` line:

```python
rl = fetch("https://api.github.com/rate_limit")["resources"]["core"]
if rl["remaining"] < needed:
    print("RATE_LIMITED: cannot audit — this is NOT a green result")
    return 2
```

Tell the scheduled job to report exit code 2 as "could not look", never as green.

## 3. Two scheduled jobs, different privileges

| Job | Cadence | Privileges | Output |
|---|---|---|---|
| Deep audit + fix | one-shot a couple of hours out | may edit, commit, push | per-workflow root cause, fix sha, or `needs human: <reason>` |
| Trend monitor | recurring, staggered off the audit's clock | **read-only** | RED count, delta vs previous tick, IMPROVING / FLAT / REGRESSING |

Stagger the monitor so its first tick lands before the audit fires (baseline) and later ticks after it (did the fix hold?). Give the monitor continuity with its own previous report so it reports a real delta instead of a fresh snapshot each time.

## 4. Forcing green is forbidden

Never disable a workflow, add `continue-on-error: true`, delete a job, or change a cron so it stops running. A known-broken green is worse than an honest red, because it retires the alarm that would have caught the outage.

When the cause is a missing repo secret, expired token, exhausted quota, or an external outage, report the exact secret/env name and stop — do not invent a code change to mask it.

## 6. Verify the deployed artifact, not the build

A green workflow proves the build ran, not that anything usable landed. Three checks, all cheap, all commonly skipped:

**Does the URL the deploy targets actually resolve (HTTP 200)?** A dashboard workflow can be green while uploading to a dead path (`/audit/` → 404) while the live page is served elsewhere (`/audit2/` → 200). Grep the deploy script's remote-path table and `curl` the live URLs before believing a "deployed" claim. A test that asserts the *filename is present* is a false green; the test must assert the real URL resolves.

**Is the page actually rendering the canonical ledger?** A repo can ship several audit pages that are not one system. Grep the overview page's HTML for the canonical ledger filename: zero hits means it renders a parallel stack (its own `money_ready_verdict`, a legacy tribunal sidecar) and will show a different PF for the same class than the tribunal page. Two PFs for one class means two cohorts or two denominators — require a `cohort_id`/`denominator` label, or collapse to one source. A template still fetching a sidecar that 404s is a silently dead panel, so check every `fetch()` target returns 200.

**Is there really one publisher?** Prove it by byte parity, not by reading a copy: `curl` the canonical ledger at every URL it is served from and compare `sha256sum`. Identical bytes means a single publisher owns it. A parity gap that tracks two publishers' cadences (e.g. 3-hourly vs 6-hourly) is a race, not staleness — fix the deploy glob so only one workflow writes each artifact.

## 7. Hermes cron specifics

- A job's `script` must live under the Hermes scripts dir (`~/AppData/Local/hermes/scripts/`) and be referenced by filename only. To reuse a scanner that lives in the repo, put a three-line wrapper there that `subprocess.run`s the repo script and prints its stdout — do not copy the scanner.
- Script stdout is injected into the agent prompt each tick, so the prompt can say "the scan above" instead of re-describing the command.
- State the *baseline* counts in the audit prompt (workflow names, streaks, run URLs). A fresh session has no chat context and will otherwise re-derive them, or worse, guess.
- **Intervals cannot be delayed.** There is no "start in 2h, then every 90m" schedule: `in 2h` is one-shot, `every 90m` fires a tick out. Use the recurring interval and state in the reply how far the first tick lands from the requested start. Do not bolt a paused job plus a resume-it job together to fake the delay — that resume link is a single point of failure and the monitor silently never runs.
- **Make repo scope a flag, not a fork of the scanner.** `--repo` for the full audit plus `--secondary <owner/repo> --secondary-runs N`, where each secondary run is marked whether a later success followed it, covers "primary repo, plus the last two runs over there" without duplicating the code.
- **Budget the requests.** Anonymous REST is 60/hr per IP. A tick costs workflow-list (1) + run pages + one per secondary repo — keep it near 5 and state the per-tick cost in the prompt so an 8-tick sweep cannot hit the limit mid-window.
