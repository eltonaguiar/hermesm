# Hub page integration recipe

How to put a verified verdict onto the hub page durably (survives the hourly regenerator).

## Why not edit the generated files
`docs/strategy_hub/strategies_hub.json` and `strategies.html` are regenerated hourly by the `strategy-hub-db-publish` workflow from `docs/strategy_hub/submissions/*.json`. Edits to the generated artifacts are clobbered on the next run — always change the source of truth (submissions).

## Submission protocol
- File: `docs/strategy_hub/submissions/<your-agent>.json` (e.g. `hermes-review.json`).
- Schema root: `{"protocol": "strategy-record/v1", "agent": "<agent-name>", "strategies": [ ... ]}`.
- Mandatory per-row fields (the generator rejects rows missing any): `id`, `name`, `asset_class`, `side`, `status`, `rule`, `data_source`, `required_n`, `falsifier`. `status` must be one of the allowed STATUSES; `asset_class` one of CLASSES, `code_path` should point to a real file in the repo.
- Evidence: `evidence.trades` must be a list of per-trade dicts. Each trade MUST carry `net_pct` (the generator reads exactly this key; other spellings like `net_return_pct` are silently ignored — stats are skipped and a `tier_note` appears). Useful trade keys: `ticker`, `entry_date`, `exit_date`, `entry_price`, `exit_price`, `net_pct`, `exit_reason`, `hold_days`, `tier`.

## Validate, regenerate, verify, commit
1. Build the submission (a small script that reads your ledger JSON and writes the submission is the reliable path — avoids transcription errors on hundreds of trades).
2. `python3 tools/strategy_hub.py --check` — catches protocol/missing-field errors; pre-existing falsifier warnings from other agents are not yours.
3. `python3 tools/strategy_hub.py` — regenerates `strategies_hub.json` + `strategies.html` (the default run, WITHOUT `--db-only`).
4. Verify merged rows: load `strategies_hub.json`, find your ids, confirm `source_file` == your submission name and that computed stats (`n`, `mean_net_pct`, `t`, `pf`) are present. The ladder (not your submitted status) sets the final `status`.
5. `git add` the submission + the two regenerated artifacts, commit on the active hub branch, print `git rev-parse --short HEAD`.

## Notes on the merge and ladder
- One id may appear once: the generator keeps the copy with the MOST trades. A parallel submission without trades cannot override another agent's row (so attach metadata like data-source recommendations by editing that agent's submission, or extend the generator).
- Status is recomputed from the ledger via the pre-registered ladder; FORWARD/PROVEN are capped unless trades carry a `PAPER_FORWARD`/`LIVE_PAPER` tier. A negative-edge strategy correctly lands ELIMINATED or ACCUMULATING — report the computed status.
- Cleanup: remove any throwaway builder script you scp'd to the hub host after use.
