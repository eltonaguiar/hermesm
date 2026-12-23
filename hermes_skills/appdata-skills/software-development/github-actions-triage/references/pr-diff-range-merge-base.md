# PR diff-range guards: use the merge-base, not the base-branch tip

Rule: when a workflow computes the range a PR "introduced" with
`github.event.pull_request.base.sha` as the base, a branch that is far behind main looks like it
**deleted every file main added since the branch point**. Observed: a PR branch 2,762 commits behind
base triggered 14 false "deleted protected path" failures — the PR's own diff removed 0 of 53 files.
Every flagged path was present at the merge-base, absent at the guard's (tip) base, and absent at the
PR head, i.e. the guard compared against the wrong base, not a real deletion.

## Fix (resolve the merge-base)

In the "resolve the range" step, for `pull_request` events use the merge-base of the two endpoints,
not the tip of the base branch:

```bash
base="${{ github.event.pull_request.base.sha }}"
head="${{ github.event.pull_request.head.sha }}"
MB=$(gh api repos/${GITHUB_REPOSITORY}/compare/${base}...${head} --jq .merge_base_commit.sha \
      2>/dev/null || echo "$base")
if [ -n "$MB" ] && [ "$MB" != "null" ]; then
  base="$MB"
fi
```

## Verify before believing the red

For each flagged path, check presence at three refs: the merge-base, the guard's base (tip), and the
PR head. If a path is absent at the merge-base AND absent at the PR head, there is no deletion in the
PR — the guard is comparing against the wrong base. Count how many flagged paths are false positives
before diagnosing a repo data bug.

## Related

- A `fetch-depth: 1` checkout on `pull_request` does not contain the head sha unless you pin
  `ref: ${{ github.event.pull_request.head.sha }}` — the default checkout of the merge ref leaves the
  guard with nothing to resolve on the head side. (See antigravity-evidence-pages references for the
  shallow-checkout pin.)
