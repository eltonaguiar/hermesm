# PR / CI truth: what is actually mergeable, and what a gate is actually checking

Use when the operator asks "are the open PRs mergeable / is main green / why is this check red".
The expensive mistake in all of these is answering from commit counts, filenames or a single green
check instead of measuring the merge.

## 1. Merge-cleanliness is not containment

Before calling two PRs duplicates because they share files, compare **bases**:

```
gh api repos/O/R/pulls/<n> --jq '{base:.base.sha, head:.head.sha, title:.title}'
```

A child whose `base.sha` equals another PR's `head.sha` is **stacked**, not duplicated. Shared files
are then inherited by construction and the child's diff is only the increment. Merge order follows
the chain: parent first, then rebase the child (its base sha moves, so its old green checks no
longer describe the merge).

Only call a pair genuinely duplicate when their bases differ **and** they set the same files to the
same final values.

## 2. Test the merge instead of estimating it

```
git merge-tree --write-tree --name-only <main-sha> <pr-head>   # git >= 2.38
# rc 0 = clean, rc 1 = conflicts; the tree oid is printed first
```

- It performs the real three-way merge in memory: no worktree change, no branch, no push.
- Parse **only path lines**. The output also carries `Auto-merging <path>` and
  `CONFLICT (content): Merge conflict in <path>` message lines; counting those inflates the conflict
  count several-fold.
- Report per PR: clean/conflict + the conflicted paths. "Mergeable" from the API only means no
  conflict against the base recorded at that moment — it says nothing about main's later commits.
- A generated artifact (hub JSON, payload blob) as the single conflicting file means the remedy is
  **regenerate in stack order**, not hand-resolve.

## 3. Two-dot diffs blame a PR for the base branch's own commits

`git diff base head` is two-dot. When the base branch has moved on since the fork, every path base
added and head lacks is reported as **deleted by head** — a deletion the PR never made. GitHub's
compare endpoint is three-dot (merge-base), so the two disagree:

- compare says `removed: 0` while a local `git diff --diff-filter=D base head` names files → trust
  compare; the local diff has the wrong semantics for review.
- Diff from `git merge-base base head`, never from base.

## 4. A gate that cannot compute its range must fail, not skip

"Cannot resolve the range" is the failure mode that turns a guard into decoration: the job goes green
having checked nothing. Rules:

- `exit 2` (or raise) on an uncomputable range, with the remedy in the message.
- Fix the **caller** (fetch depth), never the gate's strictness.

## 5. Reproduce the CI fetch pattern before trusting merge-base logic

`actions/checkout` with `fetch-depth: 1` plus `git fetch --depth=1 origin "$base"` leaves **no
common ancestor**, so `git merge-base` returns non-zero and every PR becomes "undecidable". Any
merge-base-based gate therefore needs the workflow to fetch deeper.

Simulate the runner exactly, in a throwaway repo:

```
git init -q && git remote add origin <url>
git fetch -q --no-tags --depth <D> origin <head-sha>
git fetch -q --no-tags --depth <D> origin <base-sha>
git merge-base <base-sha> <head-sha>     # rc != 0 means depth D is too small
```

Measure the depth instead of guessing: probe D = 1, 10, 50, 100… and stop at the first that resolves.
Observed spread on a fast-moving repo: an active PR resolves at 10, one 79 commits behind needs 100,
one 1600 behind needs ~1608. Ship a **deepen-until-reachable loop** rather than a single depth:

```
for depth in 50 200 2000; do
  git fetch --no-tags --depth="$depth" origin "$base" || true
  git fetch --no-tags --depth="$depth" origin "$head" || true
  if git merge-base "$base" "$head" >/dev/null 2>&1; then echo "resolved at $depth"; exit 0; fi
done
# exhausted: warn, let the guard fail closed
```

`behind_by` from `compare base...head` gives the depth a PR needs; `ahead_by` is its own commit count.

## 6. An exhausted REST quota looks like "nothing diverged"

When core quota is spent, `gh api repos/.../compare` returns an error body; tolerant JSON parsing
turns that into `{}` and `ahead_by` is `None`, which reads identically to "no divergence" in a loop.

- Check quota first: `gh api rate_limit --jq .resources.core`.
- Prefer the **git wire protocol** for measurements — `git ls-remote`, `git fetch --depth`,
  `git merge-tree` are not rate-limited — and keep REST for what only REST exposes (check runs, logs,
  mergeability, PR metadata).
- Treat "0 compared / all None" as a failed measurement, never as a result.

## 7. Comment-aware parsing of a heavily commented workflow tree

This estate documents its history in `#` blocks that contain literal `key: value` strings. A naive
regex over the file over-counts declarations (measured: 421 naive matches vs 403 real values; 143 vs
137 `true`; 139 vs 136 files).

- Skip lines whose first non-space character is `#`.
- Strip trailing comments before parsing: `re.sub(r"\s+#(?![^{]*\}\}).*$", "", line)`.
- Report **values** and **files** separately — one file can declare the key in two blocks, so
  `files_with_X` and `X_values` differ and mixing them produces an unreconcilable total.

## 8. Auditing outbound URL dependencies (dead endpoints)

1. Extract every URL from the workflow files with one regex; count distinct.
2. Drop the unprobeable ones — anything containing `$`, `{{`, `}}`, `<`, backticks is a shell
   template, not a URL.
3. Probe sequentially: `curl -s -o /dev/null -w "%{http_code}" --max-time 12 -L <url>`.
4. Classify: 200 alive; 403 alive-but-gated (directory listing denied, auth wall) — not a defect;
   000 no answer; 404 candidate defect.
5. **Before calling a 404 a defect, ask whether the workflow creates the file itself.** Diagnostic
   workflows that upload over FTP and then fetch produce 404 at rest — expected absence; count those
   separately so the headline number is not inflated.
6. For each real 404, record whether the owning workflow is `schedule`d (bleeding) or
   `workflow_dispatch`-only (manual, lower urgency), and state the remediation choice explicitly:
   repoint at the surviving path, restore **and version** the file, or retire the workflow.
