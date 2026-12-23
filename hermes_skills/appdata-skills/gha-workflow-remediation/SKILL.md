---
name: gha-workflow-remediation
description: Fix GHA workflow merge conflicts and pip cache on slow jobs.
version: 1.0.0
author: Hermes Agent
license: MIT
platforms: [windows, macos, linux]
metadata:
  hermes:
    tags: [github, actions, ci, workflows, merge-conflicts, cache]
    category: software-development
    related_skills: [github-actions-triage, github]
---

# GitHub Actions workflow remediation

> Refs: `references/merge-conflict-resolution.md`, `references/workflow-conventions.md`

## When to Use

Any request to fix `.github/workflows/*.yml` files that contain unresolved git merge conflict
markers (`<<<<<<<` / `=======` / `>>>>>>>`), broken YAML structure after conflict resolution,
or missing `cache: 'pip'` on slow Python jobs. Also use for applying consistent conventions
across workflow files (checkout@v7, setup-python@v7, cancel-in-progress:false,
path prefixes).

## Procedure

1. **Scan for conflict markers.** Grep each workflow YAML for `<<<<<<<`, `=======`, `>>>>>>>`.
   Report the count per file before editing.

2. **Resolve each conflict block.** Track nesting depth: a `<<<<<<<` inside an unresolved
block increments depth; `>>>>>>>` decrements. Only emit when depth returns to 0.
   - If both sides are textually identical, keep ours (HEAD).
   - If one side is empty and the other has content, keep the non-empty side.
   - `actions/checkout@v7` beats `v6`; `actions/setup-python@v7` beats `v6` (v7 supports
     `cache: 'pip'`).
   - **`cancel-in-progress: false`** on writer/concurrency groups. `queue: max` is valid syntax
     (see Pitfalls), but only add it where the repo already exempts it in
     `.github/actionlint.yaml`; adding it without an exemption fails the lint gate.
   - `fetch-depth: 1` (shallow) beats `fetch-depth: 0` unless the job needs full history.
   - `alpha_engine/data/` path prefixes beat bare `data/`.
   - For env blocks, combine `KEY: value` lines from both sides, deduplicating by key.
   - Default: keep ours (HEAD) when no rule above applies.

3. **Fix structural YAML.** After markers are removed, check that every step block has
   required keys (`name:`, `uses:` or `run:`, `if:`/`continue-on-error:` as appropriate).
   A common break: an `id: gate` step missing `name:`, `if: always()`, and `run: |`
   before its script body. Add the missing keys at the correct indentation.

4. **Add `cache: 'pip'` to slow Python jobs.** On `actions/setup-python@v7` steps,
   add `cache: 'pip'` and `cache-dependency-path:` listing requirements files. Target
   jobs with high average runtime or high frequency — audit the fleet first (parse every
   active workflow: does it use setup-python, does it pass `cache: 'pip'`, does its run
   block install pandas/numpy/scipy/yfinance/torch/`-r requirements*`). Cache only the
   heavy installs; a workflow that installs `requests` or `pymysql` alone gains nothing and
   gains a cache-restore step.
   **When the install is inline (`pip install pandas numpy yfinance`, no requirements file),
   `cache: 'pip'` has nothing to hash and will not invalidate.** Two valid shapes: point
   `cache-dependency-path` at the workflow YAML itself (`cache-dependency-path:
   '.github/workflows/<slug>.yml'`) — editing the install line busts the cache exactly when it
   should — or create a `requirements.txt`, switch the install to `pip install -r requirements.txt`,
   and point `cache-dependency-path: requirements.txt` at it. Prefer the requirements.txt shape when
   the project has no dependency file yet: it keys the cache on a stable hash and is the conventional
   shape a reviewer expects. Verify the next run's setup-python step reports a cache hit, not
   "No file matched" (that warning means it cached nothing). Verify the glob matches by checking the
   setup-python step runs `success` on the next run; a cache step that warns
   "No file matched" caches nothing and looks green.

   **Settle the backlog number with ONE filter, and show the buckets sum.** A thread that carries three different
   counts (188, 176, 109) has three different greps behind it. Publish the exact command and make the partition
   exhaustive — has `actions/cache` / only `cache: 'pip'` / neither — then state `85 + 86 + 110 = 281` so anyone can
   recompute it. A count nobody can reproduce gets re-litigated every session, and "has no cache line" is not the
   same population as "pays for the install".

   **Measure the install step before touching the file.** Read real per-step durations
   (`gh run view <id> --json jobs` → `steps[].startedAt/completedAt`; the log's own
   timestamps are bucketed to the second and are useless for this) on a recent successful
   run. If `Install dependencies` is single-digit seconds the cache buys nothing after its
   own restore step, and a repo-wide sweep is churn: measured across this fleet it was 1–3 s
   on most jobs, 15–45 s on the heavy ones. **A package that builds from source is not
   cacheable at all** — an 82 s `Install TA-Lib C library` step sits next to a 21 s pip step
   and pip caching cannot shorten it; leave those steps alone and say so.
   Scale the diff to the saving: a mechanical 186-file edit that saves 1–45 s per run is a
   worse trade than the review risk it creates, even when every file validates. Prefer the
   handful of genuinely heavy jobs, or decline with the measurement.

5. **Validate YAML.** Run `yaml.safe_load()` on every edited file. Zero conflict markers
   must remain; valid YAML must parse without error.

