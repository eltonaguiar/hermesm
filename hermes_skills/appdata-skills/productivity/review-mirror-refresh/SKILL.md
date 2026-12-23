---
name: review-mirror-refresh
description: Use when refreshing the antigravity review mirror page.
version: 1.0.0
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [strategy-hub, mirror, benchmarks, ledger, github-pages]
    related_skills: [strategy-hub-maintenance, windows-native-path-mangling]
---

# Review mirror refresh

## When to Use

- Refreshing `docs/strategies.html` / the hub of record in `antigravity_review_Nov192026`.
- `tools/mirror_upstream_ledger.py` refuses with 'differ outside the delta; merge it by hand'.
- The live review page lacks benchmark windows, `row-window` chips or `data-k="bwin"`.

The review site (`eltonaguiar/antigravity_review_Nov192026`, page
`https://eltonaguiar.github.io/antigravity_review_Nov192026/strategies.html`) is not
generated from the fte hub: it is a *surgical merge* of fte main into the mirror's hub of
record (`tools/mirror_upstream_ledger.py --renders`). Never hand-edit the page and never
copy fte's page in.

## Recipe

Fresh worktree of mirror main, plus a checkout of fte main that carries the fix.
Clear `PYTHONPATH`; `git` and `node` must be the real binaries (the Hermes payload copies
in PATH raise `WinError 5`), so prepend `C:/Program Files/Git/cmd;C:/Program Files/nodejs`.

```
python tools/mirror_upstream_ledger.py --upstream <fte> \
  --upstream-commit <fte hub commit> \
  --builder <fte>/tools/strategy_hub.py --renders \
  --adopt-remarks <ROW> [...] \
  --report docs/review_YYYY-MM-DD/ledger_mirror_<n>.json
python tools/snapshot_banner.py --apply
python tools/canonicalize_ledger.py
python tools/ledger_reconcile.py --json docs/ledger_reconciliation.json
python tools/build_evidence.py
python tools/build_overview.py
python tools/stamp_status_counts.py
```

The merge tool already runs `render_status_gate --apply`, `reconcile_strategies_status`,
`render_review_rows --auto/--drilldown`, `remint_hub_clusters`, `sync_render_rescope_rule`,
`refresh_forward_tables`, `symbol_attribution --apply` and `remint_hub_dsr`. The block
above is the part it does not own.

## Refusals that are not bugs

* `X carries ledger rows that differ outside the delta; merge it by hand` — a fill's exit
  price moved while its dates did not (an upstream re-mark). Pair both sides on (row,
  symbol, side, entry date, exit date), prove one trade (same `trade_id` in both trade
  logs, `gross = exit/entry-1` on both sides), write the decision to `docs/review_*/`, then
  re-run with `--adopt-remarks <ROW>`. The guard is fail-closed by design.
* `X adopted mean_net_pct=... but the merged ledger gives ...` — the row's review cost
  basis is higher than declared, or the row is not actually a delta.

## Traps

1. **Key on row + symbol + side + dates.** Without symbol/side an advanced EURUSD exit
   pairs with the GBPUSD record on the same dates: EURUSD published twice, GBPUSD dropped,
   duplicate trades in the hub. After every merge, count duplicate serialised trades per row.
2. **Re-marks keep the key.** Detect them on every row (not only rows whose key multiset
   moved), pair only clean 1:1 groups, and allow only
   `entry_px/exit_px/gross_pct/net_pct` to move. A `net_pct` rounding difference is not a
   moved fill.
3. **Review-side trade fields make rows look replaced.** `symbol_attribution` adds
   `symbol/symbol_role/symbol_source`; upstream names the instrument `proxy`/`instrument`/
   `position`. Resolve both sides through `symbol_attribution.resolve()` and serialise
   records without the review-added fields, or every attributed row is dropped and re-added
   (which reorders the 106k-row flat export). The flat export carries only `symbol`, so
   resolve it from the hub each export was written from before merging it.
4. **A copied upstream render imports upstream's statuses** for every row whose n did not
   move, plus upstream's `status_source` prose. Choose rows for a whole re-render with
   `verify_row` ('does not reproduce from the hub'), not 'n lags'.
5. **The banner count is chained.** `snapshot_banner --check` reads the hub, but
   `evidence.html`/`overview.html` come from `docs/ledger_reconciliation.json` via
   canonicalize → reconcile → build_evidence. Skip a link and the banner gate fails.
6. **CI-only failures.** A test can pin the published hub's `generated_at` against a
   historical stamp; every later hub generation breaks it (the invariant is
   `regenerated_at >= benchmark stamp`). `check_hub_freshness.py` needs `git` on PATH;
   `PLAN/tools/ci_anchor_gate.py` expects the fte layout and is not a mirror gate.
7. **Hub snapshot, page and class panel move together.** Never sync a single bench value
   into `docs/strategies_hub.json` (or the page) on its own: the `hardening gates` job
   recomputes every stored benchmark from the mirror's `docs/strategy_hub/class_benchmarks/`
   panel over the row's window, and `drift_ids()`/`check_drilldown()` compare page rows to
   the hub. A value taken from a newer upstream hub cannot be reproduced from the
   mirror's older panel copy (the panel ends before the new row window), and fixing the
   snapshot alone flips the failure from the anchor test to the panel test. If the mirror
   lags upstream, revert the partial edit and run the merge pipeline instead.
