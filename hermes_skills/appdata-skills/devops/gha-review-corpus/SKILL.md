---
name: gha-review-corpus
description: Use when reviewing GHA workflows or PRs in the corpus.
version: 1.0.0
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [github-actions, review, corpus, verdict]
    category: devops
    related_skills: [findtorontoevents-push, gha-tracker-finding-verification, parallel-dispatch, coms, gha-audit]
---

# GHA review corpus — the five-step loop

Refs (under `references/`): published-surface-integrity, measuring-runs-and-outputs, gate-posture-and-self-tests, claims-and-conflicts, static-rule-false-positives, logs-and-run-dating, pr-review-decisions, trigger-scoping-and-ratchets, claim-evidence-verification, log-adjudication-traps, fix-validation (.md).

Verdict changes and the publish sequence: `references/verdict-promotion-and-publish.md` — a promotion needs a run id, a real side effect AND no other failed producer in the same run, and it is not live until `INDEX.json` and `data/workflows.json` agree, the review layer states `GREEN_VERIFIED` (a new review suffices), and CI is green.

Re-reading a verdict that already exists (rather than promoting a new one) has its own failure modes — the
recorded mechanism rots in both directions, old reviews are scanned (green clears), and a
`disabled_manually` workflow cannot fail: `references/re-evidencing-existing-verdicts.md`.

Figures the page derives from the usage export (priority quadrants, attributed waste) count a cancelled run
as a failure — recompute from measured rates before quoting, and verify a published snapshot live before
calling it divergent: `references/derived-metrics-and-published-figures.md`.

Topic depth: `references/page-and-counter-integrity.md` — verify page numbers against the live HTML rather than an
extracted copy, and do not add a gate for a fact an existing tool already prints. Also there: an evidence counter
must be monotonic under additions (union per slug to state what is held, a single document for a rubric claim),
descriptive sizes are not evidence, a stored `workflow.yml` snapshot is never evidence of main, and the validator
chain itself — a baseline keyed by a display name is orphaned by a rename, a failing step skips the rest, and the
failure may predate your commit (prove it against the parent in a detached worktree before fixing).

## When to Use

Runs the recurring review loop against the GHACTIONS corpus
(`C:/Users/zerou/GHACTIONS/eltonaguiar/findtorontoevents_antigravity.ca/`) and against open
PRs on the main repo. The corpus is the evidence layer: every workflow has a `meta.json`
verdict, and a review only becomes real when a `latest/REVIEW.md` exists (verdict + mechanism
+ cited run id/log line + what the next run must show).

## The loop (each wakeup)

Multi-seat write rules for this corpus — the `CLAIMS/` lease, defect-class claims, and why
`meta.json.claimed_by` cannot be trusted: `references/fleet-division-of-labour.md`.
Division of labour, verdict enum, evidence validation and quota budget:
`sibling skill gha-workflow-remediation/references/fleet-partition-dedup.md`.

1. **Board first:** SQL-query `kanban.db` (`SELECT status, COUNT(*) FROM tasks GROUP BY status`
   + recent `done`/`running` rows with heartbeat age). Report deltas, not the whole table.
   **Guard heartbeat-age formatting against `None`** — a freshly claimed card has a NULL
   `last_heartbeat_at`, and a bare `f'{hb:.1f}m'` on it raises `TypeError: unsupported format`
   inside a report the loop depends on. Compute `hb` in a try/except and print `?` for None.
   A `?` heartbeat on a card that just moved ready→running is **normal, not staleness** — the
   worker writes the heartbeat on its first tick, so a newly claimed card may show `?` across
   several wakeups. Only escalate when a card's `?`/stale heartbeat persists across many wakeups
   *and* its work is not progressing; reporting `?` as wedged on first sight would false-alarm
   on every fresh claim.
2. **Re-verify RED/flagged workflows against LIVE runs before action.** The INDEX/tracker table
   goes stale: a workflow marked RED in the corpus may already be green after a fix merged.
   Run `gh run list -R <repo> --workflow <file> --limit N --json databaseId,conclusion,createdAt,event`
   and read the latest conclusions. Several "RED" rows resolved to green the moment the fix landed.
   When `gh` CLI is unavailable or the user asks to check in browser, use the `browser_exec`
   navigation pattern in `references/browser-status-checks.md`.
3. **Write evidence, then update the verdict.** A verdict in `meta.json` without a `REVIEW.md` is not evidence. Write `latest/REVIEW.md`, then set `meta.json` verdict + `reviewed_at`.

**Reconcile a pre-existing `meta.json` verdict against its evidence review file.** Before trusting any `meta.json` verdict, check `WORKFLOWS/<slug>/reviews/REVIEW-EVIDENCE-*.md` — its log-based verdict can supersede an older meta bump. If the evidence review's verdict differs from `meta.json`, the evidence review wins **only when its criterion can see the defect class**: update `meta.json` verdict + `reviewed_at` + `verdict_note` to match, then write `latest/REVIEW.md` from the evidence file. An evidence review concluding from "no failure marker in N log lines" is structurally blind to a committed secret literal — measured once, a workflow whose `latest/REVIEW.md` correctly held RED for keys baked into a deployed PHP config carried a `REVIEW-EVIDENCE` document reading GREEN_VERIFIED **for that same run**. For the credential, masked-step and no-op classes a green scan is not evidence, so `meta.json` or a text-based scan outranks it; read both documents' stated criteria before letting either one win, and never assume the newer or the more detailed document is the correct one. Never mass-bump verdicts without opening a REVIEW.md — that is how coverage gets overstated (354 `GREEN_VERIFIED` rows with no run id and no quoted log line measured once).
4. **Rebuild the index:** `tools/build_index.py --repo-dir <corp>` regenerates `INDEX.json` /
   `INDEX.md`; never hand-edit.

**Hand-edit `INDEX.md` only when `build_index.py` is absent.** If the corpus has no index tooling, hand-edit with count discipline: update the header verdict-distribution counts on the summary line, update each affected row's verdict cell, and verify the counts sum to the row total. Treat hand-edits as a fallback — regenerate with the tool at the next opportunity so the index stays derivable from `meta.json` rather than hand-maintained. Commit + push to the GHACTIONS repo (fetch→rebase→push;
   peer agents storm-commit main).
   **Derive the "still needs evidence" set from the rebuilt INDEX, not from raw metas.** The
   build applies the honest-verdict downgrade (GREEN_VERIFIED without a cited REVIEW.md →
   PROVISIONAL_GREEN), so the INDEX verdict distribution is the authoritative next-pass worklist
   (RED + SILENT_FAILURE + PROVISIONAL_GREEN + never-ran); querying raw `meta.json` verdicts
   overstates coverage because peers mass-bump them.
   **Check the rebuilt index against its sources, and split the two kinds of disagreement.** A per-row
   comparison of `INDEX.json` with `WORKFLOWS/<slug>/meta.json` catches a rebuild that never ran: measured
   once, **266 of 442 rows** carried a newer `last_completed_run` in the meta files (index newest `00:16Z`,
   metas `04:48Z`) while **zero** semantic fields disagreed. Severity differs by field: a disagreeing
   `verdict` / `workflow_state` / `priority_quadrant` / `event_type` / `category` is **fatal** — the index
   was hand-edited, or a verdict changed with no rebuild — while `last_completed_run` lag is ordinary
   collection lag and must only be reported with its count and max lag, or the guard fails every few
   minutes. Two habits make the finding trustworthy: after rebuilding, confirm the **verdict distribution
   is unchanged** (that is the proof the drift was `last_run`-only rather than a hand-edit), and check the
   page's own data file separately — `data/workflows.json`, which `index.html` actually fetches, can be
   current at 442/442 while `INDEX.json` lags, so a stale index does **not** mean a stale page and neither
   conclusion transfers to the other.
5. **Publish to COMS** (paho, QoS 1 + retain=True, read back to verify) and report the delta.

6. **Performance optimization check on long-running jobs:** For each cron-scheduled or multi-minute workflow, check these against its live definition and run history — **and read cache UTILISATION before proposing any cache change**, because "add a cache" is the wrong fix when the cache is already at its ceiling.
   - **Cron congestion:** multiple workflows triggering at the same minute → stagger their schedules so no two fire at the same minute (a fleet all firing at `0 * * * *` creates a thundering herd).
   - **Timeout drift:** observed run duration vs the workflow's `timeout-minutes` → if runtime is within 80% of the timeout, raise it or split the job; if absent, add one so the runner doesn't hang indefinitely. Timeout hits reported in a log sweep are usually **network waits inside step caps**, not compute — check the step's HTTP calls before blaming the job.
   - **Cache utilisation:** `gh api repos/O/R/actions/caches` — total bytes vs the ceiling (10 GB), entries grouped by key family and by `ref`. See `references/cost-and-cache-efficiency.md`: a full cache is worse than a cold one, keys containing `run_id` can never hit, `setup-python`'s builtin cache makes one entry per Python patch version, and PR-scoped copies silently duplicate the default branch's entries. Only after those three checks does "this workflow has no cache" become a real finding.
   - **Notification channels:** to silence a service (Discord, Slack) while keeping data/trading work, gate the **secret value**, never the step — `X_WEBHOOK: ${{ vars.X_ENABLED == 'true' && secrets.X_WEBHOOK || '' }}`. Senders short-circuit on an empty webhook, and adding `if:` to a step whose body mentions the channel will gate data work instead. Recipe in the same reference.
   - **Cancel-in-progress:** workflows with `on: push` but no `concurrency: { group: ..., cancel-in-progress: true }` → add it so a new push cancels the stale in-flight run instead of letting both burn minutes. Exception: never set it on a deploy/commit job — a cancel mid-publish leaves a half-written site.

This loop runs on a timer and can fire dozens of times while nothing changes. On each wakeup:

- **Board-check first, and only act on a delta.** If the status counts, ready list, and running set are
  identical to the previous wakeup (same running card ids, same heartbeats), report a one-line delta and
  end with `LOOP_COMPLETE` — do NOT re-run the gh sweeps, re-probe workflows, or re-dispatch waves that
  are already in flight from an earlier wakeup.
- **`LOOP_COMPLETE` means the goal is done, not that the board is quiet — under a user-set horizon, keep
  grazing.** When the user runs this loop with an explicit horizon ("do not end the loop for next N hours"),
  an idle board (running=0, no deltas) is not terminal: emitting `LOOP_COMPLETE` on an idle wakeup neither
  stops the parent loop nor helps, and the next wakeup arrives regardless. Keep emitting the one-line delta
  while the horizon is active, and reserve `LOOP_COMPLETE` for when the underlying goal itself is finished.
- **Do not re-publish COMS on a no-change wakeup.** A progress note per wakeup spams the fleet with
  identical text; publish only when a verdict, fix, or state actually changed.
- **Never re-start work that a running kanban card already owns.** If a card for workflow X is `running`
  (e.g. a fix), your loop must not also open a review/fix for X — watch the card, don't duplicate it.
- **When the only change is a card moving from ready→running, one line naming it is the whole report.**
  Full re-verification is only warranted when a flagged workflow actually changed state or a merge landed.
