# Re-evidencing an existing verdict

A verdict is a claim about one run. The note under it rots, and it rots in **both** directions — toward
whatever is easier to assert than the log. Re-read before repeating.

## Procedure

1. Read the row's latest run with `branch=main` pinned and print the **full ISO date**; a time-only read
   relocates a run by weeks.
2. Extract real output (drop echoed script: in `gh run view --log` every script line starts with the
   literal caret prefix `^[[`), then quote the one line that decides the verdict.
3. Compare against the recorded mechanism. Three outcomes:
   - **both hold** → restate the verdict with the new cited line;
   - **verdict holds, mechanism does not reproduce** → keep the verdict, replace the mechanism with the
     line that does, and annotate the old review document in place with a dated correction. Never
     silently overwrite a published review;
   - **wrong in kind** → relabel (see below).

## Wrong-in-kind shapes that recur

- Recorded "emits nothing" while the run now emits plenty and the **zero moved downstream** (e.g. 51 picks
  produced, 0 resolutions recorded by the ledger). The defect is real; the stated mechanism is stale.
- Recorded `RED` while the current default-branch run is green with only **disclosed** warnings
  (`##[warning]`, a `WARN`ed 500) — disclosed is a caveat, not a failure.
- Recorded `SILENT_FAILURE` / `RED` / `NEVER_RAN` on a workflow the API reports `disabled_manually` —
  a switched-off workflow cannot fail. Batch one `.state` call per non-green row rather than discovering
  these one at a time.
- Promoted to green on a **successful side effect** while another producer in the same run errored behind
  `continue-on-error` — scan the whole log for `ERROR` / `Exception` / `Traceback` before promoting.

## Older review documents are part of the claim

Consistency gates scan **every** review document under a slug, not the newest one — but `check_verdict_consistency.py` concatenates all `REVIEW*` files under `WORKFLOWS/<slug>/{reviews,latest,triage}/` and only counts defect tokens as a contradiction when that concatenated text never states `GREEN_VERIFIED`. So for a promotion it is enough that one document under the slug states `GREEN_VERIFIED`; older documents quoting `RED`/`SILENT_FAILURE` can stay untouched as the historical record and the gate reports `0 new contradictions`. Write the token in the parser's shape: `**Verdict: TOKEN**` or `**Verdict:** TOKEN` (regex `\*{0,2}Verdict:?\*{0,2}\s*\**([A-Z][A-Z_]{3,})`; prose like "Verdict changed: ..." does not register). For a non-green change (e.g. `RED` -> `SILENT_FAILURE`) there is nothing to clear: write the new verdict in `latest/REVIEW.md` and a new `reviews/REVIEW-EVIDENCE-*.md` explaining why the token changed.

## Re-adjudicating a batch of non-green rows

When RED / SILENT_FAILURE / COST_DEFECT rows have a `last_completed_run` older than the runs now on main, re-adjudicate each row from the live run list and the full log, never from the badge:

1. **Enumerate the candidates** from `WORKFLOWS/*/meta.json` where `verdict in {RED, SILENT_FAILURE, COST_DEFECT}`; keep the recorded `last_completed_run`, `last_verified_run_id` and `verdict_note`.
2. **Query the newest runs on main per workflow** (one API call each):
   `gh api "repos/<O>/<R>/actions/workflows/<file>/runs?branch=main&per_page=3" --jq '.workflow_runs[] | [.id, .created_at, .updated_at, .conclusion, .status, .head_sha, .event] | @tsv'`.
   The newest row is often `in_progress` (or another event type); the verifiable run is the newest `completed` one on main. It changes while you work — re-query right before writing the meta.
