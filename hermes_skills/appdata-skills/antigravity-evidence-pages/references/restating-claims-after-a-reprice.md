# Restating the hub's DESCRIPTIVE blocks after a fill re-price

A fill re-price (`tools/emitter_fill_remint.py --apply`) changes every trade's entry/exit price and
`net_pct`. The blocks that *describe* those fills are written by the upstream builder
(`findtorontoevents_antigravity.ca/tools/strategy_hub.py`), so a re-price leaves them asserting the
pre-re-price ledger. `pages.yml` refuses every one of them and the deploy stays red.

## What drifts, and what refuses it

| Block | Written by | Gate that refuses it |
|---|---|---|
| `evidence.price_coverage` (`n`, `n_priced`, `n_unpriced`, `priced_share_pct`, `note`) | builder `_fill_price_coverage` | `publish_gate.py` "fill prices" section |
| `row.fills_unpriced` — a **dict** `{n, n_unpriced, note}`, NOT a bool | builder | same section; also drives the `FILLS UNPRICED` vs `FILLS PARTIAL` chips |
| `row.headline_mismatch` (tolerances `HEADLINE_MEAN_TOL_PP=0.25`, `HEADLINE_PF_TOL=0.10`) | builder | "HEADLINE OFF" chip count vs `publish_gate`'s own recompute |
| `docs/all_trades.csv` | `flat_ledger_parity.py --write` | pages.yml build step "Flat ledger parity" |
| `docs/trade_log.csv` | `emitter_fill_remint.apply_trade_log()` | evidence/readiness builders read it |
| `docs/quality_baseline.json` metrics (`dsr_pass_at_658` …) | `publish_gate.py --update` | the ratchet itself |
| `docs/strategies_hub.json` `regenerated_at` | `hub_freshness.stamp_path()` | `check_hub_freshness.py --base origin/main` |

## Procedure

```bash
export REVIEW_HUB_BUILDER="C:/Users/zerou/findtorontoevents_antigravity.ca/tools/strategy_hub.py"
python tools/restate_fill_claims.py --check      # exit 1 on drift
python tools/restate_fill_claims.py --apply      # coverage + fills_unpriced + headline_mismatch
python -c "import sys;sys.path.insert(0,'tools');import emitter_fill_remint as e;print(e.apply_trade_log())"
python tools/flat_ledger_parity.py --write       # all_trades.csv <- all_trades.json, then re-verifies
python tools/canonicalize_ledger.py              # gitignored, but verify_action_plan T7 needs it locally
python -c "import sys;sys.path.insert(0,'tools');import hub_freshness;print(hub_freshness.stamp_path('docs/strategies_hub.json'))"
python tools/render_review_rows.py --ids <comma,separated,flagged+partial ids> --apply
python tools/render_review_rows.py --drilldown --apply
python tools/remint_hub_clusters.py --apply      # page cluster/t family
git diff --quiet && echo stable                 # repeat the three renders until 0 changes
python tools/gate_render.py --stamp
python tools/commit_gate_stamp.py --write        # SAME commit as the artifacts it quotes
python tools/publish_gate.py && python tools/verify_action_plan.py
python tools/render_review_rows.py --check --drilldown && python tools/remint_hub_clusters.py --check
```

## Rules that cost time to learn

- **Re-derive a descriptive block from the row's own trades; never copy the previous block.** Call the
  builder's `_fill_price_coverage` so there is one definition of coverage. Rewriting the submitted
  `headline` is forging history — flag the mismatch instead; re-pricing a fill is the emitter's job.
- **`fills_unpriced` is a dict, not a flag.** Assigning `True` crashes the builder at `_pxf.get("n")`, and
  the chip it drives is chosen from `n_unpriced` (`>0` = partial, `==n` = unpriced).
- **A gate branch that tests the flag's PRESENCE is wrong once a row is partly priced.** It must compare
  `fills_unpriced.n_unpriced` against `len(trades) - priced`; presence-only logic fires on every partial
  row after a re-price. When you fix it, keep a refusal for a missing count and for a count that
  understates the unpriced fills — a false-positive fix must not become a hole.
- **The builder's coverage note can be a lie after a re-price.** It prints "no price column at all, so
  none of the N fill(s) can be re-priced" whenever `n_priced < n`; on a row that is 99% priced that is
  false. Replace it with the count and the emitter's own unpriced reasons
  (`docs/review_*/FILL_REMINT_DIFF.json` → per-engine `rows.unpriced`).
- **Re-recording the ratchet baseline is a judgement, so it is written down.** `publish_gate.py --update`
  is legitimate when the slide is the *measurement* being corrected (fills were stamped on the wrong bar),
  and illegitimate when the strategies got worse. Say which, keep the new value pinned so a further slide
  still fails, and record it in `updates/` — never `--update` silently to clear a red.
- **`flat_ledger_parity.py` compares `all_trades.json` against `all_trades.CSV` — not `trade_log.csv`.**
  Re-running the remint's `apply_trade_log()` alone leaves parity red with a byte-identical disagreement
  count, which reads as "the write did not land". Read the tool's `TRADES_CSV` constant before repairing.
- **A hub write needs `hub_freshness.stamp_path()` before the freshness gate will pass**, and the gate
  message names both stamps (`content changed but regenerated_at did not advance`). Advance it BEFORE the
  final `gate_render --stamp`, or the stamp you commit is already stale.
- **Render order is rows → drilldown → clusters, and it needs more than one pass.** A `--drilldown` run
  changes cards the next `--auto` pass re-derives; iterate until all three report 0 changes, then stamp.
- **Fixing the gate unmasks the step behind it.** The publication gate runs before the build, so while it
  was red the parity/freshness steps never executed; after it passes expect the NEXT pages.yml step to be
  the new failure. Run the whole local chain above, not just the gate you fixed.
- **A `CONFLICTING` PR gets no `pull_request` run at all** (`actions/runs?head_sha=` returns `total_count: 0`,
  which is indistinguishable from a broken trigger). `gh pr view --json mergeable` is the tell; merge
  `origin/main` into the branch (taking main's copy for refreshed data files like
  `docs/data/live_picks_tracker.json`) and push normally — do not force-push, do not wait.