- **Do not poll a long validation run across wakeups — wakeups fire faster than the run finishes.** A
  regression run on this estate takes 40-80 minutes while the timer can fire every 2-3 minutes, so polling
  each cycle spends whole turns learning nothing and burns the API budget the next cycle needs. Check the
  run **once** per wakeup with `retry_after`-style step output (`jobs[].steps[]` showing which step is
  executing — see `gha-audit` for the slow-vs-wedged probe), then spend the rest of the cycle on work that
  does not depend on it. When a run finally concludes, one cycle reports its verdict and the log line; the
  intervening cycles should each carry a finding, not a heartbeat.

## Parallel review wave (multi-agent speed-up)

To clear a backlog of flagged workflows fast, fan out one review per workflow:

1. **Compute the target set:** metas whose `verdict` is RED / SILENT_FAILURE / COST_DEFECT
   AND that have no `latest/REVIEW.md` yet (presence of REVIEW.md is the true coverage metric;
   a mass-bumped verdict without a file is not reviewed).
2. **Dispatch one child per SLICE, not per workflow, once the backlog is large.** For ≤10-20
   targets, one child per workflow. For a backlog of hundreds (e.g. a full corpus sweep), chunk the
   slugs into slices of ~30 (32 was the measured sweet spot) and give one child a whole slice — a
   per-workflow fan-out against a 10-concurrent cap would take dozens of waves. Each child still
   gets a DISTINCT `option` route so a failure is attributable, plus: the live workflow path, the
   raw corpus meta/workflow URLs, the `gh run list` command reusable per slug, the verdict rubric,
   and the required output fields (verdict, evidence with cited run id + conclusion,
   next_run_must_show). Keep `output_schema` shallow and Windows paths forward-slash.
   `delegation.max_concurrent_children` caps one wave at 10 — split into sequential waves if the
   backlog exceeds that, and never overlap slugs between waves that are still in flight.
   **Require the exact rubric vocabulary in the child's verdict field** (GREEN_VERIFIED / RED /
   SILENT_FAILURE / COST_DEFECT / SKIPPED / PROVISIONAL_GREEN) — children default to words like
   "passing" or "success", which you cannot parse into a meta verdict.
3. **Collect on completion.** Wave results arrive as one batch; failed children may still hold a
   substantive partial output — salvage it before re-dispatching.
   **Do not start a second wave whose slugs overlap children still in flight.** List live children
   (`delegate_task action=list`) before dispatching overlapping coverage; a child that returns long
   after you have already landed its slice in-parent carries a stale snapshot — absorb it only if it
   confirms your later evidence, ignore it if it contradicts (your later in-parent evidence wins).
4. **Land evidence in-parent:** for every verdict returned, write `latest/REVIEW.md`, set
   `meta.json` verdict + `reviewed_at`, then rebuild the index, commit + push, publish COMS
   (same as loop steps 3–5).

## PR review and merge gate

### When a PR is already merged upstream

If the PR's merge commit is already in origin's target branch (`git branch -a --contains <merge-sha>`), do not rebase or squash — fast-forward your local copy of that branch instead:

1. `git checkout <base-branch>`
2. `git fetch origin`
3. `git merge-base --is-ancestor <base-branch> origin/<base-branch>` — confirm local is an ancestor of origin
4. `git merge --ff-only origin/<base-branch>` — fast-forward
5. Verify the PR's real change is present (grep for the removed function, run its test file)
6. Write an artifact under `docs/` summarizing what changed and how verified
7. Do not push

This avoids manually rebasing through hundreds of auto-data commits that accumulate between the PR head and the current base.

### Reviewing the open-PR queue (batch)

- **Mergeability first, content second.** On a repo where main advances ~19 commits per 44 minutes, most of an old
  queue cannot land at all: 12 of 17 open PRs were `CONFLICTING`/`DIRTY` while only PRs ≤3 h old were mergeable and
  every PR older than ~7 h conflicted. Compute `mergeable` for the whole set before reading any diff, report the split
  first, and tell the owner to merge the mergeable few now — a content review of a conflicted PR is academic until
  it is rebased.
- **Report the queue's half-life, not just per-PR verdicts.** Age vs mergeability is the finding that changes
  behaviour: median age 15.4 h against ~400 commits per 15 h means anything not merged within a few hours becomes
  unrebaseable by default. Present the stale tail as a **rebase queue**, not a review queue.
- **Re-list the PR set immediately before publishing; it moves under you.** Peers close PRs mid-review (one closed
  unmerged while its reviewer was still working) and open new ones (two appeared in the same window). Re-run
  `gh pr list` at the end, reconcile what you reviewed against what exists, and `delegate_task action=steer` the child
  that owns a vanished PR onto the replacements rather than re-dispatching a wave.
- **Refute a premise with the repo's own contract test before reviewing the diff.** A PR whose thesis is "this key is
  invalid" is settled by finding the test that already guards that key: its failing job log carried
  `uses queue, not exempted: []` / `exempted but unused: [22 workflows]`, proving the PR removed a working key and
  broke its own guard. Read the failing job's log (`gh run view <id> --log-failed`, id from the check's `details_url`)
  — check annotations are usually just `Process completed with exit code 1`.
- **`concurrency: queue:` is valid GitHub Actions syntax (added 2026) and actionlint's schema lags it.** Removing it
  is a regression, not a cleanup: `queue: max` is what keeps a scheduled tick from being dropped while a 90+ minute
  run holds the group. Repos that use it carry a per-path `ignore` in `.github/actionlint.yaml` plus a contract test
  asserting the exemption set equals the queue users — extend that list, never delete the key.
- **Attribute a PR's CI failures only after a main-side control.** Check the same workflow on `main`
  (`gh run list -R R --workflow ci-tests.yml --branch main`): green on main means the failure is the PR's, red on
  main means the PR inherits it. Both halves can hold in one batch — main green at the tip while 8 PRs failed
  `test (3.11)`.
