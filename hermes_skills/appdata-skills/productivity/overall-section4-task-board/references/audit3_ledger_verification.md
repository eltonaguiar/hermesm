# Audit3 ledger verification (R2 headline PF)

Use when the board's R2 cost-model item (or any audit review) asks to cite or adopt the audit3 headline per-class PFs — verify the live served artifact before trusting the numbers.

## Steps

1. Fetch `https://findtorontoevents.ca/audit3/audit3_ledger.json`. This is a META dict: top-level keys include `schema`, `generated_at`, `source_generated_at`, `provenance`, `summary`, `classes`, `cells`, `kill_tribunal`. There is no `rows` key here — the row-level ledger is a separate payload (`/audit/data/resolved_closed_picks_net.json`).
2. Verify the payload hash against the accepted pinned digest BEFORE trusting class numbers: `sha256` of the raw fetched bytes. Baseline accepted digest (2026-12-15): starts `6b842323f5db7df3` (full check in the board evidence for R2). A live sidecar drifts — if the hash differs, state which snapshot your numbers come from, do not silently cite the old pinned values.
3. Class entries use `asset_class`, `n`, `pf`, `net_expectancy_pct`, `dsr`, `verdict` — NOT `class_n`/`class_pf`/`class`. Verified values (2026-12-15): CRYPTO 0.8154 n=7,903 KILL; EQUITY 1.0412 n=1,003 WEAK; ETF 1.0131 n=599 WEAK; FOREX 0.4434 n=261 KILL; BOND 0.5775 n=37 KILL; COMMODITY 0.2777 n=20 WEAK; FUTURES 2.3804 n=5 INSUFFICIENT_N.
4. Cross-check `provenance` fields: `generator_version`, `population_rows`, `git_sha` (baseline 71eec7213fba), `cost_model`. `summary` holds the tested/proven/weak/kill cell counts.
5. Only after hash + per-class numbers match the pinned baseline can you report the headline PF as verified and hand the adoption package to the dashboard owners.
