# Building a per-workflow review corpus (shared-scratchpad layout)

When the user asks for a structured review corpus of a repo's GitHub Actions ("a folder per repo, categorized workflow list, latest run(s) + extracted logs, issues/PR notes, latest/older"), build this layout under the corpus repo (e.g. `GHACTIONS`):

```
<owner>_<repo>/            # folder named after the target repo
  readme.txt               # direct URL to the target repo, link first line
  workflows/WORKFLOW_INDEX.md   # categorized list of every workflow file (by prefix keyword)
  runs/<workflow>/README.md # latest-2 runs table + findings + silent errors + verdict
  runs/<workflow>/logs/     # gzipped job logs for those runs
  prs/PR_N/README.md        # per open-PR notes (meta + link)
  prs/INDEX.md
  latest/STALE_WORKFLOWS.md # never-run + stale (>=7d) list
  older/CHANGELOG.md
```

## Data sources (zero-cost first)

1. Inventory from the local clone: `glob(.github/workflows/*.yml)` — no API calls. Categorize by keyword: audit/dashboard, scheduled, deploy/publish, test/ci, data/collect, agent/ai (default buckets).
2. Use an existing tracker sqlite snapshot if one exists (`runs`, `run_jobs`, `findings`, `silent_errors`, `review_verdicts` tables) for the latest-N runs per workflow — a `ROW_NUMBER() OVER (PARTITION BY path ORDER BY created_at DESC)` window gives latest 2 cleanly.
3. Pull logs from a collector host with `tar --files-from` (see github-actions-log-access Route E). Copy only the log files the manifest needs.
4. Staleness: derive from max `created_at` per workflow parsed as ISO; a workflow with no row in `runs` is never-run. Non-YAML dynamic paths (e.g. `dynamic/pages/...`) will appear in the tracker — filter them out of the never-run report.

## Multi-agent merge discipline (shared corpus repo)

- Expect add/add conflicts: several agents may scaffold the same folder simultaneously. Resolve by **keeping both layouts** (upper/lowercase dirs, or two index files) rather than deleting the peer's tree. Merge the two INDEX/readme by keeping the richer of the two, and note the coexistence in the index.
- **Never commit inside an active `git rebase` state** — the commit lands on a detached HEAD and the next `rebase --abort` discards it. If this happens, recover from reflog: find the commit you made, check its parent equals `origin/main`, then `git reset --hard <that-commit>` (a clean fast-forward) and fetch/rebase/push.
- Re-fetch before every push: on a busy shared repo the remote moves between your fetch and your push. Sequence that works: `fetch origin` → `rebase origin/main` → `push origin main`; if rebase conflicts, resolve, `git add -A`, and continue the rebase with `git rebase --continue` (NOT a plain commit).
- After push, verify via API (`gh api repos/{o}/{r}/contents/...?ref=main`) that the folder and HEAD landed — a rejected push with a green local commit is still unpublished.

## Log-pull pitfalls (learned on Windows)

- A tar command with 800+ literal paths exceeds the Windows command-line limit (WinError 206). scp the paths file up, then remote `tar -czf ... --files-from /tmp/paths.txt --ignore-failed-read` (some logs are already pruned; tar exit 2 on one missing member sinks the whole pull).
- Write the paths list with `newline="\n"` — a CRLF list makes every remote path end in `\r` and all fail with `Cannot stat`.
- Keep the extracted tarball and raw logs in scratch until the corpus tree is built, then remove them (they are re-derivable from the remote host).