6. **Do not commit or push unless the task authorizes landing the change.** Default to reporting what
   changed and what is verified and leave the push decision to the user. When the task does say to land it
   ("open a PR", "merge ready PRs"), never push to a protected `main` — commit to a branch via the contents
   API (`PUT /repos/{o}/{r}/contents/<path>` with the file's current `sha` and `branch=<branch>`), open a PR,
   wait for `mergeable_state: clean` plus the workflow's own gates (actionlint, masking lint, runs-for-real),
   Check a PR's true mergeability with `gh api /repos/{o}/{r}/pulls/{n} --jq '{mergeable_state,mergeable,head_ref:.head.ref}'`
   — use `mergeable_state` (`mergeState` is NOT a valid gh JSON field; the CLI rejects it).   A PR can be
   `mergeable:true` yet `mergeable_state:"clean"` (all gates green) vs `"unstable"` (mergeable but checks
   pending/failing — do not merge).
   **`mergeable` reads `UNKNOWN` for a minute or two after ANY merge lands, and that is not a verdict.** Merging a batch, every PR after the
   first reports `UNKNOWN/UNKNOWN` and a naive check reads it as "not merged"; poll `gh pr view <n> --json mergeable,mergeStateStatus`
   every ~12 s until it resolves, and treat `CONFLICTING` as the only stop-and-hand-back state. A single immediate read of `UNKNOWN` has
   caused a PR to be reported unmergeable when it was merely recomputing. Enumerate gates with `gh api /repos/{o}/{r}/commits/<head_oid>/check-runs
   --jq '.check_runs[] | [.name,.status,(.conclusion//"pending")] | @tsv'` — require each required check
   conclusion == success. "Mergeable" alone is insufficient.
   squash-merge, then confirm the change is on main (step 5's raw-file check) and dispatch the workflow once
   to prove it runs. A merged PR is not evidence the file changed — see Pitfalls.

## Pitfalls

- **A dependency pin conflict is diagnosed from package metadata, never from a guessed compatible version.**
  When `pip install -r requirements.txt` fails with `ResolutionImpossible`, the resolver's error names two
  packages but not the version that satisfies both. Reading the real requirement first avoids shipping a pin
  that still fails: `https://pypi.org/pypi/<pkg>/<ver>/json` → `info.requires_dist` (the installed metadata lies
  about the past - it reflects whatever is installed locally now). One bump of the upper package can silently
  break the lower pin: a dependabot bump of `pandas` 2.1→3.x while `numpy==1.26.2` stayed pinned made every
  workflow that pip-installs requirements fail. Fix the *lower* pin to the range the upper one declares
  (`numpy>=2.0.2` for pandas 3.x on py<3.14), and prove both directions with `pip install --dry-run
  --ignore-installed -r requirements.txt`: old pins must exit 1 with ResolutionImpossible, new pins exit 0. A
  repo can also carry its own independent pins inside step bodies (`pip install 'numpy==X' 'pandas==Y'` in a
  workflow) - those pairs are usually mutually consistent; do not "unify" them with requirements.txt.
- **`queue:` IS valid GitHub syntax; actionlint 1.7.7 just does not model it.** Added
  2026-05-07, `queue: max` allows up to 100 pending runs per concurrency group and cannot be
  combined with `cancel-in-progress: true`. actionlint reports `unexpected key "queue" for
  "concurrency" section` (rhysd/actionlint#657), so a repo that wants the key keeps a SCOPED
  per-file exemption list in `.github/actionlint.yaml` plus a contract test asserting the
  exemption set equals the set of workflows that use the key. NEVER "fix" that lint failure by
  deleting `queue:` lines — it reverts intended queued-publish behaviour and breaks the
  exemption-count test. A linter rejecting a construct is not evidence GitHub rejects it: check
  the repo's own exemption/config doc and a green run that already carries the construct.
  Diagnose with the pinned version, passing FILES explicitly; the no-argument form scans 400+
  files and looks like a hang.
- **`.gitleaks.toml` is inert on pull requests unless `GITLEAKS_CONFIG` is set.**
  `gitleaks-action@v3` does not auto-detect a repo-root config (v2 did), so an
  allowlist that works on the nightly tree scan still flags `key: pip-...-v1` cache
  keys on PRs. Set `GITLEAKS_CONFIG: .gitleaks.toml` on the action step. Note gitleaks
  scans PER COMMIT: a literal introduced in one commit and removed in the next still
  fails, so the fix must be a single clean commit (a squash or a fresh branch).
  **The allowlist SHAPE decides whether a suppression works at all**, and only the gate's own check can tell you which shape worked. A
  top-level `[allowlist]` table — or `[[allowlists]]`, which gitleaks v8 silently ignores — does not suppress a default-rule finding: two
  changes to the same file, one red and one green, differed only in this. The shape that suppresses is `[[rules.allowlists]]` nested under
  the offending rule id, with `regexTarget = "secret"` and an ANCHORED value regex (`^pip-walk-forward-py311-v1$`). A line-targeted regex
  matches the whole `key: value` line and competes with the rule's own pattern instead of exempting its capture, which is why the
  line-targeted variants kept failing. Never merge a config change on the strength of the shape looking correct while its own scan is red —
  that check going green IS the acceptance test, and it is the only evidence that the mechanism works.
- **`core.autocrlf=true` turns a one-line edit into a 400-line diff.** Some workflow
  files are stored with CRLF in the repo; rewriting them with LF (or vice versa)
  rewrites every line. `git diff --numstat` exposes it. Stage such files with
  `git -c core.autocrlf=false add <file>` and write the original line endings back.
- **A stale local `origin/main` looks exactly like a revert.** After merging through the API, a
  clone that has not been re-fetched still serves the pre-merge blob, so the merged edit appears
  missing and an unrelated bot commit looks like it clobbered the file. `git fetch origin main`,
  then compare `git rev-parse origin/main` against
  `gh api /repos/{o}/{r}/commits/main --jq .sha`; only then judge the file. A ref that is behind
  is indistinguishable from a revert by content alone.
- **Dispatching into a busy fleet can silently no-op.** With the default `queue: single` pending
  slot a newer trigger REPLACES a pending run: the dispatch ends `cancelled` with zero jobs and
  no failure. Read that as superseded, not as a broken fix, and verify with the scheduled run
  (or re-dispatch once the queue is idle).
- **Verify the changed STEP, not the run badge.** A green run proves a fix only if the edited
  step executed: `gh api /repos/{o}/{r}/actions/runs/<id>/jobs --jq '[.jobs[].steps[]|{n:.name,c:.conclusion}]'`
  and assert that step is `success` — and for a guard that it ran rather than `skipped`, because a
  guard that never executes passes for the wrong reason.
- **When a gate goes green only because of an allowance or a re-scoped metric, the acceptance test is a direct query on the data, not the badge.**
  A freshness gate that failed on `latest_exit 2026-12-08 -> 2026-11-24 (n 21 -> 217)` passed the next run through a written allowance,
  and reading the ledger showed 217 rows spanning five years with ZERO inside the flagged window — the smaller previous build was the
  broken artifact and the "loss" was a repair. Both readings were available and only the query settled it. So when an allowance, a
  `--floor-threshold` re-scope, or a best-of-N selection turns a red gate green, do not report "fixed": find the acceptance question
  that can only be answered from the data, run it, and ship the command as the test (`exit 0` = the expected rows exist, a distinct
  code = they legitimately do not). Otherwise a green badge and a real regression are indistinguishable, and the next green run will be
  cited as proof the missing data came back.
- **Every gate that hides a publish is the actual defect, not the `continue-on-error`.**
  Blanket-removing `continue-on-error: true` from a fail-open workflow (audit-dashboard
  has 35 of them) converts a bad-API day into a red run and a stale page. Fix the few
  steps whose output is published (deploy/upload/generate/resolve) and leave the
  external-source fetches tolerant.
- **Parallelise a fan-out deploy by DESTINATION HOST, never by target count.** "Three sites"
  is not three servers: two surfaces frequently live in one shared-hosting account, and two
  concurrent FTP sessions to one account get `421 Too many connections` — which lands as the
  partial publish that made the author serialise it in the first place. Group targets by host,
  run one thread per group, keep targets inside a group sequential: the wall clock becomes
  `max(group)` instead of `sum(all targets)` with exactly one session per host. Measure first
  (per-target elapsed lines in the previous run's log, or step durations from `/runs/{id}/jobs`)
  — if one target is two thirds of the total, grouping saves only the remainder, and a per-host
  file-count problem (thousands of files re-uploaded every run) is the bigger lever.
- **A per-target counter derived from a shared list's length delta is racy the moment targets
  run concurrently.** `target.uploaded += len(UPLOAD_LOG) - before` attributes another thread's
  uploads to this target. Count by label after the work (`sum(1 for lab, _ in LOG if lab == site)`)
  or increment on the per-target status object; never diff a global length.
- **Prove a deploy/step refactor by executing the REAL step body under a fake module**, not by
  reading the diff. Extract the heredoc (`step['run'].split("<<'PYEOF'\n",1)[1].rsplit("\nPYEOF",1)[0]`)
  from the workflow YAML in a pytest, inject `sys.modules['ftplib']` with a fake whose `login`/`storbinary`
  sleep for one group and raise for another, block `urllib.request.urlopen`, and assert: a failing target
  still fails the step (exit 1 + one `::error title=...::[<label>]` naming it), the successful targets are
  still reported OK, and wall clock ≈ `max(group)` not `sum`. That harness immediately catches the
  extraction bug no diff review does: **indenting the original `for spec in TARGET_SPECS:` loop inside the
  new per-group worker leaves it iterating the GLOBAL list, so every group deploys every target** — symptom
  is duplicated target headers and per-target error annotations equal to groups x targets. Rebind the loop to
  the group (`for spec in group_specs:`), then re-run; keep the test in the repo so the next refactor cannot
  quietly reintroduce masking.

- **Nested conflict markers.** A `<<<<<<< HEAD` inside an existing conflict block must
  be tracked by depth; flattening all markers at once corrupts the file. Always count
  depth before emitting a resolution.
- **checkout@v6 vs v7.** v6 lacks `cache: 'pip'` support on setup-python and is the
  older action version. Always resolve in favor of v7.
- **setup-python@v6 vs v7.** v7 is required for `cache: 'pip'`. v6 forces full
  re-download of dependencies on every run — this is the main cause of slow Python jobs.
- **Empty `if:` or `continue-on-error` sides.** When one side of a conflict is blank
  and the other has `continue-on-error: true`, keeping the blank side silently drops
  the guard. Prefer the non-empty side unless convention dictates otherwise.
- **fetch-depth: 0 clones the entire history.** For 400+ workflow repos this adds
  minutes per run. Prefer `fetch-depth: 1` unless the job genuinely needs all branches
  and tags.
- **Broken step structure after merge.** Removing markers can leave a step with `id:`
  but no `name:`, `run:`, or `if:`. Always validate with `yaml.safe_load()` after
  editing, not just by marker count.
- **`cancel-in-progress: true` on writer workflows.** Killing a run mid-commit can
  leave `origin/main` with a partial commit while the run looks cancelled. Writer
  workflows (auto-commit-main groups) must use `cancel-in-progress: false`.
- **Verify a reported fix against live main, not the branch/worktree it was tried on.**
  A card closed on local `--verify` or a branch-only green run leaves main red — the
  cited commit may be a data commit, not the fix. Concrete proof steps (in order):
  (1) `git fetch origin main` then `git merge-base --is-ancestor <sha> origin/main` —
  exit 0 means the sha is in main's history; exit 1 or 128 means it is not on any
  remote branch and the fix never landed. (2) `git show origin/main:<path>` and grep
  for the actual change; the file on main is ground truth, not the PR branch.
  (3) For a workflow fix, `gh api .../actions/workflows/<name>.yml/runs?branch=main`
  and require a green run whose `head_sha` is the merged commit. A card citing a sha
  that `git fetch origin <sha>` cannot find is a local-verify-only close — track it as
  un-landed (re-open or open a follow-up) rather than accepting it.
  **The inverse also happens: a PR can be MERGED and its edit still absent from main.**
  A later merge or conflict resolution restores the old run block while the merge commit
  stays in history, so `commits?path=<file>` lists your sha and the file on main does not
  contain your change. After every merge, re-read `https://raw.githubusercontent.com/<owner>/<repo>/main/<path>`
  and assert on the exact line you edited; only then dispatch the workflow to prove it runs.
- **A `<<<<<<<` string in a step body can be a legitimate script literal**, not an
  unresolved conflict — e.g. a JS step asserting `html.includes('<<<<<<<')` to reject
  conflict-marked output. A grep hit is not proof; inspect surrounding lines before
  classifying it as a marker.
- **`retry:` is NOT a valid step key.** GitHub Actions steps accept only `name, id, if,
  uses, run, shell, working-directory, with, env, continue-on-error, timeout-minutes`.
  An audit or a card that says "convert continue-on-error to `retry: 3`" cannot be
  implemented literally — actionlint fails it as an unexpected key. Implement the retry
  as a `for attempt in 1 2 3; do … done` loop in the `run:` block and say so in the commit.
  **A retry loop must fail the step when every attempt fails.** `bash safe_push.sh && break` inside
  `for i in 1 2 3` falls through with exit 0 after the third failure, so the run's commits stay on the runner
  and are discarded while the job reports success — for a workflow whose product is a committed JSON file, that
  is the entire output. Set a flag and check it after the loop:

  ```bash
  pushed=0
  for i in 1 2 3; do
    if bash .github/scripts/safe_push.sh; then pushed=1; break; fi
    echo "Push attempt $i failed, retrying..."; sleep 5
  done
  if [ "$pushed" -ne 1 ]; then
    echo "::error::push failed after 3 attempts - this run's output was produced and then dropped"
    exit 1
  fi
  ```

  Retries of this shape are common and their bodies are NOT uniform: before patching a batch, parse each loop body
  (`^\s*for i in 1 2 3; do.*?^\s*done`, DOTALL) and group by shape. Loops that `git rebase --abort`, `git stash
  --include-untracked`, or back off (`sleep $((i*10))`) between attempts need a per-shape reading — a mechanical
  rewrite there can turn a green workflow red every run, which is worse than the silent drop it fixes. Patch only the
  uniform `safe push && break` shape mechanically and say in the PR which shapes were excluded and why. Verify the
  premise from a real log first: a push that failed and a retry that recovered it (`failed to push some refs` then the
  commit landing minutes later) proves the retry is load-bearing.
- **`gh pr view --json mergeState` is rejected; use `mergeable_state`.** The CLI's known fields are
  `mergeable` and `mergeStateStatus` — there is no `mergeState`. Query `gh api /repos/{o}/{r}/pulls/{n}`
  and read `mergeable_state` (clean/unstable/dirty) as the single gate string.
- **Triage a fleet of conflicting PRs through subagents with strict no-push semantics.** For several
  CONFLICTING/DIRTY PRs, dispatch one subagent per PR to determine: conflicting files vs current main
  (`git diff origin/main...origin/<branch> --name-only`), whether a plain rebase resolves them, and whether
  main supersedes the change — ending in a disposition (`merge-now / rebase-then-merge / superseded-close /
  needs-author`). Give each the repo + clone paths, the gha-workflow-remediation skill name, and the rule:
  local scratch branch only, never push/force-push/open PRs. The parent then acts on the returned dispositions;
  this parallelizes investigation without ever risking a force-push to a shared branch.
- **Different audit counts than the live file usually mean phantom entries, not edits.**
  Line numbers/step counts taken from a conflict-marked working tree (or from a pre-merge
  PR branch) include both sides of the conflicts and steps that no longer exist. Re-grep
  the live file for each construct and delete nothing you cannot see; report the delta
  instead of inventing a deletion to match the audit.
- **`if: always()` on a post-producer step is usually load-bearing.** Pattern to keep:
  the producer step carries NO `continue-on-error` (so a crash is red), every downstream
  step carries `if: always()` so the pipeline still runs and the final commit step still
  commits partial output. Removing the `always()` calls hides failures and loses the
  partial commit; only the last step is truly optional.
- **Removing `continue-on-error` makes the coe-baseline stale, and that gate still exits 0.**
  `tools/silent_continue_on_error.py --baseline docs/silent_continue_on_error_baseline.json
  --verify` prints `[notice] … remove them so the ratchet shrinks` and returns 0 for stale
  entries, so CI stays green and the debt is silently forgiven. When a coe-removal card
  forbids touching a third file, prune the entries in a follow-up card; never add new ones.
- **Read each `run:` block before trusting "coe is redundant".** Most `continue-on-error`
  flags sit on steps whose run already ends in `|| echo` / `|| true`, so removing them
  changes nothing except the reported step verdict. The removals that actually change
  failure behaviour are the unguarded ones — call those out explicitly in the report.
- **Use the local git working tree to verify state when the REST API is rate-limited.**
  `gh api` returns 403 `API rate limit exceeded` under heavy polling; the same facts
  are available without consuming quota via `git fetch origin main` + `git show
  origin/main:<file>` (and `git merge-base --is-ancestor`). The local repo lags
  origin by a few commits, so always `git fetch` first before trusting `origin/main`.
- **Apply silent-failure fixes to the LIVE repo (verify against `origin/main`); the GHACTIONS corpus `WORKFLOWS/` copies are an audit/tracking mirror, not the deployed workflows.** A card that fixes only the corpus copies leaves the real `.github/workflows/` swallowing on every scheduled run — the mirror's green verdict then contradicts the live behavior. When a task says "make X fail-loud", edit the file under `<repo>/.github/workflows/` at `origin/main` (fresh worktree — see `kanban-board-ops`), then verify the edited line in `git show origin/main:<path>` after landing. Conversely, when verifying a peer's "fixed" completion, grep the LIVE file at `origin/main` for the old swallow pattern — a clean corpus copy proves nothing about the running workflow. Same class of error as trusting a `done` status over the artifact.
- **Classify silent failures against `.github/masking_manifest.yaml`, not the verdict label.**
  A workflow marked SILENT_FAILURE may be intentionally fail-open and documented (cross-aggregator,
  db-freshness-guardian, hyro-daily) or an un-documented swallow. List the manifest entries;
  a workflow NOT in the manifest that swallows a failed input fetch (`File not found, skipping`,
  `::warning` + `|| true`, bare `SKIP — could not load`) is a real defect, while one listed
  in the manifest is by-design. For un-documented swallows, the fix is either add to the manifest
  with justification or make the required-input step fail-loud (`::error` + nonzero exit) —
  never blanket-`continue-on-error`.
- **A step's own `::warning` text is not the root cause — read the tool's error lines.**
  Masked steps commonly hard-code a diagnosis from an older incident ("it requires
  audit_dashboard/data/dashboard_data.json") that is now false, so the warning names a
  dependency while the tool's real complaint is different (e.g. argparse refusing the
  call for a missing flag). When a soft-failed step reports nonzero, grep the log for the
  usage/error lines the tool itself printed, fix the cause they name, and rewrite the
  warning to point at the tool's output instead of asserting a cause.
- **Never pipe a Python tool into `head`/`grep` inside a step — Python exits 120 on a closed
  pipe.** `python tool.py | head -50` truncates the pipe; at interpreter shutdown the stdout
  flush raises BrokenPipeError and the process exits 120, so a successful run reports a
  nonzero rc and the step's mask fires. Redirect instead: `python tool.py --args > /tmp/out.json 2>&1`,
  take `rc=$?` from the tool itself, then `head -50 /tmp/out.json`. Same trap for `| grep -q`.
- **A corpus GREEN_VERIFIED verdict must cite both a run id AND a quoted log line.**
  Without both, it is PROVISIONAL_GREEN by the corpus's own rule. When auditing a corpus,
  sample the REVIEW.md files and count verdicts missing a run id or a log line before
  trusting any green count; a batch of ~300 green verdicts with ~95% missing a run id
  means the corpus is not evidence-grade despite the label. The fix is backfill the
  citation from meta.json `last_completed_run` + the retained log, or downgrade.
- **A green verdict + a retained log containing `##[error]` is a masked failure until
  proven benign.** When auditing, decompress the retained gzip logs (`gzip` module), scan
  for `##[error]`, and list workflows whose verdict is green but whose log has that
  annotation. Classify each as TRUE_ERROR (task failed / nonzero exit) vs BENIGN
  (an intentional, caught `::warning`/error echo) before reclassifying — never blanket
  downgrade on a grep hit.
- **Verify a CI test fix by the CI check run, not local pytest.** Local pytest under Hermes
  runs with injected plugins and a different Python than the job's runner (e.g. 3.14 vs
  3.12); plugin-injected argparse flags can collide (a second `--browser` registration makes
  collection fail with exit 3) even though the same test passes in CI. Reproduce a failure by
  reading the failing check's log, not by running pytest yourself. If a check must be re-run,
  `POST .../check-runs/{id}/rerequest` returns 422 for non-rerequestable runs; the reliable way
  to re-trigger CI is a new commit or rebase on the PR head, not an API retry.
- **A check parked in `IN_PROGRESS` for many polls is stuck, not running.** A test check that
  normally completes in ~13 minutes but stays `IN_PROGRESS/pending` across several loop cycles
  is queued/wedged, not legitimately executing — waiting for it will hang your loop. Try
  `POST .../check-runs/{id}/rerequest` (often 422); the reliable recovery is a new push or
  rebase on the PR head to re-trigger the run, or cancel+re-run the stuck job. Do not re-open
  the investigation or file duplicate cards while the fix card is the owner — record the stuck
  check on that card and move on.
- **A subagent that starts reverting its own diff state is looping — steer it to converge, then
  stop it.** When a do-a-local-fix subagent spends many tool calls, then a `git checkout --`
  undo of the very file it just fixed (re-reverting an unrelated file too), it is thrashing on
  its diff state, not progressing. Steer it once to finalize/run tests/return (it sees the
  text as a user message after its current tools); if it keeps reverting, `delegate_task
  action=stop` and recover the useful partial from its interrupted result yourself rather than
  let it burn quota. A stopped child still re-enters its partial output — use that, do not
  re-dispatch blindly.
- **When a peer COMS note contradicts a subagent's audit conclusion, settle it with your own
  direct re-scan of the source — the subagent's aggregate verdict can be wrong even when its
  per-item report is well-formed.** Observed: a subagent returned "0 bare traceback headers /
  all 85 have exception lines" while a peer note claimed 13/13 bare; a direct gzip scan of the
  retained logs showed all traceback blocks were bare headers (0 with an exception line). The
  subagent's table was structurally valid but its classification was inverted. Verify disputed
  aggregate counts by re-running the narrow scan yourself (decompress the retained `*.gz`, count
  `Traceback` blocks with vs without an Error/Exception line) before accepting either side, and
  correct the record on any card the wrong figure touched.
- **A bare `Traceback (most recent call last):` header with no exception line is content-free
  evidence.** Many retained logs store only the header because the exception line was suppressed,
  so the block proves an exception was printed but not what it was. When auditing a corpus, count
  traceback blocks that lack an Error/Exception line separately — do not treat them as diagnosed
  failures or reclassify a verdict on a bare header; they only warrant investigation, not a
  verdict change.
- **When the user asks you to speed up a batch of investigations, dispatch subagents in
  parallel, require each to write its findings to a .MD report file, then validate the
  reports yourself against the underlying source before acting on them.** The subagent
  summary is a self-report; the .MD is the artifact you check. Validate citation-bearing
  claims (run ids, quoted log lines) against the actual files, and only then feed
  conclusions into cards. Before applying a proposed patch, grep the target file for the
  knob or step it adds: reviewers repeatedly propose `cache: 'pip'`, an env var, or an
  actionlint exemption that is ALREADY present, and they propose unsafe shapes (a cache key
  with no hash never invalidates; an action pin below the repo's floor). A report whose
  central claim is "X is missing" is the one to check first.
  `audit_dashboard/data/dashboard_data.json` are gitignored and produced hourly by another
  workflow, so a clean checkout never has them; the step then prints `... missing` and exits 0,
  and the verification it was supposed to do never runs. Fix with the repo's canonical pattern —
  a step immediately before the consumer: `curl -fsS --max-time 180 "<production-url>" -o <path>
  || echo "::warning::<artifact> fetch failed — <consumer> will skip"` (keep the explicit
  `::warning` so the masking lint does not flag a bare mask). **But the warn-mask shape is only
  correct for an OPTIONAL fetch whose consumer genuinely skips on absence. When the fetched file is
  a REQUIRED input to a producer that publishes a surface (dashboard_data.json feeding the anti-overfit
  audit, dashboard_payload.json feeding the site, validation-gates), the same `|| echo
  "::warning::…fetch failed"` guard is the masking defect: the job exits 0 while downstream runs on
  missing/stale data, so the run stays green while its output degrades. Those must fail loud instead —
  `|| { echo "::error::<artifact> fetch failed"; exit 1; }` — and the workflow reclassified
  SILENT_FAILURE. Detection is static: grep the workflow at head_sha for `|| echo
  "::warning::…fetch failed"` on a step whose output a later publishing step consumes. Search the workflow directory for
  the artifact name first — a dozen other workflows usually already fetch it, and that URL and
  step shape are the convention to copy. The 6 MB
  actionlint binary shells out to git for project/config detection; with the broken
  `/mingw64/bin/git` in front it never returns. Run it with
  `PATH='C:\Program Files\Git\cmd;'+PATH`, from the repo root so `.github/actionlint.yaml`
  applies, and pass files explicitly: `actionlint -no-color -shellcheck= <files>`.
- **A lint gate whose own tool failed to install reports red as if the tree were broken.** The
  `bash <(curl -sSf …/download-actionlint.bash) <version>` helper fetches a release tarball with no retry and no
  verification, so a truncated download surfaces as `tar: Error is not recoverable: exiting now` plus
  `##[error]Process completed with exit code 2` — 21 identical failures in one day, none of them a workflow defect.
  Install explicitly and make the binary prove itself before any lint step may use it: three attempts of
  `curl -fsSL --retry 3 --retry-delay 2 --max-time 120 -o /tmp/actionlint.tgz <release-url> && tar -xzf /tmp/actionlint.tgz -C "$PWD" actionlint`,
  then `./actionlint --version` as a hard assertion. When all three attempts fail the step must fail as a DOWNLOAD error —
  otherwise the gate's verdict is about the network and no reader can tell the two apart.

- **A case-only path duplicate makes rebase impossible and looks like an unstaged edit.** Two tracked paths that
  differ only by letter case (`.../CLAIMS/foo.json` and `.../CLAIMS/FOO.json`) are legal in git and illegal on a
  case-insensitive filesystem: they are one file, so `git checkout -- <path>` never clears the reported modification
  and `git rebase` fails with `error: cannot rebase: You have unstaged changes` while listing **no** conflicted file —
  there is no conflict, the tree genuinely holds two entries. Only a case-folded comparison of the index finds it:
  `git ls-tree -r --name-only HEAD` folded by `str.lower()` and grouped; never a filesystem walk, which cannot represent
  the collision it is looking for. Resolve by keeping the version that is a superset of the other (check key counts and
  whether one side carries the verdict/payload), delete the duplicate, and add a gate that re-runs the folded check so
  it cannot return. When a publish is blocked by this, do not fight the working tree: push a branch and merge
  server-side (`POST /repos/{owner}/{repo}/merges` with `base`/`head`), which needs no local rebase.

- **A bare `ftplib.FTP(host)` has no socket timeout, so one stalled shared host blocks the step until the
  runner's own limit.** Measure the damage before arguing: a deploy job that sat 98 minutes was one stuck
  connect, not slow transfer. Fix in two moves — `ftplib.FTP(host, timeout=30)` everywhere (bounds the hang),
  then a 3-attempt connect retry with 10 s backoff that ends in `raise` after the last attempt so a genuine
  outage still fails the job loudly. `import time` must be added inside the same heredoc; several of these
  blocks import as `import ftplib, os` and a missing `time` turns the retry into a `NameError` at the worst
  moment. Do not wrap the retry in `except: print(...)` — a swallowed retry is indistinguishable from a
  successful deploy in the log.
- **Retry is the discriminator between deploys that survive a flaky host and deploys that fail, so compare
  workflows rather than guessing.** Two workflows deploying to the SAME host with the SAME secret behaved
  differently: the one with 3 attempts had 7 successes / 1 failure, the bare one had three consecutive
  failures. When a deploy fails at connect, first count the environment (DNS resolves, port 21 answers a
  banner from outside in <1 s means the host is up) and then diff the two workflows' retry shape. The fix is
  the workflow that already works, copied.
- **A poll of the REST artifacts list is not a guard for `actions/deploy-pages` — it reads a DIFFERENT index.** `deploy-pages@v5`
  resolves the artifact through `DefaultArtifactClient().listArtifacts()` → Twirp `ArtifactService/ListArtifacts` at `ACTIONS_RESULTS_URL`
  and filters by name in JS; the REST `GET /actions/runs/{id}/artifacts` endpoint is a separate projection that can already show the
  artifact while the Twirp index still returns none. Measured in this fleet: guard logged `14:58:15.1769047 attempt 1/15: 1 'github-pages'
  artifact(s) visible` and deploy-pages answered `14:58:15.9051185 Found 0 artifact(s)` 0.73 s later, in 4 separate runs — so a green
  wait step proves nothing about the deploy. Fix by RETRYING THE ACTION, not by lengthening the REST poll: attempt 1 `continue-on-error: true`
  (+ the repo's `# silent-ok:` note where a ratchet requires one), attempt 2 `if: steps.<a1>.outcome == 'failure'` and fatal, keep
  `id: deployment` on the fatal one and `environment.url: ${{ steps.deployment.outputs.page_url || steps.deploy_attempt1.outputs.page_url }}`.
  Safe because a failed metadata read never creates a deployment and the existing dedupe leaves exactly one artifact, so the retry cannot
  collide on the `github-pages` environment. Prove it with a line the pre-fix code could not print and `Found 1 artifact(s)` + `Reported success!`.

- **A green run after your own merge is not evidence your fix worked — check whether the new code path
  actually executed.** A merge can trigger the workflow immediately and it can pass with the retry never
  firing (the host was simply healthy that minute). Say so plainly instead of implying causation: point at
  the runtime line that would prove it (`attempt 1/3 … failed` followed by recovery) and, if it is absent,
  report "green, retry not exercised; correctness shown only by the stubbed harness". In these logs the
  echoed script also contains that text, so only a line that appears after the echo block counts.
  **Design the fix so it emits a string that CANNOT exist before it** (` uploaded <path> (attempt $attempt/$FTP_ATTEMPTS)`),
  then a green dispatched run on the merge commit proves the new path executed even when no retry was needed — without it,
  "success" and "the old code also succeeded" look identical in the log.

- **Removing a long write transaction is half the fix: the same connection must not stay open across the network loop.**
  A writer that committed its read snapshot before ~188 sequential quote fetches (10 min) then issued its first UPDATE died with
  `OperationalError: (2013, 'Lost connection to MySQL server during query')`; the handler's `conn.rollback()` on the dead socket raised
  `InterfaceError(0, '')` and *replaced* the real error in the traceback. Fix both halves: close the connection right after the commit and
  reopen a fresh one immediately before the write phase, retry 2006/2013 with a new connection, and wrap rollback so it can never mask the
  original exception. Prove it with the runtime line (`[live_pnl] wrote 188 ... rows to DB`, no 2013) and re-run the OLD head once to show the
  failure was code, not flake.
- **A job's `timeout-minutes` is a real defect source once steps approach it, and the API does not report the field.**
  Measure step spans from `runs/<id>/jobs` (`steps[].startedAt/completedAt`) and compare with the limit: one job finished in 14m23s of a
  15m budget (37 s margin) and a sibling run was cancelled at 15m03s mid-deploy. Ship a comment in the workflow carrying the two run ids and
  the measured spans, then verify at the NEXT run's head sha that the file carries the new value.
- **A `#` inside `if: >` / `run: |` is DATA, not a comment.** Block scalars carry comment-looking lines into the value, so a condition
  becomes `a == 'true' && # explanation b == 'true'` and the step errors instead of deciding. Put the comment lines above the key, never
  inside the scalar. Verify by parsing and printing the resolved field (`repr(step['if'])`) — a clean diff and a clean `yaml.safe_load`
  both tolerate this bug.
- **`cmd | tee log; rc=$?` records tee's status, so the gate can never fail** and every downstream `if: steps.x.outputs.rc != '0'`
  is dead. Use `rc=0; cmd > log 2>&1 || rc=$?` — Actions runs `bash -e`, so a bare following `rc=$?` never executes when the command
  fails — or `set -o pipefail`. Prove it with a fixture that exits 3: naive capture reads 0, pipefail reads 3.
- **Inside a `python -c "…"` step, backticks are command substitution and a stray `"` ends the string — both silently break the program.**
  Wrap a word in backticks anywhere in the step (even in a `#` comment) and bash EXECUTES it: `line 1: results: command not found`. A `"`
  in a comment terminates the double-quoted argument, so Python receives a truncated program and the rest is reinterpreted as shell commands.
  The tell is nasty: the step still exits 0, through the truncated program's FIRST early-exit branch (`No … found, skipping`), so the real
  work never runs and the run stays green. Use single quotes only in comments inside such blocks, and verify by executing the extracted
  body and requiring **clean stderr** — a clean exit code proves nothing here.
- **`outputs.x != 'false'` accepts an EMPTY output, so a skipped or crashed gate reads as a pass.** Gate the dependent step on
  `== 'true'`. A gate step whose `run:` ends in unconditional `exit 0` writes nothing when it crashes, which is exactly the state the
  `!= 'false'` form waves through.
- **Commenting out the only keys under a step's `env:` leaves it null and makes the workflow unparseable.** GitHub then emits failure
  runs *named after the file path* — that naming is the fingerprint of an invalid file, not of a failed job.
  Confirm in one call before reading any log: `gh api repos/{o}/{r}/actions/runs/<id>/jobs --jq .total_count` returns **0** for these,
  and `gh run view --log-failed` then yields nothing useful (there is no job to have a failed step). A burst of path-named zero-job
  failures looks like a chronic red in workflows nobody edited — check the job count first, then check the commit is on main at all. Detect: for each
  `^(\s*)env:\s*$`, skip blank/comment lines; if the next real line is dedented to `<=` that indent, drop the `env:` line. On a burst of
  path-named failures, first establish the commit is even on main (`git merge-base --is-ancestor <sha> origin/main`) — a branch push
  produces the identical signature and needs no main-side repair.
  **A `workflow_call`-only file is not runnable by a push, so a zero-job failure under its name is pure noise, not a YAML defect.**
  A reusable template (`on: workflow_call:` and nothing else) that no workflow `uses:` still produces a run per push reading
  `This run likely failed because of a workflow file issue`, with `jobs: 0` — 22 of the last 80 failures in one fleet came from one such
  file, on every branch including `main`, and actionlint called the YAML valid. Confirm the deadness (`git grep -l "<file>" origin/main`
  returns the file plus audit docs, no `uses:` caller), then delete it or move it out of `.github/workflows/`; pushes stop producing the
  run. Never "fix" the YAML of a file nobody calls, and never let the deletion be reported as the proven cause of the whole class —
  re-check the next push's run list and say whether the signature returned.
  **For a repo-wide disable, empty the VALUE in place instead of commenting the key out:** `DISCORD_X: ""  # disabled <date> (owner
  directive)`. The mapping stays valid, the diff is one line per key, and it is a one-line revert per file. Commenting the key is what
  creates both the null-`env:` and the orphan traps: any nested child of the commented key (a `required: false` under
  `workflow_call.secrets.<NAME>:`) is left dangling and actionlint reports `secret of workflow_call event is scalar node but mapping node`.
  **A `workflow_call` secret cannot be emptied at all** — its value must be a mapping, so remove (comment) the declaration and its
  children together rather than setting `""`.
  **Verify a bulk transform by counting, not by reading:** `git diff --stat` should show insertions == deletions == number of keys
  intended, and a paired line comparison of origin vs edited files should find no changed line that lacks the target token (the only
  legitimate exception is a child line that had to move with its parent). Then run the repo's own actionlint gate — `yaml.safe_load`
  passing is not evidence, since every one of these traps parses fine.
- **PyYAML passing is not GitHub accepting.** actionlint and the Actions parser reject constructs PyYAML allows; the null `env:` above
  is the canonical one. Validate an edit with both, and run the repo's lint workflow rather than trusting `yaml.safe_load` alone.
- **Read workflow state from `origin/main:<path>`, not from the working tree.** A long-lived checkout is stale within minutes on an
  active repo, and judging a defect from the working copy flags problems main has already fixed. `git fetch origin main`, then
  `git show origin/main:<path>`, before reporting or patching.
  **Same rule for a PR's red checks: CI runs workflows from the BRANCH HEAD, so a branch that predates a main fix keeps failing on files its
  diff never touches.** Fetch the file at the PR head ref (`gh api repos/{o}/{r}/contents/<path>?ref=<head_oid> --jq .content | base64 -d`)
  and compare it to `origin/main` before attributing the failure to the author — the correct advice is usually "merge main in", not "fix your
  change". Say which of the two it is; a reviewer who "fixes" an inherited red rewrites code that was already correct on main.
- **`git checkout -- <path>` restores HEAD, not origin — after you have committed a bad bulk edit it hands the bad version back.**
  A transform that broke 44 files and was committed cannot be undone with `git checkout -- .github/workflows`; that is a no-op and reads
  as "restored, 0 dirty files", which is easy to mistake for success. Re-derive from origin explicitly:
  `git checkout -f -B <branch> origin/main`, then re-apply and re-verify. Print `git status --porcelain` and `git log -1 --oneline`
  after the reset so the state you are editing from is stated rather than assumed.
- **Prove a step by executing its extracted `run:` body against fixtures, including the empty case.** Take the lines AFTER `run: |` (including
  the `run:` line yields `bash: run:: command not found`) and dedent by the block's own indent, then run three fixtures: one that must trip
  the failure path, one that must pass, and no-file/empty. Assert rc, the success marker in stdout, AND that stderr is empty. A step can
  reach `exit 0` through its first early-exit branch, so "rc 0" alone is the trap that hides truncated programs and unreachable code paths.
- **Never compare runs on a time-only slice of `created_at`.** `created_at[11:16]` renders
  `2026-12-09T10:47Z` as `10:47` and reads as today; I attributed yesterday's failures to a change made hours
  ago and filed an overstated blast radius. Keep the date in the comparison (full ISO string, or a `since`
  filter on the API call) and re-read the raw timestamp before using "already failing" as evidence.
- **A structural "gate swallows failure" scan needs the neighbouring steps.** `continue-on-error: true` on a gate-named step is often
  scaffolding so a Summary step can render, with a later `Fail if gate failed` step doing the enforcing (and an `ENFORCE` repo variable
  as the switch). Read the next two steps and the step's own comments before calling a gate decorative.
- **The workflow API has no `schedule` field, so "it has no cron" is an easy false conclusion.** `gh api .../workflows/<file>
  --jq '{crons: [.schedule[]?.cron]}'` prints `[]` for every workflow, scheduled or not — the Workflow schema carries only id, name, path,
  state and urls. Read the trigger from the file (`git show origin/main:<path>` and its `on:` block) before telling anyone a workflow
  cannot fire on its own, and never let a missing schedule change your plan for proving a fix.
- **Before swapping a literal for `${{ secrets.X }}`, prove every call site has the variable in SCOPE.** A `run:` block
  expands `$VAR` from its environment, and an unset variable expands to the empty string — so a conversion that is textually
  correct still sends `key=` and 401s. Enumerate mechanically rather than eyeballing the diff: parse each touched file, then for
  every step whose `run` mentions `$NAME`, require `NAME` in that step's `env` OR the job's `env`. A measured conversion had
  **44 of the affected steps with no definition at all** across 10 files — it would have broken exactly the workflows it was
  meant to fix. Prefer ONE job-level `env:` per file (covers every step, one edit per file) over per-step edits, and state in the
  PR which two things must exist first: the secret itself, and the scope.
- **`error: Path '<file>' not uptodate; will not remove from working tree` is a DIRTY REUSED workspace, not a checkout-config bug.**
  It fires inside `actions/checkout`'s own "Checking out the ref" phase - the job dies before any of your steps run - and it
  arrives one line after `git sparse-checkout disable`, which makes a sparse-checkout theory look right and be wrong. Git is
  refusing to discard TRACKED files that earlier runs in the same directory left modified (generated artifacts committed to the
  repo: results/, logs/, evaluations/). The reused directory exists because the job reads a repo variable for its runner label,
  so consecutive runs land in one workspace. Fix with a step placed BEFORE `uses: actions/checkout`:
  `if [ -n "$GITHUB_WORKSPACE" ] && [ -d "$GITHUB_WORKSPACE/.git" ]; then cd "$GITHUB_WORKSPACE"; git reset --hard -q; git clean -ffdxq; fi`
  with `continue-on-error: true` (it is a no-op on a fresh runner, and must not become a new failure mode). Canary it in one or
  two workflows and publish the falsifiable prediction — "if these still fail at checkout, the dirty-tree explanation is wrong" —
  before rolling it out. Re-running the same workflow sometimes passing is the signature that separates this from a real config bug:
  a config bug is deterministic, a dirty tree depends on what the previous run left behind.
  **A second shape survives that reset: an ABSENT file carrying an S (skip-worktree) bit.** Checkout then SUCCEEDS and the job dies
  later with `python3: can't open file '...': [Errno 2] No such file or directory`; `reset --hard` does NOT clear the bit, so repeated
  resets keep the file absent and the failure looks unrelated to the workspace. Clear it in the same pre-checkout step:
  `git ls-files -v | awk '/^S/{print substr($0,3)}' | while IFS= read -r p; do git update-index --no-skip-worktree -- "$p" || :; done`.
  The two shapes are distinguishable by WHERE they die — inside checkout (dirty) versus a later step complaining about a missing
  path (S bit) — and both appear in one fleet, so a reset step that only handles dirty files is a partial fix. The `|| :` is
  deliberate: one bad index entry must not abort the rest of the cleanup, and this step is not a gate. Annotate the step's
  `continue-on-error` with the repo's own marker (a `# silent-ok: <reason>` comment where a lint ratchet requires one) or the lint
  gate reports your fix as new debt.
- **A gate-shaped step that ends in `exit 1` can still be flagged for swallowing — `|| fallback` on a diagnostic command IS the swallow.**
  `sw=$(git ls-files -v | grep -c '^S') || sw=0` and `entries=$(git ls-files | wc -l) || entries=0` mask commands that exit 1 on
  zero matches / empty input, so a rule that scans for masked commands reports the step even though its own exit path is correct.
  A step's comment claiming "no `|| true` here" is not evidence; read the code. Use forms that cannot fail:
  `sw=$(git ls-files -v | awk '/^S/{n++} END{print n+0}')`, `entries=$(git ls-files | awk 'END{print NR+0}')`.
  More generally: when such a gate reports exactly one NEW finding on a step you believe is fine, the finding names the real
  pattern — quote it before defending the step, and never clear it by adding the key to the baseline.
- **`${{ vars.X || 'default' }}` makes an unset variable indistinguishable from the default, so a fleet-wide lever can be OFF while
  the YAML looks wired.** 246 workflows read `vars.ACTIONS_RUNNER_LABEL || 'ubuntu-latest'`; the variable was never created, so every
  one ran on hosted runners while the checked-in config read as self-hosted-ready. Before believing a repo variable is steering
  anything, `gh variable list` and confirm the name exists — and before setting it, remember the blast radius: flipping one such
  default moves every workflow that reads it, so introduce it per-wave (a label per cohort) rather than switching the default for
  hundreds of jobs at once.
- **Treat repository secrets as a shared dependency with no history.** Overwriting one breaks every workflow that reads it, and the prior
  value is unrecoverable. Before touching or blaming one: `gh secret list` for the `UPDATED_AT` timestamp, grep the workflow tree for the
  identifier to get the real blast radius, and compare with the file revision behind the last green run — identical names plus a green run
  means the values changed, not the code. **Before declaring the value unrecoverable and escalating to the operator, look on
  the server you already have FTP for:** deploy pipelines leave `*.bak-cred-<stamp>` siblings holding the last working
  config, and `error_log` at the account root names the exact fatal. A status-only probe PHP uploaded over FTP then shows
  which host/credential pair actually answers. Only escalate when all three come up empty — the full recipe is in skill
  `shared-hosting-remediation` (its on-server DB probe reference). Deliver the names, timestamps,
  consumers and the restore commands alongside whatever you recovered. Procedure and probes: `references/secret-and-credential-changes.md`.
- **A generated multi-field config must be pinned from one source.** Repairing only the fields whose symptom you measured (host/name) while
  leaving `DB_USER`/`DB_PASS` from the same broken secret set converts an empty result into `Access denied` — a regression that reads as
  your fix failing. Also: `os.environ.get('K', 'default')` does NOT fall back when the secret is missing, because GitHub sets the variable to
  an empty string; use `os.environ.get('K') or 'default'`.
- **Disabling a step by deleting or commenting it out shifts every later step index — first check whether any gate keys on position.**
  This repo's silent-step ratchet keys its baseline as `path::job::idx` (`tools/silent_continue_on_error.py`), so removing one step above
  them reports a pile of untouched steps as new offenders (`step 48/49/50 … swallows its failure`) and silently stales the pins that moved.
  Disable in place instead: keep the `- name:` line, then `if: false` and a one-line `run: echo "disabled by owner policy"`. Step counts
  stay identical, the baseline still matches, and the disable is visible in the diff. Two YAML traps in that micro-edit: `if: ${{ false }}`
  fails `yaml.safe_load` (the `{{` opens a flow mapping) so write the bare boolean `if: false`; and keys belonging to a sequence item indent
  at dash+2, not at the dash.
- **Before blaming your diff for a red gate, run that gate on a pristine `origin/main` tree — with MAIN's copy of the baseline.**
  `git archive origin/main .github/workflows | tar -x -C /tmp/main`, overlay your changed files, and run the identical command. Extract the whole tree in ONE call: looping `git show origin/main:<f>` over 400+ workflow files stalls past a 300 s tool timeout halfway through, and the half-written directory then reads as "files missing". On this Windows host pass `tar -C` an MSYS path (`/c/Users/…`) — a `C:\…` argument is treated as a remote spec and fails with `Cannot open: No such file or directory`. A gate can be
  red on main already: measured `144 silent, baseline 190`, exit 1, no PR involved. Two traps make a local green meaningless — the gate's
  baseline FILE is part of the gate (a long-lived clone had 240 pins against main's 190, disjoint sets, so the same command passed locally
  and failed in CI), and `--verify` exits 0 for *stale* entries, so only the finding set tells you anything. Compare the FINDING SETS, not
  the counts or the badge: `main = 144 keys, main+patch = 144 keys, 0 added, 0 removed` proves a change is neutral in a way a pass/fail
  result cannot. Never regenerate a baseline to green your own PR — file the baseline defect (index-keyed pins cannot survive any
  insert/delete) and keep the ratchet honest.
- **When a gate reports a burst of "new" findings, suspect the parser before the tree — a trailing inline comment is not part of a YAML
  value.** A repo-wide disable written as `DISCORD_WEBHOOK: ""  # disabled 2026-12-10 (owner directive)` made a literal-credential
  value: it stripped the leading quotes, stopped at the space, and the surviving *comment text* cleared the
  6-character threshold. Strip the trailing comment first, then judge. Accepting the findings by
  adding 56 entries to the baseline would have budgeted empty strings as approved credentials and buried the bug for every future
  `KEY: ""  # …` line. **Strip quote-aware, never on `\s+#` alone.** YAML ends a value only at an UNQUOTED ` #`, so a naive strip
  silently truncates real credentials and creates the opposite defect: `REAL_SECRET: "abc #def"` loses everything from ` #` and leaves a
  3-character "value" under the length gate, so an obvious secret is never reported — a false negative in exactly the case the gate exists
  for. Parse the captured value the way YAML does: if it starts with a quote, take everything up to the matching close quote (a `#` inside
  is literal); otherwise cut at the first `\s+#`. **Loosening a matcher obliges you to prove it still catches the real thing:** run paired
  fixtures in BOTH directions — empty-with-comment passes, quoted `"abc #def"` fails, real literal + trailing comment fails, no-space
  `abc#def` fails — and add the quoted case to the tool's own `--self-test`, then prove that new case bites by reinstating the buggy
  one-liner and watching the self-test exit 1. A self-test that cannot fail is documentation, not a gate.
- **A ratchet baseline drifts upward in slack and `--tighten` will not tell you.** `--tighten` reports only entries that vanished
  entirely; a file that went `KEY 17 -> 16` shrinks silently, so every "fixed" literal without a baseline regeneration leaves budget
  for the same literal to return. Compare the scanner's own totals (`78 found` vs `baseline 83`) and regenerate the baseline from its
  `scan()` output — reading the module directly (`importlib.util.spec_from_file_location`, then `m.scan(root)`) keeps you honest about
  what the tool sees. Confirm the tightened gate still passes at `found == baseline`, and `--tighten` then reports zero removals.
- **A scanner for "key left with only comments" must accept sequence items at the parent key's own indent.** Valid YAML lets `steps:`
  be followed by `- name: …` at the *same* column, so a dedent test (`next non-comment line indent <= key indent` => empty block)
  reports every normal workflow as broken — a 32-file false-positive sweep is the tell, not a real finding. Restrict the check to keys
  whose children must be mappings (`env`, `secrets`, `with`, `strategy`) and confirm each hit by parsing the file and inspecting the
  resolved value (`d['jobs'][j]['steps'][k]['env'] is None`).
- **Classify a credential before you "replace" it — a shared admin/write key is not a DB password.** A literal that appears as a
  `?key=` query parameter on dozens of call sites, as `SM_ADMIN_KEY`/`PENNY_ADMIN_KEY`/`ADMIN_KEY` env vars, AND as a hard PHP gate
  (`if ($key !== '<literal>')`) is compared by exact string equality on the server. Swapping it for a database password breaks every
  live endpoint, usually as a 200 carrying an auth-failure body — so the scheduled workflows stay green while the writes stop. Rotate
  in three independently deployable steps: (1) ship PHP that accepts the new source first with a fallback
  (`$expected = getenv('LIVE_MONITOR_KEY') ?: '<legacy>';`), so old and new both work; (2) switch consumers to
  `${{ secrets.LIVE_MONITOR_KEY }}`; (3) set the secret value, then delete the literal. Create the secret BEFORE step 2 — a missing
  GitHub secret arrives as an EMPTY STRING, not unset, so call sites silently request `key=` and every endpoint 401s.

## References

- `references/merge-conflict-resolution.md` — decision table for conflict block resolution
- skill `gha-workflow-audit` → its `workflow-syntax-traps` reference — the fuller set of false-success syntax and exit-status traps
- `references/workflow-conventions.md` — consolidated conventions table for GHA workflow YAML
- `references/secret-and-credential-changes.md` — blast-radius enumeration, secret timestamps, host-scoped MySQL grants, multi-field generated configs
- `references/fleet-partition-dedup.md` — multi-agent review division of labor: deterministic slug-hash ownership, Final-State taxonomy, bulk log extraction, DEDUP_APPROACH doc convention
