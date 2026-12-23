# Repo-wide Actions audit: dimensions and probes

Use when asked to "review every run and every workflow" in a repo. The trap is reporting the same
finding twice; the value is a new dimension each pass, each with a fresh measurement.

## Operating rules

1. **One new dimension per pass.** Re-check state (queue, hub/data freshness, newest failures) but
   only *report* something measured for the first time. Keep the dimension list below so you know
   what is already burned.
2. **Falsify your own causal claim before publishing it.** A plausible mechanism is not a finding.
   Cheap live test beats a tidy story: e.g. before blaming a stuck queue on capacity starvation,
   sample `status=in_progress` and `status=queued` several times — if slots free and the queued runs
   still do not start, capacity is refuted. When refuted, post the correction immediately (same
   thread, next comment), write a `refuted_by_measurement` block into the artifact, and state which
   numbers survive on their own merits. Do not delete the first comment; retract inside the record.
3. **State "what I am not claiming"** in every report. An inventory of 269 advisory steps is not 269
   defects; only the subset carrying thresholds is. Naming the non-claim stops the next reader (and
   the next pass) from amplifying it.
4. **Persist to an artifact JSON** (`docs/review_<date>/<repo>_actions_audit.json`, one
   `iteration_N` block per pass, plus separate inventory files when the payload is big), publish the
   same findings as an issue comment with links, then post the summary to COMS.
5. **Let the artifact compute the prose.** Write every count in the comment from the same variables
   that serialize the artifact, and compare them before posting — a hand-typed "57 of 58" against a
   generated `with_environment: 0` is a correction comment waiting to happen. When the generated
   number and the sentence disagree, the generated number wins and the conclusion usually gets
   *stronger*, so post the correction immediately rather than quietly reusing the right figure later.
   Corollary: when one member is cited as "the exception", assert it is actually a member of the set
   being counted — the protected deploy in one pass turned out not to be a writer at all, so
   "57 of 58" should have been "58 of 58".
6. **Compute elapsed time from timestamps, never from intuition.** A run that looks 45 minutes old at
   a glance measured 9 minutes once `now - started_at` was evaluated; check the job/step before
   calling anything hung.
7. **Pair every cumulative count with a last-N rate.** Lifetime failure totals conflate history with
   health: a workflow with 44 lifetime failures measured 40/40 green over its last 40 runs, and
   another with 24 failures of 40 was the only genuinely sick one. Rank by the recent rate and cite
   the cumulative number only as context, or the table points the next pass at fixed problems.
8. **Bound every window explicitly.** `status=failure` without a `created=` filter returns all-time
   failures (capped at 1,000 with `total_count` carrying the lifetime figure), so it reads like a
   recent window and is not one. Use `?status=failure&created=>=<iso8601>` and state the fetched
   span from the runs themselves, not from the filter you intended.
