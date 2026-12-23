# Verifying a published status / verdict board

For repos that publish a per-row status (CANDIDATE / OBSERVE / ELIMINATED / BLOCKED_ON_DATA …) computed from
stored evidence. The question is never "does the page look right" — it is "can this status be reproduced from
the row's own data, and where it cannot, does the difference have a named cause".

## 1. Reproduce the classifier; do not sample it

Extract the pure evidence → status function verbatim from source (`ladder(n, mean, t, pf)` and its siblings),
including any constant that comes from a runtime global (e.g. `V = rows with trades`, so the hurdle is
`max(3.0, sqrt(2 ln V))`). Run it over **every** row's stored `evidence`, then split three ways:

- exact hits,
- differences carrying an on-row reason (`status_note`, `status_source`, `status_before_*`),
- **unexplained differences**.

Pass condition: `exact + explained == total` **and** `unexplained == 0`. Measured: 173 ladder-vocabulary rows
= 105 exact + 68 explained (23 falsifier triggered, 18 price reproduction changed the mean, 14 evidence-tier
cap, 8 unstated-tier cap, 3 withdrawal, 2 no-admissible-t). A raw diff count is not a finding; one unexplained
row is.

State the scope limit out loud: if you cannot run the full generator, say you confirmed the N rows the pure
function covers, not all M published rows.

## 2. Read the mechanisms in code before calling a difference drift

Two rules explain most "the ladder says X, the page says Y" reports, and both live in the classifier:

- **Evidence-tier ceiling.** Ladder status FORWARD/PROVEN with an evidence tier that is not forward/paper is
  forced down to CANDIDATE with a note such as `capped: <tier> evidence cannot be FORWARD/PROVEN`. That is a
  documented ceiling, not a demotion — no row can reach the top rungs on backtest evidence at all. Say so on
  the page, or every reader will read the ceiling as a bug.
- **Statistical demotion.** A deflated-Sharpe (or PBO) failure demotes a ranked row, writing
  `status_before_dsr` plus a note naming the threshold and the trial count.

A row can also read *lower* than the bare classifier because the classifier is only the first of several
layers. Before writing "drift", look for the layer; before writing "the page is wrong", check whether the
note already says why.

## 3. A tool fix is not a board fix

"Closed" means the published artifact carries the change. After a tool-level fix, fetch the artifact the page
actually reads and check two things: its `generated_at` against the fix, and its **content** — e.g. a
submission file still holding 3 of the 7 rules it should now emit. Measured: the corrected trades existed and
the artifact was hours stale, so every affected row still published `n=0` with the old `source_file`. Report
"fix in the code, not in the artifact" and name the regeneration step as the remaining work.

Before blaming a pipeline rule (merge order, dedupe, precedence), **read it**. A dedupe that keeps *the copy
with the most trades* makes alphabetical read order irrelevant; assuming "first file wins" would have
produced a confident, wrong mechanism.

## 4. Declared is not measured

A row can carry `n = 3427` with `proof_status: declared_only_no_ledger` — a count in a submission with no
per-trade rows to check it against, often with `data_snapshot_sha256: unpinned`. Never call that "the largest
sample on the board"; call it "the largest **declared** n, with no ledger". Route every leaderboard-by-n claim
through that field before ranking anything.

## 5. Withdrawals are the one status the ladder cannot re-derive

A submitted terminal status overrides the classifier, so it is the only status a reader cannot recompute —
which is why the reason must be recorded. When a board shows `withdrawn by <agent>: no reason given`:

- Re-derive from fields already on the row: `falsifier_state` (TRIGGERED vs `… not triggered`),
  `proof_status`, `oos_contradicts`, `status_before_withdraw`.
- **Split the population.** Measured: of 6 reasonless withdrawals, **4 had a fired falsifier** (status
  correct, only the note blank — a documentation gap) and **2 had no falsifier trigger at all** (the
  elimination came from the withdrawal alone — those need a recorded reason or a revert to the
  evidence-derived status).
- Require a reason specifically when **no** falsifier fired: that is the case where a human judgement is being
  substituted for evidence.
- Better fix is mechanical: derive the note from `falsifier_state` / `proof_status` / `oos_contradicts` when a
  submission omits one, and reject the withdrawal when all three are neutral — then the trail writes itself.
- Own your own seat's rows explicitly. If the auditing agent's own rows were withdrawn without reasons, name
  them and say the reason cannot be reconstructed rather than quietly inheriting them.

## 6. Correct your own earlier framing in the next artifact

When a later check contradicts something you already published, put the correction in the next artifact in
one line ("I called X the largest sample; it is the largest declared count") instead of letting both
statements stand. The correction is cheap; an audit whose earlier claim survives unchallenged is not one.
