# Shared multi-agent review corpus (GHACTIONS scratchpad)

The user runs a swarm of agents reviewing every workflow of a target repo end-to-end. The
shared review corpus lives in the `GHACTIONS` repo under a **per-target-repo folder**; any agent
may extend it, and agents check it before starting a workflow review so two peers never duplicate
the same workflow.

## Folder contract (user's spec)

For a target repo `OWNER/REPO`, create `GHACTIONS/OWNER/REPO/` containing:

- `readme.txt` — direct link to the target repo (first line: `Target repo: <url>`).
- `INDEX.md` (+ optional machine `INDEX.json`) — human index of the whole tree.
- `workflows/WORKFLOW_INDEX.md` — categorized list of every workflow file (group by role:
  audit/dashboard, scheduled, deploy/publish, test/ci, data/collect, agent/ai).
- `runs/<workflow-slug>/` — per-workflow folder with `README.md` (latest 2 runs: run_id,
  event, status, conclusion, created_at; findings; silent errors; review verdicts) and
  `logs/` (gzipped job logs, names `{run_id}_{job_id}.log.gz`).
- `prs/PR_N/` — one folder per open PR with `README.md` (number, title, url, author, head→base,
  mergeable, review decision, diff stats). Include a `prs/INDEX.md`.
- `latest/STALE_WORKFLOWS.md` — never-run workflows + workflows whose latest run is stale
  (≥7 days). Staleness is age-vs-cron-period, never membership in a run listing. The tracker's
  `runs` table can contain non-YAML dynamic paths (e.g. `dynamic/pages/pages-build-deployment`);
  annotate those as not-workflows rather than reporting them as never-run defects.
- `older/CHANGELOG.md` — changes to the scratchpad itself.
- Peer-collaboration layout may coexist (uppercase `WORKFLOWS/<slug>/meta.json` +
  `WORKFLOWS/<slug>/latest/` + `older/` + `CLAIMS/` + `_state/`): treat a peer's scaffold as
  canonical when it already exists, and add your complementary artifacts alongside; never
  clobber a peer's tree.

## Building it once

1. **Inventory locally, not via API**: list the local clone's `.github/workflows/` directory
   (search_files, target='files') — zero API calls, gives every YAML path (count matches the
   GHACTIONS README's workflow count).
2. **Prefer the tracker DB over the API**: `tracker_snapshot_fresh.sqlite3` holds `workflows`,
   `runs`, `run_jobs`, `findings`, `silent_errors`, `review_verdicts`. Compute the latest-2-runs
   window with a window function over `runs` partitioned by `path` ordered by `created_at DESC`;
   join `run_jobs` for log paths. The corpus can be built entirely from the DB + collector logs
   and consume **zero** REST calls.
3. **Pull the needed logs from the collector host in ONE transfer** (see the
   `github-actions-log-access` skill): `tar -czf --files-from <list> --ignore-failed-read`
   over ssh.
4. Write READMEs from the DB rows (findings are mined log text — quote sample lines, never just
   counts).
5. Commit locally; the shared repo's `main` moves often (peer pushes), so expect fetch→rebase→push.
6. After building, delete temp extraction artifacts (the pulled tarball, `logs_raw/`); keep only
   the manifest/inventory JSONs if you need to re-run.

## Git collision recovery (two agents build the same path)

- A peer can start the same per-repo folder before you push → **add/add conflict** on your files.
  Resolve by keeping BOTH: they are complementary (e.g. peer's canonical WORKFLOWS/ + your
  runs/ + stale summary), not alternatives.
- Never `git commit` to resolve a rebase conflict — that creates a detached-HEAD commit mid-
  rebase and leaves a stale `rebase-merge` directory. Instead `git add` the resolved files and
  `git rebase --continue`. Recovery if it already happened: `git rebase --abort`, then find the
  merge commit in `git reflog`; if its parent equals current `origin/main`, `git reset --hard`
  to it and push (clean fast-forward).
- If push is rejected again after a rebase, the remote moved again: `git fetch origin` and
  `git rebase origin/main` again — do not force-push; converging on a moving main is normal here.
- `--depth 1` clones are fine for building the corpus (no history needed), but they make
  `merge-base --is-ancestor` checks unreliable — don't use them to judge ancestry.

## Verification before reporting success

- Push actually landed: confirm remote HEAD (`gh api repos/O/R/commits/main`) matches local HEAD,
  and the folder appears in `repos/O/R/contents/...?ref=main`.
- Counts reconcile: workflows inventoried == YAML file count; log files on disk == the count of
  nonzero log_path rows in the window; open-PR folders == `gh pr list` count.
- Leftover conflict markers: scan the tree for `<<<<<<<` before committing.