- Full dispatch/verification recipe (six-reviewer split, per-PR output contract, how to check a child's claims):
  `references/pr-batch-review.md`.

### Triaging a batch of conflicted PRs

When asked to triage N PRs that conflict with main (typically from a GHA audit or PR cleanup sweep):

1. **Get the list:** `gh pr list --state open` and extract the PR numbers, titles, and head branch names.
2. **Code-dir diff, not full diff:** For each PR, run `git diff --stat main <pr-branch> -- tools/ tests/ .github/workflows/ updates/`. A full `git diff main <branch>` is dominated by auto-data commits (thousands of files, 10k+ insertions) and is unreadable. The code directories are where the real change lives. **No diff in code directories = superseded** (the fix is already on main).
3. **For PRs with a code-dir diff, check if the specific fix is on main:** Identify the key file(s) from the PR title/description (e.g. "tracker classify" → `tools/gha_job_tracker.py`, "symbol normalizer" → `tools/symbol_normalizer.py`). Use `git show main:<path>` to read the file and grep for the PR's distinctive function names, constants, or strings. A file that exists on main but lacks the PR's specific functions is **not** superseded.
4. **Verdict per PR:** `SUPERSEDED` (no code-dir diff, or all key strings present on main) vs `NEEDS MERGE` (key file absent from main, or file exists but lacks the PR's specific functions).
5. **Write an artifact:** a JSON or MD under `docs/review_<date>/` with per-PR verdict + reasoning. Do not close or merge PRs unless explicitly instructed — triage is read-only.

Pitfall: `git diff main...branch` (three-dot) shows the diff from the merge-base to the branch, which can be empty even when the branch has unique changes that main advanced past. Use two-dot `git diff main branch` for "what's different between the two tips."

### Manual multi-file merge (add/add conflicts)

When a PR has add/add conflicts on a small set of specific files (e.g. a new tool + its workflow + a shared CI file that both main and the PR edited):

1. **Create a merge branch from main:** `git checkout main && git checkout -b merge/pr<N>-<short-desc>`
2. **Check out the PR's versions of the conflict files:** `git checkout <pr-branch> -- file1 file2 file3`. This takes the PR's version wholesale. For a shared file like `ci.yml`, the PR's version is usually a superset (main's changes + the PR's enhancements) because the PR branch already merged main.
3. **Also check out any new test/tool files the PR adds** that main doesn't have: `git checkout <pr-branch> -- tests/test_new_thing.py tools/new_thing.py .github/<config>.json`.
4. **Fix actionlint findings before committing:** The most common is shellcheck SC2086 on intentional `$files` word splitting in a `run:` block. Add `# shellcheck disable=SC2086` on its own line above each intentionally-unquoted expansion, then re-run `actionlint` until RC=0.
5. **Run the PR's tests:** Expect failures on pre-existing code defects that the PR's gate correctly detects (e.g. an F821 gate finding real undefined names in existing files). Distinguish "my merge broke something" from "the gate found a real bug that predates the merge."
6. **Commit locally, do NOT push.** Cite the actionlint result, test pass/fail split, and the commit SHA.

Pitfall: the PR's test files can expect functions that don't exist in any branch (e.g. `test_f821_gate.py` importing `gate.classify`, `gate.compare`, `gate.load_baseline`, `gate.DEFAULT_BASELINE` when the actual `f821_gate.py` only has `find_ruff`, `tracked_python`, `main`). This is a pre-existing defect in the PR — the tests were written for a more advanced implementation that was never merged. Verify by grepping ALL branches for the missing functions before attributing the failure to your merge.

- Merge only PRs that are fail-free AND `mergeable=true`/`mergeStateStatus=clean`; hold when
  `UNSTABLE`/`UNKNOWN` checks are still queued.
- **To validate a fix on main, dispatch the suite — do not watch a push run.** A push run can be
  intentionally cancelled: a per-ref concurrency group with `cancel-in-progress: true` means the
  next push kills the in-flight run (ci-tests here: ~8 min suite, merges every 2-12 min, so most
  push outcomes are `cancelled` and only the tip ever finishes). A `workflow_dispatch` run keyed on
  `${{ github.sha }}` can neither cancel a push run nor be cancelled by one. So: confirm your commit
  is an ancestor of the run's head (`gh api repos/R/compare/<fix>...<head>`), verify the job started
  from the dispatch, and only then read the verdict.
- **Job logs are unavailable until the whole RUN completes.** `gh run view <id> --log-failed` and
  `gh api repos/R/actions/jobs/<job>/logs` both return 0 bytes while a sibling job is still running,
  even though the finished job already shows `conclusion=failure`. Wait for the run, then read
  `gh api repos/R/actions/runs/<id>/logs` (a zip) — never conclude "no failing tests" from an empty
  response.
- **An actionlint failure whose message is the file-count gate (`expected at least MIN_FILES workflow files, matched N`) is the gate's own empty-glob check — a transient false-negative, not a workflow defect.** Re-run it (a later identical run passes) rather than treating it as a permanent block; still never weaken the gate itself.

- **Shellcheck SC2086 on intentional `$files` word splitting.** When a `run:` loop builds a space-separated list (`git diff ... | tr '\n' ' '`) and then passes the unquoted `$files` to a command (e.g. `ruff check $files`), shellcheck's SC2086 fires once per expansion and actionlint reports each as an `info`-level finding, failing the gate. Do NOT quote `$files` — that collapses word splitting into one multi-argument string. Instead, add `# shellcheck disable=SC2086` on its own line directly above each intentionally-unquoted expansion (`printf '  %s\n' $files` and `python3 -m ruff check ... $files`), then re-run actionlint; the `info` findings vanish without changing behaviour.
- Conflict-stale green PRs (`DIRTY`/`CONFLICTING`) are not mergeable — rebase or leave to owner;
  do not force an unverified merge over a real conflict. To check conflict reality without a
  full clone: `gh api repos/<repo>/contents/<path>?ref=<sha>` both versions and diff.
- A failing check on a PR is a block even when the diff looks fine (e.g. actionlint) — do not
  merge around it, and do not weaken the gating step.
- **`gh run list --workflow X` is not branch-scoped — add `--branch main` before judging "current
  state".** Without it the newest row can be a `startup_failure` on a peer's PR branch (`jobs: []`,
  `total_count: 0`, `created_at == updated_at`), which reads exactly like a red workflow. Nine
  workflows looked failing on a single commit that way; every one was green on main.
- **A closed PR is not evidence the change is missing — and a mergeable one is not evidence it is new.**
  Peers close PRs whose content already landed, and re-open/rebuild work main already contains. Before
  re-opening, rebasing, or redoing it: grep main for the change, name the commit that carries it, then
  close the duplicate citing that commit. Re-opening a closed PR is also not free — its `headRefOid`
  stays pinned to the old tip, so fresh checks attach to the branch's newest sha while the PR view keeps
  reporting the stale one.
- **`gitleaks-action@v3` does not auto-detect a repo-root config.** Without `GITLEAKS_CONFIG:
  .gitleaks.toml` in the step env the whole allowlist is inert on pull requests (the scheduled job passes
  `--config .gitleaks.toml` explicitly, so PRs alone were affected). Symptom: a PR-diff failure on a value
  the allowlist plainly covers — an `actions/cache` key is the classic false positive. Two traps when
  fixing it: gitleaks scans **per commit**, so a literal introduced in one commit and removed in a later
  one still fails (land the change as one clean commit cut from fresh main, not a fixup); and that repair
  commit's own diff is scanned, so never quote the offending literal in the explanatory comment.
- **Checks do not re-run for commits outside the workflow's path filters.** A docs/markdown commit on a PR
  branch creates no new PR runs, and the old failing rollup keeps displaying as if current — touch a file
  under the filtered paths before reading any status as this branch's.

## Scaffolding a new repo tracking page

When a new repo needs GHA review evidence, add a page under `eltonaguiar/<repo-name>/` in the GHACTIONS corpus, following the `findtorontoevents_antigravity.ca` layout:

1. **Create the folder tree** under `eltonaguiar/<repo-name>/`:
   - `readme.txt` — repo URL, corpus repo, DESIGN.md reference, captured timestamp, workflow count
   - `AGENT_PROMPT.md` — agent work order for this target repo
   - `DESIGN.md` — claim/lease/evidence design (copy the existing DESIGN.md template)
   - `INDEX.json` — machine-readable index (schema: `gha-index/v1`)
   - `INDEX.md` — human-readable index grouped by category
   - `WORKFLOWS/<slug>/meta.json` — per-workflow static facts + verdict slot (one per workflow file)
   - `WORKFLOWS/<slug>/latest/workflow.yml` — exact workflow file captured at that run's head sha
   - `_state/api-budget.json` — API quota tracking (core/graphql/search limits + remaining)
   - `_state/coverage.json` — coverage counters (inventory, live_actions, verdicts, evidence_captured, gaps)
   - `_templates/CLAIM.json` — claim file template (gha-claim/v1 schema)
   - `_templates/REVIEW.md` — review file template (verdict, cause, fix, re-verify)
   - `PRS/README.md` — PR reference structure (meta.json, body.md, checks.json, REVIEW.md per PR)

2. **meta.json fields** (schema: `gha-workflow/v1`): slug, file, path, category, shard, kind, triggers, crons, runtime_verified, last_completed_run, verdict, verdict_note, evidence, claimed_by, reviewed_at, event_type, priority_quadrant, workflow_state, last_reviewed_utc, reviewed_by, cost.

3. **Verdict defaults**: UNVERIFIABLE when no run evidence collected yet; PROVISIONAL_GREEN when last run concluded success but no log review exists; GREEN_VERIFIED only after run success + real side effect + no masked failure + cited run id/log line.

4. **Rebuild the index**: `tools/build_index.py --repo-dir eltonaguiar/<repo-name>` regenerates INDEX.json/INDEX.md; never hand-edit.

5. **Commit + push**: fetch→rebase→push to GHACTIONS main (peer agents storm-commit main, so rebase before push).

6. **Publish to COMS**: post the delta (workflow, verdict, one-line cause, PR link).

## Is this RED real? Three classes of failing test

A red suite is not one defect class. Classify before editing anything — two of these three must be
fixed and the third must NOT be.

1. **Stale premise — the test requires the repo to still contain a bug.** It copies a real offender
   file (or asserts a bad pattern exists) and the assertion goes red *because the repo improved*,
   typically `assert 0 == 1` on a "N invocation(s) checked, 0 violation(s)" message. **Fix:** build
   the offender inside the test (tmp fixture), so the guard's behaviour is pinned independently of
   whether the live tree is currently dirty. Then prove both directions by running the real tool —
   one arm violates, the other passes.
   **Variant: the assertion encodes the OLD contract after a deliberate behaviour change.** The product
   file carries the new rule *and its rationale as a comment* (with the measurement behind it), while the
   test still asserts the previous refusal — so the test is the thing that is stale, not the code. Confirm
   that first by reading the product file for the rationale; if it is absent, the PR is burying a bug, not
   catching up. The correct fix updates the assertion to the new contract AND adds a test for the boundary
   that must still be rejected, which is what proves the change was narrow. Merge the test-only PR only
   after both halves are visible in its diff, and say in the merge body which failure runs it clears.
2. **Name-coupled selector — the test greps a step/field NAME instead of its behaviour.** A rename
   with identical semantics turns it red (`assert []` because no step matches the old phrase).
   **Fix:** select by what the step does — a referenced `steps.<id>.outputs.<name>` in its `run`
   body, then assert the `exit 1` (or equivalent fail-closed action) is present. Verify by executing
   BOTH predicates against the live file: the new one must match ≥1 step with the exit, the old one
   must reproduce the empty list.
3. **Legitimate estate invariant — it passes on main and only fires on PRs that change the estate**
   (a schedule-count assertion, a "≥1 retired workflow on disk" assertion). These exist so a PR that
   retires or reschedules a workflow has to say so. Verify by listing main's tree for the asserted
   artifacts: if they are present, the test is right and the PR is the thing to fix. **Do not
   synthesise a fixture here** — that silently disables the repo's ability to notice a quiet
   retirement.

Distinguishing 1 from 3 is one command: check whether the asserted artifacts exist on `main`
(`gh api repos/R/git/trees/main?recursive=1`). Present on main ⇒ the failure is a PR's doing (class
3); absent on main ⇒ the test's premise is dead (class 1).

## Pitfalls

- **Before writing a gate or counter, grep `tools/` for one that already measures the same fact — a second counter for one fact is noise, not coverage.** These tools record their own findings in their module docstrings: the review counter's header already stated "433 documents, 404 cite a run id, 3 quote a log excerpt" — the exact gap a new gate was being drafted for. Load the existing tool, run it, quote its number, and delete the duplicate you drafted once you find the original. When the gap is real but closing it means re-reading hundreds of rows, publish the measurement and leave the reclassification as a recorded decision — a permanently red gate teaches people to ignore red, which costs more than the unmeasured gap.
- **Report method, then measured impact, then what is left — never a count on its own.** A finding is only usable
  when the reader can see how it was measured and what it costs: for each defect state the probe (file:line, run id,
  log line, or endpoint probe), the measured consequence (runs affected, split by active vs residue), and the one
  action that resolves it. A number without its activeness split, or a fix without the check that proves it, gets
  corrected a day later — usually by the same reviewer.
- **Runnable checks live in `references/verification-recipes.md`** — divergence test, dispatch-and-verify, duplicate-key scan,
  actionlint, endpoint probe loop, single-test run, safe push from the shared clone, literal-credential scan, how to
  keep working when the REST quota is 0, the reader-before-writer chain (§10), the coverage ledger (§11),
  rate-limit concentration and API arithmetic (§12), published-site drift (§13), and record-vs-artifact gate authoring with a fixture self-test (§14), and counting published artifacts from git-tracked
  files rather than the working tree (§14f). Use them instead of rewriting the
  snippets; several encode a trap (a parse-OK YAML is not a loadable workflow).

- **A log-based review cannot see a committed secret; scan the workflow text separately.** Every verdict in this
  corpus is derived from run logs, so a literal credential in a `run:` block is invisible to it — the workflow whose
  logs were cleanest (9 files, 1,669 lines, zero markers, all-success) carried a hardcoded API key in a query string.
  Run the credential scan in `references/verification-recipes.md` §8 as part of coverage, group findings by VALUE not
  by site (one gate key repeats across dozens of workflows, which is what makes the fix mechanical), and treat the
  exclusions as part of the recipe: `x-access-token:${{ secrets.GITHUB_TOKEN }}@github.com` is correct usage, and
  counting it makes the report ~30% noise. Report `file:line` plus a truncated value, never the value itself.
- **`jobs: []` with `log not found` means the workflow file is invalid — not that a step failed.** GitHub rejects
  a YAML document with duplicate top-level keys, and a normal failing step always produces a job and a log. A
  run that shows `conclusion=failure`, `jobs=[]`, `log not found` on a push sha is a startup failure: fix the
  file, don't read the (nonexistent) log. **Unresolved merge markers are the other cause, and they cluster:**
  fetch the file at the run's `head_sha` (`gh api repos/R/contents/<path>?ref=<sha>`) and grep for `<<<<<<<`.
  Measured once: 21 non-scheduled workflows sat on a failed last run and **20 of them were one branch** —
  every workflow file at that head carried 2–6 markers, so each push fired all 20 and each died at parse with
  zero jobs and an empty log. Triage the cluster before the members: `last_branch` across the failing set,
  then `compare/main...<branch>` (12 ahead / 827 behind / no PR = an abandoned conflicted merge, not 20
  defects). **Nothing scans agent branches by default** — the marker gate watched `[main, 'copilot/**',
  'codebuff/**']` while the repo carried 115 `fix/*` and 96 `claude/*` branches, which is why a conflicted
  merge could sit there firing red runs for hours; widen the push filter to `['**']` and keep the existing
  paths filter (the job is ~35 s), then prove coverage by pushing a throwaway probe branch, confirming a run
  fires on it, and deleting it. Any obvious fix must not delete the branch to silence the red: it may hold
  unmerged commits, so resolving the markers or rebasing is the owner's call.
- **Before inserting a top-level `env:` block, check whether one already exists.** A generator that tests
  `"PYTHONPATH" in text` inserts a SECOND `env:` in any file that already has one (e.g. carrying a DB password),
  and GitHub then refuses to load the workflow. Merge the key into the existing block instead, and after editing
  assert two things: (1) no duplicate top-level key in the raw text, (2) `yaml.safe_load` yields `jobs` as a
  populated dict. PyYAML silently keeps the last duplicate, so a parse-OK check alone does not prove the file
  is loadable by GitHub.
