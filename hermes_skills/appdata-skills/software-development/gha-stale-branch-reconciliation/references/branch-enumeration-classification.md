# Branch enumeration + classification (GitHub API or local clone)

Use when you need the full inventory of remote branches and a safe-to-delete classification. Works from the API alone (no clone) or from an existing partial clone (faster for large repos).

## Steps (local clone variant)

1. **Refresh refs first** — `git fetch origin --prune '+refs/heads/*:refs/remotes/origin/*' --quiet`. Without `--prune` you classify branches that no longer exist (measured: 529 stale refs vs 496 live branches). Partial clones (`blob:none`) fetch tips cheaply because trees/commits are all that is needed.
2. **Pull all PRs once, build a head-ref map** — paginate `gh api repos/{owner}/{repo}/pulls?state=all&per_page=100&page=N` with `--jq '.[] | [.number, .state, (.merged_at // ""), .head.ref, .updated_at] | @tsv'`. One sweep of ~2k PRs beats one call per branch.
3. **A PR association is recoverability, not containment.** Open PR → KEEP. Merged or closed-unmerged → *maybe* recoverable later via `refs/pull/N/head`, **not** a delete. Squash merges drop the branch commits; a closed PR never landed on main. Classify those names with the compare table in “Per-branch compare tiering” below — if `ahead_by>0` and `files` is nonempty, unique content is still only on the branch.
4. **Guard anyway**: if the tip committer date is newer than the PR `updated_at`, the PR ref is stale relative to the branch — do not delete. The inverse is not a green light: equal dates still leave unique files vs main.
5. **Split the no-PR set by age**: older than ~1 month (often whole agent families such as `claude/<name>-*`) -> archive-tag then purge; recent -> hold, they may be live work.
6. **Check protected branches** (`gh api 'repos/{owner}/{repo}/branches?protected=true'`) and always keep the default branch and deploy branches (`gh-pages`).
7. **Tip-SHA duplicates**: group `git for-each-ref --format='%(objectname) %(refname:short)'` by SHA; most repos have none, but a duplicate tip is the cheapest safe delete.
8. **Tag before deleting no-PR branches**: `git tag archive/<branch> origin/<branch> && git push origin archive/<branch>`, then delete. Tags make the purge reversible without relying on reflogs.

## Large-data-file duplication scan (across branches)

Git dedupes identical blobs, so "same file on 400 branches" is free unless the versions differ. To find the real garbage:

