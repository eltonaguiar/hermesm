---
name: gha-workflow-audit
description: Audit GH Actions runs, logs, false-success, caching.
version: 1
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [github-actions, audit, false-success, caching, ghapi]
    related_skills: [github-actions-log-access, github-actions-triage]
---

# GitHub Actions workflow audit (scheduled sweep + false-success hunt)

Target repo in this workspace: `eltonaguiar/findtorontoevents_antigravity.ca` (mirror docs at `eltonaguiar/GHACTIONS`).
Spreadsheet tracker: `19W1UY08XNUKXhkmgCbaTXDFPohOq7jzrq2-wo9uFMoM`, tab `GH ACtions` (via the googledrive connector).

## When to Use
Covers scheduled/dispatch run audits (durations, failures, caching, false-success), CI-speed vetting (`references/ci-cost-profiling.md`), runner routing (`references/runner-routing-audit.md`).

Before writing any verdict, read `references/is-the-green-real.md`: it covers classifying a log hit as echoed script text vs a runtime line, proving a cache actually restores instead of merely existing in YAML, sweeping green runs at fleet scale, and quantifying a growing backlog instead of filing it as a defect.

## Buckets and quota (a big fleet shares one PAT)
- `gh api rate_limit` -> core is often CHRONICALLY 0 (fleet starves 5000/hr). GraphQL is a SEPARATE bucket (~5000) and stays usable.
- When auth core == 0, fetch PUBLIC repo metrics via UNAUTHENTICATED `https://api.github.com` (separate 60/hr/IP, resets hourly) - run lists (durations/fails/conclusions) work unauth. Run LOGS still need auth.
- Leave a buffer; the unauth 60/hr drains fast at 15 workflows/wakeup.
- **The Actions UI in a browser is a third channel when both buckets are dry** (user-sanctioned): the workflow page with `?query=event%3Aschedule` lists per-run number, status, event and duration, and a run page carries the `maximum execution time` annotation. Durations read this way agreed with the API to the minute, so it is enough to overturn a stale table — cite the UI as the source and re-pull logs once auth returns.

## Metrics tier vs log tier
- Metrics (cheap): last 10 main runs -> conclusion, duration (updated_at - run_started_at, sanity < 600 min), fails, skips. Works unauth.
- Logs (deep): `gh run view <id> -R <repo> --log` (auth) to grep cache + real errors; `--log-failed` for step-scoped cause.

## Address a workflow by resolved id — a slug lookup 404s on filename case

`.../actions/workflows/<slug>.yml/runs` takes the **file path**, and the API is case-sensitive on it. A corpus slug is
lowercased while the file may be mixed case (`rapid-validation-CLAUDECODE_Feb152026.yml`), so a direct substitution
returns **404 `Not Found`** — which reads exactly like "this workflow has no runs". Silent data loss, not an error.

1. Pull the list first: `.../actions/workflows?per_page=100&page=N`. It is **paginated and `total_count` can exceed
   one page** (435 records here = 390 active + 45 disabled, five pages). Stop at `len(rows) < per_page`, not at page 2.
   A fixed `for page in range(1,5)` loop is the trap: 4 x 100 lands on exactly 400 records, which looks like a
   complete map, so every workflow past the cap resolves to "no workflow" and gets reported as never-run. Compare
   `len(map)` against `total_count` before using the map, and print both.
2. Build a `filename.lower() -> {id, path, state}` map and resolve the slug against it.
3. Call `/actions/workflows/<id>/runs` with the numeric id from that map — never re-derive the path.

Two payoffs beyond the 404: the map carries **`state`** (`active` / `disabled_manually`) for the whole fleet in one
pass, and the numeric id works for `workflows/<id>/dispatches` too.

**A `#N` from a fleet tracker is often an ISSUE, not a PR.** `repos/<r>/pulls/N` 404s for an issue number, which reads
like a dead reference; `repos/<r>/issues/N` resolves both and carries a `pull_request` key when it is a PR.

## False-success detection (the killer feature)
A run can conclude success while a step errored. Grep the SUCCESS run log for: `##[error]`, `Traceback (most recent call last)`, `Permission denied`, `command not found`, `ModuleNotFoundError`, `fatal:`, `remote: error`, `All .* endpoints failed`, `could not create workflow dispatch … HTTP 422 (disabled workflow)`, `line N: (None|-): command not found`.
Real finds: `##[error]All premiumIndex endpoints failed` then `No data retrieved. Exiting.` yet green; a `Traceback` in a metrics runner; sklearn `ValueError: y contains 1 class after sample_weight trimmed` in a green run; `fatal: pathspec '<file>' did not match any file(s) known to git` when a commit staged a MISSING file (green, artifact silently not committed); **deploy/FTP jobs that guard an upload with `|| echo " WARNING: failed to upload $filename/$name"` and still conclude success** (a masked upload failure — the deploy skipped the file and went green). A trailing `|| echo` also erases the exit
status of whatever precedes it, which is the stronger form: a step that pipes into a quoted python snippet and ends
with `|| echo` turns a script that deliberately raised a non-zero exit into success, so the vendor/auth error it
printed never fails the run — one endpoint answered a missing-API-key error on every run for ~10 weeks while green.
Combined with `continue-on-error: true` that is three independent masks inside one step: removing any two still
hides the failure..
Data-fetch-degradation nuance: a run stays green on handled per-symbol misses (Yahoo `quoteSummary` 404, Binance 451). One or two hits = benign; a large count (e.g. 200+ `quoteSummary` 404s, ~1000 `price fetch failed` skips) means the run produced degraded/empty data on exit 0 — flag it. Full benign-vs-real table: `references/false-success-signals.md`.

**A caught-and-demoted hard failure logs at `WARNING`, not `ERROR`.** Grepping only `ERROR`/`Traceback` misses whole dead modules: `[regime_detector] WARNING: VIX fetch failed: float() argument must be a string or a real number, not 'Series'` was a permanently dead macro overlay in a green run. Search first-party logger lines (`\[<module>\] WARNING:`) as part of the sweep, and treat a WARNING naming a computation (not a missing optional key) as a defect until proven benign.

Two failure shapes that survive every log grep because the log looks correct:

- **A shell fallback loop that breaks on `curl`'s exit status is dead code.** `curl -s` exits 0 for an HTTP error body, so `RESULT=$(curl …) && break` always takes the FIRST endpoint even when the body is `{"ok":false,"error":…}` — the "fallback" never runs and the second endpoint's real work is never done. Break on the body: `case "$RESULT" in *'"ok":true'*) break ;; esac`. When auditing a first-then-fallback step, read the loop, not just its output.
- **Success without a persistence proof is unproven.** A handler that guards its write with `if ($db)` / `if ($conn)` returns `ok:true` when the handle is null — the insert is skipped and nothing distinguishes that from a real write. Require an explicit `recorded` / `persisted` / `rows_written` field in the response; absence of one IS the finding. Diagnosis and the minimal instrumentation fix: `references/live-endpoint-verification.md`.

## A monitor's verdict can be CRITICAL while the job is green

The inverse of a masked error: the check works, prints its verdict, and **nothing acts on it**. One health
workflow printed `Overall Status: CRITICAL` / `Critical Issues: 1` on every run for months while concluding
success, because the only consumer was a notification step gated on a repository variable nobody had set. Two
distinct rules come out of that:

- **A check whose precondition can never be satisfied is permanently critical, and therefore carries no
  information.** Grep the path it tests against the tree before believing the verdict: this one looked for a
  `forward_tracking.db` that exists nowhere in the repo and assumed a `signals` table, while the real data sat
  in another path under another table name. Resolve across the known locations AND schemas; keep CRITICAL for
  "present but unreadable" (a real fault) and downgrade "not configured / not found anywhere" to WARNING with
  the checked paths named in the message — a configuration gap is not an outage. Prove the fix by executing the
  embedded script against the repo and showing the verdict move (CRITICAL → WARNING, and the check reporting OK
  because it now reads real rows), not by reading the diff.
- **Separate the verdict from the job conclusion deliberately.** If a genuine CRITICAL must not yet fail (its
  causes are owner-side credentials), make it *visible* instead of silent: an `if: always()` step that emits
  `::error title=<monitor> <STATUS>::<count> — see <report path>` on CRITICAL/ERROR, plus a repository variable
  (`HEALTH_FAIL_ON_CRITICAL=true`) that turns the same step into `exit 1` once the known causes clear. Report
  which of the two modes you left it in; "green with an annotation" is a decision, not an oversight.