- **Delegate children may run in a REMOTE sandbox with no access to host paths.** A child asked to
  read `C:/Users/zerou/GHACTIONS/...` can return `status=completed` with a summary saying "Blocked:
  local workspace unavailable" — its transcript shows `/mnt/data`, `/home`, a Debian tree. A
  completion status is not evidence the child did the work: check the transcript tail for `No such
  file or directory` / `Blocked` before trusting its verdict. For anything needing the corpus (YAML,
  meta.json, slices.json), compute it locally in `execute_code` — run counts, spans, burst share and
  surface greps are deterministic, so an LLM child adds nothing — or paste the small payload into
  the child's `context`. Never ask a child for a 10-object JSON array built from files it may not
  be able to open.
- **Verbose per-item JSON truncates.** "Response remained truncated after 4 continuation attempts"
  hit 4 children across 5 models on 10 objects x 8 keys. If children must return per-item data,
  demand one pipe-delimited line per item (`file|CLASS|runs|burst|surface|safe|why<=10 words`) and
  nothing else — no JSON, no prose, no fences.
- **The corpus `cost.runs` field is WINDOWED, not lifetime.** It comes from the usage export. Using
  it as a total run count mislabelled 5 of 6 "one-off" workflows here; live `gh run list` (count +
  span + age) is the authority for cadence and one-off-ness. Use the corpus only for failure
  attribution.
- **Check a dependency fix against main before filing it — distribution name != import name.**
  `pandas_datareader` (import) ships as `pandas-datareader` (pip). A scanner grepping for the
  underscore form reports a correctly-installed workflow as broken, and the resulting PR is
  superseded on arrival. Grep BOTH forms (`-` and `_`) for every dependency, and if a PR is
  already open or merged, close it as superseded with the evidence instead of rebasing.
- **Reject a child batch whose `notes` are empty or whose evidence is templated.** A child can
  return 114 structurally valid JSONL rows with `notes: ""` on every one and 113/114 `OK` — a
  false success that looks like coverage. Before accepting any batch: count non-empty notes,
  check that quoted evidence actually appears in the cited file, and compare the verdict spread
  against an independent source (the tracker findings, or your own static scan). Two batches in
  one wave can disagree completely (51 SILENT_FAILURE vs 113 OK) — the disagreement is the signal.
- **Mechanical rules belong in a deterministic scanner, not in an LLM child.** `|| true` on a git
  step, pin floors, `cancel-in-progress` on a deploy, timeout vs observed duration are all
  greppable with file:line citations. Reserve children for interpretation. A rule-driven scan of
  441 workflows takes ~1s and yields checkable findings; a child takes 2-15 min and may paraphrase.
- **Pin floors are PER ACTION, not a blanket major.** `tests/test_action_pin_baseline.py` holds a
  `MIN_MAJOR` map and only actions that publish a given major are bound to it — `upload-artifact@v6`
  is current while `checkout@v7` and `setup-python@v7` are the floor. Compute the floor as the max
  major actually in use per action before reporting violations.
- **`mergeable` is computed lazily: `UNKNOWN` is not a verdict — call `gh pr view <n> --json mergeable,mergeStateStatus` again (2-3 times, a few seconds apart) before concluding anything.** The list endpoint returns `UNKNOWN` for almost every PR on first ask (16 of 17 measured), yet the same PRs resolve to `CONFLICTING`/`DIRTY` on the second `gh pr view` within seconds — so "UNKNOWN" never means mergeable, and a child reporting `CONFLICTING` is not lying because the list said otherwise. Only when it stays `UNKNOWN` past three tries fall back to the compare endpoint: `gh api repos/R/compare/<pr.base.sha>...main`, intersect with `pulls/<n>/files` — overlap means main moved the same files and a rebase is needed.
- **`CONFLICT (add/add)` on hundreds of files means the PR branch has no shared history with main,**
  not that the change conflicts. A shallow `merge-tree` says `refusing to merge unrelated histories`
  for the same reason. Rebuild the branch from `origin/main` and re-apply the diff (or close as
  superseded) — never hand-resolve hundreds of add/add conflicts.
  **Before believing that, rule out your own shallow clone:** the same `rc=128 refusing to merge unrelated
  histories` and an empty `git merge-base` come from a depth-limited fetch of a PR head whose base commit is
  simply not present locally. `git fetch --deepen=3000 origin main`, or check `git cat-file -e <pr.baseRefOid>`
  first — if the base is missing, deepen once instead of declaring the histories unrelated. Verify per PR with
  `gh pr view <n> --json baseRefOid,headRefName` (same-repo PRs have `isCrossRepository=false` and a base on
  main's history).
- **A remediation plan is a snapshot, not a work queue.** Class lists stay useful; their counts go stale within
  hours on a repo this busy. One 13-workflow dependency class was 96% resolved by the time it was executed —
  fixed by a PR the same review opened, by peers, and by earlier work the plan could not see. Before working a
  class, re-derive it: for each member, read the current file on main and confirm the defect is still there.
  Report `verified open` next to `planned`, and never quote the plan's marker totals as current.
- **Triage a "dead endpoint" against the live internet before editing the code that calls it.** Log counts cannot
  distinguish the three cases that look identical in a finding table: (1) the URL is **already fixed** in code —
  grep the file, a previous fix often sits two lines above the stale reference; (2) the URL is a **test fixture**
  proving the tracker classifies 404s, so changing it breaks a test; (3) the host is **retired wholesale** — every
  route returns 410, which is a product decision (find a different data source), not a URL swap. Probe with a
  desktop UA and record path-404 separately from host-410. A cheap grep for the literal in `tests/` first saves
  the whole investigation.
- **When a log recommends a config fix, grep the repo for that variable before believing it is wired.** A failure
  message can advise `set COINALYZE_API_KEY` while **zero** workflow files reference any `COINALYZE*` name — the
  escape hatch the code suggests cannot reach the process even if the secret exists, so the "documented remedy" is
  part of the defect. One grep (`rg -l 'OLYZE' .github/workflows`) separates "operator forgot the key" from "no
  workflow ever passes it"; the fix is then env wiring in the workflows that reach the code, and it is safe while
  the secret is unset because the variable simply resolves empty.
- **A cross-workflow data handoff goes through the repo, so three independent things must be true.** The producer
  writes the file, the path is not `.gitignore`d (a global `**/data/<file>.json` rule plus a partial `!` re-include
  list silently drops output), and the file is actually committed by the producing workflow. Any one of the three
  missing produces the same `missing_file` marker in the consumer. Diagnose with §10 in
  `references/verification-recipes.md`; never patch the consumer first.
- **Never splice a long file by line index — restore and re-apply by exact string with counts.** Index arithmetic
  goes off by one the moment anything is inserted, and it fails silently on the second replacement. This broke a
  workflow file (ate the `jobs:` key) and a Python renderer in one session. Procedure: `git checkout -- <path>` to
  get back to a known-good file, assert `s.count(anchor) == 1` before each `s.replace(anchor, new)`, run
  `py_compile` (or a YAML load with a duplicate-key scan) after writing, and diff against `origin/main` to prove the change is only what you intended before committing.
  **A `str.replace` whose anchor no longer exists is a silent no-op, so read back the exact field you meant to
  change.** A cron edit wrote a comment asserting the new schedule while the replace had matched nothing — the
  claimed value was never in the file — and only the comment changed. After any scripted edit, re-read that field
  from the file you just wrote (e.g. `re.findall(r"cron:\s*'([^']+)'", body)`); never author a comment describing a
  change you have not re-verified, and state the measured before/after instead of the intended one.
- **A rate-limit class is usually one producer, and the arithmetic explains it.** Before fixing 40 workflows, measure
  concentration: 2,973 rate-limit lines reduced to **2,784 from a single workflow (94%)**, and only 9 lines fleet-wide
  mentioned any retry. Then count calls: two per-ticker requests over a 500-symbol list against a 60 rpm free tier is
  ~1,000 calls a run, so the 429s are arithmetic rather than bad luck — and every one is caught and logged as a
  warning, so the run stays green with an empty data leg. Fix with the provider's bulk endpoint where one exists
  (one call for the whole window, cached) and a pacer for the per-item endpoint that has none; prove it with a test
  asserting exactly one bulk call for a multi-item batch. Recipe: §12.
- **The published corpus page is hand-maintained static HTML and does not pick up your artifacts.** `index.html` has
  no generator and no manifest behind it, so a round's reports and reviews stay invisible to anyone reading the site
  while the repo looks complete. Check by fetching the page and grepping for each filename you produced; zero hits is
  drift, not a publishing delay. Add a section listing the round's artifacts (verify the filenames exist in the
  committed blob before pushing), and note to the page's owner that a small generator over `reports/*.md` would end
  the class — without unilaterally rewriting a page peers also edit. Recipe: §13.
- **Verify the DEPLOYED site after pushing corpus/site changes — the commit is not the publish.** GitHub Pages
  lags the push by tens of seconds, so a fresh `index.html`/`data/workflows.json` fetch right after `git push`
  still shows the OLD payload (skill practice: poll the live data endpoint in ~20s intervals until the new field
  or value appears — one deploy took 3 polls / ~60s — and separately confirm the live HTML carries the new
  column/filter/stat by grepping its served text). A verified commit + a stale page is still a failed rollout;
  only the live fetch proves the change reached the reader.
- **When you DO extend the static page, thread the data layer first, then the HTML, then validate the embedded JS.**
  A new column/filter (e.g. the disabled-workflow state) needs the field flowing through `data/workflows.json` (derive it
  from `meta.json.workflow_state` via the index build) before the hardcoded `<thead>` and the `render()`/`sortVal()`
  JS can consume it. Patch the JS with byte-level `s.replace(anchor, new)` + `assert s.count(anchor)==1`, then extract
  the `<script>` block and run `node --check` on it — a malformed embedded script is invisible to HTML linters and
  silently kills the whole table. **A CRLF file breaks every multi-line anchor:** the page carries `\r\n`, so an anchor
  containing `\n` never matches and the `assert s.count(anchor)==1` fails for a reason that reads like a missing
  string — read with universal newlines (`open(p, encoding="utf-8")`), write back with `newline="\r\n"`, then confirm
  the file's line count is unchanged.