1. Build `main_map = path -> blob sha` from `git ls-tree -r origin/main`.
2. For every branch, stream `git ls-tree -r origin/<branch>` and aggregate: `junk[path] += 1` when the path is absent from main, `changed[path] += 1` when the sha differs, `foreign[sha] += 1` for both. Save aggregates to JSON every chunk.
3. **Chunk the loop** (~120-160 branches per `execute_code` call). A 300s kernel timeout kills the session state mid-loop; persisting aggregates lets the next call resume instead of restarting.
4. Rank by `size x branch count`, taking sizes from the checked-out working tree (`os.path.getsize`), and confirm whether versions are actually distinct by sampling: `git ls-tree -r origin/<branch> -- <path>` across 15 branches and counting unique SHAs (measured: ~10 distinct SHAs per 15 branches for committed `*.db`/data JSON).
5. Ground the size claim with two real numbers: `gh api repos/{owner}/{repo} --jq .size` (KB, GitHub's repo size) and `du` of `.git/objects/pack` locally. Report raw `size x branches` as an upper bound, not as reclaimed bytes.

## Per-branch compare tiering (API-only, no clone) — preferred for large repos

1. List refs: paginate `gh api repos/O/R/branches?per_page=100&page=N`, keep `name` + `commit.sha`. Reconcile a count discrepancy **by name**, never by number: a branch you just created (a docs/PR branch) is a legitimate +1 over yesterday's snapshot, and a merged PR's head branch disappearing is a legitimate -1.
2. One `compare` per branch: `gh api repos/O/R/compare/main...<branch>` → `status`, `ahead_by`, `behind_by`, `files[]`, `merge_base_commit`. Measured ~1.1 s/branch on a 497-branch repo (~9 min). Run it as a background job that rewrites the TSV every 25 rows, or a tool timeout loses the whole sweep.
3. Tier each branch:
   | Signal | Tier | Action |
   |---|---|---|
   | `ahead_by==0` and `files==[]` and `merge_base_commit.sha==tip` | SAFE | tip is an ancestor of main; nothing unique exists |
   | `ahead_by>0`, few files, paths absent from main | BUNDLE-FIRST | unique content; extract/bundle before any delete |
   | `ahead_by>0`, paths already on main with identical content | DUPLICATE | verify content, then treat like SAFE |
   | `compare` 404 "No common ancestor" | ORPHAN | KEEP — main cannot reproduce this history |
   | `422 diff taking too long` | UNKNOWN | keep, retry later with a narrower ref |
4. Default and deploy branches are never candidates, whatever the numbers say.
5. Watch for agent-generated families (`claude/<name>-*`, `rescue/*`, `backup/*`): they dominate the count and usually hold a single auto-generated doc each. A family of 96 branches each adding one unmerged log file is 96 refs and 96 small files, not garbage — decide about the *content*, not the branch count. Note also that `updates/` may be a protected path in the repo (`tools/protected_path_guard.py` style), which makes bulk-deleting those docs a policy question, not a hygiene one.

## Reversible deletion: what actually makes it recoverable

- For the SAFE tier nothing extra is needed: the tip is an ancestor of main, so `git branch <name> <sha>` restores it while main's history exists. State that in the report instead of implying a bundle was produced.
- For anything with unique commits: `git bundle create <name>.bundle refs/heads/<name>` must be **self-contained and non-shallow** — an incremental bundle needs its prerequisites preserved alongside. Verify by cloning from the bundle in a fresh directory, fetching the ref, comparing the tip SHA, and running `git fsck --full`; record the checksum, git version, prerequisites, storage path and the exact restore command.
- Bundles do NOT carry LFS objects, submodule repos, uncommitted work, or PR/discussion metadata. Inventory those separately before deleting.
- Fallback when the local clone is shallow and a bundle is impossible: `compare/main...<branch>` gives the full patch and `contents/<path>?ref=<branch>` gives file bodies, so a patch file plus the tip SHA is a recoverable record — label it as weaker than a bundle, do not present it as equivalent.
- Execute in batches of ≤20 with a recorded table (name, tip sha, reason, prior PR, backup path, UTC timestamp), conditional delete (`--force-with-lease=<ref>:<EXPECTED_SHA>`), re-inventory between batches.

## Pitfalls

- **Never treat a peer “purge-safe because it has a closed/merged PR” list as a delete set.** Cross-check every name against `compare/main...<branch>`. A list built from PR association plus “tip not newer than PR updated_at” still comes back mostly `diverged` with unique files vs main — squash dropped those commits, or the closed PR never landed. `refs/pull/N/head` is a recovery *hint*, not proof the unique paths exist on main. Import or archive-tag unique paths first; only `ahead_by==0` and `files==[]` with `merge_base==tip` is SAFE.
- **Never classify SAFE by ancestry alone in a squash-merging repo.** `git branch -r --merged origin/main` undercounts (squash writes a new commit). Use the compare table, not `--merged`.
- **`git ls-tree -r -l` hangs in a `blob:none` partial clone.** `-l` prints blob sizes, which are blob properties: git lazily fetches every missing blob to answer it (measured: >300s for one branch, then a killed kernel). Use `git ls-tree -r` (paths + SHAs only) and get sizes from the working tree or `gh api repos/{owner}/{repo}/contents/<path>?ref=<branch> --jq .size`.
- **A branch's `ahead` count can be enormous and meaningless** (hundreds of thousands) when main's lineage and the branch's merge-base are far apart; it measures inherited history, not unique work. Use it only to bucket branches, never as proof that a branch is valuable.
- **Expect `422 Reference does not exist` for part of a merged-PR list.** GitHub deletes the head branch on merge when
  the repo is configured to, so a snapshot taken earlier contains refs that are already gone. That is success, not a
  failure — count it separately instead of retrying.
- **Deleting merged branches does not shrink the repo.** Report the size claim with the check that decides it: if the
  large artefacts still appear in `git log origin/main -- <path>`, they live in main's history and only a history
  rewrite (`git filter-repo` / BFG, force-pushing every branch) reclaims bytes. Branch deletion is ref hygiene; say so
  instead of implying a space win. That rewrite is destructive and needs explicit owner approval — never bundle it
  into a "cleanup" pass.
- **Parse the API response with `json.loads` on the raw array.** Slicing the response by lines (e.g. `.splitlines()` then treating each line as one record) breaks on multi-line JSON objects and silently yields bogus counts (e.g. "distinct head branches: 0").
- The pulls list API's `merged` key is `null` for both open and closed-without-merge PRs; `merged_at` is the reliable truth.
- If you are fingerprinting a repo with thousands of PRs, prefer GraphQL for inventory (one query per page of 100) over REST to stay inside rate limits; REST is fine for the branch/pull listing above when total PR count is moderate.
- Deleting branches is irreversible: never delete from the open-PR set, and require owner approval before executing the delete script (the user's standing gate).
