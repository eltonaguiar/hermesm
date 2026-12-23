# gh CLI diligence loop — PR checks, failed runs, repairs

Programmatic GHA diligence with `gh` (authenticated) instead of browser CDP. Covers the
"diligently analyze failed Actions and open PRs" class of work.

## Poll PR check status reliably

- Use `gh pr view <n> -R <org>/<repo> --json statusCheckRollup,mergeStateStatus`.
  A check entry is pending while `conclusion` is null; `FAILURE`/`ERROR`/`CANCELLED` are fails.
- Do NOT trust `gh pr checks <n> --json`: it can return an empty array (total=0) in some
  states, which looks like "no checks" and will fool a green-wait loop.
- `gh run list --json` fields: the branch field is `headBranch`, NOT `branch` (wrong field =>
  "Unknown JSON field" error).

## Pull failing-job logs

`gh run view <id> -R <org>/<repo> --log-failed` prints only failed steps' logs; tail the last
~50 non-empty lines to see the assertion/error that matters.

## Repairing a pinned-inventory CI gate (drift)

A guard test asserts a pinned count of committed artifacts (e.g. `PARSED_ARTIFACT_COUNT` vs
`reports/*.json`). When it fails with "X committed, pinned Y":

1. Re-measure the committed inventory before touching the pin:
   `git ls-tree -r --name-only <ref> | grep -cE '^reports/[^/]+\.json$'`
2. If the count changed legitimately (a new artifact was committed), bump the pin to the new
   count and commit. If a file was removed, find out why before re-pinning.

This exact gate fails multiple PRs at once — one fix on one branch unblocks all of them.

## Merging a stack of related PRs

- When several PRs touch the same guard files, merge the green ones first, then rebase the rest
  onto the new `main` before merging — otherwise `gh pr merge` fails with GraphQL
  "Pull Request has merge conflicts".
- To rebase a PR head cleanly when the branch has local dirt: rebuild the branch from latest
  `main`, re-apply the fix, `git push --force origin <local>:<pr-branch>`, wait for green,
  then merge.
- Merge when green: `gh pr merge <n> -R <org>/<repo> --squash --delete-branch`.

## actionlint duplicate-key failures

`key "run" is duplicated in element of "steps" section` (same for `continue-on-error` /
`timeout-minutes`) with a blank gap before the second block usually means a merge dropped a
`- name: ...` line from a YAML step. Insert the missing step-name line — do not delete the
"duplicate" keys, the step itself is the one that lost its name.

## Report extras

- `gh` push responses surface the Dependabot vulnerability summary for the default branch
  (critical/high counts) — include it in the diligence report.
- `gh api repos/<org>/<repo>/contents/<path>?ref=main --jq .content | base64 -d` is the fast
  way to read a main-branch file (e.g. verifying a pin landed) without cloning.