9. **Check that a threshold is reachable inside the window before reporting an empty bucket.** A
   count-based scan (`per_page=100`, N pages) is a *span*, not a period: 400 runs of a busy repo
   measured 1.66 h. An audit whose thresholds are 30/60/90 min therefore has a `90 min` bucket only
   for runs created in the first 9 minutes of its own window — 9% of it. `{"queued_stuck": []}` from
   such a scan is not evidence of a healthy queue, and an independent measurement found 13 of 100
   runs waiting ≥30 min in the same 21-hour range. When reviewing any audit artifact (yours or a
   peer seat's), print `span_minutes` next to `max_threshold` and refuse the empty result if
   `span < 3 × threshold`. Scan by `created_at` window instead of by run count.

10. **An inherited findings list is a hypothesis, not an input — re-verify each item against the code before
   restating it.** A review brief (or a predecessor's readme) that marks a finding "mandatory to flag" is
   describing what was true when it was written; by the time you inherit it the fix may have merged, and
   propagating it injects false P0s into every artifact downstream. Check the operator, not the description:
   an "opens a new issue on every failure" finding was already closed by a `listForRepo` + `createComment`
   dedup plus a close-on-success step, and a "push rebase race" finding was already closed by a
   `concurrency:` block — both still read as open in the brief. Report each item with its verified status —
   OPEN / ALREADY FIXED (cite the lines) / CLAIM NOT FOUND IN CODE — and record any *new* defect the
   verification surfaces (a deploy step that only `::warning::`s when the upload failed is one). The audit
   earns its credibility exactly where it contradicts the brief with evidence.

## Dimension list (extend as new ones are burned)

| # | dimension | probe |
|---|---|---|
| 1 | failure classification | `gh run list --json conclusion,name,createdAt`, group by workflow |
| 2 | `startup_failure` runs | `gh api .../runs` then `/runs/<id>/jobs` — empty job list = syntax/label validation |
| 3 | cancellations vs failures | conclusion histogram per workflow |
| 4 | disabled workflows | `gh api repos/X/actions/workflows` → `state` field |
| 5 | silently green (advisory steps) | pyyaml parse + `continue-on-error` inventory (below) |
| 6 | workflow-file static security | `permissions:`, unpinned actions, `pull_request_target`, script injection via `${{ }}` in `run:` |
| 7 | per-workflow reliability table | success/fail/cancel counts, last run, mean duration |
| 8 | artifact reproducibility | re-download a run artifact, recompute digest, compare to in-repo copy |
| 9 | gate wiring | does the gate actually block? both-ways unit test (a passing and a failing input); a header comment claiming a gate is not wiring — grep `needs:` / `workflow_run` / a consumer of the output first |
| 10 | job/queue layer | job counts, runner labels, queued ages, orphaned entries |
| 11 | capacity arithmetic | runs/hour × mean duration; see below |
| 12 | advisory-vs-gating inventory | thresholds silenced twice (below) |
| 13 | concurrency collision map | literal group names shared across workflows (below) |
| 14 | deployment surface / `environment:` gating | classify writers (FTP, MySQL, git push, Pages) and intersect with `environment:` and `permissions:` (below) |
| 15 | schedule health + disabled-vs-orphan taxonomy | cron → expected interval vs last-run age; `state` cross-checked against file existence (below) |
| 16 | red-run → root cause | failing step's log line + the fix commit's diff (below) |
| 17 | deploy proof (green ≠ published) | live URL byte size vs repo copy, remote path from the heredoc (below) |
| 18 | `workflow_run` upsteam resolution | every `on.workflow_run.workflows` name resolved against the live workflow list (below) |
| 19 | secret-name resolution | referenced `secrets.X` names vs the secrets API names, `||` fallback check (below) |
| 20 | cache-key correctness | `actions/cache` keys that never hit (per-run nonce, no input fingerprint) (below) |
| 21 | action pins / conditionals | `uses:` pin kinds, version spread, Dependabot presence; `if:` clauses that cannot be true (below) |
| 22 | auto-commit write pressure | push-workflow path partition (collisions), commits/hour, bot share, `[skip ci]` share (below) |
| 23 | fix-reached-main | is the fixing commit on `main`, or only on an open PR head? (below) |
| 24 | artifact freshness stamp | `generated_at` inside each generated JSON vs the date of the last commit that touched it (below) |
| 25 | cancellation taxonomy | job count per cancelled run, and `pending_deployment` on queued runs (below) |
| 26 | failure-notification capability | per workflow: any mail/slack/discord/webhook/issue-create step (below) |
| 27 | CI lag: commits per run duration | commits/hour ÷ (60 / run minutes); >1 means the gate samples, not gates (below) |
| 28 | deselected/quarantined tests | pytest `N deselected` vs the quarantine file's line count; does the compensating "visibility" job execute anything? (below) |
| 29 | coverage of the gating code | the run's own coverage table, filtered to the modules that decide status (below) |
| 30 | queue latency vs verdict | `run_started_at − created_at` per run, cross-tabbed against `conclusion` (below) |
| 31 | diagnostic adequacy of failed steps | `gh run view --log-failed`: does the log name a reason or only the exit code? (below) |
| 32 | artifact volume and retention | `/actions/artifacts` size bucketed by retention days; upload traffic ≠ storage (below) |
| 33 | threshold reachability of a peer's audit | span of the runs it scanned vs the thresholds it applies (rule 9) |
| 34 | branch attribution of every verdict | per-workflow `runs?branch=main&per_page=1` census + YAML drift (see the probe below) |
| 35 | workflow-YAML vs checked-out-script skew | for `pull_request` events the YAML comes from the **base** branch and the files from the **head** — compare the invoked CLI against each PR head's copy of the script (below) |
| 36 | scheduled workflow that has never run | registration timestamp vs the cron's next boundary — 0 runs before the first due tick is expected (below) |
| 37 | annotation taxonomy | normalise every `##[warning]`/`##[error]` line in the retained logs and group by shape — N occurrences are usually ONE root cause (below) |
| 38 | checks that consume what they check | any preflight/gate calling a quota-costing endpoint to test quota or auth (below) |
| 39 | all-masked workflows | every compute step `\|\| echo`/`\|\| true` — the run cannot fail, so its failure rate is meaningless (below) |

## Parse workflows correctly before measuring anything

Three parsing traps produce wrong counts, and each one cost a published-then-retracted claim:

1. **PyYAML turns the `on:` key into boolean `True`.** `doc.get('on')` returns `None` for exactly the
   workflows you are auditing, so every trigger test silently reports "no triggers". Always
   `doc.get('on') or doc.get(True) or {}`.
2. **A `continue` inside one classification branch skips the later ones.** A SHA-pinned branch that
   `continue`d before the third-party test reported "0 third-party actions" on a repo with seven.
   Collect attributes first, classify after, or assert the sum of categories equals the total.
3. **Validate the detector's premise, not just its output.** Every "dead X" claim needs the operator
   re-read: `event_name != 'push'` is trivially *true* on schedule-only workflows (redundant clause,
   not a dead branch); `a == 'x' || a == 'y'` with one live disjunct is not dead; a `paths:` entry
   starting with `!` is a negation, not a missing directory. Before reporting N finding, re-print the
   flagged source lines and ask what would have to be true for the claim to hold.

4. **Comment text is not config.** A regex over raw YAML matches the phrase inside a `#` comment: a
   quoted log excerpt naming `Deploy to all 3 FTP sites in parallel` was picked up as the step itself,
   and a backticked `queue: max` inside a comment read as a real key — each producing a confident
   wrong reading (one hid the true `if:` value, the other invented a config that was not there).
   Skip any line whose first non-space char is `#`, or parse with PyYAML and read the mapping.

Sanity check that catches most of the above: count the population you claim to have scanned and
compare with the table you are about to publish (393 files parsed ↔ 404 `if:` expressions ↔ 826
`uses:` invocations). If a subtotal is zero in a large estate, suspect the parser first.

## Probe: orphaned queue entries

```bash
gh api "repos/$R/actions/runs?status=queued&per_page=20"
gh api "repos/$R/actions/runs?status=in_progress&per_page=50"
```

Sample both repeatedly and print id + age. A run that stays queued while `in_progress` is below the
concurrency ceiling and while **newer runs of the same workflow complete** is wedged, not waiting:
recommend cancellation (`gh run cancel <id>`) plus a scheduled sweep that cancels runs pending > N
minutes. Do not confuse this with capacity starvation — that shows queued runs draining as slots
free. Eliminate causes explicitly: per-workflow `concurrency` group holders, runner labels
(`gh api .../runs/<id>/jobs` → `labels`), and account-wide starvation (are *any* jobs starting?).

## Probe: capacity arithmetic

```python
rate_per_h = len(runs) / span_hours            # from a 100-run sample
job_minutes_per_day = rate_per_h * 24 * mean_duration_min
```

A public repo has **unmetered minutes**: cost is never the constraint, concurrency slots are
(~20 concurrent jobs on the free plan). Quote the share of capacity a long job consumes
(`timeout-minutes` × runs/day ÷ total job-hours/day) instead of dollars — a persistent bot on a
355-minute timeout every 6 hours holds its slot 98.6% of wall clock and can be ~14% of total
capacity while costing nothing visible in billing.

## Probe: advisory-vs-gating inventory (thresholds that cannot fail)

Parse with pyyaml (never regex over YAML), then intersect three signals:

```python
for path, txt in workflow_texts.items():
    doc = yaml.safe_load(txt) or {}
    for job in (doc.get('jobs') or {}).values():
        for st in (job.get('steps') or []):
            if str(st.get('continue-on-error')).lower() == 'true':
                record(st.get('name'), str(st.get('run') or '')[:160])

inline_silenced   = re.search(r"\|\|\s*(true|echo)", run)          # second silencing
threshold_bearing = re.search(r"--(pf|wr|mdd|n|t|dsr|pbo)[-a-z]*\s+[0-9.]+", run)
```

The finding is the **intersection** (silenced twice *and* naming a numeric threshold) — those
gates can never fail. The rest of `continue-on-error` usage is usually legitimate (data refresh,
notifications, optional pip installs); say so explicitly rather than reporting the raw count.

## Probe: concurrency collision map

Parse `concurrency.group`. A group **expression** (`${{ github.workflow }}-${{ github.ref }}`)
is per-workflow and therefore safe. Only **literal** names (no `${{`) shared by ≥2 workflows can
collide. For each shared literal, list members with their `cancel-in-progress` flag:

- **Asymmetry is the bug**: one member `true`, another `false` means the aggressive workflow kills
the passive one's runs, never the reverse. For deploy workflows, either both queue or both stay
isolated.
- Members with the **same `name:`** running the same module minutes apart are duplicate workflows;
  collapse or rename them.
- `cancel-in-progress: false` across a group is correct for anything DB-writing (one refresh at a
time) — report it as correct, and only flag members that are dormant duplicates (last run weeks ago,
ending in failure/cancellation, superseded by a `-v3` sibling).

## Probe: deployment surface and `environment:` gating

Classify every workflow by what it can *write*, then intersect with protection:

```python
kinds = {
  'ftp_live_site': r"(ftplib|FTP_HOST|FTP_USER|lftp|\.htaccess)",
  'mysql':         r"(pymysql|mysql\.connector|INSERT INTO|REPLACE INTO)",
  'git_push':      r"(git push|contents:\s*write)",
  'pages_deploy':  r"(actions/deploy-pages|gh-pages|peaceiris/actions-gh-pages)",
}
# protection fields, parsed with pyyaml
has_env   = bool(doc.get('environment')) or any(j.get('environment') for j in jobs.values())
has_perms = bool(doc.get('permissions'))
```

Report in this order, because the clean results constrain the finding:

- **State the clean results first**: `pull_request_target` count (zero = no pwn-request class) and
  `permissions: write-all` count. They are genuinely good news and they shrink the threat model.
- **Then the gap**: N workflows write to live infrastructure, of which **how many** declare
  `environment:`. In a large estate the answer is often zero or one, and the one is usually a Pages
  deploy that never matched the writer classifier at all.
- **Threat model honestly**: with owner-only `push`/`schedule`/`dispatch` triggers and no
  `pull_request_target`, no outside party can cause a deploy. The exposure is defence in depth — one
  bad commit reaches production with no second gate and no approval record. Do not write this up as
  an open door.
- Largest secret surfaces: count distinct `secrets.X` names per workflow; a 30-secret job with no
  environment scope is the concrete target for splitting.
- Recommendation that stays practical: `environment:` on all publishers (scopes secrets, records
  deployments, allows a branch restriction even with no reviewers), reviewers only on the top 3–5.

## Probe: schedule health and the disabled-vs-orphan taxonomy

```python
# expected interval from a 5-field cron (handle */N min, */N hour, fixed hour=daily, dow=weekly)
# then: age_h = (now - last_run.created_at) / 3600;  stale if age_h*60 > 2.5*interval_min
```

Bucket last-run ages (`<1h, 1–24h, 1–7d, 7–30d, >30d, never`) — in a busy repo the finding is
usually that schedules are **healthy** and something else is wrong, so lead with the healthy table.

Then the real dimension: `state != active`. Two states hide behind the same API string:

```bash
gh api repos/$R/contents/<workflow path>?ref=main   # rc != 0 (404) = file deleted, record orphaned
```

- **`disabled_manually` + file present** = switched off on purpose. Still report it: the YAML keeps
  declaring crons and `secrets.*` names, which misleads anyone auditing the repo, and a whole
  vertical switched off at once (five `sports-*` workflows) is an unwritten product decision.
- **`disabled_manually` + 404** = orphaned record; the file was deleted and the Actions list still
  shows it. Check its run history: a security-scanner workflow whose only run ever ended in
  `failure`, followed by deletion, is a control that disappeared after its first red build — call
  that out explicitly rather than counting it as "disabled".

Never report the disabled count without this cross-check; the two states have opposite call-to-action.

## Duplicate workflow detection

Group all workflows by `name:`; identical names with different `cron` and overlapping write paths are
production duplicates that serialize against each other and are indistinguishable in the Actions UI.

## Probe: from a red run to the root cause (log line, then the fix diff)

Job-level status tells you *that* it failed; only the step log says *which case*, and the fix diff
tells you *what class of defect* it was. Do both before characterising a failure.

```bash
gh api repos/$R/actions/runs/<run_id>/jobs \
  | jq -r '.jobs[] | select(.conclusion=="failure") | .id, .name'
gh api repos/$R/actions/jobs/<job_id>/logs > /tmp/job.log
```

Grep the log for the **case list**, not for `Error`: hand-written gate scripts print
`<case name>   PASS/FAIL` and exit 1 with no traceback, so `AssertionError` / `FAILED` / `E   `
searches return nothing. The single `FAIL` line among the `PASS` lines names the broken contract.
Then read the commit that turned it green:

```bash
gh api repos/$R/commits/<sha> \
  | jq -r '.commit.message, (.files[] | "\(.status) +\(.additions) -\(.deletions) \(.filename)")'
```

If the fix touches **only the test file**, production code was never broken — do not call the gate
fail-open. Recurring real cause: a sentinel argument that does not mean what the test author assumed
(`apply(artifact=None)` means "load the default artifact", and the default is committed, so a case
named "no artifact" was silently exercising the real one). Report "gate was never fail-open" as its
own conclusion, because it is materially different from "the gate failed open".

## Probe: deploy proof — a green deploy step is not a published file

lftp/FTP deploy steps print **no** transfer output. Grepping `Transferring file`, `bytes transferred`,
`creating directory` returns 0 across every lftp deploy workflow even when the upload succeeded, so the
log can neither confirm nor deny what was sent. Prove it from the outside:

```bash
# 1. what remote path does it really write? (read the heredoc, do not guess from the workflow name)
gh api repos/$R/contents/.github/workflows/<file>?ref=main   # cd $REMOTE_BASE/<path>; put <file>
# 2. fetch that exact path and compare bytes to the repo copy
curl -sL "https://<host>/<path>" -o /tmp/live && stat -c%s /tmp/live
gh api repos/$R/contents/<file>?ref=main --jq .size
```

Rules that each cost a false alarm when skipped:

- **Derive the path from the heredoc.** `/competition/` 404s while the step writes `/STOCKS/competition/`;
  the 404 looks like "green deploy published nothing" and is only a wrong URL.
- **Compare byte sizes, not HTTP status.** 200 proves a file exists, not that it is current; a live copy a
  constant delta smaller than the repo copy is a stale publication.
- **Measure as binary.** `curl -o file` then `os.path.getsize`; never measure a body after decoding it
  as text. Decoding cp1252 and re-encoding to UTF-8 changes byte counts and manufactures stale-file
  findings — in one pass three "stale" files became two exact matches plus one real difference.
- **Check for a legacy duplicate path before blaming the deploy.** The same filename can be served from
  two URLs: the heredoc may write `.../audit/index.html` while an older deploy's `.../audit_dashboard/`
  copy lingers, a day stale. Verify the heredoc target, then report the orphaned path (301 or delete) —
  do not report it as a failed upload.
- **Quote the job's own credential probe** if it prints one (`ftp host source: set; user: set; pass: set`).
  One line settles "did it skip for missing secrets" and kills the false-positive class below.
- **"Skipping deploy" in a log is usually the echoed script**, not an emitted warning — see the
  log-access skill's discriminators (`##[warning]` count, probe output) before reporting a skipped deploy.
- Recommendation that is worth making: have the step print a per-file manifest with byte counts, and add a
  post-upload fetch-and-compare — the step already holds both sides.

## Probe: `workflow_run` upstream resolution (dead triggers)

```python
# names must match the upstream workflow's `name:` field exactly - a rename silently kills the trigger
for target in (on['workflow_run'].get('workflows') or []):
    assert target in live_workflow_names, target
```

A referenced name that does not exist is a **dead trigger**: `Fast Trading ... Master Scheduler` had no
workflow at all; `Forward Test Daily` had been renamed to `Forward Test - Strategy Validation`. Confirm
the impact from the consumer's event mix — if `gh run list --workflow <consumer> --json event` is
100% `workflow_run`, that list *is* the only live trigger path, so 2 dead names out of 8 means a
quarter of the declared upstream events can never fire. Recommend a lint step that resolves every
name against the live list; this defect class survives indefinitely because nothing errors.

## Probe: secret-name resolution (silent empty strings)

An **undefined** `secrets.X` resolves to the empty string: no warning, no failure, green job running
unauthenticated. That makes name resolution a first-class audit dimension.

```bash
gh api repos/$R/actions/secrets --jq '.secrets[].name'        # names only; never request values
gh api repos/$R/environments                                   # then .../environments/<n>/secrets
gh api orgs/$OWNER/actions/secrets                             # 404 on a personal account
```

Then match every `secrets.([A-Za-z_][A-Za-z0-9_]*)` reference across the workflow texts and split by
whether the **same line** carries a `||` fallback:

- **bare** (`${{ secrets.X }}`, no fallback) = silently empty. This is the finding.
- **guarded** (`${{ secrets.X || 'default' }}`) = harmless, but note that the fallback hardcodes the
  value in the workflow, so the secret reference is decorative — worth its own sentence.

Exclude builtins (`GITHUB_TOKEN`) before counting. Report name drift separately: a typo used as a
real credential (`GOOGLE_SERCRET_CLOUD` feeding `GOOGLE_CLIENT_SECRET`), one provider referenced under
three spellings, or two spellings of the same service with neither defined (so no spelling works).
Recommend a lint that fails when a name is neither defined nor a builtin nor fallback-guarded.
Audit boundary to state: names only — this cannot tell whether a defined secret holds a working value.

## Probe: cache keys that can never hit

```python
key = step['with']['key']
has_hash = 'hashFiles(' in key          # fingerprints the inputs => correct
run_id   = 'github.run_id' in key       # unique per run => exact key never matches
```

Test the two **independently**. A key can call `hashFiles(...)` and still append `${{ github.run_id }}`;
asking only "does it contain hashFiles" passes it, and the key still never matches exactly. When a
generated count differs from an earlier pass by one, that appended-nonce case is the usual reason.

A `${{ github.run_id }}` key with a prefix `restore-keys` still *works* — the restore falls back to
the newest entry by prefix — but it never gets an exact hit, writes a new cache entry **every run**
(quota churn, evicted by age not relevance), and carries no input fingerprint, so a restored cache
cannot be shown to match the code about to use it. That last point is what to report when the cache
pairs "previous" state with the current run. Fix: `hashFiles(...)` of the consumed inputs, or
`github.sha` when the payload is commit-specific.

## Probe: action pins, conditionals, and refresh automation

- Classify every `uses:` ref: 40-hex SHA (strongest), version tag, branch (`@main` — mutable), local.
  Report third-party action pins separately from GitHub-owned ones; SHA-pinned third-party is the good
  outcome and should be stated as such.
- **Version spread** is the useful metric, not the count: every action at exactly one ref across the
  estate means no divergent caches from mixed majors.
- Check `.github/dependabot.yml` presence — with hundreds of `uses:` invocations and no Dependabot, the
  pins have no refresh path, which is the actual gap when the pins themselves are fine.
- Deprecation warnings (`Node.js 20 is deprecated ... upload-artifact@v4`) must be attributed: if no
  repo workflow uses that action at that major, the warning comes from GitHub's own managed
  `pages-build-deployment` workflow and is **not** actionable. Say so, or the next pass chases it.
- `if:` audit: 404 expressions across 393 workflows yielded zero real dead gates. Expect false
  positives from `!=` and `||` (see the parse section) and report "0 of N" when that is the finding —
  a clean result stated as clean is worth the paragraph.

## Probe: did the fix actually reach the default branch?

A red-then-green sequence on one head does not mean the repo recovered. Confirm membership in `main`
before writing "closed":

```bash
gh api "repos/$R/commits?path=tests/test_x.py&per_page=8"   # history of that file ON MAIN
gh api "repos/$R/compare/main...<sha>"                      # status / ahead_by / behind_by
gh pr view <n> --json state,mergedAt,mergeStateStatus       # open + green + unmerged is the trap
```

If the file's only commit on `main` is the *pre-fix* one, the fix never landed: it sits on an open PR
(`status: diverged`, ahead 2 / behind 75 is normal in a fast auto-commit repo) and every push to `main`
keeps failing the same case. Recovery = merge, then a confirmed green run **on `main`** — never a green
run on the PR head. This is a correction worth posting in-thread immediately, because the earlier
"thread closed" claim reads as resolved to everyone who saw it.

**Measure the streak from push runs only.** `gh run list --workflow <wf> --json event,conclusion,createdAt`
then keep `event == 'push'`: the newest success in that filtered list is the last green *main* build, every
`failure` above it is a red push, and `now - last_green` is the red duration. Unfiltered, PR-head successes
interleave and the streak reads as recovered when main has been red for hours. Pair the streak with the
timestamp of the commit that started it — matching the first red push to the commit that introduced the
breaking artifact is what turns "CI is red" into a causal statement. Cost it too: failing pushes × matrix
jobs × job duration gives the job-minutes being spent on an already-fixed defect, which is the number that
motivates merging. A long-running red *job* is not a hung job: CI suites here take ~9 min, so check
`now - started_at` per job before reporting a hang (see the elapsed-time rule above).

## Probe: auto-commit write pressure (and the collision question)

"The auto-commit workflows clobber each other's paths" is worth testing once and is usually **false**:

```python
for m in re.finditer(r"git add ([^\n;&|]+)", text):     # then keep only literal path shapes
    ...                                                  # drop $vars, redirects, '-A'/'.', escapes
```

- Naive tokenising scrapes shell syntax (`$f`, `$STATE`, `2>/dev/null`, a lone `\`) and reported five
  "collisions" that were all variables. Filter to `name/sub/...` shapes before counting anything.
- A clean result is publishable: N push workflows, M literal paths, **0** shared. Report `git add -A`
  separately — whole-tree add is the only genuine cross-contamination risk, and it is usually one
  dispatch-only workflow.
- The useful number is **write pressure**: commits/hour over a fixed window, bot share, and the share
  carrying `[skip ci]`. That marker is load-bearing: it firewalls ~94% of commits from CI in a ~99
  commits/hour repo, so removing it multiplies eligible CI load ~15x against the concurrency ceiling.
  The commits *without* it are the only ones that can re-trigger a red `main`.

## Turning burned dimensions into a gate (do this after ~5 passes)

Prose reports stop compounding; a script does not. Once a dimension is understood, fold it into one
checker rather than writing a sixth comment about it.

Shape that works:

```python
def check(texts, facts):                      # one block per dimension, each appending findings
    findings = {'H1_undefined_secret': [], 'H2_dead_workflow_run': [], ...}
    ...
    return findings

main():  # exit 0 clean / 1 findings / 2 setup error; --snapshot FILE for offline determinism;
         # --repo OWNER/REPO to fetch live; --json for the artifact
```

- Keep a `--snapshot {path: text}` mode. Offline runs make the check deterministic and testable, and
  they are how you reconcile against earlier passes without depending on a moving repo.
- **Write the checker against the REST API over `urllib` (token from `GH_TOKEN`), not by shelling out
  to `gh`.** A helper spawned from a nested interpreter can be refused outright by the host's process
  sandbox, and the same REST-only shape then also runs unchanged in CI and on hosts with no `gh` on
  PATH. Public-repo reads do not even need a token (~60/hour anonymous), which is what keeps a
  registration/runs check usable while the shared PAT quota is exhausted.
- Prefer writing the checker as a file under the review artifact directory and running it, then quoting
  its JSON and exit code — `rc 0 = clean / 1 = findings / 2 = setup error` is what makes it gate-usable
  and lets the next pass re-run it instead of re-deriving the measurement.
- Add the class first, then **run it and reconcile against every count you already published.** A
  disagreement is never noise: it is either a bug in the gate or an earlier error of yours. Both are
  worth fixing before anything is published, and the gate usually wins (an earlier "3 cache keys" was
  really 4 because the key appended `run_id` *after* a `hashFiles` call).
- Expect your own gate to ship false positives too. Running it caught 11 glob entries (`*.py`) misread
  as concrete paths, and a pairs-vs-names discrepancy that looked like a contradiction until both
  counts were emitted separately. Fix the check, then re-run; never publish the first output.
- Emit both an aggregate (pairs) and the distinct-name count when one entity appears in many places,
  so later passes can reconcile instead of appearing to disagree.
- Do not push it into the audited repo. Land it beside the audit artifacts and let a card carry the
  wiring step (baseline the noisy class, gate the mechanical ones), so the check can go green on day
  one instead of being disabled on day two.

## Probe: zero-job runs — "could not parse" vs "all jobs skipped"

A run can conclude `failure` having executed nothing, so read `jobs.total_count` before interpreting
it, and read the run's `name` field before anything else:

| signature | meaning | confirm with |
|---|---|---|
| `name` is the workflow **file path** (`.github/workflows/x.yml`) rather than the declared `name:`, `total_count == 0` | GitHub could not parse the workflow at that SHA | parse the file at that ref: `git show <sha>:.github/workflows/x.yml` then count `jobs` |
| `name` is normal, jobs exist, none ran | every job skipped by an `if:` guard | job-level `if:` / `github.ref` conditions |
| file absent at that ref | workflow added/removed mid-history, or invalid `on:` | `git ls-tree <sha> .github/workflows/` |

**Cluster before adjudicating.** Group failing zero-job runs by `(head_sha, head_branch)`. One bad
push produces one run per triggered workflow — dozens of "failures" that are ONE incident, not N
defects. Same `created_at` minute + same sha + all `total_count == 0` is the tell; re-adjudicating
those rows one at a time wastes a review cycle each and buries the cause.

**Conflict markers reach the default branch through the gate gap.** A conflict-marker gate usually
runs on `pull_request`; a direct push to a feature branch never passes it, so markers survive and
every triggered workflow becomes a zero-job failure while the workflow's own logic is fine. Check the
branch's files for `<<<<<<<` / `=======` / `>>>>>>>` before hunting logic bugs. Resolving on `main`
does not repair the branch head: any later push to it, or a PR opened from it, re-breaks the same set.
Deleting or repairing it is an owner decision — record the residual risk instead of quietly fixing it.

**Before concluding your own fix failed, prove it shipped.** A red run that still shows the old error
may simply predate the merge:

```bash
gh api repos/$R/actions/runs/$ID --jq .head_sha
curl -s https://raw.githubusercontent.com/$R/$SHA/path/to/file.py | grep -F '<the fixed expression>'
```

- Present **and** the error persists → a *different* instance of the same bug class, not a broken
deploy. Sweep every other way the same value is consumed before re-diagnosing.
- Absent → the run predates the merge. Compare merge time with `created_at`, but remember `created_at`
is queue time: under a `concurrency` group a run can start tens of minutes later, so "created before
the merge" does not guarantee "ran old code".
- When the failing module swallows exceptions per unit (logs `N/M modules OK`, exits 0), a green run
is compatible with a crashed module: keep the verdict `SILENT_FAILURE` until a post-merge run shows
the module succeeding **and** you know the swallow is still in place.

## Probe: queued vs cancelled — two different objects

```bash
gh api repos/$R/actions/runs/<id> --jq '{status,created_at,pending_deployment}'   # queued runs
gh api repos/$R/actions/runs/<id>/jobs --jq '.jobs|length'                        # cancelled runs
```

- A run queued for hours with `pending_deployment: false` is **not** awaiting an environment or an
  approval. Nothing will ever start it: it is an abandoned queue entry, safe to cancel. Reading that
  one field is what converts "probably stuck" into "definitively abandoned", and it closes the
  ambiguity a queue-age probe alone leaves open.
- `cancelled` hides two different outcomes. A **mid-run** cancellation (jobs present, several steps
  green) is usually `cancel-in-progress` doing its job on a superseded PR run — check the workflow's
  expression, which is often PR-only. A **zero-job** cancellation never acquired a runner and is
  queue churn, not failed work. Count jobs before concluding anything.
- Before blaming repo automation, grep the workflows for cancel APIs — the hits are usually
  *comments* describing someone else's cancellation. Also confirm the cancelled commit is still an
  ancestor of the default branch (`gh api repos/$R/compare/main...<sha>` → `status: behind`), which
  rules out force-push as the cause.
- Reporting rule: a zero-job cancellation is **neither green nor red** and must be excluded from both
  the numerator and denominator of any reliability percentage. Saying that explicitly keeps earlier
  percentages standing instead of looking contradicted by the new finding.

## Probe: `generated_at` is not a freshness signal

A generated artifact can change without its stamp moving, because the stamp is written by the
*generator* while the file can also be hand-edited by a later commit that never runs it.

```bash
# stamp from a huge JSON without downloading it:
curl -sL -r 0-3000 "https://raw.githubusercontent.com/$R/main/<path>" | grep -o '"generated_at"[^,]*'
# last write:
gh api "repos/$R/commits?path=<path>&per_page=1" --jq '.[0].commit.committer.date'
```

- Compare the two. Minutes of gap is normal (generate → commit); **hours** means the file holds
  content the stamp does not describe. In one estate 3 of 6 stamped artifacts were off by 40 min to
  5.5 h, and the artifact the promotion gate trusted had no stamp at all.
- The healthy cases are exactly the ones written by their generator immediately before commit — so
  "the stamp is usually right" is not a defence for the rest.
- Consequence to state: any page or dashboard printing `generated_at` as "last refreshed" can be
  hours wrong, including the audit surface that quotes it.
- Fix: a CI check that fails when `(last commit time − generated_at) > N minutes`, or a generator-
  written hash of the payload-minus-stamp verified in CI. Separately: give unstamped gate artifacts a
  timestamp, since a gate input with no provenance time cannot be ordered against its own regen.

## Probe: failure-notification capability

Before ranking workflows by failure count, ask whether any of them can *tell someone* they failed:

```python
NOTIFY = ("send-mail","action-send-mail","slack","discord","webhook",
          "create-issue","issues: write","telegram","teams")
notify = sorted(k for k in NOTIFY if k in text.lower())
```

- Report the pair, not the count: **N workflows, of which M have no notification path.** In a large
  estate most of the loudest failures have none, so the failure record is one nobody reads.
- A scheduled workflow with no notification path that starts failing every run is invisible
  indefinitely — the only remaining detector is a human polling. Say that plainly; it converts a
  metric into a risk statement.
- Recommendation that holds up: one reusable failure job (`if: failure()`) invoked by the
  un-notified workflows, and alerting on **streaks** for scheduled jobs (two misses on an hourly job
  is noise, six is a dead job) rather than on individual failures.

## Probe: CI lag (commits per run duration)

```bash
# commit rate on the default branch, bounded window
gh api "repos/$R/commits?sha=main&since=<iso>&per_page=100" --jq 'length'   # page until short
```

```python
commits_per_h = n_commits / span_hours
lag = commits_per_h / (60 / run_minutes)      # commits landing per completed run
```

- **`lag > 1` means the repo writes faster than CI reads.** The run finishes having gated a tree that
  is already `lag` commits stale, and queued runs are superseded before they start (which is what the
  zero-job cancellations in dimension 25 are). Report the arithmetic, not "many commits":
  `128 commits/h ÷ 7.2 runs/h ≈ 18 commits per run`, against a declared `cancel-in-progress` that a
  workflow comment claims protects main runs.
- **Attribute the writes.** Bot share (usually the majority), plus the number of workflows with
  `git push`/auto-commit and how many are scheduled. Each commit then fans out to every push-triggered
  workflow: count distinct commits in the push-run stream and divide to get the fan-out factor
  (measured 4–7 workflows per commit). That product explains a run rate that otherwise looks impossible.
- **Repeated identical SHAs in a run list are fan-out, not duplicate runs.** Group push runs by
  `(head_sha, workflow name)` before claiming duplication; one push firing seven different workflows is
  correct behaviour.
- **Hour-of-day clustering is not a broken cron slot until you print the per-run timestamps.** One
  commit burst reproduces the same hour histogram as a dead schedule (measured: 16 of 24 failures in
  UTC hour 12, all of them `push` events inside a 68-minute window; the scheduled runs were 9 of the
  last 10 green).
- **A workflow's current YAML does not explain its historical runs.** `event: push` runs under a file
  that now declares only `schedule`/`dispatch` mean the trigger existed then and was removed since —
  so cumulative failures can belong to a trigger that no longer exists. Check `on:` before attributing
  a count to a live trigger.

## Probe: deselected and quarantined tests (and the visibility job that runs nothing)

A green suite can be green over tests that never execute. Two counts to reconcile first:

```bash
gh run view <id> --log > run.log
grep -n "collected .* items" run.log        # "collected 9545 items / 87 deselected / 9458 selected"
grep -in "quarantined .* tests" run.log     # the workflow's own echo, e.g. "Quarantined 73 known-drift tests"
```

A gap between the echoed file size and pytest's `deselected` count (73 vs 87) is normal and worth one
sentence — parametrised ids expand — but it must not be reported as the finding.

**The finding is usually the compensating control.** Quarantine is defensible only if something still
runs the excluded tests. Check the step that claims to:

```bash
grep -c "::notice::known-drift test skipped" run.log   # how many were declared uncollectable
grep -c "::notice::no quarantined test is collectable" run.log
awk '/Known-drift tests/,/##\[endgroup\]/' run.log | grep -cE "[0-9]+ passed|[0-9]+ failed"
```

Zero pass/fail lines plus a "no … collectable" notice means the job executed **nothing** and exited 0 —
the compensation is a notice, and a notice is not a verdict. Usual cause: the excluded suites
module-level `pytest.skip` when a gitignored payload file is absent, so pytest reports
`ERROR: found no collectors` for node-id selection; the workflow was then patched to *drop*
uncollectable ids instead of dying, which fixes the crash and leaves nothing to run.

- Raise the empty-selection branch from `::notice` to `::warning`, and print the **executed count** in
the job summary so "0 executed" is visible rather than buried in dozens of skip notices.
- Materialise the missing payload (committed minimal fixture or a generator step) so the suites collect.
- Publish the quarantine list in-repo with an owner and a removal date per entry; an inline heredoc with
  no owner is how the list outlives the reason for it.

## Probe: coverage of the code that decides the verdict

A suite can be 9,000 tests and still leave the gate itself unexecuted. The coverage table is in the same
log — read it for the modules that assign the statuses you are auditing:

```bash
grep -E "(gate|promot|pbo|quality_gates|validat).*\.py +[0-9]+ +[0-9]+ +[0-9]+%" run.log | sort -t'%' -k2
```

What the shape looks like when the gate is decorative: the module that applies the rule sits at ~13%
with the decision lines inside the missed ranges, the module that *builds* its input artifact is at 0%,
and sibling modules in the same gate family are at 0%. Acceptance tests that run as a **standalone
script** (`python tests/test_x.py`, printing its own PASS lines) rather than under pytest contribute
nothing to coverage — say that, because "we have a test for it" reads as covered.

- State the number next to any gate claim: a 13%-covered gate is a gate whose failure modes are untested.
- If the prompt/importer for the gate runs outside the gating suite, that is the wiring gap to report,
  not the raw percentage.
- Recommendation that lands: raise coverage on the decision function, and add a both-ways test (a
  passing and a blocking input) whose assertions fail if the gate is bypassed — see
  `trading-strategy-audit` → `references/gate-layering-and-pbo.md` §5 for the bypass class itself.

## Probe: queue latency predicts the verdict

Queue wait is not just a comfort metric — cross-tab it against the outcome and it separates cleanly:

```python
q  = (run_started_at - created_at).total_seconds() / 60      # wait
ok = run["conclusion"] == "success"
# bucket by q and print n + failure share per bucket
```

Measured over 100 main-branch runs: `<1 min` → 72 runs, **19% failed**; `1–15 min`, `15–30 min`,
`≥30 min` → 28 runs, **100% failed**. Median queue 0.0 min, p90 33 min, max 63.8 min — and the
longest waiter then ran only 7.4 min.

- Report it as an association with the mechanism stated, not as causation: a run that waits starts
  later on a tree the repo has already moved past, and waits happen during the bursts that also
  produce bad commits. The usable claim is "queue time is a better predictor of the verdict than
  anything in the run".
- Use `run_started_at`, not `updated_at − created_at`: the latter adds execution time to the wait and
  makes a fast run with a long queue look like a slow run.
- Runs with `run_started_at` null never started — exclude them and count them separately (they are the
  zero-job cancellations of dimension 25, not slow runs).

## Probe: does a failed step actually say why?

A failure is only actionable if the failed-step log names a reason. Sample one newest failing run per
workflow (exclude the loudest one, or the sample is all it) and pull only the failed steps:

```bash
gh run view <id> --log-failed        # failed steps only; far smaller than --log
```

Classify each log: any line that is not `##[error]Process completed with exit code N` counts as a
reason. Measured across 10 distinct workflows: **5 of 10 had no diagnostic at all**, and the shapes
were —

- 36 KB of output and still only the exit-code line (the diagnosis is in there, unmarked);
- a 37-byte failed-step log (the run failed and left no evidence — treat that as a defect in itself);
- a 2.36 MB log whose first error lines are non-fatal warnings, with the real failure buried;
- two push races (`error: failed to push some refs`), one of which burned a 600 s retry budget before
  aborting — the direct cost of high write pressure, so cross-link dimension 22 when you report it.

Report the pair "N sampled, M say nothing", because it compounds the notification gap (dimension 26):
unannounced and unexplained are two failures of the same signal chain. Recommendation that lands: one
`::error::<reason>` line per failing step, and a fetch-rebase-retry helper instead of a retry budget.

## Probe: artifact volume — upload traffic is not storage

```bash
gh api "repos/$R/actions/artifacts?per_page=100&page=1" \
  | jq -r '.artifacts[] | [.name, .size_in_bytes, .created_at, .expires_at] | @tsv'
```

Bucket the newest N by `(expires_at − created_at).days` — `0` means transient, `~30` / `~90` are the
configured retentions — and compute MB/day per bucket from the span of the sample. Measured: 100
artifacts in 2.90 h (≈828/day), transient bucket 2.6 GB/day retained **zero** days, durable bucket
≈349 MB/day → ~31 GB steady state at 90-day retention.

- The site-deploy artifact dominates bytes and usually has 0-day retention: it is a deploy *transport*,
  not a record. Say so; it is the single cheapest fix (`retention-days: 1`, or skip the artifact and
  deploy from the same job).
- Count workflows that upload vs workflows that set `retention-days`. The defaulting minority is
  invisible until you notice most artifacts carried 89 days.
- Public repos make this free, so frame it as noise/quota-churn and deploy hygiene, never as cost.

## Probe: branch attribution — a stored "latest conclusion" is not main's health

Any run store without a branch column (a tracker DB, a `gh run list` scrape, a hand-kept table) mixes
PR-head runs with `main` runs, and "latest" then selects whichever branch pushed most recently. In one
audit that inflated the red estate by a third: five workflows called red were green on main, and the
loudest red CI run belonged to a Dependabot branch. Never publish a per-workflow verdict without the
branch.

Census the whole estate cheaply — one call per workflow, 6 concurrent workers measured 434 workflows in
34 s:

```python
# for every path in the tracker/workflow list
gh api "repos/$R/actions/workflows/{filename}/runs?branch=main&per_page=1" \
  --jq '.workflow_runs[0] | [.id,.status,.conclusion,.created_at,.event] | @tsv'
```

Report the histogram per state (`success / failure / cancelled / in_progress / pending / skipped /
never-ran-on-main`) and keep `never-ran-on-main` as its own verdict: a guard workflow that exists and
has never executed on the default branch is wire-or-delete, not "green".

Then prove the findings are still about the current code before re-reviewing any of them:

```bash
git clone --depth 1 --filter=blob:none --sparse <repo> wf && cd wf
git sparse-checkout set .github/workflows
git fetch --deepen=300 --filter=blob:none origin main   # REQUIRED: see the graft trap below
git log --format=@@%cI --name-only -- .github/workflows     # newest commit per file, one pass
```

- **Depth-1 clones graft every file onto the single fetched commit.** With history at 1 commit, `git log
  --name-only` reports every workflow as "changed at HEAD", so a drift check against a mining timestamp
  prints 100% drift. Deepen first; then 0 changed files is a real result and lets you keep the existing
  per-job findings instead of re-mining.
- **A tracker's `yaml_sha` may not be reproducible.** If hashing the file bytes (raw, LF-normalised,
  stripped, per-line rstripped) matches none of the stored values, do not treat "sha differs" as drift —
  it means the tracker hashes something else (parsed YAML, resolved jobs). Use commit dates for the drift
  question and leave the hash alone; never invalidate findings on an unreproducible hash.

Quota arithmetic for this dimension: 434 workflows ≈ 434 REST calls, and REST core is a *separate bucket*
from GraphQL. A few parallel workers plus a sweep drains 5,000 in minutes and every later read 403s. Cap
the sweep, run it once, and tell peers immediately (rest use GraphQL for check state meanwhile; reset is
~1 h). Do not retry-loop a 403 — it only burns wall clock.

When a delegate or a peer reports a root cause, verify it against the raw log before acting on it. The
mechanical false positive to check for first: a workflow guard's own `::error::...` text appears in the
log as the **echoed script body**, so grepping for the message finds "the failure" inside a job that ran
fine. Confirm execution instead — the step's `::notice`/count lines (`Quarantined N ...`, `collected N
items`, PASS/FAIL lines) prove the branch was taken, and the real failure is elsewhere in the same log.

## Probe: a PR that created ZERO workflow runs

`gh pr checks <n>` printing `no checks reported on the '<branch>' branch` is neither a pending verdict
nor a path-filter miss. Count runs by head SHA before believing either:

```bash
SHA=$(gh pr view <n> --json headRefOid --jq .headRefOid)
gh api "repos/$R/actions/runs?head_sha=$SHA" --jq .total_count     # 0 = never created
```

- Check the filter first, because a genuine `paths:` miss and a never-started run look identical from
the badge: if the changed files match several workflows' filters, the trigger *should* have fired and
the zero count is a registration failure.
- Remedy: make GitHub recompute the head with `PUT /repos/$R/pulls/<n>/update-branch` (merges the base
  into the head, also desirable in a fast-moving repo) or push an empty commit. Measured: 0 runs
  before the call, 17 after it.
- Never read "no checks" as "waiting its turn". A PR in this state sits forever, and every retry of the
  underlying task looks like a worker crash rather than a blocked merge.

## Reconciling a long-lived snapshot against the live repo

A review workspace holding its own copy of `.github/workflows/` drifts, and both directions produce
confident wrong summaries: in one estate **37** workflows existed in the API but were missing from the
snapshot (including the gate workflows being reviewed) and **25** snapshot files no longer existed at
all. A snapshot that still holds 403 files can look complete while being months stale.

```bash
gh api "repos/$R/actions/workflows?per_page=100&page=N"    # authoritative: path + state + id
# diff basenames against the snapshot dir BEFORE reviewing anything
```

- Read the workflow for each summary from `origin/main` (raw fetch), and record which ref it was read
  at. Keep the snapshot for greps only.
- The same drift check tells you which "disabled" records are orphans (dimension 15) and which files
  were added after the snapshot was made.

## Whole-estate metrics in ~16 calls

Never spend one call per workflow to get failure rates. Page the repo-wide run feed once and attribute
by workflow name:

```python
runs = []
for p in range(1, 17):
    runs += gh(f"repos/$R/actions/runs?per_page=100&page={p}")["workflow_runs"]
# group by .name -> n, failures, mean(updated_at - run_started_at)
```

1,600 runs covered every workflow active in the last day (188 of 435 in one estate) and left the rest
explicitly `UNMEASURED` — which is a finding in its own right: hundreds of registered workflows that
never ran inside the window. Rank on that table, then re-read the last N runs of anything you intend
to call red, because a windowed `failure_rate` is frequently historical (a top-ranked 27% offender had
its last six runs all green).

## Probe: the open-PR backlog is usually ONE blocker, not N

Triage open PRs by their **set of failing check names**, never one PR at a time. In one estate 27 PRs
held 0 mergeable-clean, but `test (3.11)` and `test (3.12)` failed on 15 of them — the same two tests,
so 15 tickets collapsed into one fix.

```bash
gh api "repos/$R/pulls?state=open&per_page=30" --jq '.[] | "\(.number) \(.mergeable_state) \(.title[0:60])"'
gh pr view <n> --repo $R --json statusCheckRollup,mergeable,mergeStateStatus   # per PR
# then aggregate FAILURE check names across all PRs -> the work item is the top name(s)
```

- **`mergeable` is `UNKNOWN` until GitHub computes it.** A merge-readiness gate that reads UNKNOWN as
  "not ready" blocks every merge forever; treat UNKNOWN as its own state and either poll or force
  computation before judging.
- 2–4 failing names covering most PRs means the fix is in the shared branch/tests, not in the PRs.
  Read one failing job's `--log-failed`, find the failing test ids, then fix those; do not open 15
  per-PR investigations.
- Merge only when a PR is `MERGEABLE` AND its failing set is empty. Merging a red PR to clear a queue
  is identical to disabling the gate.

## Two silent-empty traps when attributing per-workflow facts

1. **`gh run list --workflow <file>.yml` can return `[]` while the ID works.**
   `gh run list --workflow 281986383` returns the runs; the path form silently yields nothing, which
   reads as "never ran". Resolve `path -> id` from `actions/workflows` once and key every query by id.
2. **A workflow can carry several crons in one string.** `cron: '14 22 * * 1-5; 14 5 * * 0'` is valid;
   validating the whole string as a 5-field cron flags 36 healthy workflows as broken. Split on `;`
   and validate each segment. Same class as PyYAML's `on:` -> `True`: the parser, not the estate.
3. **GraphQL falling over makes `gh pr list --json` return `[]`.** A `502 Bad Gateway` from
   api.github.com/graphql prints an empty list on stdout, which reads as "no open PRs" and can flip a
   whole report to the opposite conclusion. Always check the return code and the byte count of a `--json`
   call before believing an empty array; retry with REST (`gh api repos/$R/pulls?state=open`) when
   GraphQL is down. REST core quota draining to 0 is a separate, silent 403 for the same reason —
   anonymous `api.github.com` still answers for a public repo (~60/hour), which is enough for a
   registration/runs check while the PAT is exhausted.
4. **`.../commits/<sha>/check-runs` can come back with `check_runs: null`.** Do not index into it
   unguarded; `gh pr checks <n>` prints the same information as `name / pass|fail / duration / job URL`
   and is the cheaper first call for a single PR.

## Probe: workflow-YAML vs checked-out-script skew (the exit-2 class)

On `pull_request` events GitHub runs the workflow YAML from the **base** branch but checks out the
**PR head**. Any script the workflow invokes therefore has two versions in play, and a CLI flag added
on `main` turns every stale PR branch red without saying so clearly:

```
protected_path_guard.py: error: unrecognized arguments: --merge-base <sha>   -> exit 2
```

The tell is a failed step that reports **0 seconds** and a job whose own unit tests passed moments
earlier. Diagnose and size it in three calls:

```bash
gh pr checks <n> --repo $R                       # per-check name + job URL (better than check_runs)
gh run view <run_id> --log-failed                # the exact command line the workflow ran
gh api repos/$R/contents/<script>?ref=main        # vs the same path at each PR head sha
```

- Compare **capability, not bytes**: download main's copy and each head's copy and test the flag
  (`'--merge-base' in src`), or probe `--help`. Byte size is only a shortcut for the report.
- Blast radius is every open PR whose copy predates the flag, and those PRs are **green on stale
  evidence** — their guard last ran before `main` gained the flag, so nothing is red yet. Report the
  list, not just the one red PR: "12 of 28 open PRs will fail exit 2 on their next push".
- Fix guidance: merge/rebase `main` into the branches, or make the caller tolerant (`--help | grep -q --
  <flag>`, or fetch the script from the base ref). Never drop the non-zero exit semantics — a guard
  that cannot resolve its range must fail, and that intent is usually written in the script.
- The same skew applies to test files, fixtures and reusable workflows: a workflow that runs the
  *head* copy of a helper while the YAML came from base is comparing two commits.

## Probe: a scheduled workflow that has never run

`runs_total == 0` on a young schedule is usually **not** a defect. Schedules register on push and do
not run retroactively, so derive the first tick that could have fired before claiming anything:

```python
created = wf["created_at"]                                   # actions/workflows/<file>
first_tick = next cron boundary strictly after created      # for '41 */6 * * *' -> next 00/06/12/18:41
verdict = "BEFORE_FIRST_TICK" if now < first_tick and not scheduled_runs else ...
```

- Print `registered_at`, `first_possible_tick_utc`, `runs_by_event` and the newest run. A workflow
  registered at 19:38 with a `41 */6` cron cannot have run the 12:41 or 18:41 ticks; its first chance
  is 00:41 the next day.
- Prove the trigger path works with a **control** workflow in the same repo that has a schedule and a
  recent green run — that separates "this workflow is broken" from "schedules are broken".
- A `workflow_dispatch` run in that list is a person testing it, not evidence of the cron. Read
  `event` before crediting a run to the schedule.
- Ship the verdict as a checker (anonymous REST is enough for a public repo: 60 req/hour) with time
  left on the clock — `BEFORE_FIRST_TICK / SCHEDULED_AND_OK / SCHEDULED_BUT_FAILING /
  OVERDUE_NO_SCHEDULED_RUN` — and arm a one-shot job just after the first due tick instead of sitting
  on the card.

## Probe: annotation taxonomy — N annotations are usually one defect

Ranking workflows by badge tells you where red is; ranking the **annotations** tells you what is actually wrong.
Score every retained log line by shape, not by workflow:

```python
def norm(s):
    s = re.sub(r"^\S*?Z\s*", "", s)                 # leading runner timestamp
    s = re.sub(r"##\[(warning|error|notice)\]", "", s)
    s = re.sub(r"https?://\S+", "<url>", s)
    s = re.sub(r"\b[0-9a-f]{7,40}\b", "<sha>", s)    # run ids, request ids, user ids
    s = re.sub(r"\b\d+(?:\.\d+)?\b", "<n>", s)      # counts, HTTP codes, symbols
    return re.sub(r"\s+", " ", s)[:150]
# Counter over shapes; track the set of workflows per shape as well as the count
```

- **Print count AND workflow spread.** A shape appearing 46 times across 24 workflows is one bug in one
  shared script, not 24 defects — the fix is one file, and the report should say so instead of opening 24
  investigations. The reverse also holds: a shape in one workflow 19 times is one broken loop.
- Keep `##[notice]` out of the ranking (schema-drift and informational lines swamp the total), and treat
  `Process completed with exit code N` as the *absence* of a diagnostic, never as a cause.
- The shapes are the estate's real defect classes: a token/quota class, a data-contract class (artifacts
  emitted missing the fields needed to grade them), an upstream-endpoint class, an infrastructure class
  (DB disconnects). Grouping by shape is what turns 396 lines into five decisions.
- Locating the emitter from a log line is the fast path to the defect: read ~15 lines above the match to
  find the `##[group]Run ...` step, then grep the repo for the message. If the message is not in the repo
  at all, it is emitted by a script outside your sparse checkout — widen the checkout before concluding it
  is third-party.

## Probe: the check that consumes the resource it checks

A preflight that validates a token with `GET /repos/{repo}` spends **one unit of core REST quota**; when the
shared PAT is drained it answers 403 "API rate limit exceeded", the classifier reads that as a rate limit,
and every workflow that pushes prints a warning. One script, dozens of warning annotations per hour, and the
preflight itself is a contributor to the exhaustion.

- `GET /rate_limit` is documented as **not counting against the limit** and returns the exact remaining
  count. Probe it first; when `remaining == 0`, emit `::notice` (not `::warning`) and **skip** the
  authenticated call — the token is not in question, since that call would answer 403 for quota, not auth.
  Let the work proceed: `git push` uses the git protocol and does not draw on REST quota.
- Keep the fail-fast path intact: only the quota branch may skip, so a genuinely bad token (401/403/404) still
  aborts with its message. Branch table to prove before landing — quota 0 → skip; healthy + 200 → validated;
  healthy + 401 → fail-fast; probe failed/odd shape → quota unknown → old path.
- Test the counter against every payload shape it can meet (exhausted, healthy, `resources` missing,
  `resources: null`, non-JSON). Unguarded `d['resources']['core']['remaining']` turns a quota outage into a
  crash of the push helper.
- Generalise: **any check that costs the resource it measures reports that resource's absence as its own
  failure**, and multiplies the noise by the number of callers. Also state what the change does not fix —
  de-noising the estate does not create quota; per-consumer tokens or a collector budget is the real fix.

## Probe: all-masked workflows cannot be ranked

A workflow whose compute steps all end in `|| echo "… failed (non-fatal)"` (or `|| true`) can crash every
stage and still report success, because the guard returns 0 and the runner never sees a failure.

- Detect by counting: steps whose `run:` matches `\|\|\s*(true|echo)` vs total steps. When **all** compute
  steps are masked, the class is UNFALSIFIABLE: exclude it from failure-rate rankings and refuse to score it
  green *or* passing. Its 0.0% failure rate is a property of the masking, not evidence of health.
- Find what actually decides the exit code — usually one unguarded `git commit` or `git diff --quiet` at the
  end. Then read the badge precisely: green means "a file changed", not "something worked". Say that in the
  report, because the badge is the only signal anyone downstream reads.
- Recommendation that holds: mask once at job level with `continue-on-error: true`, where the runner records
  the soft failure, instead of laundering each step individually — a per-step `|| echo` erases the evidence.
- **Before calling a workflow's output dead, verify consumption.** Diff size of its commit (a real cycle is
  thousands of insertions, not touched timestamps) plus whether its artifact's sources appear fresh in the
  live payload. "Grep found no reader" + "produces real output" + "payload shows it fresh" means the
  workflow is alive and the earlier no-output finding was yours to retract.