## Coverage phases (scheduled then active unique)
The sweep is two phases: (1) all scheduled workflows, then (2) when the scheduled pool has no remaining failing/skipped/high-cost items (only low-value STABLE long-tail), pivot to ACTIVE UNIQUE non-scheduled runs (push / workflow_dispatch / workflow_run gates and deploy jobs) and audit those for caching, performance and false-success. For gates/deploy jobs, a `success` conclusion with a "skipping gate / FTP credentials not configured / secrets not set" step is a NON-ENFORCEMENT, not a pass — the gate did not run (see the fleet-dedup skill's "A gate that SKIPS is not enforcing" rule). Record these as TEST_STALE / non-enforcement findings, and separate masked-failure flags (real `|| echo`-guarded errors) from benign skips (FTP creds absent, no input).
- **An `UNCLAIMED` row is not automatically pickable work — check the workflow's `state` first.** Of 34 unclaimed
  non-scheduled rows, 20 were `disabled_manually` and 13 had **no workflow record at all** (file removed or retired);
  only one was active. Twelve of those rows were nevertheless marked `GREEN_VERIFIED`, i.e. the board advertised a green
  pass for workflows that cannot run. Adjudicate to `BY_DESIGN` (disabled, state cited) or `RETIRED` and
  put the reason in R; reserve `NEEDS_ACTION` for the genuinely active ones.
- **`RETIRED`, not `NEVER_RAN`, for a deleted workflow — and check all three signals before choosing.**
  `NEVER_RAN` is defensible only when the file is PRESENT on `origin/main`, the workflow is `active`, and its run
  list is genuinely empty. A workflow whose file is gone (`git ls-tree -r origin/main .github/workflows/`), whose
  API record is `state: deleted` or a 404, and which has runs in its history was not never-run — six of seven such
  rows here had succeeded on schedule days before removal, so the board was reporting a defect where the only
  fact was deletion. Record `RETIRED` with the last successful run date in R, and re-verify the count afterwards:
  the whole `NEVER_RAN` bucket dropped from 7 to 1 once the files were checked. An active workflow whose last run is days
  old while its trigger is `push` is usually a `paths:` filter that stopped matching — a gate that is passing but never
  fires.
- **A static board means "this surface is done", not "the mandate is done".** Each wakeup still ends with a one-line confirmation plus LOOP_COMPLETE (do not re-dispatch a covered pool), but successive idle wakeups must walk the REMAINING surfaces one at a time instead of re-polling the same counts: open PR review, then open issues, then closing stale ones with evidence. Repeating "board unchanged" for a hundred wakeups is the failure mode — every one of those surfaces had real findings waiting (a masked FTP upload failure was sitting behind an auto-edited CI digest issue).

## Actions echoes the whole `run:` script — never grep the script, grep the OUTPUT

Every `run:` block is printed verbatim at the top of its log group, so any string inside it appears in **every** run — including strings inside branches that never execute. Grepping for such a string fabricates a finding.

Concrete miss: `claude-gainer-ml-live` has a fail-open branch

```bash
if ! ls models/*.joblib >/dev/null 2>&1; then
  echo "::warning::No model .joblib files ... scanner_skipped (reason=no_models)"
  exit 0
fi
```

Grepping `no_models` matched the echoed script and read as "the scanner is skipping every run". The runtime output was `[MODEL] Loaded RF + XGB ensemble` — it ran fine, and the models were present at that very commit. Three wasted steps chasing a phantom.

Rules:
1. Distinguish the echo from execution: echoed lines sit immediately after `##[group]Run <first line>`; real output interleaves with timestamps and follows the echo.
2. Confirm with an output-only marker (a `[MODEL] Loaded`-style log line, a printed count, an artifact) rather than the script text.
3. A `::warning::`/`::error::` string inside a script is a *literal being echoed* until the same text appears again as a runtime annotation.
4. **A COMMENT inside the run script is a third copy of the same trap.** Fixing a bug commonly leaves a comment documenting it — `# "[external] SPX/VIX fetch failed: No module named 'yfinance'" and then # exited 1 with "trained 0 models"` — which greps identically to a live `ModuleNotFoundError`. Confirm with the install line that actually ran (`Collecting yfinance` → `Using cached yfinance-1.8.0`) and the commit line before reading it as a failure.
5. **A product delivered as an ARTIFACT leaves no commit, so a commit-based "did anything happen" test calls it a no-op.** Check for `Artifact <name> has been successfully uploaded! Final size is N bytes` before concluding a green run with zero commits did nothing.
6. **A workflow's own grep GUARD echoes the pattern it hunts, so an audit grep for that pattern matches the guard.** A step shaped `if grep -qE "(1045,|Access denied|is not allowed to connect" log; then ::error … fi` puts those strings in every log of every run. Judge the guard by whether it FIRED (an `##[error]` annotation exists), never by whether the pattern appears: a `1045` hit in such a file means MySQL was *searched for*, not that it rejected anything. This is how a corpus note came to blame a module for "MySQL 1045 on every run" while zero runtime `Access denied` lines existed — the real defect was an unrelated `TypeError` in a sibling module.
7. **A workflow that both PRINTS an error string and RAISES on it leaves two copies; the print is the echo.** When an `except` branch does `print(f"Error: …")` and then `raise SystemExit(1)`, grepping `Error:` matches the literal in the script even on runs where the branch never executed. The discriminator is the job's own conclusion plus a runtime annotation, not the text.

## A workflow-only diff skips every gated workflow — run the invariant tests yourself

Before merging any change whose diff touches only `.github/workflows/**`:

1. The PR will show **0 runs / 0 checks**. `paths:` filters and required-job wiring mean no gated workflow fires, so CI cannot catch anything. A green-looking "no failing checks" is the absence of evidence.
2. Invariants that protect those files live in **other** workflows' test suites, which only run on push. Find and run them first: `pytest tests/test_*workflow*.py tests/test_ueps_workflow_yaml.py -q`.
3. Grep is not a substitute for those tests. A static scan for `git log`/`git diff`/`merge-base` proves nothing about *runtime* requirements the tests encode.
4. **Read the gating suite's own `paths:` filter — it may exclude the very file class its tests police.** One
   `CI Tests` filter listed Python dirs, `tests/**`, `tools/**/*.py`, `.github/scripts/**` and only
   `'.github/workflows/ci-tests.yml'` itself, so a change to ANY other workflow YAML matched neither `push` nor
   `pull_request`, even though `tests/test_ueps_workflow_yaml.py` and the quality-framework tests police those
   files. Widening it belongs on the `pull_request` filter only: bots commit to `main` all day and a push-side
   glob re-creates the run storm these filters exist to prevent, while PRs are rare enough to absorb the run.
   After widening, the proof is that a workflow-YAML-only PR finally shows a *running* test job.

Real cost of skipping this: setting `fetch-depth: 1` on three UEPS workflows looked provably safe by grep, merged with 0 checks, and turned `CI Tests` on main red — `test_workflow_checkout_uses_fetch_depth_0` requires depth 0 because those workflows **commit and push**, and a shallow clone forces `git fetch --unshallow` at 16-18 min per run. Reverted in a follow-up PR.

## "Scheduled workflow isn't running" — three gates before you believe it

Absence of recent runs is the weakest evidence there is. In a 54-workflow "missed run" set on this repo, **every** hit was correct behaviour once these gates were applied:

1. **Strip YAML comments before parsing `cron:`.** A commented-out `# - cron: '*/15 * * * *'` matches any naive regex. Parse line-by-line, skip lines whose `lstrip()` starts with `#`. Real example: `crypto-winner-scan.yml` carries a commented `*/15` and a live `2 */6 * * *`; its 4 runs/day are exactly right, not a 96%-drop.
2. **Check `.state`.** `gh api repos/O/R/actions/workflows/<file> --jq .state` returns `disabled_manually` for deliberately paused workflows. 3 of 4 high-frequency "misses" here were manual disables.
3. **Honour the cron's own window.** `7-59/15 14-21 * * 1-5` can never run at 04:30Z. Compare against the hour and day-of-week fields, not just "now".

Also size the observation window honestly: at ~294 runs/hour, 10 pages of `per_page=100` covers ~3.4 h, not 24 h. Report the measured span (oldest `created_at` to now) instead of claiming "no run in 24h". **The same arithmetic applies to a failure sample:** `per_page=60` on a fleet firing ~1 run/min is a **~1-hour** window, so "0 failures in the last 60 runs" is a one-hour claim — a workflow whose run failed 76 minutes ago is *outside* it and will look clean. Quote the span alongside the count ("0 failures across the 61 minutes covered"), and when a known red run is missing from the sample, check its `created_at` against the window before concluding it recovered.

And re-read the workflow file from `origin/main` at diagnosis time. Several agents edit this fleet concurrently, so a cron, a `if:` condition or an endpoint list can change under you mid-investigation — an "unexplained" behaviour change is usually a peer's concurrent fix landing, and the file's own dated comments will say so. Confirm the current file before writing up a cause.

## Anchor `now` before computing any age, and treat a grep hit as a candidate

Two measurement habits that each produced a false finding here:

- **Ask a real clock what the time is before reasoning about a run's age.** Computing elapsed time from an
  assumed clock made an 11-minute run look like "2+ hours in flight, possibly stuck" twice in one session,
  and the same error inflates "no run in N hours" claims. Get an authoritative instant first —
  `curl -sI https://api.github.com | grep -i ^date:` (or any run's `created_at` you just read) — and do the
  arithmetic only against that. Cross-check with the run's own `created_at`/`updated_at` deltas rather than
  subtracting from "now".
- **A repo-wide grep for a known-bad pattern lists candidate SITES, not confirmed defects.** Sweeping the
  live surface for the `float(df['Close'].iloc[-1])` shape turned up 132 hits across 75 files; the production
  log for the scanner that consumes them contained ZERO `not 'Series'` lines, because those modules load
  prices through helpers that already normalise columns. Mass-editing 75 files on the strength of the pattern
  would have been churn with regression risk. Confirm with runtime evidence (log lines, a stub-fed call to
  the real function) before touching more than the file you have proven, and record the negative result so
  the next audit does not repeat the sweep.

## Log-grep pitfalls (filter these)
- Zero-job / path-named runs, guard-sample windows, per-module swallows, inert caches, and YAML-vs-script validation: see `references/green-run-diagnostics.md` before diagnosing any of them.
- Gitleaks suppressions: see `references/gitleaks-suppression.md` before promising one (inline `#gitleaks:allow` and top-level `[[allowlists]]` both failed in measurement; scans re-detect earlier commits).
- Zero-job run named after its file PATH = unparseable workflow at that SHA; plus run-window and pip-cache evidence rules: `references/zero-job-and-cache-signatures.md`.
- Zero-job / startup-failure rows: see `references/zero-job-startup-failures.md` (0 jobs + run named after the file path = unparseable workflow at that sha, usually conflict markers).
- **Strip the echoed script first.** `gh run view <id> --log` prints the whole `run:` block inside `##[group]Run ..` .. `##[endgroup]`; a grep for `::error::` then matches the SOURCE of a check on every green run. Drop those blocks before counting errors, or you will report false masked failures.
- **Tracker sheet edits (gid 1120153637):** columns A workflow, B category, C trigger, D quadrant, E verdict, F final state, G seat, H status, I-P metrics, Q reviewed-at, R verdict note; grid is 26 columns (A..Z) x 1000 rows. Use `BATCH_UPDATE_SPREADSHEET_VALUES` with one entry per cell (`Q{r}:R{r}` contiguous, E/H separately, so F/G are never clobbered). Find rows with `=MATCH("slug",$A$2:$A$470,0)+1` in a scratch column, read back, then clear. Spilling formulas (`FILTER`, `QUERY`, `ARRAYFORMULA`) return `#REF!` on this sheet - use MATCH cells instead. Clear every scratch cell before finishing.
- Drop echoed/comment lines: after stripping the leading `YYYY-MM-DDTHH:MM:SS…Z ` timestamp, message starts with `#`, or contains `echo "`, `|| echo`, `::warning::`, `Skipped `, `[SKIP]`.
- Bare `404` matches digit runs like `34048` -> use `Error 404`/`HTTP 404`, never a bare `404`.
- **`0 rows` / `affected 0 rows` counts per-symbol misses, not the job — compute the non-zero subset before condemning.**
  An OHLCV refresh logged 76 `0 rows` hits across 350 upsert lines, but 274 of those lines carried real row counts
  (720 klines per symbol): a healthy job that a grep would have called broken. Report the ratio (`274/350 upserts
  non-zero`), not the hit count.
- `Nothing to push - local HEAD matches origin/main` and `Updating files: N% (x/y)` are BENIGN; so is any `# ...` comment once the leading `YYYY-..Z ` timestamp is stripped (comment markers survive AFTER the timestamp, e.g. `…Z # so git add died…`).
- Concrete benign test on the message part (after the last tab): `re.search(r'(Z\s+#\s|^\s*#\s|\s#\s|echo "|\|\| echo|Nothing to push|Updating files:)', m)` -> skip. If you only check `m.lstrip().startswith('#')` you will flag timestamp-prefixed comments as false-success.
Use clean signal regexes; verify a suspected defect against YAML + context before flagging. Metric fail%/runtime OVERSTATES defects.
- `git add <file> || true` + `fatal: pathspec ... did not match` is USUALLY BY DESIGN: workflows stage optional per-run artifacts, not every file is produced each run. Decide with three calls — `contents/<path>` exists?, `commits?path=` ever committed? (empty = no consumer has ever seen it), and who writes it (`search/code` + the producer). BENIGN = conditional writer, unmet; DEAD LINE = no writer, or a module name pasted into a `.json` path. Ladder: `references/false-success-triage.md`.
- **Count SUCCESSES, not only errors, before calling a noisy run benign.** Zero successful fetches = a blind run: a live trader logged `HTTP 451 (geo-blocked)` 57x with zero price lines, exported 0 picks, and still pushed a `[skip ci]` commit. `rc=124 (expected timeout cap)` beside a green commit step is the mask.

## Zero-output = false success (strongest tell)
A green run whose step ends with `Synced 0 …` / `0 picks` / `0 rows` / `No data retrieved` after `command not found`, `ModuleNotFoundError`, or a swallowed `Traceback` did NOT do its job. **0 results after processing N inputs is valid; 0 without an input is the defect** — cite N and pass the first, treat the second as a defect. The honest-zero vs defect table, the multi-module `CYCLE COMPLETE: N/M` ratio rule and the fail-loud remediation pattern: `references/false-success-triage.md` §4.

**A multi-module runner's own ratio is the confession.** A job that wraps each module in `try/except: traceback.print_exc()` and ends with `CYCLE COMPLETE: N/M modules OK` exits 0 while computing a PARTIAL artifact — every downstream consumer then reads a scorecard/aggregate that silently lost whole sections. Read that ratio on every green run of such a runner, and treat `N < M` as a defect even though nothing is red. Fix the module that raised, then say plainly that the swallow itself is unchanged (a future module failure stays invisible) rather than promoting the verdict to green on the strength of the crash being gone.

A NEWLY added vacuous/zero-output gate turning a long-green workflow red is usually evidence the workflow was **always** broken, not that the gate is miscalibrated. Read the workflow's own run history before suspecting the gate: if it produced the same empty output while green, the gate just became the first thing that ever looked.

## An empty result inside a `try/except` is a shape change, not a quiet market

When a green run's module logs `Failed to fetch …: 'Adj Close'` / `Cannot fetch historical returns` / `Data fetch failed: 'Adj Close'` and returns `None` or `{}`, the `except Exception` swallowed a `KeyError` caused by an upstream **library default change**, not by missing data. Read the exception string literally — it names the key the library no longer returns — and fix it by feature-detecting the new shape (`data['Adj Close'] if 'Adj Close' in fields else data['Close']`) rather than pinning the old version.

Two traps that follow:

- **A completeness filter computed over a UNION index discards the smaller-calendar universe.** `yf.download` unions trading calendars; a basket of 24/7 crypto plus weekday equities gets a 365-day index where every equity column is ~31% NaN, so `columns[notna().sum() > len(df) * 0.8]` drops **all** the equities and the module reports "Need at least 3 tickers" — the fix is to restrict to business days BEFORE the coverage filter, never to loosen the threshold or forward-fill.
- **Fixing the first exception exposes the next failure; re-run and read again.** Removing the `KeyError` produced a different error on the very next dispatch. Treat the second dispatch as a fresh diagnosis, not a regression of your fix — and only then claim the module is alive (row/column counts before → after, from the production run).

**A config default that no workflow supplies is a permanent silent fallback.** `os.environ.get("X",
"hardcoded-value")` where `git grep X origin/main -- .github/workflows` returns nothing means the
hardcoded value IS the value, for ever, and the resulting auth/API failure is byte-identical to a
server rejection. Check the variable's supply path before blaming the server. This is how a sports
edge finder queried an empty odds table inside a green job for weeks: its sibling module already
resolved the consolidated secret, this one never got that fix. When a 1045/401 names the caller's
**own verified egress IP**, the credential is wrong rather than the firewall — and ask the server
(`SELECT USER(), CURRENT_USER()`; `@'%'` means the grant is not host-scoped) instead of inferring
scope from the error text.

Depth, verification recipe (stub the client, call the real function), the MultiIndex scalar-extraction trap (`float(df['Close'].iloc[-1])` raising on a Series while `.values.flatten()` in the same file keeps working), and the credential-resolution and DB-1045 diagnostic: `references/data-pipeline-silent-failures.md`.

### A pinned client that can no longer reach the vendor

`Expecting value: line 1 column 1 (char 0)`, `%ticker%: No timezone found, symbol may be delisted`,
`<library> returned no data for <SYM>` together mean an **empty response body**: the client failed
before it parsed anything. That is not missing data and not a transient blip — retries, backfills and
`period=` changes are wasted effort until the client is fixed.

- **Read the `pip install` line before the code.** When two workflows in the same family fail
  identically, an exact pin that is years old (e.g. `yfinance==0.2.30`) is the cause: vendor endpoints
  move, an exact pin cannot.
- **Take the new floor from precedent in the same CI, not from the newest release.**
  `git grep -h -o '<pkg>[=<>!]=*[0-9.]*' origin/main -- .github/workflows` lists what sibling workflows
  install; prefer a floor at or below a version another workflow is already passing on, and name that
  workflow in the PR body so the choice is auditable.
- **Bump to a floor (`>=0.2.54`), not to another exact pin** — an exact pin is what rotted.
- **Verify locally, then in CI.** Install the current client and run the real script
  (`python tools/<x>.py --fetch --write`): require rc 0 plus per-symbol row counts, and reject
  `0 bars` / `no data` as a pass. Then dispatch the workflow after merge and require the log to show
  the same counts. A bump can also change the returned *shape* (MultiIndex columns even for a single
  ticker; `auto_adjust=True` dropping `Adj Close`), so read how the script post-processes `df.columns`
  before assuming the version alone is enough.

## Optional steps that downgrade failure to a warning: record outcomes, then summarise once

A workflow whose N "optional enrichment" steps are each shaped

```bash
if ! python3 x.py; then echo "::warning title=…"; fi
```

can conclude success with most of them dead, because every failure becomes one warning line
inside a 30k-line log. Green then carries no information about any of them — and a script that
never worked (placeholder arguments, a bare `except` returning zeros, a DB it cannot reach) looks
identical to one that is simply optional.

Fix it once per workflow, and keep it a visibility change:

1. **Each step records its own outcome next to its warning** —
   `if python3 x.py; then echo "OK x" >> "$RUNNER_TEMP/steps.txt"; else echo "FAIL x" >> "$RUNNER_TEMP/steps.txt"; echo "::warning …"; fi`.
   `$RUNNER_TEMP` persists across the steps of one job, so no artifact juggling is needed.
2. **One final `if: always()` step aggregates**: print `N ok, M failed (of N+M recorded)` and emit a
   SINGLE `::warning` naming the failures (`3 of 5 optional steps failed: a,b,c`). Also handle the
   file being absent, with its own explicit warning — silence there would mean the ledger itself
   failed.
3. **Do not make them fatal and do not delete them in the same pass.** That changes the pipeline's
   intent and can red every run over pre-existing breakage; surfacing is the honest minimum. Say in
   the report which of the two you chose and why.

**Verify the summary block by simulation, not by reading it.** Extract the `run:` body and execute it
under bash against three synthetic outcome files: some ok/some failed (assert the counts AND a
single warning listing every failed name), all ok (assert **no** warning is emitted), and file absent
(assert the explicit no-outcome warning). Reading the YAML proves nothing about branch selection.

## Systemic classes — fix once in the shared helper
- Missing-file commit: `fatal: pathspec '<generated file>' did not match any file(s) known to git` recurs across many commit/deploy/backfill/stats workflows because a shared commit routine does `git add <generated-file> || true`. When the artifact isn't produced the add silently skips and the run stays green. Fix the ONE shared helper (assert the file exists before add; fail-loud on pathspec) — do not patch each workflow. Flagging four+ instances of the same pathspec error IS the signal that it's systemic.
- Masked data-payload fetch: a monitor/deploy family whose step ends `... || echo "::warning::dashboard_<x>.json fetch failed"` (or `fetch failed — <audit> will degrade to its skip path`) and still concludes success masks a real fetch failure across many workflows that share the same dashboard-payload reader. Treat N workflows with the SAME masked-fetch line as ONE shared defect class: fix the shared fetch/guard once (fail-loud or annotate the degraded run), not each workflow. When consolidating a batch, group these into a single finding and single remediation card rather than N identical flags.

## Audit the OUTPUT, not only the run status

A green run that publishes a stale, misnamed or ambiguous artifact is the same class of defect as a masked
error — and run logs will never show it. Read the artifact the job publishes, not just the conclusion.

- **Freshness**: compare the payload's own `generated_at` / `Last-Modified` against the workflow's cadence.
  A workflow that "succeeds" hourly while the artifact is hours old means the writer and the reader are
  different stores, not that the job is slow.
- **Field semantics, not just field presence**: count the values. A field named `active*` here held 4,897 rows
  of which **3,561 were expired**, spanning nine months — 73% history under an "active" name. Any consumer
  that trusts the name gets the wrong set. When the cap is in scope, bound the existing snapshot rather than
  relocating it — an earlier-before-filter capture is usually deliberate, and the recipe (window the terminal
  rows only, keep undated rows, fixed-`now` tests, prove on the real payload) is
  `references/output-payload-audit.md` §7.
- **A `last_*` timestamp may be an event counter, not a heartbeat.** `last_scan` on one stats endpoint only moved
  when a *winner* was inserted, so it sat hours old while a 113-pair scan with 0 winners ran correctly. A frozen
  `last_*` is therefore NOT proof of a stalled writer — find the INSERT/UPDATE that sets it before calling the
  writer dead, and prefer a row count that increments per run over a timestamp whose increment condition you
  have not read. **Trace the writer before believing a stale table is a code bug:** its workflow's `state`, its last
successful scheduled run, and the data's own watermark (`SELECT COUNT(*), MIN(<event_time>), MAX(<event_time>)
FROM <table>` via a read-only probe) separate the three stories — writer disabled, writer green while writing
nothing, or a query window that is simply correct. A `MAX(<event_time>)` weeks behind the last successful run is
the "green while writing nothing" signature: read that run's RUNTIME output for the vendor error it printed, and
fix both the source (key/endpoint) and the step that printed instead of failing.
An event counter is a different fix: correct the METRIC, not the writer: point it at the table that records
  every attempt (one endpoint logged every analysed pair in `mc_scan_log` while stats counted `mc_winners`, so a
  quiet market was indistinguishable from a dead scanner) and return the provenance alongside it
  (`scan_activity_source: mc_scan_log`) so the next reader can tell which store answered. Expect the corrected
  number to jump — "scans" is not "scans that found something", and saying which one it now means prevents the
  jump being read as a regression.
- **All-null metric columns mean a missing input, not a quiet market.** A snapshot with the right row count but every
  metric `null` is the signature of an enrichment loader whose input file was absent: `if not path.exists(): return {}`
  degrades silently, every row classifies as "no data", and the run stays green — one such workflow had been green
  daily for a week writing 27 rows of nulls. Check the loader's path against the repo (`gh api
  repos/O/R/contents/<path>` → 404 means the file is generated-only and never present in the CI checkout), then
  re-run the script with the real artifact in place to prove the difference; the fix reproduces exactly (one
  `MUTATE_FIRST` candidate appeared the moment real data was present). When fixing: fetch the artifact in a step
  before the script AND assert it is non-empty (`assert d.get('systems'), 'snapshot has no systems block'`) so a
  failed fetch cannot recreate the same all-null output, and delete it again before the commit step so a multi-MB
  generated payload never lands in git.
- **Uniqueness before any join**: the same payload had 4,897 rows but only 4,434 distinct `id`s (446 duplicated
  ids, 463 extra rows, 45/446 byte-identical — two systems legitimately share a lifecycle id). A consumer that
  dedupes or joins on `id` silently drops the partner row; that is the by-symbol dedupe regression in a new
  costume.
- **Measure the bytes the client actually pays before calling a payload too big**: `curl -sS -H 'Accept-Encoding: gzip'
  -o NUL -w '%{size_download}' <url>` returned **1.27 MB** for a 28.8 MB JSON — the raw size was never a defect.
  (`-o /dev/null` under Git-bash writes a literal file and reports a bogus `0` bytes; use `-o NUL`.)
- **A coverage/consistency metric that can never reach zero is measuring the wrong population.** Before quoting a
  "gap" trend (orphaned strategies, unmatched keys, strategies with no backtest), open the artifact and CLASSIFY the
  outliers: keys that mirror a source entity (`stocktwits/<user>`, `4chan/<board>:<post id>`, per-account copy-trader
  rows) can never match a static registry, so they grow with every scrape and drown the real gap. One audit reported
  "orphaned live strategies 724 of 1143" — reaching that number meant separating 7% source-scoped and 3% per-item ids
  from the 89% that were ordinary strategy names, which are the only rows with an answerable fix. Say which bucket the
  number is, because a metric mixing both cannot be trended, thresholded, or closed. Corollary: an INFO-level count
  that only grows is drift nobody owns — file it with the measured series and a split by population rather than
  reporting the latest integer alone.

Recipes and the checks worth running: `references/output-payload-audit.md`.

## Was it a defect, or a flake? (network / FTP / deploy jobs)

A timeout or refused connection is not automatically a finding. Before writing it up, prove it is not transient:
(1) probe the host independently — a 0.2 s TCP banner from another machine means the host is up, so the runner's
network or connection contention caused it; (2) read the next runs — if the same step passed twice minutes later,
it was a flake. Say so and file nothing. Only a failure that repeats, or whose cause survives both probes,
deserves a defect entry.

- **A local probe that issues a different request is not a reproduction.** Fetching `?limit=1` returned 200 while
  the workflow's `?limit=500` was being rejected with 406 — which nearly confirmed a false "blocked from the
  runner's IP" theory. Replay the EXACT request: same path, every query parameter, same headers. Thresholds
  (page size, accept-encoding, required auth scope) only trip at production values, so a scaled-down probe
  proves nothing about the failing call.

## A recurring red with several causes: classify by mode before fixing

When one workflow fails a large share of its runs, measure the rate before picking a cause: pull the last
N runs and count `failure` / `success` / `cancelled` as three separate buckets (one here was 10 / 10 / 5 —
a 40% failure rate that a single failed run would have hidden). Then sample 4-5 failed runs, take the first
`##[error]` from each, and group them. Distinct modes need distinct fixes, and some may already be fixed.

Modes found inside one workflow's single failing job:

- **Transfer timeout on a large payload** — `OSError: cannot read from timed out object`, then the
target-verification step refusing to publish that target.
- **Post-merge gate refusal** — `REFUSING: '<key>' appears twice with different metrics -- not a duplicate`.
- **Startup failure with 0 jobs** on `push` events — there are no step logs, but it IS diagnosable and the
  fleet's own zero-job guard already does the diagnosis: it prints `<workflow> run <id> executed no jobs` and
  states the cause — **the file could not be parsed at that commit** (nested conflict markers or a duplicated
  key). Confirm by fetching the workflow AT THAT SHA (`gh api repos/O/R/contents/<path>?ref=<sha>`) and diffing
  it against `origin/main`; two such runs minutes apart are one agent pushing broken YAML and re-pushing the
  fix, and a dispatch shortly after usually succeeds. Only investigate further if the CURRENT `main` copy also
  fails to parse. Do not file these as unexplained reds.
- **A 0-job run can also be an orphan of a trigger the commit REMOVED.** Confirm the YAML actually parses at
  that sha (`git show <sha>:<path>` → `yaml.safe_load`, print `jobs` and `on`) before accepting the
  "unparseable file" explanation. If it parses and its `on:` block no longer lists the event that fired the run
  (e.g. `push:` deleted while push runs were still in flight), the red is an artifact of the trigger edit, not a
  defect. Either way there are no step logs, so the parse check is the only discriminator — and dedupe such runs
  out of any failure-rate metric, since a red with zero jobs carries no diagnosable evidence.
- **A 0-job run whose files lint clean is a bulk event, not N defects — check the file NAME, then the cron.**
  When dozens of workflows take a 0-job `failure` inside the same few minutes from one push, `jobs total_count == 0`,
  `created_at == updated_at` to the second, `gh run view --log` returns `log not found`, and `actionlint` is clean
  at HEAD, YAML validity is not the cause and there is no per-workflow defect to file. Two cheap checks decide it:
  (a) does the slug exist only as `<name>.yml.disabled` now? A bulk rename in that same push explains both the run
  and the silence — verdict `BY_DESIGN`, cite the rename; (b) parse each surviving file's `on.schedule` cron and
  count the fires due between the failed run and now. Weekly/monthly crons with 0 fires due carry **no evidence
  either way** (say that instead of RED), while a daily cron that has since skipped a fire is the single row with
  positive proof the schedule stopped — escalate only that one, and describe the cluster as one infrastructure
  event in the report rather than 30 red rows.
  Parse `on:` as `d.get("on", d.get(True))`: YAML 1.1 turns the bare key `on` into boolean `True`, so `d["on"]`
  raises or returns nothing and every workflow looks cron-less — that false negative is what makes a fleet look
  like it lost its schedules.

Two rules that fall out of that:

- **A different name each run is a merge artifact, not a producer bug.** A gate that refuses duplicate rows
  while naming a *different* strategy key on every run is describing `git pull -X ours`: it resolves
  hunk-by-hunk, so this run's freshly generated artifact and `main`'s copy each keep a row for the same key
  at non-overlapping positions and both survive with different metrics. Fix the merge (regenerate the
  artifact after the pull, or make it single-writer) — the gate refusing to guess which row is right is
  correct behaviour, and "fixing" it by loosening the check would publish a conflated payload.
- **Check whether the retry you are about to add already exists.** A deploy failing on a socket timeout may
  already use `ftplib.FTP(timeout=300)` plus a priority pass, a fresh-session retry of the payload, and
  per-target verification. When all of that exists and it still times out, more retries are not the lever:
  the transferred bytes are (trim the payload, or stop uploading it uncompressed). Confirm"already hardened"
  before proposing hardening — otherwise the report recommends work that is already in the file.

## Bare client connects are unbounded hangs — bound them fleet-wide

A successful FTP/deploy history does not mean the step is safe. `ftplib.FTP(host)` with no `timeout=` falls
back to the OS default, so one stalled shared host blocks the step until the runner's own limit — that is how
one deploy job burned **98 minutes** and still looked like an ordinary slow run.

- **Sweep the fleet, not the one failure.** `git grep -n 'ftplib.FTP(' origin/main -- .github/workflows` then
  drop every line already containing `timeout`. One failing deploy usually means a dozen siblings share the
  same bare connect; skip anything under `.github/workflows/disabled/` (not loaded by Actions).
- **Two fixes, different jobs.** `timeout=N` bounds the hang (fail in seconds, not until the runner limit);
  3 attempts + backoff + `SystemExit(1)` after the last one rides out a flake. Apply the timeout everywhere,
  the retry where the host is known flaky — and say in the report which files got which, because "bounded but
  no retry" still fails on a single stall.
- **Copy the retry shape from a sibling that already survives**, don't invent numbers: match its
  `MAX_RETRIES` / `timeout` / `BACKOFF` so the fleet stays consistent and the choice is auditable.
- **A connect wrapped in `except Exception: print(...)` is the worst shape** — neither a fast failure nor a
  usable error, so the step goes green-or-red for reasons unrelated to the work. Grep for those too.
- **Read the exception text to tell your own bound from a real TCP failure.** `TimeoutError: timed out` is the
  socket timeout you added firing (connect waited `timeout=N` and gave up) — the host is unreachable *from the
  runner*, and the step now fails fast instead of hanging. `TimeoutError: [Errno 110] Connection timed out` is a
  kernel-level connect failure, which can also appear where no `timeout=` exists. Same 30 s symptom, different
  evidence: the first means your bound worked and the deploy still lost, the second means nothing bounded it.
  Traceback frames decide it too — `ftplib.__init__ → socket.create_connection` proves the connect itself never
  completed, so no amount of upload-level work (compress, skip unchanged, smaller payload) addresses it.
- **Diagnose by sibling differential, not by hypothesis.** Two workflows deploying to the SAME host secret,
  minutes apart, where one is 7/8 green with 3 connect retries and the other has failed every run since a
  bare connect, locates the cause with no network theory needed — the only difference in the step IS the
  finding. Pair it with an external probe (`socket.create_connection((host, 21), timeout=12)` → 0.03-0.15 s
  Pure-FTPd banner) that rules out "the host is down" at the same time; a host that answers from here but
  stalls from runners means retry, not DNS.
- **When the sibling differential turns up a WORKING and a failing step on the same host, compare the
  credential INPUTS before adding a retry — identity, not shape.** Two steps sending the same host and the
  same username with a *different password* means the failing step is a duplicate deploy wearing a stale
  secret: every attempt fails identically, so a pause only lengthens the red. Print `user_len/has_at/user_ws`,
  `pass_len/pass_ws`, `host_len/has_scheme/slash/colon/space` and then equality booleans
  (`user_X_eq_Y`, `pass_X_eq_Y`, `host_X_eq_Y`) — never a value. Recipe, decision table and the env-insertion
  pitfall: `references/credential-identity-diagnostics.md`.
- **A diagnostic workflow's green conclusion proves nothing about what it diagnoses.** Credential probes,
  connectivity checks and health monitors conclude `success` when the *probe script ran*, whatever it printed —
  so citing their green tick as evidence that credentials or hosts work is a false-success inversion of exactly
  the class this audit hunts ("the monitor is green" ≠ "the thing is healthy"). Read the probe's own output
  lines (`TDOTEVENT (SERVER/USER/PASS)  OK  login works`, `FAIL  530 auth`) before citing it, and say plainly
  when an earlier inference rested only on the conclusion.
- **A diagnostic you add must not file itself as an incident.** A probe whose failing path exits 1
  lands in the fleet failure list as `<probe> failed` — a false alarm you created, of exactly the class
  this audit exists to remove. Default the probe to report-only (`::warning` + exit 0) behind an
  explicit input (`expect_login: yes`) for when asserting access IS the point, then re-dispatch once
  and confirm the run is green *while the evidence lines are still printed*.
- **Confirm a "move it to the fixed-IP runner" plan actually has a different IP.** A workstation and a
  self-hosted runner behind the same NAT share one public address, so relocating a rejected DB job
  there changes nothing — measured as a live plan that would have bought zero. Compare the runner's own
  egress (`curl -s https://ifconfig.me` from a job on that runner) against the address named in the
  server's rejection message before proposing the move.
- **A green run after your fix is not proof the fix ran.** Successor runs land in healthy windows and pass
  without exercising the new code. Read the runtime log for the retry's own line (`connect attempt 1/3
  failed`) before attributing the pass to it; if it never fired, report the workflow as green while saying
  the mechanism is proven only by the stub. Claiming causation from a coincidentally-green run is the same
  false-confidence failure this audit exists to catch — and it is the easiest one to commit when the change
  is yours.

### A dead host is not a blocked host — resolve the name before theorising

An auth/connect error invites a theory (rotating runner IP, allow-list, geo-block, rate limit) and one cheap
check disposes of most of them: **does the hostname still resolve?** A `gaierror`/NXDOMAIN from
`socket.gethostbyname` and no answer from `nslookup <host> 8.8.8.8` means the endpoint is **gone**, and no
credential, grant or IP change will help. Compare sibling hostnames of the same product — one subdomain dead
while the parent resolves is a retired service, not a network problem.

When that dead host sits inside a per-item loop, the symptom is N identical errors per run inside a green job
(one per market/symbol/page) describing a single failure. Collapse it: resolve once per process, print one
`[SKIP] …` plus a `::warning title=<source> unreachable::`, return `None` for later calls and issue no further
requests — then file the endpoint decision (find the current API, or retire the source) rather than guessing a
replacement URL. Full recipe, classification table and the two-way test: `references/false-success-signals.md`.

**Run that check proactively, over the whole surface, not host-by-host after a symptom.**
`python scripts/dns_host_sweep.py --root .` walks the source tree, collects every `http(s)://<host>` literal and
resolves them in a thread pool — a fleet here resolved 343 hosts with 22 dead. Classify before acting:

- **API host, primary** — the integration is dead (produce nothing / emit one error per item). Find the
  successor or retire the source.
- **API host, secondary mirror** — it can never serve a failover, so it silently costs a DNS lookup plus a
  connect attempt every time the primary fails. Drop the entry and correct any docstring that still advertises
  "N mirrors". Safe, mechanical, shippable without further research.
- **Content / placeholder URL** (event sites, `some-thing.example`) — not a finding; say so and move on.

**Never guess the replacement URL — read the vendor's own docs, where a rebrand is usually stated.** A dead
primary often means the product renamed: `docs.<old-domain>` redirecting to `docs.<new-domain>` names the
successor, and the docs page's `.md` variant (`…/page.md`) returns the exact endpoints and their parameters
without JS noise. Then verify three ways before repointing: DNS + a live request for each endpoint the code
actually calls, and a call **through the module's own function** (`get_l2_orderbook(0) -> 100 bids`) so the
check proves the client path, not just curl. Only then flip the constant — and leave the resolve-once guard in
place so it protects the new host too.

For the "is it us or is it them" round in general, dispatch a probe instead of arguing: copy
`templates/diagnostic-probe-workflow.yml` (caller egress IP, DNS resolution, TCP reachability, login result,
report-only by default) and keep its output as the evidence.

### Log the provider's own error body, not `requests`' status line

`str(e)` on an HTTP error stops at `400 Client Error: Bad Request for url: …`, so distinct causes become
indistinguishable lines. Providers routinely return the **same status for different causes** — FRED answers
HTTP 400 both for `Variable api_key is not set` and for `The value for variable api_key is not registered`,
and only the body tells them apart, which flipped the diagnosis from "code bug" to "rotate the key".
When a green run logs N identical fetch failures, append the response's `error_message` (fall back to the
first ~200 chars of `resp.text`), then re-run with a deliberately bad credential to prove the new line names
the real cause. Message-only changes carry no risk and turn the next run into its own diagnosis.

### A `400 … Missing <x> data` is a payload contract the server will state, not one you infer

When a green job logs `POST <action>: Error — Missing <x> data` on every run, the request body is wrong.
Probe the contract instead of editing field names:

- **Guessing fields does not work.** Appending plausible flat keys to the rejected body returns the same
  400 — stop after the first failed guess and go read the API instead.
- **The matching read action states the shape.** `?action=get_<thing>` returns the object the service
  expects back (served as `{"market":{…},"macro":{…}}` where the client had been posting a flat dict).
  The error's missing noun names the missing child literally.
- **Confirm with the endpoint's own current values.** Re-post the object you just read, unchanged: success
  proves the shape and makes the write a semantic no-op. Never probe a stateful production table with
  invented values when that table drives live behaviour — a "successful" probe that writes junk into a
  sizing input is worse than the original bug.
- **Merge into the live object, never replace it.** The client typically knows two of six fields; posting
  only those blanks the rest (`hurst`, `composite_score`, `strategy_toggles`). Read → update your keys →
  post the whole object.
- **Test the dict, not the connection.** Stub the read/post helpers and assert: nested container present, no
  stale flat keys, my values applied, sibling fields preserved verbatim, fallback still posts a valid shape.
- **An empty container satisfies validation — prove the required key without writing a row.** `POST {"sizing": []}`
  returned `200 {"ok":true,"inserted":0}` while `POST {}` returned the 400. Send the shape with an empty array to
  confirm the contract at zero side effects, then rely on the read action for the row schema. This is the safe
  probe for any stateful table you must not pollute.
- **One action usually has several callers — grep them all, not just the one that logged.** An endpoint rejected
  three different scripts: two sent flat per-item bodies that belonged in a container, and a third sent a payload
  of a different KIND (per-ticker weights to a per-algorithm sizing action) that no wrapping can make correct.
  Fixing only the caller named in the log leaves the identical 400 arriving from the next script in the same job.
  `git grep -n "'<action>'" origin/main -- '*.py'` first, then classify each caller as wrap / merge / stop.
- **If the contract cannot fit the caller's data, stop calling it rather than forcing a shape.** Wrapping ticker
  weights into per-algorithm sizing rows would have satisfied the endpoint while writing numbers the sizer then
  reads as its own inputs — fixing a 400 by corrupting state. Log that the result is computed locally and not
  persisted, and say in the report that the call was removed rather than repaired.
- **Sibling shape is a hypothesis, not evidence.** Five sibling scripts all sent `source` + `computed_at`, so that
  looked like the missing piece; adding both to the rejected body returned the same 400. Pattern-matching across
  callers is worth one test, never a conclusion — the read action is the authority.

Procedure and the flat-vs-nested worked example: `references/live-endpoint-verification.md` §11.

## Caching-priority heuristic (don't flag cache on short runs)
When auditing for caching, tie the cache recommendation to RUN DURATION. A workflow that runs < 3 minutes (e.g. gates, monitors, lints, quick scrapers) rarely pays back a pip-cache/setup-python-cache addition — the pip install is a rounding error against the job's total runtime. Flag missing cache only on long-running workflows (>= several minutes, ideally the biggest minute-consumers / highest-frequency long jobs), where cache misses dominate cost. Treat "no pip cache" on a 0.5-min run as NOT a finding; otherwise the audit produces a wall of false cache flags on the cheap jobs and buries the real cost lever. Record the duration that drove each cache verdict in the batch note.

**Measure the install step per workflow before any fleet-wide cache sweep.** Across 337 setup-python workflows
here, `Install dependencies` came back **1–45 s** (1 s, 3 s, 15 s, 21 s, 45 s across five sampled workflows) and
the single largest item was an 82 s **TA-Lib C build** — compiled from source, which pip caching cannot help at
all. A 186-file `cache: 'pip'` sweep was built, validated and then discarded on those numbers. The count of
uncached workflows is not a cost estimate: read `startedAt`/`completedAt` per step (`gh run view <id> --json
jobs`) and multiply by the real saving before proposing the diff, or the PR is churn with 186 files of
regression surface.

## Hardcoded credentials found mid-audit

A sweep for the `os.environ.get("X", "<literal>")` shape will surface credential-shaped literals, and in a
public repo those are an incident rather than a note. Distinguish live from dead before reporting: an invalid
key answers `401/403 Invalid API KEY`, while a **valid key past its quota** answers `429 Limit Reach` — so 429
means rotate, not "already dead". Treat "appears in N files" as the finding's scope (code, archived HTML dumps
and old audit notes all carry the literal, and history keeps it for ever), remove it from live code only, and
route the rotation request to a **private security advisory** rather than a public issue:
`gh api -X POST repos/O/R/security-advisories --input advisory.json` (summary, description, severity, `cwe_ids`,
`vulnerabilities[]`). Procedure, the advisory payload shape, and why archived audit artefacts must not be
rewritten: `references/repo-secret-sweep.md`.

