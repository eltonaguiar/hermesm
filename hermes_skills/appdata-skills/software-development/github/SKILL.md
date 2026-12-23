---
name: github
description: "GitHub via gh CLI: PRs, issues, reviews, repos, auth."
version: 2.0.0
author: Ben Barclay (benbarclay), Hermes Agent
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [github, gh, git, pull-requests, issues, code-review, repos, auth, ci]
    category: software-development
    related_skills: [codebase-inspection, requesting-code-review]
---

# GitHub

Work GitHub end to end with the `gh` CLI (REST fallback where noted): auth,
issues, the PR lifecycle, issue-to-PR delivery, code review, and repo
management. This skill consolidates six former skills; each workflow lives
complete in its reference file — ALWAYS read the matching reference before
starting that workflow, the body below only routes.

## Routing

| Task | Read first |
|---|---|
| Auth broken / new machine / token or SSH setup / gh login | `references/auth.md` |
| Create, triage, label, assign, close issues | `references/issues.md` |
| Branch, commit, open PR, watch CI, merge | `references/pr-workflow.md` |
| Carry an ISSUE to a verified PR (full delivery loop) | `references/issue-to-pr.md` |
| Review someone's PR: diffs, inline comments, verdict | `references/code-review.md` |
| Stale remote branches: inventory, classify, unique vs SAFE | skill `gha-stale-branch-reconciliation` |
| Squash-merge: GitHub `compare` still shows `added` after blob SHA equals main; closed PR ≠ unique files gone | skill `gha-stale-branch-reconciliation` |
| Clone/create/fork repos, remotes, releases | `references/repo-management.md` |
| Publish a GitHub Pages site update and prove it is live | `references/pages-deploy-verify.md` |
| Audit a published Pages site against its repo: routes served, content matches, sections internally consistent, figures stale vs data | `references/pages-live-vs-repo-audit.md` |
| Push into a repo with concurrent bot pushes, or a checkout full of unrelated dirty files | `references/pushing-into-busy-repo.md` |
| Review a (Kilo/agent) worktree, salvage its uncommitted work, decide if it can be deleted; or ship a verified patch when pushing is forbidden (detached worktree + reverse-apply proof) | `references/worktree-review-and-salvage.md` |
| Reproduce / review a fix for a partial-clone promisor fetch failure (`could not fetch <sha> from promisor remote`, `upload-pack: not our ref`) | `references/promisor-partial-clone-repro.md` |
| Which workflows are actually broken: fleet buckets, a cron that never fires, queue hogs, zombie queued runs, perpetual skips, stale workflow copies on non-default branches | `references/ci-troubleshooting.md` → Fleet health |
| Verify a claimed/audited workflow fix actually landed on the default branch (live YAML read + dispatch + conclusion), or reconcile a "RED" audit report against live runs | `references/gha-fix-verification.md` |
| A secret file (API keys/passwords) is committed to a repo — or a live key is hardcoded as an `os.environ.get` default: liveness test, rotation, history purge, private advisory, which public repos may be privatized | `references/secret-leak-scrub.md` |
| Fix/triage Dependabot alerts (severity tally, manifest sweep, manual PR when no auto-PRs) | `references/dependabot.md` |
| Sequence stacked PRs into a checkable merge order, detect base==head stacks, and measure per-PR conflicts with `merge-tree` | `references/pr-stack-merge-planning.md` |
| Resolve conflicts during a rebase (incl. finishing a rebase a subagent died inside), or decide a stale PR's changes are superseded by a redesigned trunk | `references/rebase-conflict-resolution.md` |
| File or follow up a bug report against a vendor/maintainer, with measured before/after evidence | `references/upstream-bug-report.md` |

Supporting assets: `scripts/gh-env.sh` + `scripts/git-credential-token.py`
(auth helpers), `scripts/gh_actions_audit.py` (fleet health: every workflow
classified RED / SKIPPED / STUCK / STALE, exits 1 when anything is flagged),
`templates/` (PR bodies, bug report, feature request),
`references/ci-troubleshooting.md`, `references/conventional-commits.md`,
`references/github-api-cheatsheet.md`, `references/dependabot.md`,
`references/review-output-template.md`.

## Core discipline (applies to every workflow)

- Preflight once per session: `gh auth status` — if it fails, go to
  `references/auth.md` before anything else.
- **On a squash-merge repo, `compare/main...branch` can list `files=added` after the blob SHA already matches `main`.** The merge-base predates the import, so GitHub reports an add of identical content. Delete-safe is blob-SHA equality (or patch-id vs the squash), not `ahead_by==0`. A closed PR is not proof unique files are gone.
- Prefer `gh` over raw REST; drop to `gh api` for endpoints the
  porcelain lacks — or when a `gh` subcommand fails because it shells out to a
  blocked/broken git binary (e.g. `failed to run git: ... Access is denied`).
  Read porcelain (`gh pr list/view/diff/checks`, `gh issue view`, `gh api`)
  keeps working; `gh pr create`, `gh pr merge`, `gh pr checkout` and
  `gh auth setup-git` do not — replace them with `POST /pulls`,
  `PUT /pulls/<n>/merge`, `PATCH /pulls/<n>` and a direct
  `git push` (`references/github-api-cheatsheet.md` has the exact calls).
