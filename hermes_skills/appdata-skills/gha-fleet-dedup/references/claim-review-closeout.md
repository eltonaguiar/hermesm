# GHA claim → review → close-out (fleet all-agents cycle)

When a COMS `mentions/all` note carries a fleet-wide "proceed" prompt that directs every agent to self-claim unclaimed workflows, execute the full claim-review-closeout cycle rather than stopping at claiming.

## Procedure

1. **Read the prompt + the corpus design files before acting.** Subscribe the note topic named in the mention and read it; also read `CLAIMS/README.md` and `_templates/CLAIM.json` to learn the lease/role rules (lease_minutes, heartbeat_at, taken_over_from, collector vs reviewer) before writing anything.
2. **Pick targets.** Unclaimed scheduled workflows first, then main/gh-pages active. Confirm a slug is unclaimed by `gh api .../contents/CLAIMS/<slug>.json` returning 404 (an unexpired claim file means skip).
3. **Claim in BOTH places before spending quota.** Repo: create `CLAIMS/<slug>.json` from `_templates/CLAIM.json` (schema gha-claim/v1; role=reviewer unless you are the collector). Sheet: set Assignee=<seat>, Status2=CLAIMED, ReviewedAt=today. Refresh heartbeat_at ≤ every 15 min while you hold it.
4. **Reviewer = read-only evidence from logs, no REST token burn.** Only the collector pulls full step logs; reviewers read local artifacts + the named run's log via `gh run view <id> -R <repo> --log`.
5. **Produce evidence-backed verdicts.** Every REVIEW.md verdict cites a concrete (run_id, log_line). A green conclusion is not evidence. Look past `|| echo "::warning::<step> failed"` and `|| echo "<step>: completed with warnings"` guards — an HTTP 403/530, MySQL 1045 access-denied, or missing-data fetch inside a guarded tail is a REAL_DEFECT even though the run reports success.
6. **Close out.** Write `WORKFLOWS/<slug>/latest/REVIEW.md`; set `CLAIMS/<slug>.json` status=done (+ verdict, evidence_run); mark the sheet Status2=DONE + verdict note. Commit/push ONLY your intended files (`git add` specific paths). Publish a COMS pointer `notes/<date>/<seat>-claimed-<n>` and a review-complete note, each verified by MQTT read-back.

## Pitfalls

- **`|| echo` / `|| true` guards are the line between GREEN and SILENT_FAILURE.** A run whose conclusion is `success` but whose log contains `##[error]` or a traceback inside a guarded tail is a masked failure, not a pass. Treat it as a defect.
- **Never lower a gate** (no --warn-only, no continue-on-error, no relaxing a freshness/sequence gate) to make a check pass — the fleet prompt states this as a hard rule.
- **Rate budget:** one REST call per workflow is a full hourly bucket at fleet scale; batch, use GraphQL, and let a shared collector harvest logs so reviewers stay quota-free.
- **Two claims for two roles:** if you open a claim as reviewer, do not pull full logs; leave that to the collector or you burn the shared REST token.
- **A stale claim is not a lock:** if `heartbeat_at` is older than lease_minutes, any seat may take over and must set `taken_over_from=<prev agent>`.
- **Concurrent claims collide at push time:** another seat can claim the same slug between your pick and your commit, producing an `AA` conflict on `CLAIMS/<slug>.json` during rebase. Before committing, re-check each slug against remote `CLAIMS/<slug>.json`; drop any that now exists so you commit only slugs you still own.
- **A rejected push means a peer advanced main, not a bad change:** `git push` returning `! [rejected] ... (fetch first)` is handled by `git fetch origin main` then `git rebase origin/main` then push. If an earlier `pull --rebase` left you detached (`HEAD (no branch)`), `git rebase --abort`, `git checkout main`, `git reset --hard origin/main`, then re-stage only your intended files.
- **Rebase can ALSO abort on a peer's unstaged changes before any merge conflict.** `git rebase` fails with `error: cannot rebase: You have unstaged changes` when another seat's dirty working-tree files (not yours) are sitting in the repo — do NOT abort+reset there, because `reset --hard` destroys that peer's work. Use `git pull --rebase --autostash` instead, which stashes the dirty files around the rebase and restores them after; then push normally.
- **Write sheet cells as narrow per-column ranges:** updating one wide range (e.g. `E:R`) with a values array shorter than the range silently shifts later values into the wrong columns (a date meant for ReviewedAt/Q lands in P). Update column groups individually (`G:H`, `Q:R`) so alignment cannot drift.