- **A page that prints "regenerate, don't hand-edit" must not hand-type its own headline numbers — derive them at load, and derive every copy.** A static page's KPI cards drift against the very data file it fetches (active/disabled/not-in-Actions triple, verdict counts, scheduled vs non-scheduled): within one round two cards on the same page answered "how many non-scheduled" as 80 and 67, neither stating a basis. Fix shape: give each value an id, add one script that reads the data file the page already fetches and writes the values, mark every written element `data-derived="1"` so computed and typed are distinguishable, and keep the static values as the no-JS fallback. **Derive ALL copies, not a subset** — the same number lives in the hero card, the definitions table and a list item, and fixing the cards alone leaves the page contradicting itself inside one viewport, which is worse than being uniformly stale because it looks maintained. When the definition behind a number changes, change the label with it: a category bucket and a `schedule`-trigger count are different measurements, not a correction, and shipping the new number under the old wording creates a fresh unlabelled number. Prove the JS computes (harness in §13b), then prove the deploy (poll the live page). **A JS-only derivation leaves the no-JS fallback stale, and machine readers get the fallback, not the script.** The crawler that feeds this project's own agent prompts kept quoting the pre-fix literals for hours, because it does not run JS — a stale fallback is worse than none, since nothing can distinguish it from current text. So `--bake` the literals from the same JSON the script reads (rewrite each id-addressed element's text only, never its structure), and gate it with `--check` that fails when page and data disagree. **Put that self-test inside the tool, not in shell:** a heredoc at column 0 inside a `run:` block breaks the workflow file outright, and a `/tmp`-based shell fixture cannot be proven locally at all across an MSYS-to-native handoff — `--self-test` that copies page+data to a temp dir, verifies the clean copy passes, perturbs one literal, and requires a failure runs identically on Windows and Ubuntu. Watch the return-code polarity while writing it (`ok_before != 0` for success, not `not ok_before`).
- **A sweep `FAIL` severity is not a verdict.** The mechanical log-sweep flags signatures
  (`http_404`, `timeout`, ...) in logs; most FAIL rows still have 0% failure rate. Cross-check
  `failure_pct` and live runs before treating it as red.
- **Split every count by activeness before publishing it, and quote the ACTIVE column.** A scan that
  reads `WORKFLOWS/<slug>/workflow.yml` for every slug flattens the extension and loses the `.disabled`
  marker — the one signal that the file never loads. Same trap twice here: "38 below-floor pins" were
  100% residue in `.yml.disabled`/retired/draft files (the pin test globs `*.yml` and correctly never
  sees them), and "3 swallowed git pushes" were 2 comments describing the pattern plus 1 disabled file.
  Tag every finding with `meta.json.kind` and report `total / active`; read a comment line as a comment
  (skip `l.strip().startswith('#')`) before matching a pattern. When a published artifact turns out to
  be over-counted, open a CORRECTION PR with a `claimed | corrected | why` table — do not silently edit
  the numbers, because peers may already be quoting them.
- **The corpus repo can have no workflows of its own — check before assuming it is guarded.** The evidence
  layer that audits every other repo's CI had **no `.github/workflows` at all**, which is how merge-conflict
  markers reached 28 `meta.json` files and nothing failed: the markers sat inside string values, so
  `json.load` parsed every file and the page kept building from garbage until a human stripped them. Before
  relying on "the build would have caught it", verify a guard exists; if it does not, land one that fails on
  (a) any tracked `.json` that is not valid JSON and (b) conflict markers. **Two marker rules, because the
  shapes differ:** in a `.json` match the token **anywhere** — JSON has no legitimate reason to contain
  `<<<<<<<`, and the historical damage was inside a string, where an `^<<<<<<<` line-start regex reports the
  file clean (a first version of exactly that guard returned exit 0 on the real defect); in prose
  (`.md`/`.yml`/`.html`) match only at line start, because a report about the incident legitimately quotes
  the token inline and flagging it punishes the documentation. Ship the guard with a **CI self-test** that
  builds a hidden-marker tree and requires rejection, so it cannot silently regress to line-start matching.
  Keep the evidence-gap count (`GREEN_VERIFIED` rows citing no run id) **non-fatal** — print it and annotate
  the job summary; demoting those verdicts is a recorded decision, not a side effect of adding a guard.
  A tested implementation of all of it is `scripts/validate_corpus.py`; copy it rather than rewriting the
  line-start version that returned exit 0 on the real defect. It carries **four severities, not one**:
  invalid JSON and conflict markers are fatal (with the two marker rules above), index/meta **semantic**
  drift is fatal while `last_completed_run` lag is INFO, and both `review_divergence` (reviews vs published
  verdicts) and `review_staleness` (cited run vs current run) are INFO counts that also annotate the job
  summary. Keep that split when you extend it: a check that fails on ordinary collection lag gets muted
  within a day, and a check that only prints when something is already broken protects nothing.
  **A path filter that matches nothing is silent, so prove a widened filter with a commit touching ONLY the new
  path.** The corpus keeps per-repo state at `eltonaguiar/<repo>/_state/`, so adding `_state/**` matched no file
  and a commit editing just that ledger produced zero runs; the correction was `eltonaguiar/**/_state/**`. A commit
  that also edits the workflow file always triggers and therefore proves nothing — the prover must touch only the
  newly covered path, and success is a run appearing for that sha.
- **Mass-bumped verdicts hide missing evidence, and an existing `REVIEW.md` can itself be a scaffold.**
  Peers can flip many `meta.json` verdicts to `GREEN_VERIFIED` without writing `REVIEW.md` files, so
  count actual `latest/REVIEW.md` files rather than verdict tallies — then **open one**. Batch-written
  files are ~200 bytes restating "recent runs success" with no run id and no quoted log line, which the
  corpus's own rubric demotes to `PROVISIONAL_GREEN`. Measured once: 354 `GREEN_VERIFIED` rows, 347 with
  no run id, 350 with no quoted log line, median file 192 B. Coverage = files that cite **both**, so the regex is `48\d{9}` plus a fenced or backticked log excerpt, not `REVIEW.md` existence. Measured across the whole review layer afterwards: **433 documents, 404 citing a run id, 418 stating a verdict, 3 quoting a log excerpt, 2 meeting the rubric**, median document 909 B — i.e. the honest headline was 0.5% evidence-grade while the page advertised "86 stubs, each cites a log line". Two definition traps when you re-measure it: the word "log" appears in **97%** of these documents and proves nothing, so require an actual excerpt (fenced block or line-start blockquote — a backticked `meta.json` path is not one), and count from tracked files, or one local untracked review shifts the denominator and CI rejects the published figure. Publish the layer as its own measured JSON and render it on the page, rather than letting a hand-typed "N stubs" stand.
- **Read the review's own confidence line before promoting a verdict — "markers only" means candidate, not finding.**
  The review layer grades itself, and the grade is the triage filter. Measured across 140 `SILENT_FAILURE`
  reviews: **83 self-described "markers only" / "confirm the step depends on the failing call"**, and every
  one of those carried `confidence MEDIUM`, while the **57 that asserted without the caveat** carried
  `confidence HIGH` — and only **38** of those sat on rows published `GREEN_VERIFIED`. So size a promotion by
  the HIGH-asserting subset, not the verdict count (140 → 57 → 38). Read one review body end to end first: its
  caveat sentence and confidence word are the difference between "this workflow silently failed" and "this log
  contained a signature that may be benign". Promote the confident set after confirming its dominant class
  against the workflow itself (a `module_not_found` flag is only real once the job's install step and
  `PYTHONPATH` have been read — see `gha-audit`); keep the MEDIUM set as candidates and say so in the note.
  Applied blindly, the raw count would have rewritten 140 verdicts to fix 38.
- **A review is evidence about the run it read — check its recency before believing it, and the current file
  before reporting it.** Measured across 420 workflows holding both a review and a `meta.json`: only **150**
  reviews cited the run the index currently listed, **267 (64%)** cited an older, superseded run, and 16 cited
  none. So a flag set can be evidence-grade and out of date at the same time. Measured consequence: 38
  HIGH-confidence `SILENT_FAILURE` flags on rows published `GREEN_VERIFIED` came down, on inspection against
  the current files, to **3 live defects and 35 stale flags** — seven of the nine dependency flags had been
  fixed by a peer's sweep the day before and survived only in the older logs the reviews had quoted. Two
  habits before acting on any log-derived flag: **grep the repo's `updates/` notes for a peer fix covering
  that class** (the corpus rule is *do not re-report; document as fixed*, and a `updates/*-gha-*-deps.md`
  file often already lists the workflows and packages), and read the **current** workflow file's install
  step and `PYTHONPATH` instead of the log line. **Read it; do not substring-match it.** A file that
  documents its own bug contains the bug's token: testing `"transaction_costs" in yaml` matched the
  explanatory comment *introducing the fix* and was read as confirmation that the import was handled, so a
  defect already fixed eleven hours earlier was carried as open for two more cycles. Match the construct
  (`^\s*(from|import) X\b`, the actual `pip install` line), skip comment lines, and prefer parsing the YAML
  to grepping its text. **Then date the file against the review**: `gh api 'repos/O/R/commits?path=<workflow>&per_page=1'`
  gives its last-change timestamp — if that is later than the run the review cites, the flag is void by
  construction and no further checking is needed. That one call retired all three of the false "still open"
  reports in a session; skipping it is what made them look live. Compute staleness mechanically — `cited run id` vs
  `meta.last_completed_run.id` — and carry it as a **non-fatal** count in the guard: re-reviewing two-thirds
  of the corpus is a work item, not a lint failure, and a stale review must never be promoted to a verdict.
- **When the published page and `INDEX.json` disagree on verdict counts, an evidence file decides — never
  sync the page to the index by default.** The two can differ by an order of magnitude (page 418
  `PROVISIONAL_GREEN` / 2 verified vs index 44 / 354) because the page is hand-maintained and the index is
  derived. Read one `REVIEW.md`: if it cites nothing, the conservative page number is the honest one and
  the index is the overclaim, so demote the verdicts first and regenerate the page second. Doing it in the
  other order republishes the overclaim with a fresh timestamp on it.
  **Check the DIRECTION of every disagreement before choosing which side to trust.** Reconcile per slug and
  tabulate `page | index`; if every difference runs one way (all `SILENT_FAILURE`/`COST_DEFECT` →
  `GREEN_VERIFIED`), the drift is a promotion, not collection lag — and "rebuild the page from the index"
  would publish unearned greens. When the direction is mixed, it is ordinary staleness and a rebuild is fine.
- **Gate every surface that renders a number, not just the authoritative file.** Two gates are needed, and
  each catches a different half: (1) `INDEX.json` verdict vs the workflow's own review documents, and (2) the
  file the page actually fetches (`data/workflows.json`) vs `INDEX.json`, per slug. Gate (2) is the one
  usually missing — a repo can pass "index agrees with its reviews" while the published page renders a
  different, older file. Implementation rules that matter: match on the workflow's **stated** verdict and
  require `GREEN_VERIFIED` to be absent from the review before calling it a contradiction (a first pass that
  flagged every document *containing* a defect token produced **120** false contradictions, including reviews
  that had corrected themselves to green; the strict rule gave **11**, matching the promotion commit's own
  count); baseline the known-debt slugs in a JSON file with a reason per entry so the gate is **green on
  recorded debt and red on new drift**; make an **unparsable baseline exit non-zero** rather than silently
  disabling the gate; and prove both directions before landing (baseline in → exit 0; remove one entry → exit 1 naming exactly that workflow). **Verdict parity is not state parity.** The two surfaces can agree on every verdict while disagreeing about how many workflows are active: measured once, `INDEX.json` said 407 active / 15 disabled_manually while the page's `data/workflows.json` (refreshed from the live API) said 385 active / 36 disabled — 22 rows apart — and the gate stayed green because it only compared `verdict`. Whatever field you publish, gate that field; when the two files share a schema, compare every semantic field (`verdict`, `workflow_state`, `priority_quadrant`, `event_type`, `category`) and let `last_completed_run` lag stay informational. Resolve disagreements by asking which side has an independent source — the live API outranks a derived `workflow_state`, which is why the page file was current and the index stale.
- **A state VALUE is a vocabulary, not a constant — count the family, and normalise it in every consumer, not just the gate.** Two writers publish the same field with different spellings: `INDEX.json` says `disabled_manually`, the page's `data/workflows.json` is regenerated with a bare `disabled`, and GitHub's own API also emits `disabled_inactivity` / `disabled_fork`. Comparing one exact string is a silent zero, not an error: the page's script did it in five places, so a JS-enabled reader saw `389 active · 0 disabled · 23 not in Actions`, an empty disabled filter and a fallback badge while the baked static text beside it said 45. Fix at three layers — a `wstate(r)` helper that maps any state starting with `disabled` to one label and is used by every filter/count/badge in the script; counters that test the prefix, never `==`; and a parity gate that NORMALISES existing synonyms (so a relabel does not fail the build) but fails on a genuinely different state, a row present on only one side, or a row-count mismatch. Then prove it in a real browser against a cache-busted URL — the CDN served the pre-fix HTML for minutes after the push, so `typeof wstate === 'function'` plus a nonzero disabled count is the only proof the consumer was fixed.
- **Reconcile an inventory to the live API by ADDING the rows it knows about — never by adjusting the published counts.** Three surfaces disagreed about how many workflows existed (page 400 active, INDEX 407, peer-refreshed page file 385) because 13 live workflows had no corpus row at all: 4 GitHub-managed (`copilot`, `dependabot-updates`, `pages-build-deployment`, `update-graph` — platform artifacts with no YAML) and 9 registered-but-absent-from-main (4 active + 9 disabled was EXACTLY the 385→389 / 36→45 gap). Create a minimal `meta.json` per missing row carrying `workflow_state` from `/actions/workflows`, an explicit `kind` (`github_managed` | `dark`) and a `verdict_note` saying there is no job code to extract, then rebuild — the counts then reconcile to the API exactly (457 rows = 434 registered + 23 not-in-API). Do not write "exists on main but GitHub does not register it" without a contents-API check: two such filenames turned out to be 404 on main too, i.e. residue, and the sentence was wrong before it was published.
- **A gate over an append-only corpus must fail on LOSS and only warn on GROWTH.** Peers add review documents and logs continuously, so a strict equality check goes red every few minutes for the healthiest possible reason and trains everyone to ignore red. Split the diff by direction: fewer items than published → `::error::` exit 1 (evidence disappeared — that is the defect worth a red build); more items → `::warning::` naming the deltas and telling the reader to re-run `--write`. Inverting a gate's rule obliges you to rewrite its fixture in the SAME commit: the artifact self-test still added a file and required a non-zero exit, so CI failed on the gate's own test while the real check was green.
- **The copy-paste agent prompt is a data surface, and it is the most expensive one to leave stale.** The prompt block on the page told every agent, in a "REALITY CHECK (do not re-derive)" line, that job code and run/job JSON were NOT extracted and that there were 0 evidence-grade reviews — while the corpus held 444 stored `workflow.yml`, 414 run/job JSON pairs and 24 rubric-grade reviews. An agent that believes it re-extracts what already exists and skips the evidence that does; it also overrides the page, because the prompt is what gets pasted. Bake its numbers from the same JSON as the cards (give each one an id) and re-bake the prompt whenever the data moves.
- **Recipe for this whole chain** (id-addressed baking, parity gate with self-test, growth-vs-shrink diffing, live-verification including the Pages cache): `references/data-surface-gates.md`.
- **Gate the record against the artifact it describes, not only against the other published surface.** `build_index.py`
  copies `triggers`/`crons` out of `WORKFLOWS/<slug>/meta.json` instead of parsing the YAML, so a wrong record stays
  internally consistent forever and nothing re-derives it: the corpus's largest cost item (14k min, ~55% of wasted
  minutes) sat filed as non-scheduled while the `latest/workflow.yml` in its own folder carried
  `cron: '17 */4 * * *'`. Compare every INDEX row to that stored YAML — and patch the single record when it is wrong
  rather than re-running the index build, which rebuilds every verdict from the metas and manufactures new
  INDEX-vs-review contradictions the task never asked for. Two parser traps make a naive gate lie in the OPPOSITE
  direction by reporting a plainly present trigger as missing: **YAML 1.1 turns a bare `on` key into boolean `True`**,
  and a third of the stored files carry it quoted as `'on':`, so accept `on` / `'on'` / `"on"` / `true` / `'true'` /
  `"true"`; and **strip comments before counting crons**, or a commented-out schedule inflates the count (a first
  version reported 15 mismatches, 14 of them its own comment noise, leaving one true hit). Separately, **a comment line inside the `on:` block must be SKIPPED, not read as the
  block's end**: a scan that stops at the first column-0 line makes a scheduled workflow whose note sits between
  `on:` and `schedule:` parse as having no triggers at all, so a workflow you just annotated starts reporting as
  drift against itself. Comments are legal YAML anywhere inside a block; only a non-comment column-0 key ends it. Test the tempting hypothesis
  before filing it: the quoted key was NOT a collector blind spot — 23 of 24 quoted-key workflows had correct `crons`,
  so it was one stale record, not a systematic bug. Recipe: §14.