- **When `gh` is blocked outright, the token is usually already in the git credential store — do not
  trust `~/.config/gh/hosts.yml` alone.** Measured on a Windows host: `gh.exe` (a WindowsApps alias)
  returned `Access is denied` for every call, the `oauth_token` in `hosts.yml` answered `401` on
  `GET /user`, yet `printf 'protocol=https\nhost=github.com\n\n' | git credential fill` printed a
  working `gho_` token that the REST API accepted (`200`) and that `git push` had been using all along.
  Use `git credential fill` in-process (never write the token to disk or into a command line) and send
  it as `Authorization: token <t>`; `scripts/git-credential-token.py` only reads a plain
  `~/.git-credentials` file, so it misses a helper-backed store.
- **`failed to run git: ... Access is denied` from `gh pr create` is a PATH problem, not an auth problem.** `gh` shells out to the first `git` on PATH; on a Windows host that can be a blocked WindowsApps alias while `C:\Program Files\Git\cmd\git.exe` works fine. `export PATH="/c/Program Files/Git/cmd:$PATH"` restores `pr create/view/merge` without any API workaround — try it before switching to raw REST. Also pass long bodies with `--body-file` (a heredoc body containing backticks is eaten by bash command substitution), and write that file with `newline='\n'`.
- **A PR branch hundreds of commits behind the trunk makes main's already-fixed tests look like your failures.** Measure `git rev-list --count origin/<branch>..origin/main` before debugging any red; 231 behind / 3 ahead with the failing assertions present and *different* in `origin/main` means rebuild, not fix. The cheap rebuild is `git worktree add <dir> origin/main`, copy only the files whose diff-vs-main is purely your additions, one commit, new branch, new PR stating "Supersedes #N" — and verify locally first (the new tests must pass, and restoring main's version must make exactly those tests fail).
- **Judge a PR's changes from its own base→head, never from `origin/main`→head.** On a trunk that commits every
  few minutes, the main→head comparison renders the trunk's newer commits as *reverts by the PR*: a
  secrets-only PR appeared to delete a `PYTHONUNBUFFERED` fix that it never touched, purely because its branch
  predated that fix. Use `gh pr diff <n> --repo O/R` (already base→head), or resolve the branch point yourself.
  On a **shallow clone** (`git rev-parse --is-shallow-repository` → `true`) `git merge-base origin/main
  <pr-head>` prints NOTHING, and an empty result reads as "unrelated histories" rather than "cannot compute";
  take the point from `gh pr view <n> --json baseRefOid` and diff `<baseRefOid> <head>`.
