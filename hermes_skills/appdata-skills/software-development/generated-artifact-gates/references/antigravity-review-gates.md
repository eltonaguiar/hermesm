# antigravity_review gate toolchain

Repo: `eltonaguiar/antigravity_review_Nov192026` (worktrees also under the paper_trading scratch
clone). The `gates` workflow re-renders committed artifacts at every commit; a PR is only green
when the committed artifacts equal what the tools produce from the CURRENT tree.

Local price panels for the fill tools live at `~/diag/edge/data` (adjusted) and
`~/diag/edge/data_raw`; set `LEDGER_PANEL_DIR` / `LEDGER_PANEL_DIR_RAW` only to override. Without
them the remint tools raise "no price panel readable".

## Tool list (what writes what)

- `tools/verify_action_plan.py` — rewrites `docs/action_status.json` on every run (this is the
  step that makes the WORKING COPY differ from HEAD; the verifier reads HEAD, so you must commit
  this before stamping). Exit 0 = check passed. Per-check rows T1…T14 are printed.
- `tools/gate_render.py --stamp` — reads the COMMITTED `docs/action_status.json` and
  `docs/gate_thresholds.json`, writes `docs/gate_stamp.json`. It compares the thresholds sha
  recorded in the committed status vs the sha of the committed thresholds; mismatch ⇒ BLOCKED.
  Exit 0 = CLEAN. If the stamp file already exists and nothing else moved it prints
  "nothing changed" and leaves the old `status_as_published_at` — `rm docs/gate_stamp.json`
  before stamping whenever action_status was regenerated.
- `tools/commit_gate_stamp.py --check|--write` — compares the committed stamp to the render of
  HEAD's artifacts. `--write` re-renders, verifies every shipped page agrees, stages the stamp and
  the page edits. It renders from HEAD, so commit the artifacts first, `--write`, then
  `git commit --amend`.
- `tools/derive_survivor_counts.py --check` — verifies `docs/audit_hardening_survivor_counts.json`
  matches frozen inputs (schema audit-hardening-survivor-counts/v1).
- `tools/check_gate_phrases.py` — scans shipped files for verdict claims that contradict gate_stamp
  (a restamp cannot rewrite a hand-typed claim; fix the prose — `gen_readiness.py` for
  readiness.html, `build_state.py` for state.html).
- `tools/check_dsr_disclosure.py --strict` — DSR survivor counts must carry V/SD/N/construction and
  the cited pair must equal a published measurement in `docs/dsr_dispersion_measurement.json`.
- `tools/measure_dsr_dispersion.py` — recomputes the published dispersion from the committed ledger
  into `docs/dsr_dispersion_measurement.json` (five named measurements). Its gate is a **coupling**
  check, not a value check: if `docs/all_trades.json` differs from the gate's base commit while the
  measurement file is unchanged, it fails and names the regeneration command. Run it in the SAME
  commit. Never hand-edit the sd.
- `tools/fill_convention_by_engine.py` — measures, per engine, whether the ledger fills on the bar
  its signal was read from, into `docs/fill_convention_by_engine.json`.
- `tools/emitter_fill_remint.py --report|--apply|--check` — re-prices the fills of engines measured
  `NON_TRADEABLE_FILL` onto the next bar's open, stamps `signal_bar`/`entry_fill_bar` on each trade,
  and re-mints n/mean/t/PF/win-rate/DSR. `--check` is panel-free and fails with "no reminted trade
  found; the ledger is back on the pre-fix fills" when the stamps are gone.
- `tools/canonicalize_ledger.py` — builds the gitignored `docs/all_trades_canonical.json` plus
  `docs/quarantine/*.json`. `ledger_reconcile.py` prefers it; without it the reconciliation falls
  fall back to RAW and the undated rows are no longer quarantined, which flips the T3 gate to FAIL and
  blocks the stamp. Build it locally before regenerating `docs/ledger_reconciliation.json`.
- `tools/check_hub_freshness.py --base origin/main [--stamp]` — compares HEAD's
  `docs/strategies_hub.json` against the base ref. The failure reads
  `ERROR content changed but regenerated_at did not advance (X -> X)`; `--stamp` advances
  `regenerated_at` and writes the hub back. Restamp after it (`commit_gate_stamp.py --write`) and
  land hub + stamp in ONE commit — the stamp records the hub's sha, so separating them reproduces
  the same failure on the next run.
