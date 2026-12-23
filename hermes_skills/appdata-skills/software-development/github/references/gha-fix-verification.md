# Verifying a claimed GitHub Actions fix actually landed

## When to Use

Use when a worker, subagent, or kanban card reports a workflow fix as done, or when a peer/audit report lists a workflow as RED. Never accept the claim or the report at face value — verify against the live repo and a real run.

A worker/agent/card saying a workflow fix is done is a claim, not proof. A fix is verified only when BOTH hold: the live file on the default branch contains the change, AND a run on the merged/main head completes success. Verifying one without the other has repeatedly produced false "fixed" verdicts.

## 1. Check the live file on main (not the PR, not local)

Read the workflow straight off `main` — a diff on a branch or a local dry-run proves nothing about what runners will execute:

```bash
gh api repos/O/R/contents/.github/workflows/<file>.yml?ref=main -H "Accept: application/vnd.github.raw"
```

Grep the output for the exact change (e.g. the `python-version:` value, the dependency pin, the new step). The raw contents endpoint is the ground truth; raw.githubusercontent.com is CDN-cached and can lag the write by ~a minute, so re-read the contents API for verification.

## 2. Dispatch the workflow on main and watch for a NEW run

`POST /actions/workflows/<file>/dispatches` returns an empty 204-style success — the HTTP response proves nothing. The only proof a run queued is a new run appearing with `event=workflow_dispatch`:

```bash
gh api -X POST repos/O/R/actions/workflows/<file>/dispatches -f ref=main
# then list runs, newest first, and confirm the new id has event=workflow_dispatch
gh api repos/O/R/actions/workflows/<file>/runs?per_page=3 --jq '.workflow_runs[] | "\(.id)\t\(.event)\t\(.status)\t\(.head_sha[:8])"'
```

Wait for it to complete and read its conclusion. A fired dispatch on a stale head (or on a branch whose push target differs) can run red for reasons unrelated to the change — read the failing step log before calling it a regression.

## 3. Resolve slugs before querying

- The workflow API slug is the FILE name (`2hour_challenge.yml`), which can differ from the display name (`2hour-challenge`) used by the UI and by audit reports. Probing the wrong slug 404s and looks like "workflow not found". List workflows first: `gh api repos/O/R/actions/workflows?per_page=100 --jq '.workflows[] | "\(.id)\t\(.name)\t\(.path)"'`.
- On this repo family, `?workflow_id=` on `/actions/runs` is silently IGNORED (returns repo-wide runs, not per-workflow). Always query `/actions/workflows/{id}/runs` or `/actions/workflows/{file}/runs` for per-workflow history.
- A run with `conclusion=null` is still queued/in-progress — not a failure. A `cancelled` run is usually a concurrency/storm-repo cancellation, not a defect.

## 4. Don't accept dry-run/local-only verification

A card that says "verified locally" (venv install, dry-run, unit test) and never pushed to `main` leaves the real workflow red. When you find a closed card whose workflow is still failing with the original error, re-open/investigate and require the live-file + dispatched-run proof above. Local success is a necessary precondition, never sufficient.

## 5. Reconciling audit reports

A tracker/peer report's "RED" list is a snapshot, not a verdict. Before creating cards or chasing failures, re-check the latest few runs on `main`: many flagged workflows turn out green (report stale) or the failure predates a landed fix. Bucket by fresh live conclusions, then act only on confirmed failures.
