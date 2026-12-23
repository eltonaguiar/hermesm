# Measurement store — design the schema so the wrong number is hard to compute

A picks-and-marks database is not a reporting table. If the wrong aggregate is the easy query, it will be
the published number. Every rule here came from a defect that produced a plausible figure, not an error.

## 1. Aggregate over the entity, never over the observation rows

A per-day marks table makes the natural query `AVG(net_bps)` — which weights an entity by **how many days
it was held**. Measured: one pick with ten marks at +100 bps and another with one mark at −100 bps reports
**+81.8 bps** from the row average while the per-entity average is **0 bps**. A 20-day pick contributes 16
rows from day 5 onward and is weighted 16× against a 5-day pick.

Fix structurally, not by discipline: a chain of views
`last_mark_date (MAX per entity) → latest_mark → entity_level → stats_by_source`, where the stats view
counts wins over entity-level rows only. `WR` must be `NULL` when the marked count is zero, never `0`.

## 2. One row per entity per day is a constraint, not a convention

`UNIQUE(pick_id, mark_date)` on the marks table. Without it, a duplicated mark is silently returned twice by
a `MAX(mark_date)` self-join and re-introduces exactly the weighting just fixed.

Prefer `ROW_NUMBER() OVER (PARTITION BY entity ORDER BY date DESC) WHERE rn = 1` to the `MAX()` self-join:
the self-join is only correct while that unique key holds, so correctness ends up depending on a constraint
someone can drop.

Keep the raw rows. A view that selects one row per entity is a read-time projection, not evidence loss —
and saying so is the right answer to "you suppressed the revision history".

## 3. A horizon is an interval, not a label

`horizon VARCHAR('SWING')` cannot make two "one-month" ratings comparable. Store `horizon_code` with an FK
to a `horizon_ref(code, min_days, max_days, anchor)` table, and filter every statistic to marks whose
`days_held` falls **inside** the window. A day-0 mark is not a one-month outcome; counting it as one is the
same error as row-weighting, one level up.

Consequence to accept: applying the window can drop most of the book. Measured, 331 crypto marks fell to 37
eligible at the 1M window — and that collapse is the finding, not a bug.

## 4. One threshold, taken from the reference table

A hard-coded `n < 30` while shipping a pick-type table of 10/20/40/60/100 is two contradictory floors in one
schema, and a reader cannot tell which suppressed the number. Derive the threshold by the entity's own type,
fall back to a default only for `UNCLASSIFIED`, and **expose the applied threshold in the output**
(`min_n_applied`) so the suppression is auditable.

Expect the reportable set to fall to zero when this is applied honestly. That is the correct outcome.

## 5. A CHECK that compares a row to itself is a tautology

```sql
CHECK (DATE(entry_ts) >= DATE(entry_date))   -- same row: proves nothing about publication
```

Carry the referenced value into the row (`entry_published_at` copied from the pick) and constrain against
**that**. Then expect the constraint to reject your own backfilled data: a synthetic `12:00` timestamp on a
pick published at `21:09` is the very lookahead the rule exists to catch. The honest repair is to flag those
rows `entry_ts_estimated = 1` and reset the timestamp to the publication moment — the earliest defensible
observation — not to loosen the constraint.

## 6. Write-time derived columns drift; make the drift measurable

`raw_pct`, `net_bps`, `excess_bps` computed at write time disagree with a later recompute after any cost or
benchmark change. Either drop them and compute in views, or keep them as evidence of what was believed at
write time **and** add a recompute view exposing `drift_bps`, with a test that no row differs.

## 7. Corrections need identity, and "duplicate" must be checked before it is deleted

Append-only with a surrogate id makes a correction indistinguishable from a duplicate: re-inserting picks
inflates the numerator with duplicated winners while the denominator grows. Add `supersedes_id`, `revision`,
`correction_reason`, and a unique key on the full identity.

**The unique key will fail to apply, and that failure is the finding.** Measured: 102 identity groups, 327
rows. Inspecting them showed they were *not* duplicates — they were distinct rules (30 strategies) firing the
same symbol in the same second. The identity is therefore
`(source, source_detail, rule, symbol, published_at, revision)`, and the real story was concentration, not
hygiene. Never dedupe on the narrow key you assumed.

## 8. A trial registry is a denominator only if it can be joined

Three fields decide whether a candidate registry can support a multiple-testing correction: `rule_hash`
**width must match** the rule table (`char(64)` vs `varchar(32)` makes the join impossible); a nullable link to
the surviving entity; and a **three-state** `decision` (`REJECTED` / `NOT_SELECTED` / `PROMOTED`) because a
two-valued `passed` flag cannot separate rule-rejection from selection bias. A registry with zero rows is
theatre until something populates it — say so rather than counting it as a control.

## 9. Excess return is unverifiable without a benchmark convention

A bare ticker string is not a benchmark. Without a stated return convention (PRICE vs TOTAL_RETURN), dividend
adjustment and version, `excess_bps` cannot be recomputed — and a price-only SPY understates the benchmark by
roughly the dividend yield, flattering every long pick. Store `benchmark_ref(ticker, return_convention,
div_adjusted, version)` plus a price series, and classify each stored excess figure as VERIFIABLE /
UNVERIFIABLE / CONVENTION_MISMATCH. Do not backfill a convention into old rows: asserting what an old
computation used is not knowable.

## 10. Database traps that cost a cycle each

- **`rows` is a reserved word in MySQL 8.** `SELECT ... AS rows ... ORDER BY rows` is a syntax error; alias it
  `n_rows`.
- **Views cannot take parameters.** A `%s` in `CREATE VIEW` fails — inline the literal and regenerate per
  parameter set.
- **Dependency order on rebuild.** A stats view that reads a column only the *rebuilt* base view has must be
  dropped **before** the base view is recreated (`DROP dependent → DROP base → CREATE base → CREATE dependent`).

## 11. Reading a two-arm result: when both arms win, the level is an artefact

If an "upgrade" bucket earns +2.19% excess and a "downgrade" bucket +1.73% over the same window, at t≈7
each, the level is not alpha — something is lifting every arm together. Two usual causes, both curable:

- **Survivorship.** A universe built from *today's* tickers across a multi-year window excludes everything
  delisted, acquired or bankrupt, so every class inherits positive drift.
- **Weighting mismatch.** An equal-weighted mean of the universe against a cap-weighted index earns a
  structural premium that is not skill.

The useful consequence: **survivorship cancels in the difference.** Publish the within-group difference
(up − down, same instrument), never the level, and state the horizon where it holds. Then apply cost per leg
and cluster-robust inference before quoting it, because the arms share market history and are not
independent draws.