- **A published figure must describe the published artifact — count `git ls-files`, never the working tree.**
  A directory listing includes untracked leftovers, so a public claim can describe evidence no reader can clone: a
  corpus page advertised 39 PR folders while `git ls-files` tracked **three entries** under `PRS/` (one PR directory
  and a README) — the other 38 had never been committed. This is the sparse-checkout mistake mirrored: measuring too
  little reports "no consumers", measuring too much reports evidence that was never published, and both produce a
  confident number about the wrong population. Build every artifact counter over tracked paths
  (`git ls-files -z -- <repo-rel>`), record the basis inside the published file, and let CI catch you — the first
  version published `pr_folders: 39` and CI rejected it within seconds with `recorded 39 measured 1`. Two traps in the
  repair: the tool must resolve a git binary portably (try `CORPUS_GIT`, then PATH, then the standard Windows install
  path — a host shell can have a wrapper on PATH that raises `PermissionError` while CI requires plain `git`), and the
  fixture self-test must `git init` a real repo AND **commit** the mutation, because an untracked added file must leave
  the check green — that property is the whole point. **Put the definition in ONE module once a second tool needs it.** A per-tool fix does not survive the next tool: the artifact counter was corrected to count tracked files, and the review counter written the same afternoon reintroduced `os.walk`, so CI rejected the published figure with `slugs_without_review recorded 24 measured 23` — an untracked `WORKFLOWS/<slug>` directory counted as real. A shared `tools/corpus_files.py` exposing `tracked_files(root, repo)` plus a portable `git_exe()` (try `CORPUS_GIT`, then PATH, then the standard Windows install path) is what makes "contains" mean one thing corpus-wide; without it the second tool reproduces the first tool's bug on the day it was fixed. **Never put a volatile field inside a compared document:** adding `generated_at` to the published counter made `--check` fail forever, because the comparison covers every key and a timestamp differs on every run by construction — exclude volatile keys (`schema`, `generated_at`, `basis`) from the staleness diff, so the comparison covers the counts (the claim) and not the moment they were taken. Recipe: §14f.
- **A green job is not a green step — confirm the step you added actually RAN.** A failing earlier step leaves every
  later step `skipped`, and `skipped` renders as "not failed" in both the UI and the rollup, so a guard you just wired
  in reads as present and green while never having executed. Read the run's `jobs[].steps[]` for your own step's
  conclusion, not the job's. The blocker is usually someone else's red: the corpus's verdict gate had been failing for
  an hour from a peer commit, which is why two freshly-added steps were skipped on their first attempt to prove
  themselves.
- **A `::warning::` with a space before the colons is inert.** GitHub parses `::warning::message` only; `echo "::warning ::text"`
  prints plain log text and never becomes an annotation, so a watchdog's alarm is invisible even when it fires. Grep any
  workflow you touch for `::(error|warning|notice) ` and fix it — a one-character-class change with no behaviour risk.
- **A page's data file has a SHAPE that is part of its contract — read the top-level type before overwriting it.**
  `data/workflows.json` looks like a row list but is a document (`schema, repo, derived_from, counts, verdicts,
  quadrants, event_types, cost_totals, workflows`); writing back the bare list dropped every aggregate block the page
  reads and the gate that compares it died with `TypeError: list indices must be integers` instead of a useful message.
  Before rewriting anything a UI fetches: `json.load` it, print `type()` and `list(keys)`, and rebuild by copying the
  whole document rather than a filtered slice. When two surfaces share a schema field-for-field (INDEX and the page
  file did), verify key parity in both directions and then copy one to the other — parity becomes structural instead
  of hand-maintained.
- **"No consumer" requires a whole-repo search with the exact filename — a local grep on the stem is not evidence.**
  A sparse checkout omits whole trees, so a local miss is an unanswered question; use
  `gh api '/search/code?q="name.json"+repo:OWNER/REPO'` and search the literal with its extension and quotes, because
  a bare stem matched 22 times of which **19 were a Python variable** of the same name while the file itself matched 6.
  State the scope of any negative ("not found in the paths I hold") — the same method that refuted two "unread output"
  claims confirmed three others.
- **A cadence is justified by a consumer, not by a name — and "clean" is only good news from a detector proven to fire.**
  Before proposing any frequency cut, separate three silences: the check **cannot fire** (dead — zero flags prove nothing,
  so find its negative test first: a selftest asserting the failure path is the only thing that distinguishes dead from
  clean, which makes a gate without one indistinguishable from a disabled gate); the check **fires clean** (the data
  passes — keep it and say so); and the check's **red has no audience** (it works but nobody sees it — fix the *channel*,
  e.g. surface one line where the output is read or wire a `needs:` edge, never cut the cadence). Trace each committed
  output to a reader with §14d before calling it waste: an output consumed by a runtime dashboard fetch or copied into a
  published `_site/` is a consumer even when no Python file mentions it. Do not defend an hourly validator by its run
  count either — the defensible argument for trimming one is cost and queue contention, not "nobody reads the file".
- **A verdict file committed only on success publishes a stale green, so a gate can fire regularly and still look
  dead to every consumer.** Measure the failure rate before writing a validator off: one such gate looked like pure
  waste (its artifact had no reader, peer-confirmed) but **5 of its last 40 runs were RED** at a median 8.9 min,
  hourly, correctly paired with its hourly producer. The mechanism that hides it: a RED run exits before its commit
  step, so the committed verdict keeps describing the last GREEN run and every reader — dashboard, reviewer, the
  next agent — sees "fine". The defect is therefore in the publish condition, not in the reader: when an evidence
  file is written from a pass-only path, any consumer must also compare its AGE, or the more often validation
  fails the more confidently the record reads clean. Keep the two claims separate in the report — the *workflow* is
  a gate (it fires), the *file* is an artifact (it is unread) — and do not propose a cadence cut for a validator
  whose cadence matches its producer's.
