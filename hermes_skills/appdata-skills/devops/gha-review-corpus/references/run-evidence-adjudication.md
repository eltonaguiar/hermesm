# Adjudicating verdicts from run evidence

For the mechanical loop (claim -> run -> log -> verdict -> claim), and for settling reviews that disagree.

## 1. Resolve the slug to a workflow id first
Never build a runs URL by substituting the slug into a path. Two traps, both silent:
- **The workflow list is paginated and larger than you expect** (400+ entries on a busy monorepo). Read `.total_count` from `actions/workflows?per_page=1`, then page `?per_page=100&page=N` until you have them all. Stopping early makes every later lookup report "workflow not found", which reads exactly like a broken workflow.
- **Filename case does not follow the slug.** The corpus lowercases slugs; the file may be `some-THING_Feb152026.yml`. GitHub's workflow-runs API is case-sensitive on the path, so a lowercase lookup returns 404 and the workflow looks like it has never run.

So: fetch the full list once, build `{basename.lower(): {id, path, state}}`, and call
`/actions/workflows/<id>/runs?branch=main&event=schedule&per_page=20` with the id. Cache the map for the batch.

## 2. Get the log, and let its size speak first
`/actions/runs/<id>/logs` returns a zip; concatenate every entry. Size is a diagnostic:
- **under ~30k chars**: usually runner boilerplate plus teardown, i.e. the step body printed nothing -> `INSUFFICIENT_EVIDENCE`, not green.
- **100k+ chars**: real work happened; go looking for the product.
A corrupt download (not a zip, or truncated) is not evidence of anything - leave the claim disputed and re-fetch later.

## 3. Decide from the log, never from the run badge
| Verdict | What the log shows |
|---|---|
| `GREEN_VERIFIED` | The product: a `[main <sha>]` commit line, `Wrote/Saved <path>`, `upserted N rows`, per-item counts (`Ingested 500 new bars for BTCUSDT 1h`). |
| `MASKED` | Green, produces output, but a named component is dead inside it - most often `No module named 'x'` killing one asset class or the ML half while the rule-based half keeps the job green. |
| `SILENT_FAILURE` | Green, product absent or explicitly skipped: `not found — skipping`, `skipped`, `0 picks` with no file, `Status: FAILED` in a response that is printed and never asserted. |
| `PARTIAL_PUBLISH` | Work done, publish failed while the job stayed green: `All 8 push attempts failed` then `(non-fatal)`. |
| `RED` | Run concluded failure, or the log carries a traceback / `exit 1`. |
| `INSUFFICIENT_EVIDENCE` | No step output to judge. Say so; do not upgrade to green because the badge is green. |
| `BY_DESIGN` / `TEST_STALE` | Disabled or superseded on purpose / testing a shape the code no longer has. Needs a recorded reason, not an inference. |

`MASKED` is the verdict that earns its keep: it is the difference between "the workflow is fine" and "one third of the workflow has not run for weeks". Reach for it whenever the log names a failing component but the run still commits something.

## 4. Echoed gate source is not a fired error
A log can be full of `::error` and still be green: shell `echo "::error::..."` and python `print(f"::error title=...")` lines are the *source of a gate* being echoed by the runner's command echo, not the gate firing. Count them and you will call healthy workflows RED.

Tell them apart: a fired annotation is not indented as code and has no surrounding `if`/`print(`/`echo "` syntax. Confirm by checking whether the underlying condition's own output line exists (e.g. `Validated: False` next to the gate) or whether a commit landed anyway.

## 5. Settling reviews that disagree
When a claim is already `verdict_disputed` because two committed reviews say different things, the log decides - and only the log. Order of preference when the log is unavailable:
1. the review authored by the same seat that owns the claim;
2. a review that cites a run id;
3. the review that quotes more log lines;
4. longer review.

Record the outcome as data, not prose:
`verdict`, `verdict_adjudicated_by`, `verdict_adjudicated_at`, `run_ids: [<id you actually read>]`, and
`verdict_adjudication: {run_id, log_line: "<the exact deciding line>", method}`.
Set `verdict_disputed: false` only when you read the log. When you could not, keep `verdict_disputed: true` and store every candidate with its evidence weight (`verdict_alternatives`). Never silently overwrite a peer's evidence-backed verdict with a stub's guess.

## 6. No claim may sit `done` without a verdict
`status: done` plus an empty `verdict` is invisible in every aggregate. Resolve each one either way: backfill the verdict from the best review (rule set above, with `backfill_note` saying where it came from) or set `status: abandoned` with `abandon_reason`. A verdict and its source belong in the same write.

## 7. Claim identity is case-insensitive
See `references/claims-and-conflicts.md` - key every claim and coverage count on `basename.lower()`, because a lowercased slug and a mixed-case filename let two seats claim the same workflow.

## 8. What a review file must contain
Verdict line with the run id, the deciding log quote, and the dimensions that are asked about every time: duration and attempt count, whether `cache: 'pip'` is set *against what is actually installed* (a cache key with nothing to cache is noise; pyarrow/scipy/pandas are the wheels worth caching), and the skip/cancel pattern over the last ~20 runs (a `push`-triggered zero-job cancel is not the workflow's fault; a `schedule` skip is).