## Probe: a workflow failing on a remote endpoint's response

When a step fails on a *response* rather than a command ("unparseable", empty body, missing field), the
workflow is usually right and the endpoint is broken. Probe the endpoint directly before editing YAML:

```bash
curl -s -i -m 30 "https://host/path/api.php?action=status"
```

- `HTTP 500` + `Content-Length: 0` + `X-Powered-By: PHP` = a PHP **fatal** hidden by `display_errors=off`.
  The body is empty, so the client cannot report a cause and the red run reads as "unparseable".
- Reproduce locally with the **same** interpreter build, not a different one:
  `php -r 'var_dump(extension_loaded("mysqli"));'`. An unloaded extension turns a bare call into an uncaught
  `Error`, and `function_exists()` on an assumed builtin can also be false on a stripped build.
- A fatal returned as **HTTP 200** with an HTML body (e.g. `Call to undefined function …`) is worse than a 500:
  every client reads it as success. Check status *and* body shape, never status alone.
- Fix shape: emit machine-readable output on every path (a shutdown handler that converts uncaught fatals into
  JSON naming file:line), guard optional extensions with `function_exists`, and let a red run say why. Do not
  silence or downgrade the workflow to make it green — that converts a visible outage into a silent one.
- **A status field that is a literal is a false-success field.** `'ok' => true` alongside all-zero counts means
  the endpoint reports health it does not have; derive it from the dependency (`ok => (bool)$conn` plus
  `db: connected|unavailable`). Every monitoring job that trusts the flag inherits the lie.

