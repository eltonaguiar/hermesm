# Derived artifacts vs the store of record

A page, summary JSON or dashboard is a *report* of a store. When the two disagree, the store is the
claim — and the report is what a reader will quote. Three measured traps, one reproduction order.

## 1. A summary's prose can contradict the row it summarises

Measured: one board's per-row `status_source` demoted 21 rows for
*"dsr 0.0942 @N=110 / dsr 0.0138 @N=296"*, while the same repo's hub carried
`evidence.dsr` of **0.9732 / 0.9999 / 0.9962** for those rows. Recomputing with that repo's own
formula at V ∈ {110, 233, 296} gave **0.9668–1.0000** — no trial count reaches the published
0.0942 / 0.0138 / 0.0000.

**The assertion that catches the class:** for every row carrying a stored statistic, the number
quoted in the published string must be within `1e-3` of the stored field. Whole class, one check.

## 2. Reproduce before you attribute — in this order

Comparing two implementations on paper proves nothing until one of them reproduces the published
number on the actual trades.

1. **Same inputs?** Compare `n`, mean/sd, and a hash of the trade list across both artifacts.
   Identical `n` (154/765/375) and `sr` (0.3449/0.2493/0.2130) to four decimals ⇒ the ledgers agree;
   the dispute is *downstream of the data*. Stop suspecting the vintage.
2. **Same formula?** Re-implement one side's body verbatim, helpers included —
   `bracket(V) = (1−γ)Φ⁻¹(1−1/V) + γΦ⁻¹(1−1/(V·e))`, `sr0 = bracket(V)·√(1/n)`,
   `z = (sr−sr0)·√(n−1)/denom`, `dsr = Φ(z)`. Reproducing to 4 dp means the formula is not the cause.
3. **Same multiplicity?** Compute at every candidate V. If a 27 % change in V moves `sr0` by 0.006
   and the statistic by 0.007, V cannot explain a 70× drop.
4. **Only then** a different code path, or a different vintage of the ledger.

Doing 1–3 in one cell took three rows and refuted two confident theories (formula drift, trial count)
before the real cause — a stale published string — was visible.

## 3. A derived summary omits the fields you wanted to gate on

Measured: a `strategies.json` display summary carried `id`, `status`, `t`, `t_source` — and **no**
`n`, `n_clusters` or `t_iid`. So `rows with n<30: 0` and `rows publishing n_clusters==1: 0` were both
**vacuously true**: the fields were absent, not compliant.

A check against a missing field returns zero findings and reads exactly like a pass. **Print the key
list of one row before writing any loop that filters on a field.** Then fetch the store (hub) and run
the check there — measured, the same check on the hub found 36 withheld rows and 0 anomalies.

## 4. A commit timestamp is the end of the job, not the fetch time

Measured: an artifact committed at 01:23:41 came from a run started 00:36:24 (**47.5 min**); the panels
embedded in it were fetched at the **start**. A supposed regression "between 00:02 and 01:23" was
really 23:25 vs 00:36 — the wrong pair of timestamps, stated confidently. Same class on an in-place
rewrite: a hub written at 03:17 still read `generated_at 00:26:58`, **2.8 h stale**, after 24 rows'
statistics changed.

Stamp `panel_fetched_at` / `reminted_at` beside `generated_at`; compare two regens by **fetch** time
and say which you mean. A 37 → 47.5 min run duration is also the staleness of every artifact it writes.

## 5. A difference that predates your fix is not caused by it

Measured: a 21-row promotion gap existed before the neighbouring fix landed and was orthogonal to it;
that fix moved 13 rows, only 2 upward, and 60 of the 86 "moved" rows had an **unchanged** input. Attribute
by **intersection** — which rows changed on both axes — not by timing. And when a summary field's *name*
implies a consequence (`ladder_rung_changes_t_only` reading as "the rungs changed"), read the generator
that writes it: it was an explicitly-labelled counterfactual beside `applied: true`, and reporting it as
live drift required a retraction.

## 6. The pipeline that produces the store is gated on the wrong side

A regenerator can publish damage while every gate on the output reports success. Three measured shapes:

**Gate the inputs, not only the output.** A publish gate restored the generated hub from HEAD on failure,
but the commit step carried the regenerated **submissions** outside that guard. The damaged inputs landed,
the next regen rebuilt `n = 0` from them, and this time every check **passed** — because the artifact now
agreed with its own broken input. Gate the layer the damage originates in, and restore it the same way.

**`[skip ci]` is a hole in every push-triggered gate.** The commit that regressed the artifact was
`github-actions[bot]` with `[skip ci]` in the message, so a push-triggered regression check would not have
run on the one commit it exists to catch. Put the check **in-job before the commit** (fail the job so the
bad regen is never pushed), or on a schedule, and drop the tag if push gates are meant to see the commit.

**Committed ≠ pinned ≠ served.** When a peer reports "committed main keeps 105 / 85 / 143 / 122", fetch the
blob at `main` **and** at the pinned ref and compare `sha` + `generated_at` before agreeing. Measured: the
pinned older blob carried n=105; the blob on `main` carried n=0 written by the regressing commit; only the
*served* copy had been re-pinned to the old one. The claim about `main` was false and the defect was live.

**Restore-and-verify is the pattern that works.** `git checkout` the artifacts from HEAD, then **re-run the
same gate on the restored file**, failing the job only if that second run also fails. Copy it.

**Fetch recipe for large artifacts.** The contents API returns an empty `content` for files over 1 MB and
the parse fails as `Expecting value: line 1 column 1`. Use the API for `sha` / `size` and
`raw.githubusercontent.com/<owner>/<repo>/<ref>/<path>` for the bytes — a 49 MB hub parses fine that way,
and the `sha` from the API is what proves you compared the same object.
