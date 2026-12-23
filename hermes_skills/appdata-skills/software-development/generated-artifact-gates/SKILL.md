---
name: generated-artifact-gates
description: "Use when gate CI re-verifies committed generated artifacts."
version: 1.0.0
---

# Generated-artifact gate workflows

Some repos commit generated artifacts (JSON gates, HTML state pages, threshold/registry snapshots)
and gate CI on them: the pipeline re-renders the artifact from the current tree and fails unless the
committed version matches. Seen in antigravity_review (gates.yml) and findtorontoevents. Landing a
PR in such a repo is a fixed procedure, not a hunt.

## Detect the gate first

- Grep the workflow (`.github/workflows/gates.yml`) for the render/verify steps and the test
  invocation (often `python tests/test_x.py` run as scripts — NOT pytest; many `sys.exit(0)` at
  module level, which makes `pytest` collection explode with INTERNALERROR).
- Read the verifier: does it hash the **committed blob** (`git show HEAD:<path>`) or the working
  copy? Gate tools commonly read the committed blob so that build-time mtimes/rewrites cannot
  spoof the check. This decides the ordering below.

## Procedure

1. **Rebase/conflict resolution on generated artifacts: take the canonical side and re-verify,
   never hand-merge.** For a frozen registry/threshold artifact, `git checkout --ours` (main is
   newer/canonical), `git add`, then run the generator's `--check` to confirm the file still
   matches its frozen inputs. Regenerate with the repo's own tool when the artifact is derived
   (e.g. `tools/derive_survivor_counts.py --check`), do not edit JSON by hand.
2. **If the verifier reads the committed blob, commit the regenerated input BEFORE running the
   stamp step.** The stamp writes a document that records the sha of the threshold/status file as
   committed. If you stamp before committing, the stamp freezes the stale sha. Order: regenerate
   input → commit → run stamp → commit stamp → re-run the whole gate list.
3. **Triage gate failures against a pristine baseline.** `git worktree add --detach <dir>
   origin/main`, run the same failing tests there. Identical failures = environmental (missing
   gitignored inputs like `docs/all_trades_canonical.json` or price panels), not your branch —
   say so instead of inventing fixes; the local clone simply lacks the data CI has.
4. **Never trust locally regenerated artifacts when their inputs are gitignored** (large data
   files, CSV panels). Local regen then diverges from CI (e.g. T7 fails locally, passes on CI).
   Solve the data problem or leave the artifact to CI — committing a local regen encodes false
   failures.
5. **A PR branch far behind main is usually stale data churn, not work.** Find the single real
   commit (`git show --stat <sha>`), then `git checkout -B clean origin/main && git cherry-pick
   <sha>` instead of rebasing a hundred churn commits through conflicts.

## Pitfalls

- **The deploy/Pages workflow carries gate steps that `gates.yml` does not.** A PR can show `gates`
  SUCCESS and still fail `Deploy GitHub Pages` on its own `build` steps (e.g. `Flat ledger parity`,
  which is not part of the gate suite). Treat the deploy run as a second gate list: read ITS failed
  step (`gh run view <id> --json jobs --jq '[.jobs[]|{n:.name,f:[.steps[]|select(.conclusion=="failure")|.name]}]'`)
  instead of concluding the repo is green because the gate suite is.

- Stamping before committing the regenerated input produces a stale stamp (the verifier reads the
  committed blob, not your working copy). Commit → stamp → commit.
- **`--stamp` will not re-write a timestamp it considers unchanged.** When `gate_stamp.json`
  already exists the renderer prints "nothing changed: the stamp and the stamped spans already say
  this" and keeps the old `status_as_published_at`; the next CI run then fails with "committed X |
  this commit renders Y". `rm docs/gate_stamp.json` first to force a fresh render, then
  `commit_gate_stamp.py --write` and `git commit --amend`, so the stamp lands in the same commit
  as the status file it quotes.
- **A repair tool that says "nothing to do" may be reading a stale measurement.** When `--check`
  reports the artifact is back on the pre-fix state while the repair tool says "no defect found",
  compare the measurement artifact's `generated_utc` against the ledger's `regenerated_at`: a
  measurement older than the ledger describes a ledger that no longer exists, and it silently
  disables the repair. Re-measure with the tool that writes the measurement first, then re-run the
  repair. The durable fix is a refusal in the tool (reject a measurement older than the ledger and
  print the re-measure command) — never trust "already applied".
- **Tests that pin a live measurement's literal, or an entry's position in an append-only log, rot
  on every honest data change.** Derive the value from the artifact
  (`json.load(f)["measurements"][key]["sd"]`) and find log entries by content, not `log[-1]`. A
  positional assertion only passes while it is the last thing appended — and a suite that aborts on
  an earlier failure hides the broken one until you fix that first failure.
