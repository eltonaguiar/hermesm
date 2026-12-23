# Merge-queue triage for a busy repo

An audit produces findings; findings produce cards; cards produce branches. In a repo whose commit rate exceeds
its review rate the branches outnumber the merges and start to collide. This is the procedure for turning a pile
of green PRs into an order someone can execute.

Use it when: more than ~3 PRs are open against the same area, a patch has already had to be re-derived once, or a
hand-off claims work is "landed" and you need to know what is actually in which state.

## 1. Snapshot the queue

```bash
gh pr list --repo <owner/repo> --state open --limit 40 \
  --json number,title,headRefName,createdAt,isDraft,mergeable,statusCheckRollup,files
```

Per row keep: number, file count, `N ok / M fail / K running`, and one line on what it does. `mergeable` is
frequently `UNKNOWN` because GitHub has not computed it yet — **do not read `UNKNOWN` as conflict-free**; it
means the question was not answered. Repeat for any companion repo that holds the tools gating the first one.

## 2. Build the overlap matrix

The only number that decides merge order is file-set intersection. Get the merged tip's file set from the
commit that landed it (`repos/<r>/commits/<sha>` → `files[].filename`), then intersect:

```python
def files(n):
    return {f["path"] for f in json.loads(gh("pr","view",str(n),"--json","files"))["files"]}

merged = {f["filename"] for f in merged_commit["files"]}   # the tip that already landed
print(len(p_a & merged), len(p_b & merged), len(p_a & p_b), len(merged | p_a | p_b))
```

Three outcomes to report, in this order of severity:

- **Intersection with the merged tip** = stale hunks. Those hunks no longer apply; the branch needs a rebase and
  its advertised file count is inflated. A PR described as "N files" is really `N − stale`.
- **Intersection between two open PRs** = near-duplicates. Whichever lands first makes the other's shared hunks
  stale. Measured: 59-file and 42-file branches sharing 39 files; the 59-file one also carried 19 hunks already
  on the tip. Merging both as-is guarantees a conflict and a second rebase.
- **Union larger than any single PR** = the work could be split; say which files each PR uniquely owns.

## 2b. Measure the merge itself, and prove containment

File intersection predicts conflicts; it does not measure them. Run the three-way merge in memory
(git ≥ 2.38, no worktree, no push):

```bash
for n in <pr numbers>; do git -C <clone> fetch origin refs/pull/$n/head:refs/remotes/pr/$n; done
git -C <clone> merge-tree --write-tree --name-only <origin/main sha> <pr head sha>   # exit 1 = conflicted
```

Output contract: line 1 is the written tree oid, then one path per line for the conflicted files;
informational lines (`Auto-merging …`, `CONFLICT (content): …`) interleave and must be filtered out of the
count. Report as `clean N / conflicted M` and name the conflicted paths — they decide the fix: a generated
artifact means *regenerate in stack order*, a single YAML file means a small rebase, a 19-file workflow set
means the branch is dead.

Fetch pitfalls: a wildcard `+refs/pull/*/head` fetch times out on a repo with 1,500+ PRs; `git fetch origin
<sha>` fails with `couldn't find remote ref` on GitHub. Single-ref fetches are the working path.

Before saying one PR supersedes another, prove **containment**: compare the resulting values (the config key,
the emitted rows) at `main`, at head A and at head B, and count files where A still differs from main but B
covers them, plus the files only A carries. Measured: 46 files of unlanded delta in A, 39 covered by B with
identical values, **7 unique to A** — so the correct action was "merge B, cherry-pick A's 7", not "close A".

Stacked PRs change the whole reading. `base.sha == parent.head.sha` means shared files are inherited, not
duplicated: 13 PRs resolved to 3 stacks (`#1572 → #1575 → #1578`, `#1572 → #1574`, `#1567 → #1573`) plus 7 roots,
and only one pair with different bases was a genuine duplicate. Never merge a child before its parent; after the
parent lands, the child needs a rebase before its green means anything.

Staleness is a separate column: `gh api repos/<r>/compare/<head>...main` → `behind_by`. A branch 15 commits
behind can still merge clean, so publish both and do not infer one from the other.

## 3. Order by overlap, not by age or by check count

1. **Zero-overlap-with-merged first.** A branch that touches nothing on the tip applies cleanly and cannot
   invalidate the others.
2. **Then the unique remainder of the duplicate.** Reduce the larger PR to `files − shared`; if that is empty,
   close it and say so.
3. **Then anything the other PRs do not touch.**
4. **Dependency order beats size** where one PR's artifact is the other's baseline (e.g. a fix that removes a
   violation, then the rule that flags it — fix first, rule second, and never allowlist a finding the other PR
   removes, or a strict baseline goes stale on the next unrelated push).

## 4. Separate "red because of this PR" from "red because of the repo"

A PR can carry a failing check that has nothing to do with it. Read the failing job's tail (`gh run view <id>
--repo <r> --log-failed`, then print the **last** lines — grepping for `error` returns environment noise):

- A render-time or readiness gate that fails closed on **pre-existing** state fails on every PR regardless of
  content. Measured: `BLOCKED (2 reasons)` naming two P0 items in a PR that touched neither. That check carries
  no information about the branch; either scope the gate to the artifacts the PR touches, or take it off the
  per-PR list until the underlying items pass.
- A new rule that fails on **real, pre-existing violations** is working as designed. Report the violations and
  the merge that removes them; do not baseline them away as a shortcut.
- A run on a superseded head is neither (see the skill's section on PRs that read red when they are not).

Cross-check the numbers in a failing gate against the committed artifact it describes (e.g. a gate log printing
`within=18.3 matched=383` and the same pair in the JSON it is stamping). Agreement between gate and artifact is
worth one line; disagreement is a finding.

## 5. Report shape

A short table is the deliverable: `repo | PR | files | checks | one-line verdict | order`. Then three statements:

- the order, with the reason per step (zero-overlap, unique remainder, dependency);
- what to close, and why closing is correct rather than rude;
- the queue-level observation when it applies: *N open PRs, 0 merges* means verified work is accumulating faster
  than it lands, and the next audit pass will be verifying branches that no longer apply.

## Pitfalls

- **Do not trust the branch's own file count.** It includes hunks already on the tip.
- **Do not merge "all green" in a batch.** Green individual branches with a 39-file intersection are a conflict,
  not a queue.
- **Do not re-derive a patch before checking whether its base moved.** Two hand-offs of the same change were
  already resolved by a different PR; the rebase was the work, not the edit.
- **`mergeable: UNKNOWN` is not a pass.** Re-read it after a rebase, or state that the field was unavailable.
