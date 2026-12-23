# Fleet scheduled-inventory & disable workflow

Use when the ask is "which of my repos still run scheduled Actions" or "disable the redundant actions" across many repos at once (a fleet sweep, not a single repo).

## Step 1 — Enumerate repos and their workflows

- `gh repo list --limit 200 --json name,isArchived` — the owner's full set.
- Per repo, list active workflows: `gh api repos/{o}/{r}/actions/workflows --paginate --jq '.workflows[] | select(.state=="active") | {name, path}'`.
  This is a CHROPY endpoint: it counts against the 5,000/hr core quota per call. A fleet sweep over ~110 repos with ~500 workflow-content fetches will exhaust the core quota mid-run — treat "no data" from a repo as `UNKNOWN`, not "no workflows", and re-query after reset.

## Step 2 — Detect schedules cheaply: raw fetch, not the contents API

Each active workflow's YAML resolves the "is it scheduled?" question, but fetching it via `gh api repos/{o}/{r}/contents/{path}` burns core quota per file. **Raw fetch is not rate-limited the same way:**

```bash
curl -s https://raw.githubusercontent.com/{o}/{r}/main/.github/workflows/{file}
# fall back to the master ref if main misses
```

- Parse `cron:` lines (`re.findall(r"cron\s*:\s*['\"]?([^'\"]+)", yaml)`) to flag scheduled workflows; a workflow with no cron and only `push`/`workflow_dispatch` is on-demand (fine per user standard), not scheduled.
- Distinguish **scheduled-but-running** (cron present AND recent runs exist) from **scheduled-but-dead** (cron present, zero/very old runs — e.g. archive repos whose last run is months old). Both matter; report them separately.
- A repo with Pages enabled but only `dynamic/pages/pages-build-deployment` has no user workflow — it is a platform-managed build that runs on every push. Do not count it as a scheduled workflow; it is push-triggered and harmless.

## Step 3 — Delta against the canonical repo (keep vs disable decision)

When the user's rule is "only [canonical repo] should own trading/audit actions; disable the rest, except true exceptions (e.g. a job-board repo) and anything with unique live value":

1. Fingerprint the canonical repo: `gh api repos/{o}/{r}/git/trees/main?recursive=1 --jq '.tree[] | select(.path|startswith(".github/workflows/")) | {path, sha}'` — the git blob sha IS a content hash, so identical files compare equal with zero extra fetches.
2. For each candidate repo, pull its tree the same way and compare per path:
   - sha equal → `IDENTICAL` → disable (pure duplicate).
   - same path, different sha → `VARIANT` → fetch and inspect the diff before deciding.
   - path absent from canonical → `UNIQUE` → fetch and inspect.
3. Classify VARIANT/UNIQUE effect: DEPLOYS_TO_LIVE (lftp/scp/rsync/curl to a live domain or prod host), API_TRIGGER_LIVE (curl/webhook to live endpoints), PAGES_BUILD (deploy-pages), or OTHER. Keep only workflows with a live effect the canonical repo does NOT also provide; disable the redundant rest.
4. Report the delta as a table (repo, path, classification, effect, keep/disable + reason) before changing anything; the user decides the final yes/no on the border cases.

## Step 4 — Disable, and verify

```bash
# get the workflow id
gh api repos/{o}/{r}/actions/workflows --jq '.workflows[] | select(.path=="<path>") | {id, state}'
# disable
gh api -X PUT repos/{o}/{r}/actions/workflows/{id}/disable
# verify: state must read disabled_manually
gh api repos/{o}/{r}/actions/workflows/{id} --jq '.state'
# re-enable later
gh api -X PUT repos/{o}/{r}/actions/workflows/{id}/enable
```

- `gh workflow disable -R {o}/{r} <file>` is the porcelain equivalent.
- **A 422 "Unable to disable this workflow" is not a failure to retry.** `dynamic/...` workflows (e.g. `dynamic/copilot-swe-agent/copilot`, `dynamic/pages/pages-build-deployment`) are GitHub-managed and cannot be disabled via the API. Treat 422 on disable as "not yours to disable": confirm it has no `cron`, exclude it from the target set, and verify the end state by counting remaining ACTIVE user-defined workflows (filter out `path|startswith("dynamic/")`), not by counting failed calls.
- **In a frozen/archive repo, disable ALL active workflows, not just the scheduled ones.** The archive will not be pushed again by intent, but one accidental commit re-arms everything — a push-triggered workflow left active is one push away from running again. A sequential disable loop over hundreds of ids (`gh api -X PUT .../disable` one at a time) completes in a couple of minutes; no parallelism needed.
- Disabling a workflow stops future runs but does not touch history or Pages settings; a disabled workflow's last run proves nothing about a schedule.
- Disabling a cron workflow is the right fix for a scheduled-but-dead or scheduled-but-placeholder workflow (e.g. a daily commit-generator the user decides is not real content).

## Pitfalls

- **Core API quota exhaustion makes a fleet scan lie by omission.** If the scan reports suspiciously few repos with workflows, the sweep hit the rate cap and silently skipped the rest. Re-run the sweep after the reset window (check `gh api rate_limit`), or use raw fetches for content reads.
- **A workflow can be conclusion-green while dead.** A daily cron that only rewrites timestamps/placeholder data commits every day and the Pages build churns without real content. Check what the job actually writes (commit-grep the repo) before declaring a scheduled workflow "valuable".
- **A failed run with zero steps and an empty/garbage log zip is a workflow-load failure, not a step failure.** When `gh api .../actions/runs/{id}/jobs` shows `steps: []` and the log zip is empty (`PK\x05\x06` end-of-central-directory only), the workflow YAML itself failed to load — typically an OLD copy on a non-default branch that still triggers on push while the default branch's copy is fine. Fix by deleting/retiring the stale branch (or updating its workflow copy), not by touching the default branch.
- **Schedules fire from the default branch only.** A cron defined in a non-default branch's workflow copy never runs on its own; but `push:` triggers DO run that branch's copy. So a stale branch with an old workflow can keep failing on every push to it even though the default branch is healthy.
- **When the user asks "check when these were last triggered", use `gh run list -R {o}/{r} --limit N`** (porcelain, avoids the raw JSON pitfalls) and report the latest run timestamp per workflow; separate push-triggered (expected to be recent only on activity) from scheduled (should be recent by cadence).
- **A run's `event` field tells you what triggered THAT run, not what the workflow CAN trigger.** A workflow whose last run was `push` may still carry `workflow_dispatch` in its `on:` block. To answer "which repos have manually-run actions", group recent runs by `event` for the recent view, then read each active workflow's YAML `on:` block to enumerate dispatchable workflows that simply haven't been dispatched lately — the last-run trigger alone under-reports the manual-trigger population.
- **A scan script run once per shard must derive its output path from its input, never hardcode it.** A hardcoded output filename means every shard overwrites the same file and silently discards all but the last shard's results; the loss surfaces only at aggregation when per-repo totals don't reconcile. Derive it: `outf = infile.replace(".txt", "_crons.json")`.
