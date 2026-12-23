# The flat export is a mirror, not a source: re-attach evidence, never delete trades

`docs/strategy_hub/trade_log.csv` + `all_trades.{json,csv}` are built from each hub
row's `evidence.trades[]`. When they disagree with the hub, one of three things is
true - and only the first is safe to publish:

1. **The flat export is stale.** It is rewritten by the generator, but not by every
   cycle: the 2026-12-08T01:23 exploration commit regenerated `strategies_hub.json`
   while `trade_log.csv` was last written at 00:02, so 134 ids' rows lagged ledger
   revisions the hub had already published. Compare `git log -1 --format=%ci --`
   on both files before believing a value diff.
2. **The hub row lost its evidence.** Never resolve this by deleting trades to match
   `n=0`. Read the submission that feeds the id (`source_file`) and re-measure:
   `tools/unblock_rules.py` swallowed a `KeyError` per rule for months, so BD-02 /
   BD-04 / BD-08 / BD-10 published `n=0` while 455 measured trades sat in the export.
3. **A generator defect.** `_trade_row()` read only `entry_ts / signal_ts / exit_ts`,
   so `entry_date`-stamped ledgers exported a blank `entry_utc` and
   `stamp_kind=unknown`, and the reconciler filed 30 rows as "ledger lost its dates".

## The tool

`tools/remint_hub_ledger_evidence.py`:

* attaches the newest submission ledger for rows published at `n=0`;
* runs the generator's own row path (`recompute_status_from_ledger` -> cost restate,
  `cluster_t_block`, ladder; then hygiene / OOS / staleness / falsifier / DSR) so the
  published status is the one a full regen would produce;
* rewrites the flat export from the hub (`trade_records` + `write_trade_log` +
  `write_all_trades`);
* `--check` gates: totals agree across hub / trade_log / all_trades, every row id
  matches, and no trade carrying a date publishes an unknown stamp.

First run: closed_trade_count 106,324 -> 106,909, five rows re-attached (BD-02 105,
BD-04 85, BD-08 143, BD-10 122, CR-08 130), the other 291 rows byte-identical.

## Proving scope

Build records from the *committed* hub with `strategy_hub.trade_records()` and diff
both ways:

* hub-records -> new CSV must differ on exactly the re-attached ids;
* old CSV -> hub-records must reduce to the date fix plus the one-cycle lag.

`tests/test_flat_export_hub_agreement.py` pins the contract (12 tests).

## Knock-ons

`tests/test_hub_dsr_remint.py::test_published_hub_reproduces_from_its_own_ledger`
pins how many rows publish a DSR (it moved 220 -> 225 when five ledgers came back).
Update the count with the reason in the comment - never loosen the exact `==`
assertion - and confirm `residual == []`, i.e. every published DSR still reproduces
from its own ledger.

## A published t the reconciler cannot derive is a missing basis, not drift

`tools/hub_ledger_export.py` derives a row's t from its own ledger. When a row's t
is filed as DRIFT, first ask *which estimator* its `t_source` names - do not assume
the clustered/iid pair is the whole space:

* `entry-date clustered (...)` -> `clustered_stats().t_clustered`
* `trade-level` -> the iid t
* `overlap-adjusted (n_eff=... hold Xd vs Yd entry gap)` -> `overlap_stats().t`,
  published as `evidence.t_overlap` with `evidence.n_overlap`

The overlap estimator fires only for a ledger that re-enters every day and holds
through its own re-entries (median hold > 2x median entry gap); on such a ledger it
is *deliberately* far below the clustered t (2.71 vs 14.487 on
`HERMES-CRYPTO-MTF20-50`), so comparing it to clustered guarantees a permanent red.

How the third basis is wired in (t_057ee09d, PR #1581):

* import `overlap_stats()` from `tools/strategy_hub.py` next to `clustered_stats()`;
  never reimplement the vintage selection, or the disagreement is your arithmetic;
* add the `overlap` candidate **only when the row's own `t_source` claims it**. The
  estimator doubles as a shape test, so adding it for every row lets a coincidental
  match pass as reconciled; gating keeps the other rows' candidate sets unchanged;
* keep the honest failure path: claimed-overlap with a differing ledger `t_overlap`
  is `DRIFT/overlap_t_mismatch`; claimed-overlap over a ledger with no non-overlapping
  sample is `DRIFT/overlap_t_unreproducible`. Report the gap against the basis the
  row claimed, not against clustered.

Result: MATCH 205 -> 234, DRIFT 33 -> 4. 29 of the 31 overlap rows reconcile; two
(`HERMES-N01`, `HERMES-N04`) then show the win rate their t gap had masked, so the
residual red is still the 3 win-rate claims + `TLT_OVERSOLD_BOUNCE`'s `t=0.0` at n=1.
Pin that residual set (`KNOWN_DRIFT` in `test_flat_export_hub_agreement.py`) as a
subset, so a new class of drift cannot hide behind the known rows.

## One statistic per field

Those four residual rows were two aliases publishing a second, different number.
`evidence.winrate_pct` is the ledger-derived rate; `win_rate` / `win_pct` / `wr`
may survive only when they reproduce it in their own unit (percent, or the 0-1
fraction agents submit) within the reconciler's tolerance, and `evidence.t_stat`
is never written or read - the published t is `evidence.t`, which is `None` at
n<2. `tools/remint_hub_published_stats.py` repairs already-published rows
(`--check` / `--apply`); the mint writers are `strategy_hub.publish_win_rate()`
and `publish_t_block()`, shared by `reclassify_from_trades()` and
`recompute_status_from_ledger()` - the second matters because a row re-attached
after ingest used to get n and t but no win rate at all. The claim stays as
`winrate_claim_pct` + `winrate_note`, which the detail pane renders as withdrawn.

On top of the overlap-basis fix the census is MATCH 238 / DRIFT 0 (PR #1582).