## Before filing a "hardcoded credential" issue, look for the ratchet

```bash
git grep -l -i -E '<literal>|<ENV_VAR>\s*=' origin/main
git ls-tree -r --name-only origin/main | grep -Ei '(leak|secret|ratchet|guard).*\.yml$'
```

A literal-secret ratchet with a frozen baseline usually means the exposure is already known, counted, and
waiting on an owner's rotation decision. Filing a new issue duplicates it — report the existing tracker
instead and, if useful, name how that specific file could drop out of the baseline. A public repo can carry
the same literal across hundreds of files, so confirm the policy before reporting one instance as a find.

## Validating YAML is not validating the script inside it

A `run: |` block that invokes `python3 -c "…"` or a heredoc is parsed twice: by YAML, then by the shell. A line
such as `str(d.get("error"))` inside a double-quoted `python3 -c "…"` **terminates the shell string** and the
step dies — while the YAML still parses and a YAML-only check passes. Reproduce the shell's view (unescape
`\"` back to `"`) and `compile()`/`bash -n` **that**, never the raw file.

## Reporting shape that worked

- Issue comment: state line (what is red/queued/stale *now*), a table of measured numbers, the
  finding with eliminated causes, then the recommendation. Keep "what I am not claiming" when the
  headline number is easy to over-read.
- COMS note: same content, flat text, with the state line first and the posting IDs at the end so the
  next pass can find its predecessor.