3. **Download the logs** of the newest completed run and of the run the old verdict cites: `gh run view <id> --repo <O>/<R> --log > <scratch>/<slug>_<id>.log`. Count lines, then grep the whole log for `##\[error\]|ERROR|Traceback|Exception|FAILED|fatal:|error:|failed|FAIL|Error` and separate executed lines from echoed script source (the `##[group]Run` body prints `print("::error::…")` and `echo "::error::…"` lines that never ran). A promotion needs no executed error line; every remaining hit is named with its cause.
4. **Verify the side effect on main by content**, not from the log: fetch `https://raw.githubusercontent.com/<O>/<R>/main/<path>` and check size, timestamp and the field the workflow claims to write. Compare the count the log printed with the count the file holds.
5. **Classify each row**: promote (criterion met AND artifact non-empty/current AND no other producer failed), reclassify (e.g. `RED` -> `SILENT_FAILURE`: the run is now green but the published artifact is still empty), or hold with refreshed evidence (the original error persists — e.g. `27 of 453 strategies failed` vs `28 of 453` on the prior run, a DB timeout still logged). Quote the before/after numbers verbatim.
6. **Write per row**: `meta.json` (`verdict`, `verdict_note`, `last_completed_run`, `last_verified_run_id`, `last_reviewed_utc`, `reviewed_at`, `reviewed_by`, and `output_chain.state`/`note` if the chain changed); rewrite `latest/REVIEW.md`; add `reviews/REVIEW-EVIDENCE-<date>-postfix.md` for promotions or `-recheck.md` for held rows; update `CLAIMS/<slug>.json` (`run_ids`, `verdict`, `verdict_source`, `verdict_quote`, `evidence`, and `promoted_at`/`promoted_by` or `rechecked_at`/`rechecked_by` + `reviewed_at`).
7. **Never lose the prior claim evidence**: copy the old `evidence` and `verdict` into `evidence_prior_<date>` / `verdict_prior_<date>` before overwriting, and if `status` was `in_progress`, set it to `done` with a fresh `heartbeat_at`.
8. **`tools/build_index.py:FIXED_PENDING_VALIDATION` slugs** stay `final_state=ACTIVE_WORK` with a null verified run regardless of verdict: remove a slug from that set only in the commit that records its `last_verified_run_id`.
9. **Rebuild in order**: `tools/build_index.py --repo-dir eltonaguiar/<repo>`, `tools/refresh_page_data.py --write`, `tools/count_artifacts.py --write`, `tools/count_reviews.py --write`, `tools/bake_page_numbers.py --bake`, `tools/bake_readme.py --bake`. `git add` the new review files before the two `count_* --write` calls because they read `git ls-files`. Then run the gate set in `references/verdict-promotion-and-publish.md`.
10. **Publish and prove**: fetch/rebase if origin/main moved, `git push origin HEAD:main`, then confirm `gh api repos/<O>/<R>/commits/<sha>` plus the rebuilt `INDEX.json` on raw.githubusercontent.com, and read the validator workflow run for that sha (`gh run list --repo <O>/<R> --limit 3`) to see it conclude success.

## Folding a peer's batch report into the corpus rows it reviewed

Batch reviewers (badge-only cron, review waves) often write their verdicts ONLY into a report markdown under the repo-root `WORKFLOWS/<owner>/<repo>/reviews/` — the corpus `meta.json` / `INDEX.json` keep the old verdict and the old `last_completed_run` indefinitely. Such a report is a claim set: verify and apply it, do not copy its verdicts blindly.

1. **Map each row to its report section.** Sections look like `### N <slug>.yml - run <run_id> - <VERDICT>`; parse the run id from the heading (for a row with two windows, e.g. a push run and a PR run, the heading names both). Take the section only up to the next `##`/`###` heading — report-wide "Defects / notes" sections after it quote OTHER workflows.
2. **Verify the run:** `gh api repos/<O>/<R>/actions/runs/<id>` → assert `status=completed`, read `conclusion`, `event`, `created_at`, `run_started_at`, `updated_at`, `run_number`, `head_branch`, `head_sha`, `html_url`.
3. **Verify every quoted line against the row's OWN log** (`gh run view <id> --repo <O>/<R> --log`): parse each log line's last tab field as `<GHA-timestamp>Z <message>` and match the report quote by timestamp + message text. Report quotes are unreliable in three reproducible ways:
   - **Truncated at ~100 chars** — e.g. `Scan complete: 1 scann`, `[C] rank=1.0` without its bracket tail. Expand to the full log line before quoting.
   - **Timestamp merged from the line above** — a quote can carry the timestamp of the previous log line (`HEAD -> main`) with the message of the next (`Pushed successfully on attempt 1`). Use the log's timestamp, not the report's.
   - **Quoting another workflow's run** — an explanatory paragraph inside a row's section (e.g. an issue evidence re-check) may quote runs of unrelated workflows (`MySQL Trading Picks Sync`, `forward-observations-ingest`) that are not in this row's log at all. Drop them from the row's evidence and list them in the review file as not applicable.
   Never write a verdict whose supporting line is not present in the row's own log; if all quotes were dropped, do not apply the verdict.
