# Purge resolved failures, with backups

Companion to `github-actions-triage`. Applies when the user wants failed runs deleted but wants to
keep the evidence — the default expectation, and the only safe way to do it.

**Candidate bar (user's stated standard):** a failed run is purgeable only when its workflow now
has **5+ consecutive completed successes** strictly after it — not merely any later success.
One lucky recovery is not a fix; a single later success does not retire history. Compute the
streak from the API runs feed newest-first (a `cancelled` run breaks it), per workflow, and only
candidates that meet the 5+ bar enter the purge manifest below.

## Phase 1 — candidate selection (dry run, no side effects)

```python
PURGEABLE = ("failure", "skipped", "timed_out", "stale", "action_required")  # NOT "cancelled"

# per-workflow enumeration beats /actions/runs (which stops at 1,000 results)
for w in workflows:
    runs = api(f"repos/{R}/actions/workflows/{w['id']}/runs?per_page=100")["workflow_runs"]
    runs.sort(key=lambda r: r["created_at"])
    for i, r in enumerate(runs):
        if r.get("conclusion") not in PURGEABLE:
            continue
        nxt = runs[i+1:i+6]                    # next 5 completed runs in this workflow
        streak_ok = len(nxt) == 5 and all(h.get("conclusion") == "success" for h in nxt)
        (purge if streak_ok else keep).append({... , "resolved_by_run": nxt[-1]["run_number"] if streak_ok else None})
```

Record for each candidate: `id`, `run_number`, `workflow`, `branch`, `conclusion`, `created_at`,
`head_sha`, `html_url`, `resolved_by_run`, `resolved_at`. Write `purge_manifest.json` and `.csv`
**before** the delete phase, and print the count plus the per-workflow breakdown.

`cancelled` is excluded on purpose: cancellations are usually a live symptom (a timeout wall or a
concurrency storm), and deleting them hides the signal the user needs.

## Phase 2 — back up, then delete, in one loop

```python
stem = f"{p['run_number']}-{p['id']}"
json.dump(p, open(f"{dir}/{stem}.json", "w"), indent=1)          # metadata
with open(f"{dir}/{stem}.zip", "wb") as fh:                        # full log archive
    subprocess.run(["gh", "api", f"repos/{R}/actions/runs/{p['id']}/logs"],
                   stdout=fh, stderr=subprocess.DEVNULL)
size = os.path.getsize(f"{dir}/{stem}.zip")
if size == 0:
    skip_and_record("no_logs")          # never delete what was not backed up
    continue
rc = subprocess.run(["gh", "api", "-X", "DELETE",
                     f"repos/{R}/actions/runs/{p['id']}"], capture_output=True).returncode
```

The archive is a **zip**, not text — `/actions/runs/{id}/logs` redirects to a signed blob. There is
no plain-text log URL, so do not try to fetch one from a browser.

## Phase 3 — survive the rate limit

Bulk work will hit `403 rate limit exceeded` mid-run. Handle it inside the loop rather than
dying:

```python
blob = (stderr + stdout).lower()
if "rate limit" in blob:
    wait = max(30, reset_epoch() - int(time.time()) + 5)   # reset_epoch() from gh api rate_limit
    time.sleep(min(wait, 900))
    continue                                               # retry the SAME run
```

Checkpoint a state file (`{"done": {...}, "failed": {...}}`) after every run so a kill or a
session end never loses progress, and so a resume pass skips what is already gone. A resume is
just the same loop with `if rid in state["done"]: continue` at the top.

Expect the budget to be the binding constraint: a few hundred candidates is a few hundred log
downloads plus a few hundred deletes. Announce the wait rather than silently idling.

## Phase 4 — verify, do not assume

All three, every time:

```bash
gh api "repos/$R/actions/runs/<deleted_id>"                       # expect 404
python3 -c "import zipfile;z=zipfile.ZipFile('<a_backup>.zip');print(len(z.namelist()), z.testzip())"
# recount failures per branch and compare against the pre-purge number
```

Report: candidates, deleted, skipped (with reason), backup bytes total, and the surviving failure
list with a cause for each. If a run was skipped for lack of a backup, say so explicitly — it is
still there and still counted.

## Delegating the purge to a subagent — verify the report, not the completion

Bulk deletion is a good delegation target, but a subagent's completion message is NOT proof
of deletion. A cleanup subagent can spend an hour enumerating (rate-limited) and exit with a
transcript and no report file at all — the delete phase never ran. Rules:

- Require a written report artifact (`gha_cleanup_report.md` or similar) with counts:
  scanned, eligible, deleted, protected-skipped, and sample 404 verification. Demand the
  path up front; if it does not exist after the child finishes, treat the deletion as NOT
  done and re-dispatch (the candidate list on disk makes this resume cheap).
- Pass the candidate list as a file, not in the prompt; children re-derive and re-verify
  each id before deleting, never trusting a pre-built list blindly.
- Protect the same ids the parent would: never delete successes, runs younger than the
  cutoff, or in-flight/queued runs; carry the protected-id set into the child's goal.
- If the child is rate-limited mid-run, it must checkpoint (resume JSON) and wait, exactly
  as Phase 3 does — and state the remaining count when it does.

## Browser alternative

The UI can delete a run without spending API quota: workflow page → `More actions for workflow run
<N>` → `Delete workflow run` → `Yes, delete this workflow run`. It cannot produce the log backup,
so use it for spot deletions of runs whose backup already exists, or when the quota is exhausted
and the user accepts losing that run's logs. See `chrome-devtools-mcp` for the control names.
