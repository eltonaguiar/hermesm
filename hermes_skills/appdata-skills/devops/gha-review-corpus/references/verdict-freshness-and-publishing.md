# Verdict freshness, and publishing to a shared corpus

## A verdict is a claim about code AND runs at a moment in time

`GREEN_VERIFIED` / `RED` / `SILENT_FAILURE` describes a specific tree at a specific sha with specific runs behind it. Nothing about the label
makes it expire on its own, but the repo moves under it: the defect gets fixed, the workflow gets rewritten, the failing dependency gets pinned.
A board that mixes fresh and stale rows reads as a live assessment when it is a museum.

**Before reporting any verdict distribution as current, compute the age spread of the red-family rows.** Group `RED` + `SILENT_FAILURE` +
`COST_DEFECT` by `reviewed_at`/`updated_at`. One date across every row means the board is a single snapshot, not a rolling audit — say that
plainly instead of quoting the counts as if they were verified today. A board showing "RED 10, GREEN 411" where all 10 reds share one date and
only a handful of rows have a `REVIEW.md` behind them is not evidence-grade.

## Re-adjudicate in cost order

1. **Tree-decidable** — no run needed, works while the REST quota is zero: a literal secret is present or absent in the file; a guard echoes a
   matched value or only a count; an unbounded `git pull --rebase` is still unbounded. Do these first.
2. **Run-dependent** — needs a run id plus a log line. Blocked by `core: 0`; do not guess.

## Static evidence does not promote a verdict

The corpus rule (run id + cited log line + a real side effect) exists precisely so a label cannot be moved on inspection alone. When you measure
the code and the defect is gone, **record it as a recheck note and leave the verdict**. Two reasons: the fix may not be exercised yet, and removing
a literal secret does not prove the credential was rotated or that an already-published copy is gone — that stays open regardless.

Write the recheck as its own file in the workflow tree (`RECHECK_<timestamp>.md`) stating the sha measured, what each check found, and which rows
were NOT re-checked and why. That is a progress record a later pass can build on; silently editing `meta.json` is not.

## The stale-ness is itself the finding

When a board's red rows are days old and nothing re-checks them, report that as the defect. The remedy is a re-check deadline or a freshness
gate on the rows — not another one-off sweep that goes stale the same way.

## Publishing when your local clone has diverged

A shared corpus clone frequently carries local-only commits (a previous agent's run, or your own earlier work) that are NOT on `origin/main`.
`git pull --rebase` then replays them and hits conflicts in files you never touched.

- **Detect first:** `git log --oneline origin/main..HEAD`. Non-empty means the clone is divergent; `git status --porcelain` clean does not mean
  the branch tracks main.
- **Do not push that branch** — you would be publishing other agents' unreviewed commits, and a force-push is off the table entirely.
- **Publish only your file:** `git fetch origin main`, add a worktree at `origin/main` (`git worktree add -B <topic-branch> <path> origin/main`),
  copy in the single file you authored, commit, push the branch, and open a PR. Base it on `origin/main` so the diff contains one file.
- If a rebase is already mid-conflict, `git rebase --abort` restores the pre-attempt state safely; it is not a destructiveness question the way
  `reset --hard` is.