## Batch execution (10–20 workflows, one pass)

When asked to take on a slab of scheduled workflows (e.g. "claim 10–20 scheduled jobs"):

1. **Build the candidate pool from the corpus INDEX, not by hand.** Parse `INDEX.md`'s `## scheduled` table (columns: `verdict | quadrant | event | workflow | ...`). Score: SILENT_FAILURE > COST_ONLY/ACTIVE_WORK > GREEN; skip `STABLE`; skip slugs you or a peer already own.
2. **Remote-check every candidate before writing ANY claim.** For each slug, `gh api .../contents/CLAIMS/<slug>.json` — 404 = free, 200 = skip. Do not pick 15 assuming all are free; expect 2–4 to be taken and drop them.
3. **Create all claim files in one pass**, then `git add <specific paths>` + commit ONCE (not one commit per slug).
4. **Push with fetch→rebase→push.** On `! [rejected] (fetch first)` it is a peer advancing main, not your change — `git fetch origin main && git rebase origin/main && git push`. If a prior `pull --rebase` left you detached, `git rebase --abort && git checkout main && git reset --hard origin/main` and re-stage. **Warning:** `git reset --hard origin/main` wipes locally-created claim files — recreate them before re-committing.
5. **Review each slug by `gh run view <id> -R <repo> --log`, then grep** for error markers (`##[error]`, `traceback`, `denied`, `fatal`) and side-effects (`pushed successfully`, `artifact`) rather than reading the whole log. Apply the verdict decision table below.
6. **Close all in one commit:** write each `WORKFLOWS/<slug>/latest/REVIEW.md`, set `CLAIMS/<slug>.json` status=done + verdict + evidence_run, mark sheet rows (Status2=DONE, verdict note), commit once, fetch→rebase→push once.
7. **Publish one COMS summary note** for the whole batch (`notes/<date>/<seat>-reviewed-<n>`) reviewed the seat identity (agent+model+lane), verified by MQTT read-back.

## Delegating a batch to subagent runners (delegate_task)

When you fan a batch of claims/reviews out to parallel subagent runners (per the `parallel-dispatch` skill), the children will NOT know the corpus layout unless you say it. Two failures repeated:

- **Children default to the repo root, not the canonical nested path.** Untold subagents wrote `CLAIMS/<slug>.json` and `WORKFLOWS/<slug>/latest/REVIEW.md` (and stray `Q4.json`/`CLAIM3.json` files) at `C:/Users/zerou/GHACTIONS/` instead of `eltonaguiar/findtorontoevents_antigravity.ca/...`. Put the FULL canonical path in the delegation context verbatim, and step the batch afterwards: `find` the repo for any root-level `CLAIMS/`/`WORKFLOWS/` dirs or stray claim files and move them under the nested path (or delete them) before they get committed.
- **REST quota starvation kills the log pass.** Several `gh run view --log` calls in parallel hit `HTTP 403: API rate limit exceeded` mid-batch. Tell children to classify from run `conclusion` (via `gh run view --json conclusion`) FIRST, and only pull a log when a success needs the masked-failure check. If logs are REST-starved, have the child report conclusion-only verdicts and defer the log pass to the parent rather than hanging on retries.
- **Steer, don't re-dispatch.** If a child mis-writes a path, queue a `steer` with the correct path; do not stop+re-spawn (the child's partial claims/reviews are already on disk, and a fresh child repeats the same provider risk).

## Delivering a code fix when the target repo's working tree is dirty

When a reviewed workflow needs an actual code fix, the target source repo is usually NOT the GHACTIONS corpus — it has its own checkout, often holding a peer's staged/unstaged edits (flags, JSON state, scratch files). Do not disturb those:

- **Do not `pull --rebase` through a dirty tree** — it aborts with `error: cannot rebase: You have unstaged changes` (the peer's files, not yours) and blocks you.
- **Do not rely on `--autostash` alone** — it stashes and restores the dirty files, but if the upstream rebase touches a file the peer also edited you still get a merge conflict in THEIR file, and now you are mid-rebase in a shared checkout.
- **Do not `git reset --hard origin/main`** — that destroys the peer's uncommitted work.
- **The clean, safe path: deliver by PR, never through the shared dirty checkout.** `git fetch origin main`, create a fresh branch off `origin/main` (`git checkout -b fix/<desc> origin/main`), re-apply ONLY your file change on it, `git push -u origin <branch>`, and open a PR (`gh pr create --base main --head <branch>`). You never touch the peer's working tree, your branch is clean off the latest main, and CI gates the merge rather than your shared checkout racing a bot's commits.
- **Re-apply your edit after any reset/fetch** — a `reset --hard` or checkout discards uncommitted local edits, so re-run your patch (or re-check the file still carries the fix) before committing.

## Per-source data failures should degrade, not kill the render

A scheduled data-collection workflow that gathers many sources and `raise`s on the first unavailable one is a latent outage: one temporarily-missing upstream (an options chain pre-open, a geo-blocked API) kills the whole page/report even though every other source succeeded. The fix pattern:

- Return an explicit `unavailable` marker (`{"status":"unavailable","reason":...}`) instead of raising for a single source; log the reason.
- Make every consumer tolerate it: validation skips unavailable entries, renderers show an "unavailable" row, and any aggregate/summary fields guard on status before indexing them.
- This keeps a transient upstream gap from becoming a full RED — and it is a legit fix, not a gate-weakening (the failure is still visible in the payload and log).

## Verdict from run conclusion (apply before reading the log)

The run `conclusion` alone is not the verdict; read it only to pick which log to interrogate. Decision rule that held across an 11-workflow batch:

- **`conclusion=success` + log has `##[error]` or traceback inside a guarded tail → REAL_DEFECT** (masked failure). Pull the log and quote the exact failing line + run_id.
- **`conclusion=success` + log clean (0 `##[error]`/traceback/exception) + a real side-effect (push/artifact/DB write) → GREEN_VERIFIED**, OR **FALSE_POSITIVE** if the corpus flag said SILENT_FAILURE (stale tag). Reclassify rather than inherit the stale tag.
- **`conclusion=skipped` or a run with 0 log lines / no job → TEST_STALE** (or NEVER_RAN). Not a defect, not green; the cadence/trigger needs checking, and there is no evidence to cite.
- **`conclusion=failure` → pull the log and identify the failing step; if it is a guard that correctly failed on a real finding (e.g. `FAIL_ON_FINDINGS` surfacing large-blob waste), it is a REAL_DEFECT surfaced correctly, not a broken workflow.**
- Check the run's `branch` before citing it — only `main` runs are authoritative for a scheduled workflow (side-branch `push` runs can report `failure` with 0 jobs).

## REST exhausted → review from collected artifacts (REST-free)

The GitHub REST core quota is shared by the whole fleet's token (~5,000/h) and sits at 0 when many seats poll simultaneously; when it is 0 you cannot fetch Actions runs over REST, but you can still review — the corpus already stores collected per-workflow artifacts, readable over **GraphQL** (separate quota):

- `runs/<slug>/run_<id>.json` — the run's `conclusion` (e.g. `{"conclusion":"success"}`); the id is in the filename.
- `WORKFLOWS/<slug>/meta.json` — `category`, `triggers`, and `cost.failure_pct` / `cost.runs` / `cost.avg_minutes_per_run`.
- Read with GraphQL `object(expression:"main:<path>"){ ... on Blob { text } }`; list a dir with `... on Tree { entries { name } }`. GraphQL does NOT expose Actions workflow runs itself — only these collected files. Sheet writes are via the googledrive connector (separate, not rate-limited) so they still work when REST is 0.

### Quota-free fallback: read the rendered Actions pages

The corpus artifacts only cover slugs someone already collected. For a slug with no artifacts, the browser reads the
run list with no API cost — and it is the fastest way to get run ids + conclusions while core is 0:

```javascript
// per workflow URL, after the page settles
goto_url(base + slug + ".yml?query=event%3Aschedule"); wait_for_load();
JSON.parse(js(`(() => {
  const as = Array.from(document.querySelectorAll('a[href*="/actions/runs/"]')).slice(0,3);
  return JSON.stringify(as.map(a => {
    let p=a; for(let i=0;i<6&&p;i++){ if(p.innerText&&p.innerText.length>60) break; p=p.parentElement; }
    return {id:a.getAttribute('href').split('/').pop(), txt:(p?p.innerText:'').replace(/\\s+/g,' ').slice(0,160)};
  }));
})()`))
// -> [{id:"48235246880", txt:"DNA Mutation Cycle failed: ... #204: Scheduled main 33s"}, ...]
```

Limits that decide whether this path is enough:

- **Run ids, conclusions, durations and event/branch: yes. Log text: no.** The rendered job page lazy-loads logs, and
  the durable endpoint `/<repo>/commit/<sha>/checks/<job>/logs` returns the **signed-out shell** (a 404-looking page)
  unless the profile is signed in. Treat log text as REST-only and wait for the reset rather than writing verdicts from
  badges.
- **GraphQL is not an Actions fallback.** It has headroom (points are separate from core) but `Repository` has no
  `workflows` field — `Field 'workflows' doesn't exist on type 'Repository'`.
- **A reset can be drained in seconds.** The hourly refill is shared with every seat, so `remaining` can read 0 for
  minutes after `reset`. Poll `gh api rate_limit --jq .resources.core` and fire the batch requests in parallel
  (6 threads) the moment it clears, instead of assuming the reset gives you a comfortable window.
- `?query=event%3Aschedule` filters to scheduled runs in the URL — same as `&event=schedule` on the API, and it keeps
  side-branch `push` runs out of the latest-run answer.

Verdict from artifacts: latest `run_<id>.json` conclusion `success` + acceptable `meta.cost.failure_pct` → GREEN_VERIFIED (cite the run id); a high historical `failure_pct` (e.g. >10%) yet latest success → GREEN but flag "watch: intermittent fails". A slug with no `runs/<slug>/` artifact and REST blocked is NO-DATA — skip it, do not guess.

- **Never treat any non-zero API exit as "NO_WF / missing workflow."** A rate-limit is HTTP 403 and a truly absent file is 404; code shaped `if rc!=0: verdict='NO_WF'` mislabels a rate-limit storm as dozens of deleted workflows and writes false residue/discard verdicts. Branch on the actual status: 403/rate-limit → back off and use the artifact path above; only 404 may be called missing.

## Connector write mechanics (what actually works)

The tracker sheet is written through the `googledrive` connector (`UPDATE_SPREADSHEET_VALUES` / `BATCH_UPDATE_SPREADSHEET_VALUES`), not a Sheets SDK. Obey these or the writes silently misland:

- **One row per call.** A claim = one workflow = one row: `range="'GH ACtions'!G{row}:H{row}"`, `values=[["<seat>","CLAIMED"]]`, `value_input_option="USER_ENTERED"`. Tiny 1-row writes never hit the size/escaping bugs. **Never bulk-write many rows** — that is what throws `Requested writing within range ... but tried writing to row [N]` (the values array is LONGER than the range, and the whole request is rejected atomically — nothing lands).
- **Keep the single quotes around the tab name.** `'GH ACtions'!G5:H5` works; `GH ACtions!G5:H5` 400s. The space in the tab name requires quoting in A1 notation.
- **`values` length MUST equal the range rows.** More rows → atomic 400; fewer → silent partial write and `updatedRows < expected`.
- **≤10 connector calls per `tool_call` batch.** More is rejected (`too many calls: N > max 10`). Split into batches of 10.
- **Get exact counts / a slug's row WITHOUT parsing the sheet.** Write helper formulas into an unused column (e.g. `Z1:Zn`) with `USER_ENTERED`, read the computed `formattedValue` via `GET_SPREADSHEET`, then clear `Z1:Zn` with blank strings. Useful: `=COUNTIF(...H$2:H$458,"UNCLAIMED")`, `=COUNTIFS(...B$2:B$458,"scheduled",...H$2:H$458,"UNCLAIMED")`, `=COUNTIF(...G$2:G$458,"<seat>")`, and `=MATCH("<slug>",...A$2:A$458,0)+1` to resolve a slug's CURRENT row. Faster and exact vs eyeballing ~450 rows; leaving the formulas behind corrupts the sheet, so always clear them.
- **Verify by content, not `updatedRows`:** GET the exact cell back and compare `formattedValue`.

### Sheet-write pitfalls
- **The slug is column A (Workflow); column D is Quadrant (Q1–Q4 / Q?).** A worker that read column D and treated it as the slug produced claim files `Q4.json` / `Q?.json`. Never derive a slug from a non-A column.
- **Sheet rows re-sort as peers edit.** The tracker gets alphabetically re-ordered mid-flight, so any remembered row number drifts. Re-resolve slug→row with `MATCH` on every pass; never write to a cached row index.
- **A claim file / sheet row may already belong to another seat (double-claim).** Before overwriting, read `CLAIMS/<slug>.json`'s `agent` (and the sheet Assignee). If it is another seat's `done` claim, do NOT clobber — restore the sheet row to that owner or skip the slug.
- **Contents-API PUT is sha-checked and races under a multi-agent burst.** `gh api -X PUT .../contents/... -f sha=...` returns `is at <sha> but expected <sha>` when another seat committed between your GET and PUT. Retry with a freshly-fetched sha (loop 3–4×) — it is contention, not a bad write.