- **A merged snapshot fix is not a fix on main until you read main's blob back.** Squash-merging a PR that only edits a generated/documented artifact can land the merge while the file edit is lost to a parallel revert: the PR reads `MERGED`, main keeps the stale numbers, and the gate stays red for every PR built on it. After the merge, `git show origin/main:<path>` and grep for the value you changed - the merge state says nothing about the file - and check for a follow-up "restore <artifact> lost from main" PR before redoing the work yourself, since the fleet usually files one within the hour.
- **Do not force-push a rebased branch.** Push the rebased head under a new branch name, open a
  fresh PR, and close the old one with a one-line reason. Repo AGENTS.md forbids the history
  rewrite, and a new branch gets the same review with none of the risk.
- Running `pytest` on a repo whose tests are standalone scripts blows up with INTERNALERROR from
  `sys.exit()` at import time. Run them the way the workflow does: `python tests/test_x.py`.
- The thresholds/registry `--check` may pass while the STAMP still fails because the stamp's
  recorded sha is that of HEAD's version of the file, not the working copy's. Always diff your
  HEAD against origin/main for that file before concluding the conflict is solved.
- A `--check` output of "13 pass / 2 fail (local)" vs "14 pass / 1 fail (CI)" usually means a
  missing gitignored input, not a code regression. Verify the input exists in the tree before
  debugging the check itself.
- **When a gate couples a published *measurement* to a ledger, regenerate it in the SAME commit.**
  The failure reads like a logic bug in your change but is a two-file atomicity rule: the gate
  diffs `ledger.json` against its base, sees it changed, then recomputes the statistic and fails
  because the published number's `input` hash no longer matches ("published sd X (input aaa) vs
  ledger now implies Y (input bbb)"). The gate's own message names the regeneration command —
  run it, commit the output with the ledger, and never hand-edit the printed number (the ledger,
  not the number, is the source). Diagnose by reading the failed step's log for that message
  rather than re-reading your diff: the diff is usually correct and the artifact is stale.
- **A review of a deployed generated page is a review of one BUILD, not of the code.** The page
  usually prints its provenance (build commit + generated date): read it first and compare it with
  HEAD of the generator. A finding like "this function compounds overlapping positions" may already be fixed in the tree while the deployed page still shows the old number - the right action
  is then to regenerate and redeploy, not to re-open the code. Grep the current source for each
  claim before planning a fix, and say which build every number came from.
- **Rendered-content reads only see the SELECTED tab of a tabbed page.** A row table behind another
  tab reads as "no matches": quote the tab you read and what was absent, never a page-wide
  negative, and switch tabs before concluding a row does not exist.
- **Read a red gate's log before declaring a PR unmergeable.** `gh run view <run-id> --log-failed |
  tail -30` usually names the exact command and file; a one-command fix is common, and posting that diagnosis as a PR comment is a complete answer when the branch is not yours to push.
- **A snapshot-vs-live tolerance guard that goes red on a PR is usually main's drift, not the PR.**
  Before reading the branch diff, check the workflow's latest runs on main
  (`gh run list --branch main --workflow "<name>" --limit 3`): if main fails the same test, fix it
  on your own branch off origin/main and every open PR inherits the fix. Repair by re-reading the
  live source ONCE and updating, in the same commit, the snapshot integers AND every derived field
  (recomputed rates, `captured_at_ref`, the source's `generated_at`) - the guard's own message
  usually spells this out. Keep the block's internal invariants true (covered <= universe, scored
  <= closed), leave the dated analysis prose alone, and append to any observation log instead of
  editing it. In a multi-GB repo, do it in a sparse worktree
  (`git worktree add --no-checkout <dir> -b <branch> origin/main` -> `git sparse-checkout set
  <dirs>` -> `git checkout`) so only the gate's files materialize.

6. **Regenerate the dependent chain in dependency order, not file order.** One data change (a
   ledger repricing, a re-mint) invalidates every artifact derived from it, and each tool reads the
   previous one: measure → repair → re-mint stats → re-mint clusters → re-render page rows →
   re-derive the sensitivity/gate reports → rebuild the state/readiness pages → stamp. Running them
   in the wrong order leaves numbers that disagree with each other and gates that fail on the third
   pass after passing the first two. Re-run the whole gate list after the chain, not after each
   tool.

## References

- `references/antigravity-review-gates.md` — the antigravity_review gate toolchain: which tool
  writes what, the dependency chain, and the exact commit/stamp ordering.