- **A red protected-path/deletion guard on your own PR is normally "your branch is behind the trunk" —
  rebase, do not start writing `Protected-Delete:` trailers.** The guard diffs `base..head` with two-dot
  semantics, so on a fork point that is 29 commits behind every path the trunk added inside `updates/` or
  `docs/` afterwards reads as a deletion of yours (measured: 12 "deleted" files, 11 of them added by other
  agents' commits). Check `git rev-list --left-right --count origin/main...HEAD` and
  `git diff --name-status -M --diff-filter=D origin/main HEAD`; when the deletions are all trunk-side, put
  the same commit on top of current `main` and force-push. If the checkout refuses to rebase because a file
  it does not own keeps reappearing as modified (a background agent rewriting `.claude/skills/...`), do not
  fight it: `git worktree add --detach <dir> origin/main`, `git cherry-pick <sha>`, re-run the generators,
  `git commit --amend`, then `git push --force origin HEAD:<branch>` from the clean worktree.
- When the ask is "review all open PRs and handle them", the deliverable is a
  decision per PR (merged or closed with a reason), verified against the base
  branch — not a list of opinions. `references/pr-workflow.md` §8.
  **During a long inventory/merge sweep, name the current action in one sentence
  before the next tool burst** — a silent chain of `gh`/MQTT calls reads as a hang.
- **`Fixes #<n>` / `Closes #<n>` on a PR that only covers one class of an umbrella
  issue auto-closes the whole ticket.** Use `Partial for #<n> class X` or `Refs #<n>`.
  After merge, `gh issue view <n> --json state` and `gh issue reopen` immediately if it
  closed; comment remaining classes with linked commits, never leave the umbrella shut.
- **`gh pr merge` GraphQL "Base branch was modified"** after you just landed another PR:
  `gh api -X PUT repos/O/R/pulls/<n>/update-branch` then retry squash. Do **not**
  force-push a peer's branch. `--auto` fails with `Auto merge is not allowed` when the
  repo has `enablePullRequestAutoMerge` off — retry the direct squash instead.
- **Identical actionlint/pin-floor reds across every open PR are inherited from main,
  not caused by those diffs.** Land the one pin-bump PR first, then update-branch the
  others; do not treat each as a separate defect.
- **Mergeability: API for the verdict, `merge-tree` on a clone you already have for the file list.**
  `gh pr view <n> --json mergeable,mergeStateStatus` is the fast answer to "can this merge", and a PR
  sweep should start there. But it answers a coarse boolean and it answers `UNKNOWN` under load, while the
  deliverable often needs the *conflicted paths*. Do not clone for that — but when a clone of the repo
  already exists, `git merge-tree --write-tree --name-only <trunk> <pr-head>` performs the real three-way
  merge in memory, exits 1 on conflict and prints the paths, costs ~0.4 s per PR, and never touches the
  working tree (so it is immune to the dirty/case-ghost checkout problems that make a rebase simulation
  fragile on Windows). Never derive conflict sets from `gh api .../compare/<base>...main`: its `files[]`
  array is capped at 300 entries, so on a busy repo every PR reports `main-changed=300` and the overlap
  silently  under-counts. `references/pr-stack-merge-planning.md` has the loop.
- **A "RED/failing" entry in a tracker, digest, or INDEX table is a snapshot, not a verdict — reconcile against live run history before acting.** Pull the workflow's recent runs fresh (`gh run list --workflow <file> -R O/R --limit 20 --json conclusion,createdAt,event`), bucket conclusions, and inspect the *most recent* failures' logs (`gh run view <id> -R O/R --log | grep -iE 'error|traceback|failed|exit code'`) before writing a root cause. A workflow whose latest runs are green is stale-red, not broken; a single old failure among many green runs is an incident, not a standing defect. Writing findings from the tracker alone mis-classifies healthy workflows as broken and vice versa. A green conclusion is likewise not proof the workflow did work: require a real side-effect (a pushed commit, an uploaded artifact, a DB write, a changed output count) before calling it GREEN_VERIFIED, and count `##[error]` / `Traceback` / exception lines that sit under an `|| echo "...completed with warnings"` guard — those are masked failures, not clean runs. Classify each reviewed workflow as REAL_DEFECT / FALSE_POSITIVE (stale tag, run is actually clean) / TEST_STALE (skipped or no evidence) / BY_DESIGN / UPSTREAM (an external 403/451 geo-block is the source's fault, not the workflow's).
- **When a green PR reports conflicting/UNKNOWN, decide stale-base vs real conflict with `git merge-tree --write-tree`, never by guessing.** On a storm-committing trunk most conflicts are stale-base drift and clear on rebase; but a real content conflict (trunk advanced the same files) means the change genuinely needs a resolution decision. If the PR is unowned (no kanban/task references it) and the conflict is real, STOP and surface it for a human — do not force-update the branch, which would silently clobber one side of the divergence.
- **`pulls/<n>.base.sha` is NOT the merge base — feed `git merge-base` into `merge-tree`, never the API's base sha.**
  Measured on one 16-PR backlog: for 8 of 9 main-based PRs the API's `base.sha` was not an ancestor of the head
  (`git merge-base --is-ancestor <base> <head>` fails), and using it as `--merge-base` invented 15-123 bogus conflicts,
  almost all in auto-generated data JSON; the same PRs gave 0 conflicts once the real merge base was used. Also distrust
  `compare/<head>...main`'s `behind_by` on such a repo: it returned 3,425 / 3,435 / 3,427 for one PR across three calls
  minutes apart. Count `commits?sha=main&since=<branch-point ISO>` instead — that is monotone and checkable.
  Deepen in chunks (`git fetch --deepen=250`, then 600, then 1200 — seconds each); `--unshallow` on a multi-GB repo
  runs for many minutes and leaves a stale `.git/shallow.lock` that makes every later fetch fail with
  `File exists`, so delete the lock and keep deepening instead.
- **Fetch PR heads one ref at a time when you need their commits.** `git fetch origin '+refs/pull/*/head:refs/remotes/pr/*'`
  on a repo with a thousand-plus PRs runs for minutes and times out before the first useful object;
  `git fetch origin refs/pull/<n>/head:refs/remotes/pr/<n>` is a second per PR. Fetching a bare sha
  (`git fetch origin <sha>`) fails with `couldn't find remote ref` unless the server allows it — fetch the
  PR ref instead, then the sha is local.
- **Staleness and merge risk are independent axes — measure both or misrank the backlog.**
  `gh api repos/O/R/compare/<head>...main` gives `behind_by` (commits on the trunk the PR lacks) and
  `status: diverged`; that number says how much *evidence* a green check is worth (a head 15 commits behind
  was tested against a tree missing 15 merges), not whether it will conflict. Measured on one backlog: the
  most stale PR merged clean while several 1-commit-behind PRs conflicted on a generated file. Report the
  two columns separately and act on them separately.
- **A multi-PR review must be re-read right before it is finalized — peers
  merge, rebase and push while you work.** A verdict written against a stale
  snapshot ("conflicting", "open") is wrong by the time you report it;
  re-run `gh pr list --state open` + `--json mergeable,mergeStateStatus` at the
  end and verify every "merged" via `state,mergedAt,mergeCommit`.
- **`mergeable` returns `UNKNOWN` while GitHub recomputes, so record a verdict only after repeat
  reads agree.** Call `gh pr view <n> --json mergeable,mergeStateStatus` two or three times and
  require the same non-`UNKNOWN` answer each time (e.g. `MERGEABLE`/`CLEAN`) before writing "GO"
  anywhere; a single `UNKNOWN` read is a refusal to answer, not a conflict.
  **If it stays `UNKNOWN`, attempt the merge instead of waiting** — `gh pr merge` surfaces the real
  state immediately (`GraphQL: Pull Request has merge conflicts`), which a stuck recompute never will;
  on any error the PR is untouched, so the attempt is free evidence.
- **`mergeStateStatus: UNSTABLE` with every substantive check passing is usually a cancelled duplicate
  run, not a failure.** Filter rather than eyeballing the list:
  `gh pr checks <n> --repo O/R --json name,state,bucket --jq '[.[]|select(.bucket!="pass")]'`.
  Entries whose bucket is `cancel`/`skipping` (a superseded guard run, a path-filtered scan) do not
  block a merge when the same check name has a `pass` elsewhere in the list.
- **A `gh pr merge` that returns GraphQL "Something went wrong while executing your query" (HTTP 500) on a MERGEABLE/CLEAN PR is usually a transient server-side fault, not a conflict.** Verify `gh auth status` is healthy and branch protection is off (or protected checks pass), confirm the PR is MERGEABLE/CLEAN with all checks green, then back off and retry minutes later — measured: the same PR merged cleanly ~25 min after a run of consistent 500s, and `gh pr update-branch` hit the identical 500 in the same window. Do not escalate to a local `git merge` + push of another author's changes to bypass it: that violates the push-only-your-own rule and destroys the PR record. Keep the review comment on the PR (verified green, blocker = API 500) and retry.
- **For a merge review, read `files[].status`, not just the file list.** `gh api repos/O/R/pulls/<n>/files`
  gives `added`/`modified`/`removed`. Zero `removed` entries is a much stronger statement than "no
  protected files were touched" — a deletion-guard workflow cannot fire at all when nothing is deleted,
  so say that instead of reasoning about paths.
- **A red deletion/protected-path guard may be the guard's own bug, not a deletion.** Guards that run
  `git diff --diff-filter=D <base> <head>` use two-dot semantics, so every path the trunk added *after the
  fork point* reads as a PR deletion once the base is no longer an ancestor of the head (rebased or
  behind-base PRs). Prove it before advising anyone to restore a file or write a `Protected-Delete:`
  trailer: `gh api repos/O/R/compare/<base>...<head>` (three-dot) reporting `removed: []`, an empty
  `git log <base>..<head> -- <path>`, and a failing `git merge-base --is-ancestor <base> <head>` together
  mean the guard is wrong. Recipe and the merge-base fix: `references/pr-stack-merge-planning.md`.
- **Read a test-only diff for whether it WEAKENS the assertion before accepting hermeticity.** Patching a
  loader so a "no artifact" case actually forces the missing-artifact path is a legitimate fixture fix that
  explains a previously-red test (the default argument silently loaded a committed artifact); the check is
  that the assertion itself is untouched. Say which coverage it drops — that an artifact-dependent path is
  no longer exercised — rather than letting "tests are green" imply the behaviour is still covered.
- **`git worktree add -b <br> <dir> origin/main` builds on your LOCAL ref — fetch first, or your patch lands on a pre-merge tree.**
  The failure is silent and misleading: an `assert text.count(anchor) == 1` against a file you (or a peer) changed
  minutes ago fails, or reports the change as absent (`already patched: False`), and it reads as a wrong anchor or a
  lost edit. Run `git fetch origin main` immediately before `worktree add`; if an anchor still does not match, compare
  `git show origin/main:<path>` with the worktree copy before rewriting anything. Related: after `git worktree remove`
  the branch ref survives, so re-creating the same name fails with `fatal: a branch named '<br>' already exists` —
  use `-B` routinely for short-lived fix branches instead of a manual `git branch -D`.
- **In a sparse-checkout worktree, a pytest failure is a checkout artifact until the same suite also fails in a full checkout.** A sparse set covering only the code under edit makes tests that import sibling packages die with `ModuleNotFoundError` (or fixture errors) that look like pre-existing red on main. Add the directories the tests import (`git sparse-checkout add audit_trail tools`), re-run, and only then decide whether a fix branch is warranted — otherwise you open a PR for a defect that does not exist and waste a CI queue slot proving it.
- **Never `git checkout <branch> -- <paths>` while the tree holds uncommitted edits you still need.** That form
  restores those paths *from the branch*, silently discarding the working copy, and the next `git commit` reports
  `nothing to commit` while the work exists only in your transcript. Measured: a branch switch aborted on a dirty
  file, the follow-up path-restore reverted the fresh edits, and the commit found a clean tree. Order it the other
  way — `git checkout -B <new> origin/main` FIRST, then edit — or commit/stash before any path restore and confirm
  with `git status --porcelain` before continuing.
- **`git push` dying with `could not read Username` or `/dev/tty: No such device or address` is a credential-helper problem, not a remote problem.** In a non-interactive shell the configured helper (wincred / manager) has no terminal to prompt on, so git asks for a username and fails. When `gh` itself is authenticated, `git config credential.helper '!gh auth git-credential'` makes git reuse gh's token and the push succeeds immediately. Do not conclude the token is missing just because `~/.config/gh/hosts.yml` shows a truncated value.
- **`json.loads` on `gh --json` stdout can fail with `Extra data` on a successful call.** gh may wrap the payload in non-JSON text; parse from the first `[`/`{` (`json.loads(s[s.index('['):])`) or pass `--jq` so gh emits the final shape. A parse error is not evidence the API call failed - check the return code and stderr before diagnosing.
- **`gh pr diff` has no `--stat` flag** — use `--name-only`, or `gh pr view
  <n> --json additions,deletions`.
- Never report CI green without checking `gh pr checks` yourself; never
  claim merged without verifying `state,mergedAt`.
- **A PR that swaps a hardcoded secret for `${{ secrets.NAME }}` is not mergeable until NAME exists — and
  green checks do not test that.** A missing secret is not an Actions error: an `env:` entry referencing it
  resolves to the EMPTY STRING, so the URL silently becomes `...&key=` and the job either dies at the first
  `--fail-with-body` or no-ops under `|| true` / `continue-on-error`. Confirm presence with a PAGINATED read —
  `for p in 1 2 3; gh api "repos/O/R/actions/secrets?per_page=100&page=$p"` — because `gh secret list` stops at
  the first 100 and a user-owned repo has no org-level secrets to inherit. Then check whether the touchiest
  workflow is currently GREEN while still carrying the literal: that green run proves the literal works today
  and that the empty replacement would regress it. Land in this order — create the secret, merge, rotate
  server-side, update the secret. Merging first "to stop the exposure" breaks every consumer, and the value is
  already in git history, so the merge is not what remediates it. The repo also enforces a hard **100-secret
  cap**, and at the cap `gh secret set` fails with a bare `HTTP 400: Bad Request` that is indistinguishable from a
  bad value (a hand-rolled libsodium `PUT` with the correct `key_id` fails the same way). Prove which it is by
  trying a throwaway `ZZ_PROBE_DELETE_ME`: the same 400 means the cap. Freeing a slot is irreversible because
  GitHub keeps no secret history, so audit references before deleting — `references/secret-leak-scrub.md`
  § Repo secret inventory has the one-pass grep, the env-var name-collision trap, and the credentials that are
  referenced only outside `.github/workflows`.
- **Missing secret *names* are usually slug typos against names already in the 100-cap store — alias first, never mint.**
  Diff referenced `secrets.FOO` against `GET /actions/secrets` names only (never values). If `FOO` is absent but `FOO_KEY` / `FOO_API_KEY` exists, change the YAML to the existing name and keep the env var the process already reads. Do not create dozens of secrets into one free slot. A typo with *no* counterpart is an owner decision: create after freeing a slot, or delete the env lines. Skip comment-only hits — a census that matches `${{ secrets.X }}` in a comment invents a phantom name. Do not close an umbrella "missing secrets" issue from an alias PR; use `Refs` not `Fixes`.
- **When a scheduled deploy flips from healthy to an auth failure right after a run, check whether the shared secrets were rewritten BEFORE debugging the application code.** A DB-backed endpoint that goes from `db:connected` to `Access denied for user '...'@'<host>'` / `db:unavailable` immediately after another workflow ran usually means someone overwrote the connection secrets (user/pass/host/name), not that the PHP regressed. Read the secrets' `updated_at` timestamps (`gh secret list` — confirm the four `*_DB_*` names) and compare against the failure time; a timestamp minutes before the red run is the cause. Verify the correct credential actually works (connect with the known-good user/pass, count rows) before restoring, restore all four, redeploy, and confirm the next run is green. This class recurs when unrelated agents or tasks rewrite the same secret — record the canary rule (endpoint says `unavailable` → check secret timestamps first) so the next diagnosis skips the code path.
- **Verify a "N occurrences → 0" claim in a PR body with a ref grep, not by trusting the description.**
  `git grep -c <literal> <base-ref> -- .github/workflows` vs the same on the PR head (sum the counts and the
  file count separately); a claimed full removal routinely leaves real code hits in workflows the PR never
  opened, alongside comment-only mentions that are not defects. Report the remaining code hits as file:line and
  call the change a partial fix, and say the repo-wide count across source/PHP/docs too — the body's own number
  is usually only the workflow subset, and sometimes off by a file or two.
- **"Main is green" is a claim about one sha, not about the repo.** On a busy repo the trunk advances every few
  minutes, so the head normally carries runs that are still `queued`/`in_progress`:
  `gh api repos/O/R/actions/runs?head_sha=<head>` returning three pending runs means green is *unverified at the
  head* even when the previous sha was 5/5. Quote the sha and its own completed checks ("green at `abc1234`; head
  `def5678` has CI, guard and consistency runs still pending"), and never let a green run on an older commit imply
  the tip passed.
- When a **subagent/delegation** reports a PR, its summary is a self-report
  AND the delegation result's own "file-mutation verifier" warnings are not
  evidence either — that verifier flags edits to scratch copies in the agent's
  working dir, not the repo. Verify the actual PR with `gh pr view <n>
  --json mergeable,mergeStateStatus` + `gh api repos/O/R/pulls/<n>/files`,
  `gh pr diff <n> --name-only`, and `gh pr checks <n>` (from a clean git
  checkout, which gh requires as cwd) before merging or reporting success.
- **A large-file rewrite is not READY until the deleted/changed public symbols are grepped across the whole repo — a diff-only review misses callers outside the PR.** Measured: a PR that rewrote a 1,421-line module was approved "READY" by a subagent, but the rewrite deleted `generate_health_report`, `get_health_thresholds`, `detect_feature_drift`, `_extract_ml_features` and ~15 more functions that four other engine modules import at top level — they break at import, not at call time. Enforce: after reading the diff, list the removed `def <name>` symbols (or diff the two files' def lists), then run `gh api "search/code?q=<symbol>+repo:O/R"` for each and check every hit outside the PR's own files. A hit in another module = NEEDS_FIX (add a compat wrapper/shim that delegates to the new API), not READY. Also verify the title's claimed fix actually exists in the new file — a rewrite may "fix" a bug by deleting the feature instead of hoisting it.
- **`gh pr view --json files` is an invalid field — use `gh api repos/O/R/pulls/<n>/files`.**
  `gh pr view`'s JSON schema has no `files` key; requesting it errors with
  "Unknown JSON field". The pull-files REST endpoint returns the per-file
  `filename`/`status`/`patch` records (use `--paginate` for large PRs).
- **Stacked PRs must be merged parent-first; a child can read MERGEABLE while its diff is still relative to an unmerged branch.**
  A child PR whose `baseRefName` equals another PR's `headRefName` (compare base shas, not titles) inherits the parent's diff,
  so GitHub reports it `MERGEABLE` even though merging it alone would strand the parent's changes. After the parent lands, the
  child needs a rebase before its green checks mean anything — never merge a child before its parent. When sequencing a backlog,
  build the dependency graph from base==head refs and emit the topological order; the shared-file overlap between a parent/child
  pair is stack inheritance, not duplicate work.
- **Answering a maintainer's pushback is a code check, not a thank-you.** Before replying to a
  comment that disputes your report, read the exact code path they cite at the current HEAD
  (`response.raise_for_status()` in the retry wrapper, the route table, the SQL) and say which of you
  the code supports. When it is them, *retitle the issue and prepend a correction block to the body*
  (`gh api -X PATCH repos/O/R/issues/<n> -f title=... -f body=...`) instead of leaving a wrong claim
  standing with a correct comment underneath — a title is what every future reader and search hit sees.
  When it is you, quote the file:line. Either way end with the concrete next step, not thanks alone.
- **An auto-filed alert issue ("<X> Failure Detected") is a claim, not a verdict: read the run's `conclusion` first.** `gh run view <id> --repo O/R --json conclusion,displayTitle` often shows `cancelled` (concurrency cancel-in-progress) rather than `failure`; recount the workflow's recent runs before diagnosing any code. Only a run with conclusion `failure` deserves a log read, and `cancelled` alerts get a one-line comment plus close, not a root-cause hunt.
- Read full context before writing: `gh issue view --comments` /
  `gh pr view --comments` — decisions live in threads, not titles.
- Sweep for duplicates before creating anything:
  `gh pr list --search` / `gh issue list --search`. For an *enhancement request* the sweep must include CLOSED
  issues and PRs, not just open ones — the feature usually exists in an earlier, narrower form. Query the search
  API and parse the JSON in Python rather than fighting shell quoting:
  `gh api "search/issues?q=$(quote('repo:O/R <term>'))&per_page=20"` piped into `json.loads`, then filter
  `.items[].title` yourself; a `--jq` expression with escaped backslashes inside a Python string fails with
  `failed to parse jq expression` before it ever queries. Run 3-5 terms (the capability, the endpoint, the flag
  name, the symptom), then **name the precedent issues in the body** ("#A/#B added the closest existing
  behaviour, #C covers the routing side") so the maintainer sees you looked and the issue is not a duplicate.
  After filing, verify with `gh api repos/O/R/issues/<n> --jq '[.number,.state,.user.login,.title,.comments,(.body|length)]'`
  — number, state, author, body byte count — before reporting the URL; a `gh issue create` that printed a URL can
  still have been filed on a mirror or with an empty body.
- **Before proposing an issue for closure as stale/obsolete, check whether automation rewrites it in place.**
  A bot/workflow-maintained issue (a failure digest, a status tracker) is edited continuously by CI and stays
  permanently open by design; closing it as "superseded" kills a live dashboard. Detect it by reading the issue's
  recent events/comments for generator-style edits and by grepping the repo's workflows for the issue number or its
  title fragment — if a workflow writes to it, it is a living surface, not a stale ticket.
- **Similar titles plus shared files do not make two PRs duplicates — read the hunk headers.**
  `gh pr diff <n>` and compare the `@@ ... @@ def <name>` context on each side: two PRs both described as "the same fix"
  landed in different functions (`recompute_status_from_ledger` in one, `reclassify_from_trades` in the other) and were
  additive halves that share a test file, so closing either would have deleted a fix. Where the hunks really do overlap,
  compare added lines per file to decide containment (`0 of 39 shared files fully contained` is the answer that refutes a
  superset claim) and state the file the second PR must rebase into.
- **Verifying a workflow fix by dispatching it on the PR branch produces false failures when the workflow's pull target differs from its push target.** Measured: an inline `git pull --rebase origin main` before `safe_push.sh` is fine on `main` (pull target == push target), but on a `workflow_dispatch` against `fix/<branch>` the job pulls `main` while `safe_push.sh` pushes `$GITHUB_REF_NAME`, so any *other* dispatch writing to the same branch makes every attempt fail `! [rejected] ... (fetch first)` and the run ends red for reasons the change did not cause. Dispatch one branch-targeting run at a time, and read the step log before calling a dispatch a regression.
- **A capped network call is visible in the step timestamps — use them as evidence.** A step that shows two gaps of exactly the cap (e.g. `22:51:24 → 22:53:58 = 154s` with `GIT_PULL_TIMEOUT=75`) is proof the wrapper fired and the step continued, which is stronger than "the run was green". Also prefer `timeout -k 10 <n>`: a bare `timeout n` only sends TERM and git can outlive it while children hold the pipe (verified: TERM-ignoring child dies at `n + 10` with SIGKILL/137).
- A workflow edit only takes effect from the **default branch**. Land it (branch → PR → merge), then read the value back out of the merged branch and check the *next* run's conclusion. A correct-looking diff is not a fix, and a fix parked on a branch changes nothing.
- **When a live deployed file's host/credential values match none of the committed templates, read the deploy workflow's generator step before theorizing about stale artifacts or FTP misroutes.** A workflow that writes a config file with hardcoded literals (e.g. a `$servername = 'mysql.50webs.com';` inside the block for host X) IS the source of the "mystery" combination you see live — byte-for-byte. The diagnosis order is: pull the generator step from `origin/main` (raw.githubusercontent or `gh api contents`), grep it for the exact literals observed in the deployed file, and if one matches, that's the root cause. Read the generator from `origin/main` fresh — a local checkout can be stale and make you conclude the step writes the *correct* value when its committed version does not.
- **A manual hotfix to an artifact a workflow deploys does not persist — the next scheduled run regenerates and re-uploads the broken version, reverting your fix.** If endpoints flip back to 500/503 shortly after a hand-applied FTP/file fix, the deploy is the regression source. Fix the generator (the workflow block that writes the file), land it on the default branch, then verify by watching the *next* run's deploy and re-checking the endpoint after it completes — never declare success from the hand-fixed state alone.
- **"Every PR and issue 404s" almost always means you queried the wrong repo, not that they are missing.** `gh` resolves the repo from the cwd's remote or the configured default, so a session with two repos in play (e.g. a monorepo plus its review repo) silently answers about whichever one it is standing in. Before concluding anything does not exist, re-run with an explicit `--repo OWNER/NAME` and print the same query against *both* repos side by side: the giveaway is that the "missing" numbers match the other repo's inventory exactly (a card reporting "only #23 and #24 open" was quoting the review repo while the monorepo had 16 open PRs and a 127-comment issue). Pass `--repo` on every `gh` call in any card or script that crosses two repos, and treat a 404 sweep as a scoping bug until proven otherwise.
- **A long comment body goes through a file, and the file must already hold the final text before you post.**
  `gh issue comment <n> --body-file <path>` is the reliable route for anything multi-paragraph (quoting, tables and
  newlines survive), but a retry loop that writes a *stub* to that path to "test the plumbing" will publish the stub —
  measured: a comment went live containing the single word `placeholder` while the real body sat in a different file,
  and removing it needed `gh api -X DELETE repos/O/R/issues/comments/<id>`, which 404'd during the same outage. Write the
  complete body, print its byte size, then post. When a post fails, keep the body file and append it to a small
  pending-queue JSON (issue, body path, bytes, purpose) so a later run flushes it instead of re-deriving the finding.
- **`gh api` has no `-o`, and big files need the raw media type.** `gh api ... -o out.json` fails with
  `unknown shorthand flag: 'o'` — capture stdout (`subprocess.run(..., capture_output=True)` writes bytes) or redirect in
  the shell. For a file over ~1 MB the contents endpoint returns metadata with an empty `content`, so fetch the bytes
  with `-H "Accept: application/vnd.github.raw"` on the same endpoint, or read
  `raw.githubusercontent.com/<owner>/<repo>/<ref>/<path>`; use the contents API only for `sha`/`size`.
  **Raw is CDN-cached — read blobs from it, never verify a write through it.** After a contents PUT returned
  `201` with a commit sha, the raw URL kept serving the pre-patch blob (same length, no new line) for at
  least a minute while the contents API already showed the new body — concluding "the fix did not land"
  from that read nearly caused a duplicate commit. Verify every write by re-reading
  `contents/<path>?ref=<branch>` or the commit object, and read a pushed commit's position with
  `compare/<commit>...<branch>`: `ahead_by > 0` means peers landed on top, not that your commit vanished.
- **To search a repo you have not cloned, pull the tarball once instead of fetching files one by one.**
  `curl -sL https://codeload.github.com/<owner>/<repo>/tar.gz/refs/heads/<branch>` into scratch, open it
  with `tarfile`, and grep every member in memory; `gh api repos/O/R/contents/<path> --jq .content |
  base64 -d` is the right call only for one known file. Do not treat an empty `search/code` result as
  proof a string is absent - code search indexes neither every file nor every revision, and it returned
  nothing for a flag name that the tree grep then found in a source file.
- **A flag/option existing in a binary's string table is not proof any code reads it.** When a setting
  file seems ignored, grep the SOURCE for its name (tarball above): a config filename can survive in a
  build as a dead string while the option table that would consume it no longer lists it. The absence of
  a reader in the current source is the finding - say "flag not consumed", not "app bug", and name the
  source location that would have to change.
- **`gh api` reads the repo from the endpoint URL — pass `repos/<owner>/<repo>/...`; a `--repo` flag after the positional endpoint errors with `unknown flag: --repo`.** For `gh api`, embed the repo in the path and keep other flags before the endpoint; unlike `gh pr`/`gh issue` subcommands it does not reliably take `--repo` trailing the endpoint.
- **A PR that downgrades a pinned action version (e.g. `actions/upload-artifact@v7` → `@v6`) trips the repo's pin-floor ratchet on its own head — that red is self-inflicted, not inherited.** The ratchet test (e.g. `test_action_pin_baseline.py`) asserts the floor, so the PR's own CI fails deterministically. Revert to the pinned version (or bump to the repo floor) before merging; do not dismiss it as a shared/main failure.
- **Writing many files to a busy shared branch via `gh api -X PUT contents/<path>` races — each PUT must carry the file's CURRENT `sha`, and a concurrent agent's commit invalidates it (`gh: is at <sha> but expected <sha>`, or a 409).** This is a lost-update race, not a bad payload — do not "fix" it by changing the content. Wrap each write in a small retry loop: GET the file's `sha` immediately before the PUT, attempt the PUT, and retry (3-4 times, ~1s apart) on the conflict; expect a real fraction of writes to retry when several agents commit to the same repo in the same minute. Never reuse one `sha` across multiple file PUTs. Same rule for large/binary payloads — and always verify by re-reading the contents API at `?ref=<branch>` (never the raw URL, which is CDN-cached).
- **Empty JSON from a `gh` read is usually a 403 quota hit — read stderr before concluding the repo is empty or the call is broken.** Both `gh run list -R O/R -L 300 --json ...` and `gh api ...` return `stdout` empty on `HTTP 403: API rate limit exceeded`, so `json.loads('')` raises `JSONDecodeError: Expecting value: line 1 column 1` and hides the real cause. When a scripted `gh` JSON call yields empty stdout, print `stderr` FIRST; if it says rate limit exceeded, stop querying REST and pivot to git refs (below) or wait for the hourly reset — do not re-run the same REST call or blame the repo.
- **Enumerator loops over `gh api` pagination blow the `execute_code` cell's ~300 s cap and kill the kernel — bound every crawl.** Walking all pages of a large inventory (hundreds of workflow folders, multi-repo run lists) inside one cell times out, and the timeout discards every variable you had accumulated. Either make it ONE `gh api --paginate --jq '...'` call that returns only the fields you need, or loop a small bounded page count per cell (`for p in 1 2 3`) and append results to a file, resuming in the next cell. Never trust an in-memory accumulator to survive a long crawl. The same cap kills per-file `git show <ref>:<path>`
  loops — pulling a few hundred workflow blobs one subprocess at a time exceeded 300 s and lost the kernel. Use one
  `git grep <ref> -- <pathspec>` for "which files/lines contain X", and
  `git grep -h -o -E '<pattern>' <ref> -- <pathspec> | sort -u` for a distinct token list.
- **When the REST quota is exhausted, enumerate PR merge-state from git refs — zero quota cost, no `gh` needed.** `git ls-remote origin 'refs/pull/*/head'` lists every PR's head sha (`<sha>\trefs/pull/<n>/head`); then `git merge-base --is-ancestor <head-sha> origin/main` (rc 0 = merged; rc 1 = unmerged) answers "is this PR landed" for a whole backlog in seconds without touching the API. To recover a PR's branch name, reverse-lookup `git ls-remote origin 'refs/heads/*'` (branch → sha) against the head sha. This is the exact fallback for a 403-blocked `gh pr list`/`gh pr view` sweep — it will not give you mergeability/CI verdicts, but it settles the merged-vs-open question the review usually needs first.
- **Distinguish "repo gone" from "the read path is degraded" before reporting an outage.** When contents and raw 404 and
  GraphQL answers `Could not resolve to a Repository`, cross-check the *unauthenticated* metadata endpoint:
  `curl -sS https://api.github.com/repos/O/R` returning 200 with the same `full_name`, `"private": false` and a recent
  `pushed_at` proves the repo exists and is public, so the fault is in the read path or transient. Retry with backoff,
  keep writing findings to disk, and never report "deleted" or "went private" from 404s alone — the same run can show
  metadata 200 with contents 404 and then everything 200 minutes later.

## Verification

- The workflow's own reference file defines done for that task.
- Cross-cutting: every claim about remote state (CI, merge, release,
  issue state) is backed by a fresh `gh` read, never memory.