- `tools/flat_ledger_parity.py --check|--write` — `docs/all_trades.csv` must be the public twin of
  `docs/all_trades.json` (the restated ledger carrying each row's declared round-trip cost). This is
  run by the PAGES build, not by `gates.yml`, so a fully green `gates` run can coexist with a red
  deploy. `--check` prints the disagreement count plus the worst strategies; `--write` re-mints the
  CSV **from the JSON** (106,790 rows → `matched=106790, net_pct_disagree=0`). The JSON is the
  source of record — never hand-edit the CSV, and never re-mint the JSON from the CSV.

## Exact order that works

1. `python tools/verify_action_plan.py` (regenerates working-copy action_status.json)
2. `rm docs/gate_stamp.json && python tools/gate_render.py --stamp` (must be CLEAN)
3. `python tools/commit_gate_stamp.py --write` then `git commit --amend` — the stamp must sit in
   the same commit as the action_status it quotes
4. Re-run the full gate list: `python tests/test_x.py` for each file in gates.yml
   (these are standalone scripts, NOT pytest — several `sys.exit(0)` at module level, so
   `pytest` collection fails with INTERNALERROR).

Steps 1–3 LAST, after the dependency chain below: running verify_action_plan again after stamping
gives action_status a newer timestamp than the stamp and CI fails on
"committed <x> | this commit renders <y>".

## Dependency chain for a ledger repricing

Running these out of order produces artifacts that disagree with each other; each reads the
previous one's output.

1. `tools/canonicalize_ledger.py` (raw → canonical + quarantine)
2. `tools/fill_convention_by_engine.py` (re-measure the ledger you are about to repair)
3. `tools/emitter_fill_remint.py --apply` (re-price, re-mint row stats + DSR)
4. `tools/ledger_reconcile.py --json docs/ledger_reconciliation.json`
5. `tools/remint_hub_clusters.py --apply` (hub, summary AND page cluster/t cells — run it AFTER
   any page row re-render, or the re-render overwrites its cells)
6. `tools/render_review_rows.py --ids "A,B,C" --apply` for the ids `drift_ids()` reports; needs
   `REVIEW_HUB_BUILDER` pointing at the upstream `tools/strategy_hub.py`. Single ids are
   comma-separated in ONE argument, not space-separated.
7. `tools/sync_render_rescope_rule.py` (re-scoped rule text on both renders; the EQ-05 gate fails
   with "needs re-render" until this runs)
8. `tools/build_dsr_cluster_neff.py` → `tools/measure_dsr_dispersion.py` →
   `tools/build_dsr_sensitivity.py` → `tools/gate_dsr_pbo.py` → `tools/build_contracts_html.py`
   (sensitivity LAST of that group: it reads the dispersion measurement)
9. `tools/gen_readiness.py`, `tools/build_state.py`
10. steps 1–3 of the ordering above

Pages that hand-cite a dispersion pair (`strategies_audit.html`, `strategies_financial_audit.html`,
`strategies_quality_picks.html`, `dsr_conventions.html`) are not generated; restate the cited V/SD
to the artifact's value at the same printed precision. `check_dsr_disclosure --strict` prints the
cited/correct pair per file — drive the replacement from that output rather than from a screenshot
or a guess.

## Registry/row-count drift

`docs/gate_thresholds.json` note/implication text cites enumerated registry-row counts
(e.g. 790 → 835 when `docs/evidence_dedupe__e7b2.json` n_rows grows). If a test like
`note_quotes_current_registry_counts` fails, update the prose references to the current n_rows
(835) — keep the distinct/range sentence structure. Then re-run derive --check.

## What is NOT environmental

- `test_emitter_fill_remint.py` "no reminted trade found; the ledger is back on the pre-fix fills"
  is a REAL regression, not missing data: the fills were repaired once and a later ledger mirror
  re-adopted upstream's same-bar rows. Confirm by comparing
  `docs/fill_convention_by_engine.json.generated_utc` with the hub's `regenerated_at` (stale
  measurement = the repair tool will refuse to select anything), then run the chain above.
- `T7 FAIL docs/nonoverlap.json or canonical ledger missing` — genuinely data-availability: the
  canonical ledger is gitignored; build it with `canonicalize_ledger.py` before believing it.
- Test any failing gate on `git worktree add --detach <dir> origin/main` first to classify
  environmental vs branch-introduced.

## Rebase

Generated pages conflict on every 2h refresh commit. During a rebase `--ours` is the UPSTREAM
side, so `git checkout --ours docs/state.html && git add` then regenerate with `tools/build_state.py`
after the rebase finishes — hand-merging HTML loses whichever side you did not pick.
