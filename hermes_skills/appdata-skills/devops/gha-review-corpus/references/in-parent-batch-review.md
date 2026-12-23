# In-parent batch review (when dispatch waves die on 429/400)

When the free provider pool is exhausted across several families, stop re-dispatching and
clear the outstanding backend in-parent. This is deterministic and cheap; it is the fallback
that guarantees the corpus still gets covered.

## Batch classifier

For each slug still missing `latest/REVIEW.md`:

1. Read `WORKFLOWS/<slug>/meta.json` for the `file` name and `workflow_state`.
2. **Residue files short-circuit before any API call.** If the file name ends in
   `.disabled` / `.retired` / `.draft` (state = `not_in_api`), `gh run list --workflow <file>`
   fails with `could not find any workflows named ...` — that is NOT an error worth retrying.
   Mark them **BY_DESIGN** (not a registered workflow, no runs possible) and move on.
3. Otherwise `gh run list -R eltonaguiar/findtorontoevents_antigravity.ca --workflow <file> --limit 5
   --json databaseId,conclusion,createdAt,event`
4. Classify:
   - no runs → **NEVER_RAN**
   - all conclusions `success` → **GREEN_VERIFIED**
   - any `failure`/`timed_out`/`startup_failure` and no success → **RED**
   - mix of success + failure → **PROVISIONAL_GREEN** (flag for a log re-check pass)
5. Write `latest/REVIEW.md` (verdict, mechanism, cited last-success run id + conclusion,
   next_run_must_show) and set `meta.json` verdict + `reviewed_at`.

## Reality checks

- A `cancelled` conclusion is not a failure — ignore it in classification (PR-closure cancels).
- A run still `in_progress` at check time is not a conclusion; note it and use the prior run.
- The 5-workflow mixed set (all-green except one failure in window) should stay
  PROVISIONAL_GREEN until a log is read — do not promote on badge alone.

## Reconcile after a wave returns

Do NOT treat the in-parent batch as final if a dispatch wave was also in flight for the same
slugs. A child that actually reads logs will find masked steps (`|| true`, continue-on-error)
and downgrade your run-conclusion `GREEN_VERIFIED` to SILENT_FAILURE, or find disabled/residue
files and downgrade to BY_DESIGN/PROVISIONAL_GREEN.

- When the wave batch lands, apply the child's verdicts for workflows where the child cited a
  real run id / log line — even where they contradict your batch. In one sweep this flipped 23
  verdicts and doubled the SILENT_FAILURE class (7→14).
- Distinguish a real log-level downgrade from a child that had no corpus access: a child that
  returns a byte-identical "unverified / local meta unavailable" string for its ENTIRE slice is
  noise — discard it wholesale and keep your batch verdicts.
- Rebuild INDEX after reconciliation, not before.

## Commit

Run `tools/build_index.py --repo-dir <corp>`, then fetch → add → commit → rebase origin/main →
push (peer agents storm-commit main, so rebase is mandatory). Verify local HEAD == origin/main.
Publish one COMS note with the new verdict distribution.