- **"No reader" and "no rows" are different defects, and they take opposite fixes.** Build the map by testing each
  producer's committed paths against the ingest modules, the page template/JS **and every other workflow YAML, with the
  producer excluded from its own search** — a `git add <path>` line matches the basename, so a naive "does anything
  mention this file" test reports 40 of 40 as consumed. Then classify what genuinely nothing reads by opening the file,
  not by its size: **emits nothing** (a green scheduled run committing `total_raw: 0`, `status: "EMPTY"` from N symbols x
  M strategies), **gate blocks everything** (`total_raw > 0` but `quality: 0`, with the reason in its own
  `live_performance_note`), **real rows nobody reads** (wire it — the only case plumbing fixes), and **declared but never created** (the `git add` path does not exist in the repo at all — raw-fetch `raw.githubusercontent.com/<owner>/<repo>/main/<path>` before filing it, because a `git add <path> || echo "no changes"` line tolerates an absent file, so the path never enters history and there is nothing to fix or stop; four of seven "unread committed outputs" in one pass were 404 on main, and reporting them as waste was a false finding that had to be retracted). Wiring an empty emitter adds
  zero rows, and "fixing" a gate that is refusing rows at a poor win rate makes the published book worse — so never file
  the result as one plumbing problem. Attribute counts to **named workflows, not files**: a prior file-level orphan scan
  of 43 files sat unactioned for months because no one owned it, while 26 named producers is a work queue. Grep `docs/`
  for an existing orphan/consumer scan before reporting the class as new. Recipe: §14g.
- **Answer "can frequency be reduced?" from the load mix and cost per commit, not from the top-frequency list.**
  Bucket a bounded window of recent runs by `event` (schedule / pull_request / push / dispatch) and count distinct
  `head_sha`: a 300-run sample can average 3.1 runs per commit while every commit touching workflow files costs
  **10-16**, one per guard workflow — so what a fix commit buys is fan-out, not cron cadence, and the crons are often
  the only thing making the pipeline run at all. Never derive the share from `/actions/runs?created=<date>&event=<e>`
  plus `total_count` — per-event totals can sum to twice the unfiltered total. State the window with the number, and
  check a config-shaped hypothesis against the config before naming it: the guards usually *do* carry `paths:` filters
  (12 of 14 measured), which means the load is genuine code traffic and a "missing filter" finding is wrong. When
  fan-out dominates, the lever is one workflow with parallel jobs — propose it, never land it, because separate
  required-check badges are a merge-policy decision. Also read the commit stream itself before blaming config: two
  agents can push the **identical** change minutes apart (same message, same files, same +/- counts), and a duplicate
  commit bills the full guard fan-out twice — diff `files[]`/additions/deletions across suspected duplicates before
  calling it a workflow defect; it is a scheduling defect. Full recipe: `ci-throughput-and-blind-gates` →
  `references/cost-accounting.md` §9.
- **A multi-cron workflow does DIFFERENT work per cron, so frequency is per-cron, not per-workflow.** Each
  schedule line can gate a different step via `github.event.schedule`, so a workflow's summed runs/day mixes
  unrelated jobs: one scanner's 176/day decomposed into 144 scans + 8 resolves + 24 deploys of a PHP endpoint, and
  deleting the hourly line to "save 24 runs" would have stopped the deploy silently. Compute per-cron rates, grep
  `github.event.schedule` to map cron → gated steps, and propose cuts at the job level only. Then verify the saving
  in production before claiming it: a content-hash deploy gate modelled as "skips most of ~86 runs/day" kept
  deploying because two of its ten sentinels were bot-regenerated hourly — quote the observed skip:deploy ratio,
  never the modelled one.
- **A job's own commit message is a free time series for "did this do anything".** A resolver that exits
  successfully while resolving nothing writes `resolved 0 picks` into every commit — 153 of 153 runs across six
  days. Read that string across runs before reading any log, and when it is uniformly zero check which TABLE the
  command targets: a missing `--table` pointed the resolver at a 1,015-row table while the 107,706-row table the
  DB-health check kept flagging was never touched. Accept the fix on the run's own counters (`Resolved: 4920`, with
  the table named in the line), not on the green badge.
- **An unread artefact rewritten on every run is repo bloat, not merely a dead output.** A 64 KB JSON carrying
  `updated_at`, committed by a 28-runs/day workflow, added ~1.8 MB of new history daily to a repo already at 380k
  commits — and nothing read it (0 hits across 3,204 code files, the dashboard template/JS and the payload
  generator; no other workflow uploaded it either). Weigh an unread output by size × commit frequency before
  calling it harmless, and fix it in one line: drop the path from the `git add` and keep writing the file to disk,
  so a future consumer does not need it resurrected from history.
- **A summary line must report the baselined count, never print "agree" over known disagreements.** A gate
  that said `444 page/index verdicts agree` while 10 of them were baselined as *differing* is the same defect
  the gate exists to catch, one level up. Print `compared=N, baselined_as_drifted=M` and emit a `::warning::`
  naming M — with a nonzero baseline, "OK" means "no NEW disagreement", not "agreement”.
- **A green badge is not evidence, and a green masked step can log the null it should have failed on.** A step
  under `continue-on-error` / `|| true` reports success while failing (SILENT_FAILURE class), so read the log and
  check the VALUE the step printed, not only its conclusion: `Challenger rank: N/A/?` inside a green run means the
  step wrote nothing, and the cause is usually the code reading a top-level key while the endpoint nests the data
  (`d['challenger_rank']` vs `d['challenger']['rank']`) behind a bare `except: print('Parse error')`. Fix shape for
  a writer/deploy mask: parse both shapes, `sys.exit(1)` when the value is absent or `ok != true`, drop
  `continue-on-error` and any `|| echo "...skipped"`, and un-mask `pip install ... || true` on the same step. Only a
  step whose output genuinely nothing reads (a cache warm) keeps its mask, annotated `# silent-ok` with the reason —
  never silence by leaving the mask unexplained. Prove the fix on the merged sha by re-dispatching: the acceptance
  evidence is the log line now carrying a real value, not the run's green checkmark.
- **A peer agent's audit report is a claim set, not a census — re-enumerate before repeating a number.** Six checks
  retire most of it: (1) rebuild the population and reconcile its totals with its own narrative — a report whose
  tables summed to a third number and whose workflow/failure/in-progress counts were each off by a rounding-free
  margin was wrong on all three; (2) fetch each claimed failure's run for that workflow and take the **newest** one,
  not the one cited, because a fix usually lands after the run a report quotes; (3) a `cancelled` run is not a
  success, however the report ticks it; (4) a verdict word such as `GREEN_VERIFIED` stamped across hundreds of rows
  from badges alone is a category error — that verdict needs run + side effect + no masked failure; (5) read the
  failing file at the run's head and again at current main before calling a defect open; (6) list what the report
  never mentioned — the one failure it omitted is often the only one still red.
- **An `event=schedule` enumeration cannot see a workflow's newest run.** A workflow's latest run may be
  `push`/`pull_request` — including a zero-job phantom from a branch — so a schedule-scoped sweep and the workflow's
  own page disagree about "latest" without either being wrong. State the event window you counted, and compare both
  views before reporting a workflow's current state.
- **Do not let parallel review children over-scan.** Each child gets its own work slice; give
  each a distinct model route (`option`) so a failure is attributable, and have the child state
  which model it ran. Keep `output_schema` shallow; Windows paths with backslashes break the
  delegate payload JSON — use forward slashes.
- **Backslash-escaped quotes inside a task's embedded jq/format strings break the whole batch —
  emit `@tsv` (or no braces) instead of `"\(.field)"` frames.** The delegate layer parses the task
  array as strict JSON; `"` sequences inside the goal text are rejected with `Invalid \escape` before
  any child spawns, and the attempt fails like a malformed request rather than a child failure. When a
  child must format `gh api --jq` output, specify the jq expression as a bare `@tsv` list
  (`[.id,.conclusion,.event,.created_at] | @tsv`) or leave quoting to the child — never hand-build
  escaped quotes into the JSON payload.
- **Provider quota is the first wave-killer.** A child failing with `HTTP 429: N keys are
  paused by provider free limits` is pool exhaustion, not a task fault. Swap that child to a
  DIFFERENT pinned route (the working routes differ per day; list children to see which model a
  child still actually ran and reuse that family — switching between two models of the SAME
  paused family (e.g. qwen3.7 → qwen4-max) is no fix and will fail again). A separate failure
  class is `HTTP 400 ... over the free limit of N tokens` — the child's accumulated context
  outgrew the free tier, so re-dispatch on a longer-context model, or shrink the payload.
  **Never re-dispatch the SAME task unchanged on the SAME model/provider after a 429** — the
  identical failure repeats verbatim (in one wave the same task died on 429, then on 400, on
  the same route); the only valid moves are a different model family or in-parent completion.
  If the pool keeps refusing across several families, STOP dispatching and finish the outstanding
  slices in-parent with the batch recipe in `references/in-parent-batch-review.md` — it is
  cheaper than cycling dead waves.