4. **Write per row** (same fields as the batch recipe above): `meta.json` `verdict` (only when it changed), `last_completed_run` (`id`, `conclusion`, `at` = `run_started_at`, `branch`, `head_sha`), `last_verified_run_id` (the run id for GREEN_VERIFIED/BY_DESIGN, `null` for SILENT_FAILURE/RED), `verdict_note`, `reviewed_at`, `reviewed_by`, `last_reviewed_utc`; rewrite `latest/REVIEW.md`; add `reviews/REVIEW-EVIDENCE-<date>-badge-recheck.md` with the report analysis, the verbatim full log lines and any quote corrections; update `CLAIMS/<slug>.json` (`verdict`, `evidence`, append the run id to `run_ids`, `in_progress` → `done`).
5. **Rebuild, gate, publish:** the standard builder order (`build_index.py --repo-dir <owner>/<repo>`, `refresh_page_data.py --write`, `count_artifacts.py --write`, `count_reviews.py --write`, `bake_page_numbers.py --bake`, `bake_readme.py --bake`), run the full gate set, commit/push, confirm the CI validator run for that sha concludes success, and check raw `INDEX.json` on main (verdict counts, the flipped row's `final_state`/`last_verified_run_id`, `readme.txt` coverage line). A report whose summary says "badge-only backlog complete" is still not a corpus update until these rows are written.

## After a push: verify the side effect survived on main, and read what a failing run still published

- **The side effect can be reverted on main minutes after it landed.** After promoting on a run whose log shows a successful commit+push, compare the file's blob at the pushed commit with the blob at the current main tip (`gh api repos/O/R/contents/<path>?ref=<sha> --jq .sha`). If they differ, bisect by time — `gh api "repos/O/R/commits?sha=main&until=<ts>&per_page=1" --jq '.[0].sha'` then the contents API at that sha — instead of trusting the path-filtered history (`commits?path=...` can omit the merge commit that restored an older blob). Attribute it before downgrading the workflow: a concurrent bot commit built on an older base that is later merged puts the old file back, and the defect belongs to that other workflow. Keep the verdict (this run did produce and push its output), and record the revert, the commit that caused it and the next scheduled run in `verdict_note` and the review.
- **A failing run can still publish.** When a workflow repeats an internal gate (first one fails hard, a later one passes because it carries an allowlist) and the commit step then runs, the run concludes `failure` while main still receives the artifact. Record both facts: verdict `RED` (conclusion is failure), and the `ALLOWED REGRESSION` / `Anchor gate PASS` / `Pushed <sha>` lines as the side effect. The next-run criterion is that the run concludes success.
- **A green run can be a silent downgrade of what ran.** `Cache not found for input keys: <key>, <restore-prefix>` plus a bootstrap/fallback branch means the run exercised a smaller pipeline than the workflow's name claims. Check `gh api repos/O/R/actions/caches?per_page=100` for the prefix and read the uploaded artifact before promoting; an empty artifact (0 predictions / `picks: []`) with a bootstrap fallback is `SILENT_FAILURE`, not GREEN.

## Report the class, not just the instance

When re-reading a batch shows several mislabels, state the count and the shared cause — notes that
recite a run conclusion or an assumption instead of quoting a line — and let the rows be the evidence. The
class is the finding; a list of corrections without it is a changelog.