8. **A full `render_review_rows --apply` needs the FTE builder AND its package tree.**
   Sparse-add fte's `/tools` and `/alpha_engine` next to the mirror checkout, or the load
   dies on `ModuleNotFoundError` (`reconcile_strategies_status`, `pbo_gate`, `alpha_engine`).
   When the mirror hub snapshot is older than the builder at fte main the render can still
   raise `ValueError: not enough values to unpack` in `apply_variants_provenance`
   (`_lab_family_for` returns a shorter tuple for the old snapshot's `lab_families` shape)
   - that is snapshot skew, not a builder bug; refresh the mirror rather than patching
   the page by hand.
9. **The data API refuses multi-MB blobs** (`HTTP 422: input was too large to process` for
   a ~95 MB `docs/strategies_hub.json`). Edit big tracked files in a sparse clone and push
   with git; reserve `git/blobs` + `git/trees` + `git/commits` for small text changes.

## Check drift without the builder

`drift_ids(page, by_id)` and `check_drilldown(drill_text, by_id)` need no builder, so they
run against a sparse mirror checkout in seconds and say exactly which row disagrees and
which fields differ:

```
import sys; sys.path.insert(0, 'tools')
import render_review_rows as RR
hub = json.load(open('docs/strategies_hub.json', encoding='utf-8'))
by_id = {r['id']: r for r in hub['strategies']}
page = open('docs/strategies.html', encoding='utf-8', errors='replace').read()
RR.drift_ids(page, by_id)
```

Get just those files with a blobless sparse clone:

```
git clone --depth 1 --filter=blob:none --no-checkout <mirror-url> ar_snap
git -C ar_snap sparse-checkout set --no-cone /tools /docs/strategies_hub.json /docs/strategies.html /docs/drilldown_v4.html
git -C ar_snap checkout main
```

## Verify the live page, not the local file

```
python tools/check_benchmark_windows.py --html <downloaded live page> --hub docs/strategies_hub.json
```

Acceptance: `data-k="bwin"` present, one `<td class='bwin'>` per row with a date on the
benchmarked ones (227/296 on 2026-12-08), a `row-window` chip in every benchmarked status
cell, and a headline of the form `Annualised over its own row window (YYYY-MM-DD →
YYYY-MM-DD · <method>): ...`. PENNY quotes IWC over its own row window (PC-09 10.7 over
2009-12-28→2026-01-30, PC-11 11.9 over 2009-04-06→2026-11-24).

## Publishing a NEW page (as opposed to refreshing the hub)

The site is `docs/` served by `.github/workflows/pages.yml` (`upload-pages-artifact path: docs`) on push to `main`, so a
new page is `docs/<name>.html` + `docs/data/<name>.json`, fetched with a **`data/<name>.json` relative path** (a
`docs/data/...` fetch inside a page served from `docs/` 404s in production while working locally via file paths).

- **Keep new picks artifacts outside the picks-guard path filter.** `tools/check_picks_guard.py` pins
  `docs/data/live_picks_tracker.json` + `live_picks_effective.json` to exact invariants (leg/instrument counts,
  weights summing to 100, `EXIT iff close <= stop`, a regenerable derivation from a pinned sha) and it runs on every
  push. A new `docs/data/validated_picks.json` sits outside that filter, so it publishes without touching an invariant;
  editing the guarded files to carry new picks is what breaks the build. Run `python tools/check_picks_guard.py`
  before pushing anyway — it is read-only and takes a second.
- **Regenerate marks through the repo's own tools**, never by hand: `tools/re-mark-live-picks.py` (yfinance closes,
  stamps `marks_source`/`checked_utc`) then `tools/check_picks.py --out docs/data/live_picks_tracker.json`
  (re-derives the book/actions). A hand-edited `mark_px` fails the regenerable-from-source check.
- **`docs/all-pages.html` is a hand-maintained table**, not generated: each row is
  `<tr><td><a href='x.html'>x.html</a></td><td class='sub'>title</td><td class='n'>N</td><td>…INBOUND…</td></tr>`.
  Add the whole row (and the nav link from `docs/index.html`) or the page ships orphaned.
- **Verify the deploy, not the push:** wait for the `pages` workflow run on your sha to conclude `success`, then fetch
  `https://eltonaguiar.github.io/antigravity_review_Nov192026/<page>` and the JSON URL and assert a known value is
  present in the live body. Between runs of the workflow the GitHub Pages HTML can still serve the previous build.
- Serve `docs/` over HTTP (`python -m http.server`) when checking client-side `fetch` — `file://` blocks it and the
  page silently renders its empty state, which reads exactly like a data bug.

## Push races

Main moves every few minutes. Fetch, rebase onto `origin/main`, re-run the gates, push; if
someone else changed `tools/mirror_upstream_ledger.py` (freshness stamps), take their
version and re-apply your hunks, then re-run the merge. Re-fetch immediately before pushing.