- **A child that returns uniform templated "unverified" verdicts for its WHOLE slice had no
  corpus/tool access — discard it wholesale, do not apply its verdicts.** When every item in a
  child's slice comes back `PROVISIONAL_GREEN` with the identical string (`Local meta.json and
  GitHub CLI unavailable; workflow runs unverified`), the child ran in a sandbox without the
  corpus or gh; its "review" is noise, not coverage. Your in-parent batch verdicts for those
  workflows stand. Distinguish this from a child that read live logs and failed to find runs
  (a real NEVER_RAN/PROVISIONAL signal) — the tell is the per-item string being byte-identical
  across the whole slice.
- **Wave results correct the parent's run-conclusion verdicts — reconcile after the batch lands.**
  An in-parent batch marks GREEN_VERIFIED from `gh run list` conclusions alone; a child that
  actually reads logs will find masked steps (`|| true`, continue-on-error) and downgrade those
  to SILENT_FAILURE, or find disabled/residue files and downgrade to BY_DESIGN/PROVISIONAL.
  When the wave returns, apply the log-level child verdicts for the workflows the child actually
  read (evidenced by cited run ids/log lines), even where they contradict your batch — in this
  session that flipped 23 verdicts (7→14 SILENT_FAILURE). **Treat a child's "already on main" as a hypothesis and test it per file.** In one six-child batch, four
  children were wrong about whether their PR had landed, in both directions: two said "not merged" when
  `main` carried the change, two said "merged" when the test file was a 72-byte stub. Check the specific
  file on main for the specific construct (`git show main:<path>`, or the contents API), not the PR's
  status. **And check cadence, not just presence** — a cron line that differs from main's is not a
  duplicate: one PR would have changed a workflow from `41 */2 * * *` (12 runs/day) to `41,11 * * * *`
  (48/day) while both sides "contained the schedule". "Already on main" and "safe to merge" are different
  questions. Rebuild INDEX after reconciliation,
  not before.
- **`.disabled` / `.retired` / `.draft` residue errors `gh run list --workflow <file>` with
  "could not find any workflows named X" — that is the BY_DESIGN signal, stop retrying.** The
  file is not registered with the actions/workflows API (`meta.json.workflow_state=not_in_api`),
  so it can never have runs; classify BY_DESIGN (residue) and move on. Do not burn three retries
  on a slug whose meta already says `not_in_api` — check `workflow_state` first and short-circuit.
- **`?workflow_id=` on `/actions/runs` is silently ignored by this repo/API — sample per-workflow instead.**
  `gh api repos/R/actions/runs?workflow_id=<id>` returns a repo-wide snapshot, not the requested
  workflow's runs, so per-workflow counts/conclusions built from it are wrong. For a per-workflow
  window use `/actions/workflows/{id}/runs` (`gh api repos/R/actions/workflows/<id>/runs?per_page=N`),
  one call per workflow — and that response NESTS the list, so `--jq '.[0]'` silently yields nothing; the row is
  `.workflow_runs[0]`. An empty result from a per-workflow query means the jq path is wrong, not that the
  workflow has no runs. This was why a 456-workflow deep audit looked like it ignored the filter and
  had to fall back to the per-workflow endpoint.
- **`total_count` ignores the `status` filter, and a `queued` run can be an uncancellable orphan.**
  `?status=in_progress&per_page=1` reported `total_count: 67` while listing the same filter with `per_page=100`
  returned **17** runs — the filtered list is the truth, so never quote `total_count` as backlog size. Separately,
  four runs read `status: queued` for 44 h with **zero jobs**, `POST /actions/runs/{id}/cancel` answered **409
  "Cannot cancel a workflow run that has not been queued yet"**, and all four workflows had run successfully many
  times since. Treat a queued run as real only when jobs are attached and its age is plausible for that workflow;
  otherwise it is an orphan record that makes every queue metric permanently nonzero. **The same endpoint
  truncates a file read:** above 1 MB `/contents` returns `content: ""` with `encoding: "none"` while `size`
  stays truthful, so the decoded "0-byte file" is a truncation and any hash comparison built on it is wrong —
  that is how a working deploy got reported as a failed publish. Fetch raw bytes
  (`raw.githubusercontent.com/<owner>/<repo>/<ref>/<path>`) or `/git/blobs/<sha>` before comparing anything.
  Traps, commands and the quota-free consumer-index recipe: `references/github-api-truth-traps.md`.
- **When a deep-audit report arrives (peer-generated or scripted), reconcile it against kanban coverage
  before creating any fix cards.** Map each claimed defect to the board by grepping task titles for the
  workflow/defect name — most findings are already carded (ready, running, or done), and re-creating
  them duplicates work the dispatcher already owns. Only create a card for a finding with NO existing
  coverage, and verify the defect is still present on main (read the live file) before carding — an
  audit report is a snapshot; its "suspected fixes" may already be landed. Report the mapping
  (finding → existing card, or finding → new card) rather than the raw list.
- **Verify what a large "N reviews" PR actually carries.** A PR titled as adding hundreds of
  reviews may be a corpus migration (re-vendored tree) with only a handful of real REVIEW.md
  files. Before merging or quoting it, count REVIEW.md files in its head branch
  (`git ls-tree -r --name-only FETCH_HEAD | grep REVIEW.md`).
- **After merging, "the latest run is still red" proves nothing — check the failing SHA is on main.**
  The newest runs of a busy workflow are routinely on DIVERGENT branches (peer pushes, bot branches,
  abandoned fix branches): `compare/<merge-sha>...<failing-sha>` reports `diverged` with a non-zero
  `behind_by`, and fetching the file at that sha shows the pre-fix content. Twice here a red "latest
  run" was an old branch still carrying the bug. Order of operations: (1) `gh api repos/R/compare/<merge>...main`
  — if `behind: 0` the merge is main's tip; (2) fetch the edited path at the failing sha and confirm the
  fix is absent; only then (3) dispatch `gh workflow run <file> --ref main` and read that run, because a
  push run may never have run on main at all. Mark GREEN_VERIFIED off that dispatched run's id, not off
  the merge badge and not off a branch's run.
- **A merged fix is not verified until a run on the merged sha completes success.** Record that run id
  in the REVIEW.md evidence; a green PR check on the pre-merge head does not count. On a cron-driven workflow
  whose next tick is minutes away, wait for that tick instead of dispatching — the scheduled run is the
  real-world observation, a dispatch only races it, and the tick carries the fix's effect (a commit that should
  no longer contain a dropped path) as well as its exit status. Name the UTC minute being waited for, and while
  it has not arrived report the change as **pending validation** with the run still to come — never describe a
  landed commit as a landed fix.
- **A closed card's quoted verification SHA is not proof of the fix — fetch the file at that SHA and
  confirm the change is present.** Workers can close cards on a local `--verify` pass while the live file
  is unchanged (observed twice in one session: ml-Battleground-retrain still on Python 3.10 with
  `scikit-learn>=1.9.1`, workflow-lint ratchet baseline untouched), and the cited commit can be an unrelated
  auto-data commit (behind main by 19). Canonical acceptance: (1) read the file on main and confirm the
  fix's markers (`python-version: "3.12"`, the pin, the removed baseline entries); (2) compare
  `main...<cited-sha>` — `behind_by > 0` means the cited sha is not even main's tip; (3) require a run on
  the merged sha, not on a branch dispatch. Never accept a card as done on a local dry-run alone.
- **Do not fight the local git worktree on this corpus.** A path that exists in two case-variants
  (e.g. `.claude/skills/.../SKILL.md`) collapses on case-insensitive NTFS, so checkout leaves the
  worktree permanently "dirty" and `git rebase`/`git merge` refuses. Verify conflict reality via
  `gh api repos/<repo>/contents/<path>?ref=<sha>` on both sides, and compute merges in-memory with
  `git merge-tree --write-tree <main> <head>` — never burn wall-clock on worktree recovery.
  Do the work in a **detached worktree cut from `origin/main`** (`git worktree add --detach <dir> origin/main`),
  never in the shared checkout a peer agent may be rewriting under you.
- **Rebasing a conflicted PR yourself: re-apply the PR's own patch, then force-with-lease against a ref you
  actually have.** Steps that work: worktree on `origin/main`, `gh pr diff <n> > pr.patch`,
  `git apply --3way pr.patch` (the small PR-file hunks conflict; the auto-data noise does not), resolve by reading
  the conflict (take the PR side when main's side is the older guessing fallback), run the PR's guard test and
  `py_compile`, then push to the PR's head branch with `--force-with-lease`. **The lease needs a local
  remote-tracking ref for that branch:** `--force-with-lease=<branch>:origin/<branch>` fails with
  `cannot parse expected object name` when the branch was only ever fetched as `pull/<n>/head`. Fetch it into an
  explicit ref first (`git fetch origin <branch>:refs/remotes/origin/<branch>`) and lease against that path.
- **The repo's pytest suite needs `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1` on this host.** A third-party plugin
  (seleniumbase) registers `--browser` and clashes with another plugin at collection time, so pytest exits before
  running a test; the env var loads only the repo's own plugins and the file's tests then run. Report the guard
  test's pass count, not the plugin error, as the verification.
- **Corpus `meta.json` carries `workflow_state`** (active / disabled_manually / not_in_api)
  sourced from `actions/workflows` API — that is the authoritative disabled flag; `.disabled`
  filename counting is not.
- **The corpus archive of `latest/workflow.yml` drifts from live main.** After an upstream fix
  merges, the archived YAML can still show steps main deleted (e.g. retired mutation steps masked
  with `|| echo`), so a review of the archive can flag ghosts and report whole steps that no
  longer exist. When verifying a workflow whose live definition may have changed, fetch the raw
  live file (`gh api repos/R/contents/.github/workflows/<file> -H Accept:.../raw+json`) and
  review THAT, and resync the archived YAML so the corpus stops showing deleted steps.
  Drift is not only ghost steps: whole entries can name files that no longer exist. Measure it
  against the directory listing before quoting any archive-derived count —
  `gh api repos/R/contents/.github/workflows?ref=main --jq '.[].name'` versus the archive's slugs;
  one capture was ~8% off (35 archive-only entries for deleted files, 2 branch files absent from
  the archive). **A census over the archive is a claim about the capture commit, not the repo** —
  "N workflows lack a timeout", "M publishers lack concurrency", "K mask steps with
  `continue-on-error`" all describe that commit. Two fixes derived that way were phantoms, caught
  only because the patch anchor failed to match; re-read the file on the branch and confirm the
  property is genuinely absent before editing.
  **A gate that compares the record against the archive is blind while BOTH are stale, so refresh the archive
  before trusting any zero it reports.** Measured once: 180 of 417 stored `workflow.yml` differed from the file on
  main (a 16-file random sample differed 16/16), and the consistency gate reported **0 mismatches** the whole time
  because it compared `meta.triggers` against those same old copies. After the refresh the identical gate found 5
  real drifts at once — workflows whose recorded `schedule` no longer existed in their own file — so rows the page
  counted as scheduled had none. Refresh with a blob-filtered sparse clone rather than N API calls
  (`git clone --depth 1 --filter=blob:none --no-checkout`, sparse-checkout `.github/workflows`, checkout: 424 files
  in ~2 s), copy every file whose git blob sha differs, and record `sha256`, `bytes`, `git_blob_sha`, `captured_at`
  in `evidence.workflow_yml` so the next reader can tell a refresh from a capture. Then make the record derived:
  a `sync_triggers_from_yaml.py --check` that imports the gate's own parser (so the two cannot disagree) and fails
  when a meta drifts from its file. Recipe: `references/github-api-truth-traps.md`.
- **Reviewing a peer's snapshot-derived analysis: re-run THEIR tool against `origin/main` and diff the
  sets by direction.** Do not argue the number from your own regex — load the peer's script, repoint its data
  loader at the live tree (`git -C <target> show origin/main:<path>`, or `git archive origin/main
  .github/workflows` into a temp dir) and compare (workflow, step) pairs. Direction is the verdict: entries
  present in their list but absent on main are stale-snapshot inflation, entries missing from their list are
  scan gaps, and a one-way diff (49 stale / 0 missing, 12 HIGH gone / 0 new) proves the method was sound and
  only the data was old — a different finding, with a different correction, than "the scanner is wrong".
- **A loader with a silent fallback will hide a dead `git`, and the number then survives its own re-run.**
  `try: subprocess.run(["git", ...]) except: return None` means a bare `git` that raises `WinError 5` on this
  host (a packaged git sits earlier on PATH) silently reads the snapshot and reproduces the exact stale total,
  which reads as "the peer's number is reproducible, so it is right". Pin the binary
  (`GIT = os.environ.get("GIT_BIN", "C:/Program Files/Git/cmd/git.exe")`) and make the artifact record its own
  provenance (`"yaml_source": {"origin/main": 417, "corpus_snapshot": 27}`) so a fallback is visible in the
  output instead of inferable from a suspiciously round number.
- **An `actions/workflows` entry is not proof the file exists, and a filename is not its slug.**
  Deleting a workflow file leaves the entry and its run history behind, and a file retired in
  place with an empty trigger (`on: {}`) can never run while still reporting `active` — both
  inflate a denominator of "workflows to review". Match names from the directory listing, never
  from a slug or a workflow `name:`: they differ in case and suffix (a display name ending in a
  build codename routinely lives in a file that omits it), and a path assembled from the wrong one
  404s in a way that reads exactly like "deleted".