## Deploy jobs: measure re-uploaded bytes, not just run time

A deploy that re-pushes its whole bundle every run with no `SIZE`/`MDTM`/manifest check and no skip branch
multiplies that cost by its trigger count. Here: `battleground/data` totalled **10.07 MB** (7.4 MB in a single
JSON) and went to **two** FTP hosts (~20 MB/run) on push + hourly cron + three `workflow_run` producers, which
fired three runs inside three minutes. Quantify bytes × hosts × runs/day before proposing anything, and when the
proposed fix is "skip uploads whose remote size/mtime already matches", report it instead of merging it: a wrong
skip freezes live site data, which is worse than the wasted transfer.

## Conclusion states & progress safety
- `conclusion` can be null (run in_progress/queued) or `skipped` (cron skipped a tick = EXPECTED). Classify: null -> IN_PROGRESS (skip, don't flag), skipped -> expected (not FAIL), failure/timed_out/cancelled -> FAIL.
- **A `running` run with ZERO jobs is QUEUED behind its own concurrency group, not stuck.** With `concurrency: {group: x, cancel-in-progress: false}` a second trigger waits for the holder; the API still reports `running`, and `jobs` is empty (or its jobs carry `started_at` much later than the run's `created_at`). Compare job `started_at` against run `created_at` and read the workflow's `concurrency:` block before calling a long run hung — the elapsed time is queue time, and a follow-up run showing 0 jobs is the same fact from another angle.
- **Decide slow vs stuck from the workflow's OWN recent durations, not from wall-clock alone.** A run sitting `in_progress` with `updated_at` frozen seconds after `created_at` looks abandoned, but if that workflow's last five runs each took 35-60 min it is simply long. Pull `per_page=8` of the workflow's runs and compute `updated_at - created_at` before filing "stuck", and note that its log download returning a non-zip is the same fact seen from another angle — the run has not finished, so there are no logs yet. Adjudicate the workflow from its last COMPLETED run and say so.
- **A run cancelled at its own `timeout-minutes` is usually a hung step, not slow compute.** `gh run view <id> --json jobs` gives per-step `startedAt`/`completedAt`: when the work step finished in seconds and the LAST step sat until the cap, the runtime number is a hang, and a hang in a `git pull|push` pipeline means the artifact was produced and then discarded with the run. Read the steps before blaming duration; the annotation (`The job has exceeded the maximum execution time of 10m0s`) plus a commit line already in the log is the proof the work was done and thrown away.
- **Never block a single tool call on a poll loop that outlives the call's own timeout.** Long jobs here run
  45-70 min; a `while … sleep 60` waiting for one dies with the cell and loses the kernel state mid-audit. Poll in
  bounded chunks (a few iterations, then return), park the run id and check it on the next pass, or dispatch the
  job and move to other work — "still running at N min, not waiting" is a complete, honest update.
- Guard formatting with `lc = w.get('conclusion') or 'none'`` — a None conclusion crashes the whole sweep mid-batch on `f"…lat={lc:<8}…"`.
- Only add a workflow to the reviewed-set when its fetch returned real data (`'err' not in row`). A 403 / rate-limit / API_FAIL must NOT mark it reviewed — otherwise a starved quota silently advances the sweep with zero evidence and later reports un-reviewed rows as done.
- Persist the reviewed-set to a scratch JSON (e.g. `fs_done.json`) and rewrite it after each workflow, so a restart or quota reset resumes where it stopped instead of re-scanning or double-flagging rows.

## Cross-check merges + free PR/issue review (GraphQL)
- Before recording a failure OR false-success, check whether a merged PR already fixes it: GraphQL `repository{ pullRequest(number:N){ state merged mergedAt } }` (or `pullRequests(states:OPEN)` to see what's still open). If `mergedAt` is AFTER the run's start time, the run PREDATES the fix -> mark RESOLVED and verify on a post-merge run; do not re-flag. A green run carrying an old error can equally predate a fix.
- When auth core == 0, GraphQL still works — use it for the non-run parts of the audit and keep the loop productive: `pullRequests(states:OPEN){totalCount nodes{number title headRefName mergeable additions deletions}}` (triage huge/stale PRs, note merges) and `issues(states:OPEN)` (surface CI-red issues). This is the right fallback when both REST buckets are dry and artifacts are absent.
- **A RED verdict records the failing RUN, not the state of `main` — check the file before opening a fix PR.** Fetch the
  offending file at `main` and read the cited line first.  A one-line guard is often already in: a `TypeError: '>' not
  supported between instances of 'NoneType' and 'int'` at `field.get("x", 0) > 0` (the default never applies to an
  explicit null) had been fixed by `(field.get("x") or 0) > 0` hours after the failing run, so the PR would have been
  a no-op. **The same blind spot shows up three ways in one file — sort key, comparison, and method call — so fix all
  three in one pass:** `sorted(rows, key=lambda p: p.get("exit_date", ""))` raises
  `TypeError: '<' not supported between instances of 'NoneType' and 'str'`, `p.get("x", 0) > 0` raises the int variant,
  and `p.get("regime", "").lower()` raises `AttributeError: 'NoneType' object has no attribute 'lower'`. Grep the file
  for `.get(<key>, <default>)` followed by any of those three uses and normalise each to `str(x or "")` / `(x or 0)` —
  and note that a per-module `try/except: traceback.print_exc()` upstream turns all three into a partial result on a
  green run, so the crash is found by reading the log, never by the conclusion. Prove the fix instead of re-shipping it: `git log`/`gh api repos/O/R/commits?path=<file>` for a commit after
the run, then read the next **scheduled** run — a post-fix green run is stronger evidence than a patch, and the
  verdict becomes GREEN with both run ids recorded (the RED stays in history as the reason).
- **Closing a stale issue requires fresh evidence, not the previous comment.** Reproduce the claim against current `origin/main` (worktree recipe in `references/verifying-workflow-patches.md`), quote the commit sha you tested and the pass/fail line, then close with the reason (`completed` for verified-fixed, `not planned` for superseded). Never close on the strength of an older comment saying "suggest closing".
- **An auto-edited digest issue is a live triage feed, not a defect to close.** An issue whose body carries a `<!-- …edited in place by .github/workflows/…-->` marker is rewritten by a workflow on each run; read it for the current failure list and mine the top entries for real defects, but leave it open.
- Superseded issues are common in this fleet: when a later issue explicitly corrects an earlier one's root cause, close the earlier one as `not planned` and say which issue supersedes it, rather than leaving both open to be re-investigated.

## Reading workflow files and corpus docs via the contents API
- `gh api repos/<repo>/contents/<path> --jq .content` returns base64 WITHOUT padding; `base64.b64decode` raises `binascii.Error: Incorrect padding`. Always pad first: `s = s.strip(); s += '=' * (-len(s) % 4)`. Same for any corpus `INDEX.md` / `CLAIMS/*.json` you pull this way.
- If the GHACTIONS corpus is cloned locally, read `INDEX.md` / `CLAIMS/` from the working tree instead of the API — no auth, no padding, no rate limit, and it is the same content the fleet just pushed.

## Editing a workflow: validate before you PR
Editing `.github/workflows/*.yml` blind and letting CI judge it costs a 10-minute round trip, and a file that stops parsing reds EVERY branch containing it. Run the four local gates first — YAML parse, extract-and-`py_compile` each embedded `python - <<'HEREDOC'` block, diff duplicated helpers before patching, and verify any "already fixed" claim by running the tests in a `git worktree` at `origin/main`. Recipes, off-by-ones and the `-p no:playwright` collection-error trap: `references/verifying-workflow-patches.md`.
That file also carries the sparse partial-clone recipe for running the repo's own checker against `main`
(`--filter=blob:none --sparse`) and the baseline-regeneration proof (`--write-baseline` then `--check` = `0 NEW`).

### Embedded Python comes in three shapes — a heredoc-only extractor reports 0 for two of them

Before touching an embedded script, extract it and `compile()` it. But match all three shapes, because a
`<<'PYEOF'`-only regex silently returns **zero blocks** and reads as "this file has no Python":

1. `python - <<'PYEOF' … PYEOF` (the common one)
2. `python3 - <<'PY' … PY` — any delimiter, so capture the tag and back-reference it:
   `re.findall(r"<<'([A-Z_]+)'\n(.*?)\n\s*\1", text, re.S)`
3. `python3 -c "\n … \n"` block scalar with no heredoc at all:
   `re.findall(r'python3 -c "\n(.*?)\n\s*"\s*$', text, re.S|re.M)`

`textwrap.dedent` each body before compiling. Report per-file as `yaml ok, heredocs=N` so a 0 is visible and
you check the file's actual shape instead of believing the count.

**The `python3 -c` shape must be compiled as the SHELL sees it, not as YAML stores it.** Its extracted text still
carries the file's backslash-escaped quotes, so compiling it raw validates a string the shell never receives. The
reverse error is worse: a bare unescaped quote written INTO that block terminates the shell string mid-statement
while `yaml.safe_load` still passes — which is how a one-line diagnostic added to such a step shipped broken. Apply
the shell's own unescaping (backslash-quote becomes quote) before `compile()`, and report it as "compiles as the
shell sees it"; for the heredoc shapes that unescape is a no-op, so use it uniformly.

### Prove embedded workflow Python by stubbing its third-party client

A YAML parse and a `compile()` prove syntax, not behaviour. For retry/fallback logic, extract the real body
and run it with the client stubbed — this is the cheapest end-to-end proof and it works for anything the
script imports (`ftplib`, `requests`, a DB driver):

```python
module = types.ModuleType("ftplib")
class FakeFTP:
    def __init__(self, host, timeout=None):
        self.attempt += 1
        if self.attempt < 3: raise TimeoutError("[Errno 110] Connection timed out")
    def login(self, u, p): pass
    ...
module.FTP = FakeFTP; sys.modules["ftplib"] = module
time.sleep = lambda s: None          # keep the backoff from costing real seconds
exec(compile(body, "<deploy>", "exec"), {"__name__": "__main__"})
```

Assert **both** directions: the flaky case must recover (`completed after 3 connect attempts`) and the
always-fail case must exit non-zero (`SystemExit(1)`) — a retry loop that swallows the last failure converts
a real outage into a false success, which is the defect class this whole skill hunts.

Two patching traps that produce a file which parses but does something else:

- **Never append an explanatory `#` comment to a plain YAML scalar.** `run: python -m pip install "x"` is a plain scalar; lines indented under it are folded INTO the value, so the rationale you appended becomes part of the command. Put the comment above the `- name:` line as a real YAML comment, then prove the value is untouched: load the file and print `repr(step['run'])` — it must be exactly the command. A successful `yaml.safe_load` does not prove this; the scalar still parses, just wrongly.
- **Workflow YAML in this repo is CRLF, so a Python `replace()` written with `\n` matches nothing.** Check with
  `open(p,'rb').read().count(b'\r\n')`, then patch line-by-line on the file's own newline (or try the CRLF form first).
  A zero-match `assert` here reads as "the anchor is wrong" when the real cause is the line ending.
- **Inject the `time` import where you inject the retry, never by rewriting the existing import line.** Heredocs
  here import as `import ftplib, os`, `import ftplib, sys, os`, or on separate lines, so one regex on the import
  silently misses most files and ships `time.sleep()` → `NameError` at deploy time — a file that parses, compiles
  and still breaks on the first retry. Emit `import time` at the indentation of the block you are adding (a
  duplicate import is harmless) and assert per-file that every patched site got one.
- **After merging, re-fetch before any survey that asserts current state.** A `git fetch --depth=1` taken before
  your own merge makes a fleet-wide sweep report `retry=False` for the very files you just fixed, and nothing
  errors — the stale reading goes straight into the report. Fetch immediately before the sweep, and treat "the
  file I changed still looks unchanged" as a stale-ref symptom rather than evidence of a failed patch.
- **A first-match string replace picks the WRONG step when the anchor line repeats.** An `env:` block, and any
  line that pipes output into a quoted `python3 -c` snippet, appear in most steps of a 700-line workflow (19
  occurrences of one such anchor here), so a single-occurrence replace silently edits the first one and your new
  keys land in a sibling step — and if it creates a SECOND `env:` block for that step, the later one wins and your
  keys are invisible. Count occurrences first; when the anchor is not unique, locate the enclosing step by its
  `- name:` line, insert at an index computed after that, then re-load the YAML and print THAT step's env keys
  (not just `ok`) to prove where the edit landed.
- **Replacing a block by line index can eat the clause that follows it.** Slicing `lines[start:end+N]` where `end`
  is a marker line inside the block drops whatever came after that marker — here the `except Exception as e:`
  heading vanished and left its body orphaned, so the file still loaded as YAML but the embedded Python no longer
  compiled. Re-extract and `compile()` immediately after every structural edit; the compile error (`expected
  'except' or 'finally' block`) is the only thing that catches this, because `yaml.safe_load` passes happily.
- **When a syntax validator flags exactly one file out of a batch, suspect the extractor before the file.** A
  `python3 -c "…"` regex can capture a partial block across an escaped quote or a line continuation and report
  `unexpected character after line continuation character` for a file whose own body compiles fine. Read the
  extracted text; if it is mis-split, fix the regex — do not "fix" correct YAML to satisfy a broken probe.

### A gate that reads `steps.<x>.outcome` needs an `id: x`, not a `name: x`

A "Gate: step outcomes" aggregator that re-reads `continue-on-error` steps is only as good as its references.
If the gated steps carry `- name: Fetch live prices` and no `id:`, then `${{ steps.fetch_prices.outcome }}`
refers to a step that does not exist:

- **actionlint**: `property "fetch_prices" is not defined in object type {breakers: {…}} [expression]` — one
error per missing id, and it exits 1 for the whole repo.
- **At runtime**: the expression resolves to an **empty string**, so the gate prints
  `Fetch live prices concluded ''` and fails the job — a red for a reason that has nothing to do with the work.

So when auditing a red run whose annotations say `concluded ''`, or an actionlint failure naming a
`property ... is not defined in object type`, compare the ids in the file against every `steps.<name>` it
reads before looking anywhere else. One missing block of `id:` keys explains both symptoms at once.
Prove the fix with the linter itself, not by eye: run the same `actionlint` version the workflow installs
(`-no-color -shellcheck=` in a dir with no `.github/actionlint.yaml`) and require rc 1 → rc 0. Fetch the binary
without a Go toolchain via `gh release download rhysd/actionlint --pattern '*windows_amd64.zip' --dir <scratch>`
(`--clobber`, then unzip), and **invoke it per file with `-shellcheck= -pyflakes=` under a per-file timeout** —
a whole-directory run can hang for minutes past a 300 s cell limit, and losing the cell loses the kernel state
mid-audit while telling you nothing about which file was slow. Then dispatch
the job and read the gate's own table out of the log — the outcome column must stop being empty.

**A fix can flip the failure instead of removing it — re-check magnitudes, not just non-zero.** After correcting
a key lookup that had been yielding `0`, the canned payload produced `change = 9200000`: the next line multiplied a
24h volume-weighted *price* by 100, so the "fixed" code would have pinned the value at its opposite extreme
(always-bull instead of always-chop). Whenever a bug's signature is "always A / never moves", build a payload
with realistic magnitudes, print the computed number, and confirm the branch selected matches the input — a
two-case test (pass/fail) cannot see this class of error. Change three inputs across the decision boundaries and
assert the resulting label each time.

**A `if x <= 0: x = <small floor>` guard is a sign-convention bug when `x` is legitimately negative.** A Kelly
sizer sanitised its loss column with `if avg_loss <= 0: avg_loss = 0.01`, but losses arrive as `-1.0`, so a 1 %
loss became 0.01 % — inflating `odds` ~100x and the resulting fraction by ~50 % (correct half-Kelly 0.1667 vs
~0.25 produced). The guard looks defensive, passes every test that only checks for crashes, and silently
oversizes positions. Before adding or trusting such a floor, print the field's real distribution from the
upstream payload: if negatives are normal (losses, deltas, returns, drawdowns), take `abs()` and keep the floor
only for exact zero. Assert the arithmetic, not just the shape — one worked example through the formula
(win rate × odds → expected fraction) catches this where a schema test cannot.

**`--log-failed` can be empty for a step that fails without an `::error` prefix.** When it returns only setup/cleanup
noise, slice the full log by step name instead: `gh run view <id> --log | grep $'\t<step name>\t'` gives just that
step's lines, which is where the actual complaint is.

**A bare `Process completed with exit code 1` with no `::error` title means the wrapper died before its own
diagnostic.** A step shaped `python gate.py > /tmp/x.log 2>&1` then `rc=$?` never reaches the capture: Actions
runs the block under implicit `bash -e`, so a non-zero gate exit aborts the script and the
`if ! grep -q '"checks"' /tmp/x.log; then echo "::error … produced no verdict …"; fi` guard below it is
unreachable dead code — every crash then looks identical to an unexplained red. Fix the shape, not the gate:
`python gate.py > /tmp/x.log 2>&1 || rc=$?`, `cat` the log, and fail only on a structural test of it (missing
JSON key / no verdict), so a crash is distinguishable from a verdict of "fail". When auditing such a red, read
the wrapper before the gate — the missing message IS the finding.

## PR mechanics when this repo is the audit target
- **`git worktree add -b <br> <dir> origin/main` uses your LOCAL `origin/main` ref — fetch first.** A stale ref silently builds the branch on a commit that predates peers' merges, so the PR's own CI fails on a file you never touched (actionlint flagging a workflow a peer already fixed) and your `patch`/`replace` on the affected file finds no match. `git fetch origin main` immediately before creating the worktree; if a patch that must match does not, check whether `git show origin/main:<path>` differs from what you expected before blaming line endings.
  Reusing a branch name after `git worktree remove` fails with `fatal: a branch named '<br>' already exists` (removing a worktree leaves the branch) — that reads as a git error but is just a leftover ref: switch the same command to `-B` to reset it onto the freshly fetched `origin/main`. Use `-B` routinely for short-lived fix branches so a retry after an abandoned attempt does not need a manual `git branch -D`.
  **A patch whose anchor does not match may be a stale-base symptom, not a typo.** If the `assert text.count(anchor) == 1` fails on a line you just added in an earlier session, confirm the worktree actually contains that change (`grep`) before rewriting the anchor — building on a pre-merge `origin/main` is the usual cause, and the fix is a fresh fetch plus a new worktree, not a second edit.
- **A PR whose diff is only `.github/workflows/**` triggers NO gated workflow.** Expect 0 runs on the branch and 0 checks; do not sit waiting for CI that cannot fire. Verify statically (grep the changed files for the capability you removed, e.g. no `git log`/`diff`/`merge-base`/`rev-list` before cutting `fetch-depth`), merge, then confirm by reading the file back from `main`. Say in the PR body that CI structurally could not exercise it.
- **Write long PR/issue bodies to a file and pass `--body-file`.** Bodies carry apostrophes, backticks and
  quoted error text; assembling one inline in a single-quoted Python string ends the string at the first
  apostrophe (`SyntaxError: invalid syntax. Perhaps you forgot a comma?`) and the whole cell — commit,
  push, PR — never runs. The same applies to `gh api --input` payloads. Write the markdown to scratch, pass
  the path, and keep the code that matters out of the quoting problem.
- **`mergeable: null` / `mergeStateStatus: unknown` is not a blocker** on a multi-GiB repo — GitHub just cannot compute mergeability fast. Merge attempts usually still work. Check `repos/<R>/branches/main/protection`: a 404 means branch protection is disabled, so no required checks exist and a merge is never "waiting on" anything.
- **`gh pr merge --squash` can fail with `GraphQL: Base branch was modified` right after another merge lands.** Sleep a few seconds and retry the same command once; it succeeds.
- **`git push --force-with-lease` is rejected here even immediately after your own push.** Do not escalate to `--force`. Recover with `git reset --soft HEAD@{1}` (keeps the worktree, moves the commit) and land the correction as a follow-up commit, or push a new branch name and PR from that.
- **Reviewing a peer session's PR: comment, do not merge.** If the head branch belongs to another agent/session, verify it and leave the verdict as a review; its checks may still be pending and the owner may still be pushing. Merge only branches you authored.
- **Prove a ratchet/baseline edit is neutral by running the checker twice.** A PR that fixes a finding AND deletes its waiver entry from the baseline artifact looks like it could slacken the gate. Do not reason about it — run the repo's own checker on the PR branch, then run it again substituting `main`'s baseline file, and compare the blocking counts. Identical counts mean the removal is exactly offset by the finding disappearing (the honest case); one extra blocking violation means the waiver was dropped without the fix. Example: `python tools/gha_quality_framework.py --check --no-runtime --json` → `blocking_violations` + `q7_acknowledged` both unchanged.
- **The same two-run comparison proves a coverage-only edit changes nothing — require byte-identical stdout.** Adding self-test fixtures for rules that already gate real runs must not move the checker: run it against the unpatched file, restore the patch, run again, and require `before.stdout == after.stdout`. Equal counts are weaker than identical output and can hide a shifted finding.
- **A "every declared rule has a self-test" test fails per-rule, so fix all of them at once.** When it reports `Q13 has no self-test`, that rule is only the first one lacking a `"<rule>:"` line — read the registry's key ORDER, because the next run will fail on the next gap (here `RULES` was ordered `…Q10, Q13, Q12, Q11`, so Q12 was equally broken). Rules added later commonly ship only PIN-labelled regression guards (`PIN Q13 an outcome reference to a missing id fires`), which genuinely exercise the rule but never satisfy `line.startswith("Q13:")` — the fix is a proper entry in the fixture dict, not relabelling the pin.
- **A PR head ref that 404s still works by sha.** When `git fetch origin <branch>` fails with `couldn't find remote ref` but the PR reports a head sha, fetch the sha (`git fetch origin <sha>` then `git worktree add --detach <dir> <sha>`) and inspect from there. Do not conclude the branch is gone, and do not review from the diff alone.
- **After merging a workflow change, exercise the job that changed.** Schedule-only jobs are hours away and PR runs use a different job, so a dispatch (`gh workflow run <file> --ref main`) is the only cheap end-to-end proof. Verify on the deployed target, not just `php -l`/YAML-parse: `references/live-endpoint-verification.md` has the portable-PHP + canned-payload + live-recall recipe. **Read the workflow's `concurrency:` block before dispatching:** with `cancel-in-progress: true` your dispatch cancels any in-flight run of that group — including one mid data-write — so either wait for the next cron (a daily job is often <1 h away) or confirm the group is idle first, and say in the report which you chose. When the next cron is imminent, waiting is the cheaper proof and costs nothing.

## Refreshing a derived corpus/index locally, then pushing it

When the review corpus (REVIEW.md + meta.json + INDEX) has gone stale, correct it from verified live evidence and
regenerate — never hand-edit the derived index.

- **Check file mtimes before committing an unexplained diff.** Running a corpus tool with cached inputs rewrote
  ~313 triage files dated with the previous day. Every one was 0.4 min old, i.e. mine; `git checkout -- .`
  restored them and the push then carried only the intended edits. If the mtimes had been older, that restore
  would have destroyed a peer's work — sample the mtimes first and only restore what you just produced.
- **Correct a stale verdict with a cited run, and withdraw findings that no longer apply.** A P0 ("TLS
  verification disabled at workflow.yml:61") was simply false by the time it was re-read: line 67 set
  `ssl:verify-certificate yes` and line 61 had become an unrelated guard. Re-check the cited line in the CURRENT
  file before repeating a finding; say "withdrawn" in the review and drop it from the machine-readable findings
  list, or the next agent inherits a phantom P0.
- **When two reviews disagree, compare the RUN IDS they cite — never their mtimes or their confidence.** A `REVIEW-EVIDENCE` file asserting SILENT_FAILURE from run `48163899979` cannot outrank a review of run `48419198014`; re-read the newer run and the verdict usually flips. Record the precedence you applied in the claim (`verdict_adjudicated_by` + `run_ids` + the deciding log line) so a third reader can audit the tiebreak instead of re-running it. Applied blindly the other way, one seat's older blanket review overwrites a newer, evidence-backed verdict.
- **Keep the verdict honest when only part of it was fixed.** Correcting several defects did not make a stale
  output fresh, so the verdict stayed `SILENT_FAILURE` with the still-open cause spelled out. Do not launder a
  verdict to green because the fixes are yours.
- **Rebuild the index with the repo's own tool** (`python tools/build_index.py --repo-dir <corpus repo dir>`,
  where the dir contains `WORKFLOWS/`), then read the three touched slugs back out of `INDEX.json`.
- **Edit `WORKFLOWS/<slug>/meta.json`, never `INDEX.json` directly.** The builder regenerates the index from the
  per-workflow metas, so a hand-edited `INDEX.json` is silently overwritten by the next build and the verdict
  counts do not move — which reads as "my correction was rejected". Print the verdict counter after rebuilding
  so a no-op edit is caught immediately instead of in the report.
- **If the local corpus branch is behind `origin/main`, rebuild rather than force.** `git fetch origin`,
  `git checkout -B <new-branch> origin/main`, `git checkout <your-commit> -- <the files you changed>`, re-run
  the index builder, then commit and `git push origin HEAD:main`. Before any `HEAD:main` push, confirm every
  commit ahead of `origin/main` is yours (`git log --format='%an <%ae>' origin/main..HEAD`) — a corpus checkout
  often sits on someone else's named branch, and pushing it publishes their in-flight work.

## Large commits - Windows WinError 206
`gh api -X PUT ... -f content=<base64>` fails with `[WinError 206] filename or extension is too long` once the payload is large. Fix: write JSON `{message,content,sha,branch}` to a temp file, then `gh api -X PUT <path> --input <tempfile>`.

## Parallel fan-out auditing (subagent runners)
When the scheduled/active pool is large, audit in parallel with `delegate_task` runners — but constrain them hard:
- **Runners are READ-ONLY: they must NOT write files, create claims, update the sheet, commit, or push.** They pull run logs, analyze, and return a strict JSON of verdicts (slug + duration + uses_pip_cache + masked_failures + hidden_errors + skipped_steps). The parent consolidates, writes the canonical CLAIMS/REVIEW.md files, updates the sheet, and pushes. This prevents N children racing on a shared repo and a shared sheet.
- **Give children the canonical paths explicitly**, because an unaided child writes to the repo ROOT (`CLAIMS/`/`WORKFLOWS/` at the repo top) instead of `eltonaguiar/findtorontoevents_antigravity.ca/CLAIMS/` + `.../WORKFLOWS/<slug>/latest/REVIEW.md`. State the nested path in every runner prompt.
- **Distrust uniform placeholder output.** A runner that hit the GitHub API rate-limit returns identical values for every slug (e.g. all `36.5 min`, all `uses_pip_cache: true`, all empty arrays). If every row in a runner's result is byte-identical, discard that runner's batch as rate-limited/unreliable and re-run or fetch via the unauth endpoint — do not record those fake verdicts.
- **Never let children push to the shared repo.** They collide with peers' uncommitted work and rebase concurrently (ahead/behind diverges), or drift onto a wrong branch. The parent does the final commit/push, ideally as a PR from a fresh branch off `origin/main` to avoid fighting local-main divergence.
- **Steer early when a child stalls on git mechanics** (creating spurious branches, `git restore` overwriting claim files, repeatedly failing to rebase) — per the stop/stall rule, cut it and finish that slice in the parent rather than polling it. Escalate in one step: try a single `steer` with the correction; if the child still churns, or reports `missed_steer` (it finished before the steer was delivered), or keeps failing the same write, just `stop` it — do not keep steering or polling a child that has already done the thinking and is only failing at write time. A background delegation result that later re-enters after you have already stopped/reconciled the batch is a receipt, not new work: the parent's reconciliation and PR are the source of truth.
- Batch ~8-12 slugs per runner, 3 runners per dispatch, to keep the unauth/rate budget bounded.

## Sheet reads when the connector is unavailable
When the googledrive connector is absent, rate-limited, or returning a huge/truncated grid, read the tracker sheet through the AGENT browser instead (opencode browse on `chrome-this-computer-2`, browseos-neo, or CDP 9240) — never the user's everyday Chrome. `browse navigate --browser chrome-this-computer-2 <sheet-url?>?gid=1120153637` then `browse snapshot --tab <id>` confirms the sheet loaded; the actual grid text is easier to read via the Sheets API than through the a11y outline (the canvas/iframe hiding the cells), so use the browse step to confirm the sheet is the right one and rely on the connector for cell reads when it works. This is a confirm-rather-than-extract tool, not a substitute for API writes.

## Report EVIDENCE QUALITY, not just coverage

A board can be 100% claimed and still be mostly assertion. Measure the evidence every time you are asked "what is the
status", and lead with the measured number rather than the DONE column:

- **Count log-backed claims, not DONE rows.** `log_pulled: true` in `CLAIMS/<slug>.json` is the only machine-readable
  proof that someone opened a run log. One fleet here: 331 scheduled+active vs 39 log-backed (~12%) while the sheet read
  263 DONE. The honest sentence is "DONE means someone wrote something; log-verified is 39 of 331".
- **Detect badge-only notes by length and catchphrase.** A VerdictNote under ~60 chars, or one equal to boilerplate
  (`parallel review: recent runs success`, `in-parent batch review`), restates the run conclusion. 182 of 250 scheduled
  greens were in that class even though every one was marked DONE. Report the remaining count and the number of passes
  it implies (8 per pass here), never "scheduled review complete".
- **Every failing row's R carries verdict + run id + the one-line fix**, not the verdict alone. A reader who must
  re-derive the fix will not apply it. Keep long detail in the backlog artifact below.
- **Keep one defect-backlog artifact per pass** (`DEDUP_APPROACH/DEFECT_BACKLOG.md`): verdict, run id, the deciding log
  line, root cause, the patch, and a closing "what this cannot prove" section (e.g. a DB/FTP write the log never
  echoes - say "I can prove silence, not failure" instead of dressing INSUFFICIENT_EVIDENCE up as a finding). Findings
  scattered across COMS notes and 457 sheet rows are not reviewable; one file with a patch per item is.
- **Reopen badge-only greens in bounded batches and say which held.** Eight per pass is a workable size: read the log,
  keep GREEN only with a cited line, downgrade the rest. Expect a mix - of one eight, five held and three became
  INSUFFICIENT_EVIDENCE (0 commits, no step output in 31k-45k chars).

## Scheduled list, sheet reads and sheet writes
- Scheduled slugs: read `reports/gha_static_sweep.json` (GraphQL blob) -> `{path.stem for w in workflows if w[scheduled]}` (~336).
- **Read the grid before you write, through whichever channel is cheapest.** `READ_SPREADSHEET_VALUES` (connector; pass several `ranges` in one call) is the direct path, and the CSV export `https://docs.google.com/spreadsheets/d/<ID>/export?format=csv&gid=<GID>` with a browser User-Agent returns the whole tab (200, ~100 KB, all 457 rows) when the connector is absent. CSV gives row NUMBERS for free — row index `i` is sheet row `i+1` — so with CSV you need no `=MATCH(...)` scratch cells. **Re-export immediately before computing those row numbers**: a CSV saved earlier in the session can be a row out of step with the live tab, and a stale row number writes your verdict into a peer's row. Re-read after the writes and assert every corrected row now carries the intended value before reporting the pass. **Before the first write, spot-check two rows you know by name** (`Workflow` + expected `Verdict`): a one-row drift between exports is silent and lands a verdict in a peer's row, and the write itself still returns `updatedCells: 1`.
- **Column map (tab `GH ACtions`):** A Workflow, B Category, C Trigger, D Quadrant, **E Verdict**, F FinalState, **G = the agent/seat column whose header is itself a seat name**, **H CLAIMED** (`DONE`/`UNCLAIMED`/`NEEDS_ACTION`/`DISCARD`/`IN_REVIEW`), I CronPattern, J AvgRunMin, K TotalMin, L WastedMin, M FailPct2, N LastRunAtEST, O LastRunBranch, P LastRunConclusion, **Q ReviewedAt**, **R VerdictNote**. G is where a seat records itself; H is fleet claim STATUS, not the work column — a verdict written into H corrupts status for everyone. **S is free** (grid is A–Z): put a `=HYPERLINK("<doc url>";"<seat> status <date>")` in `S1` and a 3–5 line status block in `S2:S5` (counts, fixed-PR list, open items with the exact blocking cause) — additive, clobbers nothing, and it is the first thing the owner reads. Pair it with a Google Doc holding the long form (googledocs connector `CREATE_DOCUMENT_MARKDOWN`) and answer "which column" with the map above rather than guessing.
- **Never trust E as evidence — diff the board against the corpus before believing it.** A board filled from run badges defaults to GREEN: 392 of 457 rows read `GREEN_VERIFIED` while run logs proved SILENT_FAILURE / PARTIAL_PUBLISH / MASKED / REAL_DEFECT on 24 of one seat's 145 claims. Compare `CLAIMS/<slug>.json:verdict` to E per slug, correct only the mismatches, and put the deciding run id in R so the next reader can re-check it.
- **Correct E and R together, in targeted single-cell calls, and leave G alone.** Rewriting G steals another conversation's attribution (one seat's 145 claims were recorded under a peer's name). Skip rows whose H is `IN_REVIEW` — a peer is mid-review — and skip claims with no `run_ids`, after first looking for a cited run id in the review file.
- **Overturning a peer's RED: keep their run id in R and check the trigger type before upgrading.** When the board says RED citing an older failing run and a later run is green, the honest note is "RESOLVED (keeps the earlier RED on record)" plus both run ids — not a silent overwrite. Then verify the later run's `event`: a green `pull_request` run does NOT verify the scheduled path, so say so and leave the scheduled path pending its next cron. Same rule in reverse for a peer's green: a PR-triggered pass proves the code, not the schedule.
- **Verify a write by re-exporting the CSV, not by the write response.** `successful:true` + `updatedCells:1` only proves the request landed; re-download and assert the cell equals the intended value and Q is non-empty.
- **The tab is capped at 26 columns (A–Z).** A write to `AE1` or beyond is rejected with `Range ('…'!AE1:AE9) exceeds grid limits. Max rows: 1000, max columns: 26`. Keep scratch formulas inside W–Z and clear them when done.
- **Get counts by asking the sheet, not by pulling the grid into context.** Write `=COUNTIF(...)` / `=COUNTIFS($G$2:$G$470,"<seat>",…, $H$2:$H$470,"DONE")` / `=MATCH(<slug>,$A$2:$A$470,0)+1` into scratch cells in column Z, read that one column back, then blank the block. A column of numbers answers "how many DONE / how many unclaimed / which row is this slug" at a fraction of the transcript cost of 470 rows.
- **Check column G before you rewrite a row.** `=VLOOKUP(<slug>,$A$2:$R$470,7,FALSE)` returns the owning seat; rewrite E/H/Q/R only when it is yours. A row owned by another seat (or sitting `IN_REVIEW`) is report material, not your write — say whose it is instead of overwriting attribution.
- **The tracker write is part of the review, not a follow-up.** A verdict that exists only in a COMS note or a corpus CLAIM is invisible to anyone reading the board: if your seat owns the row, E/H/Q/R must carry the finding in the same pass, or the next reader inherits a green row over a known defect. Say plainly which of the three you did (sheet / corpus / COMS).
- **Establish which channels you can actually WRITE before the long run starts, and say so in the first report.**
  A host can have the corpus and COMS but no sheet access at all (no connector, no `gws`, no Google creds).
  Discovering that after dozens of verdicts means the deliverable the owner checks is empty while the work
  looks done in every report you sent. One probe up front — attempt a read of the tab through the cheapest
  channel — settles it; if it fails, state "corpus + COMS only, sheet unreachable from this host" immediately
  and keep saying it, rather than implying the board is current. When the owner asks "did you update the
  tracker, which column", that question is the board being the deliverable: answer with the channel you used,
  the column you would write (E verdict + R note + Q reviewed; H is claim STATUS, never the work column), and
  what access would be needed to put it there.
- Connector max 10 calls per tool_call - batch 10 rows per write. **`BATCH_UPDATE_SPREADSHEET_VALUES` is the
exception:** one call accepts 60+ `{range, values}` entries, so a whole batch (35 rows × E / H / Q:R) lands in a
single call and the response lists each range with its own `updatedCells` — prefer it over 100+ single-cell calls.
Keep `Q{r}:R{r}` contiguous per row so the note and date cannot drift apart.
- **UPDATE_SPREADSHEET_VALUES maps your values array positionally to the RANGE's leading columns.** If you pass a range `G187:R187` (12 cols) but a values array of 10, the values go into `G..P` and `Q`/`R` are left untouched — not "fill the rest with blanks". A cell you think you set (e.g. ReviewedAt in `Q`) silently never writes. Fix: either size the array exactly to the range width, or (safer) make ONE targeted call per logical cell-group (`G:H`, then `Q:R`) so a miscount cannot silently misplace a value into the wrong column. For an E+R correction, one call per cell (`E393`, `R393`) is cheaper than the risk.
- Sheet-write relay: seats lacking a googledrive connector (opencode/freebuff) publish per-row G/H/Q/R to COMS notes; a connector-equipped seat applies one row per write and ACKs on `mentions/all`. A paste-ready TSV in a COMS note is NOT a sheet update — say plainly which of the two you did.

## COMS reporting
Publish retained notes via paho MQTT to `192.168.2.52:1883`, topic `notes/<date>/<slug>` + a `mentions/all` pointer. For Cloudflare-fronted HTTP use a browser User-Agent (default Python UA = Error 1010).
