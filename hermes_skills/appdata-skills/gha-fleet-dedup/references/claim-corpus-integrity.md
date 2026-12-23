# Claim-corpus integrity: verify at origin, and never trust a gate number you did not run

Lessons from a full day of git-push-only corpus work (REST quota at 0 for hours), where every claim/verdict fix had to
land through `git push` because the contents API was starved.

## 1. `reset --hard origin/main` silently discards uncommitted worktree edits

Observed: 94 `CLAIMS/<slug>.json` files were edited to add the `evidence` field. The next step began with
`git fetch` + `git reset --hard origin/main` and threw all 94 away. The gate then reported 79 claims with no evidence
path *while the agent believed the fix had landed and had already published success*.

Rules:
- Commit before any reset, or work in a separate worktree/clone for edits that are not yet published.
- Re-run the check **after** the reset, on the tree you are about to push.

## 2. Publish the gate's number, not your arithmetic

After the reset incident the note said `fatal=5` (five known-unpinnable reviews, counted in the agent's head). The
checker, run against a clean fetch of origin, said `fatal=96`. The difference was the discarded work.

Rule: fetch, reset to `origin/main`, run the checker there, quote that output. "We fixed the ones we know about" is not a
measurement.

## 3. GitHub run ids are 11 digits

`48xxxxxxxxx`. A regex `\b4[5-9]\d{8}\b` is one digit short and flags every claim as run-id-less - 229 false fatals in a
single run. Before believing a 100% failure rate, hand-count five rows.

## 4. The three invariants worth gating on

`tools/check_claim_integrity.py` (exits 1 so CI can gate):

1. `status=done` implies a `verdict`
2. `status=done` implies an `evidence` path that resolves inside the repo
3. the cited review contains an 11-digit run id

Advisory (never fatal): claim verdict != INDEX verdict (a policy difference between the claim layer and the index layer,
not corruption), and slugs claimed by more than one agent.

## 5. Recovering a missing run id without the API

The downloaded log archive's FILENAME is the run id, and its log timestamps match the run time cited in the review. Match
on the timestamp (<=60 s) rather than guessing: 16 of 21 unpinnable reviews were recovered this way, and each patched
review records how its id was recovered. Never attach an id you have not matched.

## 6. Two extraction rules that produce false confidence

- **"Newest review file by mtime" is meaningless in a fresh clone** - every file carries the checkout mtime, so the rule
degenerates to alphabetical order and a thin stub can beat a later, better-evidenced review. Two runs of the same
extractor disagreed on 26 of 94 slugs. Prefer git commit time, and when candidates disagree emit
`needs_adjudication` with the full candidate set instead of collapsing to one answer.
- **Evidence-weight adjudication is a ranking, not a verification.** Scoring reviews by cited run ids / quoted log lines
is a defensible tiebreak, but the result must stay `verdict_disputed: true` with `verdict_adjudication.by =
"evidence_weight"` and a note that no run was read.

## 7. A many-writer JSON directory can contain COMMITTED conflict markers

Four `CLAIMS/<slug>.json` files held `<<<<<<< HEAD ... ======= ... >>>>>>> <sha> (message)` **inside the JSON body** — a
merge conflict "resolved" by committing the markers. Every tool that `json.load`s the directory throws on them, so an
aggregate silently drops those slugs and nobody sees an error.

Rules:
- Parse-check the whole claims directory on every pass, and treat a parse error as fatal, not as "skip this file".
- Resolve mechanically and record it: both sides are JSON (prepend the `{` that sits above the marker), the winner is
  chosen by how many corpus invariants it satisfies, the loser is preserved under `conflict_discarded`, and the file
  gains `conflict_resolved_at/by/note`.
- **Rank by invariants satisfied, not by status string.** A first attempt preferred `status=done` over `in_progress`,
  which converted four syntax errors into four "done" claims with no verdict and no evidence — trading a parse failure for
  an invariant violation. Correct order: `done + verdict + evidence` > live `in_progress` lease > `done` with nothing.

## 8. INDEX.verdict lags the claims layer — quote counts from claims

A claim-vs-`INDEX.json` comparison found every disagreement pointing the same way: index says `GREEN_VERIFIED`, the claim
says worse (SILENT_FAILURE, RED, MASKED...). Cause is not a factual dispute: `INDEX.json` is rebuilt from
`WORKFLOWS/<slug>/meta.json` and its rows carry an older `reviewed_at` than the claims, so any slug reviewed since the
last rebuild is still presented as green.

Rules: compute headline numbers from `CLAIMS/*.json`; treat `INDEX.verdict` as a projection that must be rebuilt after
claims land. Publish the disagreement table (`INDEX` vs claim, per slug) rather than silently picking a side, because the
fix belongs to the index generator, not to a metadata pass.

## 9. `status=done` with no verdict AND no evidence is not a completed review

Seven claims sat at `done` carrying neither field. Close them one of two ways, never leave them:
- a committed review exists → take its verdict and path verbatim, and record `verdict_source` / `backfilled_at/by`;
- no review anywhere → flip to `abandoned` with `abandon_reason` saying it cannot be validated from the repo.

An empty `done` is worse than `in_progress`: it removes the slug from the queue while proving nothing.
