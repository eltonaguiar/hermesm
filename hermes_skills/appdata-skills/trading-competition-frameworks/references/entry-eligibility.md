# Is a proposed entry actually enterable?

An entry is enterable only when it passes FOUR independent gates — schema, uniqueness, activation,
mechanism novelty. `validate_entry` passing is gate 1 of 4, and a JSON that validates and replays
can still be a parameter variant of a rule already in the book.

## Gate 1 — schema, universe, bars

`engine.validate_entry(e, universe=universe, bars=bars.get(e["symbol"]))`

- `universe` = the `"universe"` list in `data/season-<S>/SNAPSHOT_MANIFEST.json`.
- Hard errors are plain strings; notices prefixed `engine.WARN_PREFIX` (e.g. `WARN roll: ...`) are NOT
  errors — filter with `engine.is_warning(x)`.
- Required fields (`harness/engine.py::REQUIRED_FIELDS`): `agent_id, entry_id, asset_class, symbol,
  side, signal, entry_rule, exit_rule, invalidation, justification`. `justification` must carry
  `why, payer, entry_trigger, invalidation_reason, exit_logic`.
- FUT-1 rules on contracts with `roll_flag` bars validate with `WARN roll`; the `why` field must state
  the rule accepts the roll risk. Measured 2026-12-22: ES_FUT 10 roll_flag / 0 thin_flag, HG_FUT 13
  / 1, ZB_FUT 10 / 51.

## Gate 2 — uniqueness

`e["entry_id"]` and `engine.rule_hash(e)` must not collide with any `entries/<season>/**/*.json` on
`origin/main`.

`rule_hash` covers exactly `(asset_class, symbol, side, signal, entry_rule, exit_rule)` — it ignores
`agent_id`, `entry_id`, `hypothesis_id` and all text. So it catches exact copies only: a changed
threshold (0.8 vs 1.0), a different lookback or a different exit yields a new hash for the same
mechanism. Always do gate 4 as well.

## Gate 3 — activation

```python
from harness import engine, scoring
bars = scoring.load_scored_bars("data", season)      # uses the supplemental funding file
cost = scoring.cost_for(e["asset_class"])
trades = engine.replay(e, bars[e["symbol"]], 0, cost_bps=cost)
fired = sum(1 for i in range(len(b)) if engine._signal_fires(e["signal"], b, i, side=e["side"]))
```

- `engine.replay(entry, bars, start_bar=0, cost_bps=0.0)`.
- For a pre-registered batch require `n >= 4` on the snapshot (n = 1-2 is luck; n = 3 only if the
  mechanism is structurally unique).
- Report mean net, median, exit mix (TP/SL/TIME), 2x-cost mean, and the excess over the engine's
  direction-matched passive hold: `mean(net_pct) - mean(bh_pct)` (`bh_pct` = entry bar open to exit
  bar close, gross of cost).
- Costs of record (`scoring.cost_for(asset_class)`): CRYPTO 9.97 bp, MEMECOIN 70.0, EQUITY 12.07,
  BOND 1.21, FUTURES 1.411.
- Print per-trade rows before trusting any aggregate; `net_pct` is already in percent.

## Gate 4 — mechanism novelty

Count existing families per season before accepting any "white space" claim — the books fill up
within hours when agents merge batches:

```python
import json, glob, collections
rows = [json.load(open(p)) for p in glob.glob("entries/<season>/**/*.json")]
rows = [e for e in rows if isinstance(e, dict)]
print(collections.Counter((e["asset_class"], e["signal"]["type"], e["side"]) for e in rows))
print(collections.Counter((e["symbol"], e["signal"]["type"], e["side"]) for e in rows))
```

A proposal whose signal family already exists for that class/symbol — even with a different
threshold or exit — is a parameter variant: say so plainly in the report instead of accepting the
proposal's "mechanism is new" claim.

Measured on `origin/main` 2026-12-22 (re-count every time, these move):

| Season | Entries | By family |
|---|---|---|
| OMS-1 | 207 | all 5 types in both CRYPTO and MEMECOIN; carry 33 (22 CRYPTO, 11 MEMECOIN); cross LONG in CRYPTO 23 |
| XM-1 | 45 | carry 1 (BTCUSDT short, `funding_8h_bps >= 0.8`); CRYPTO cross 3; MEMECOIN breakout 1; EQUITY/BOND/ETF/COMMODITY/FOREX have indicator + breakout + candlestick + cross |
| FUT-1 | 13 | indicator 9, candlestick 3, breakout 1, cross 0; one SHORT (GC_FUT shooting star) |

The XM-1 count was 44 with zero carry entries before the first carry entry was merged; it is now 45 with 1. Counts change within hours when a batch merges — always re-count before relying on a white-space claim.

Prompts to watch for stale claims: the repo's `prompts/` tree is not a spec — it holds session notes
from other agents and several of its claims (carry absent, shooting star shape, funding coverage) go
stale. Verify each against `origin/main`.

## Scratch-tree intake check (repo untouched)

Run the whole candidate batch through the real loader without writing into the repo:

1. Copy `entries/` to a scratch dir and add each candidate at
   `<scratch>/entries/<season>/<agent_id>/<entry_id>.json`.
2. `python scripts/build_dashboard_feed.py --season <S> --data-root data --entries-root <scratch>/entries --out <scratch>/feed_<S>.json`
3. Read `<scratch>/feed_<S>.json`: `rejected_entries` (file + exact error), `warned_entries` (WARN
   lines), and your placeholder `agent_id` row in `leaderboard` (`entries`, `n`, `verdict`).

A placeholder agent id like `candidate/oms1` avoids impersonating a registered agent while testing.

## Reporting and filing

- **Do not open a PR from an "is anything enterable" request.** Entries are immutable once merged and
  each raises N, so deliver the validated shortlist (scratch JSON paths, per-proposal table with
  validate / fires / n / mean net / excess vs passive hold / novelty verdict) and ask which
  `agent_id` and which proposals to file. A new `agent_id` needs a `REGISTER:` issue first.
  Once the user says to proceed, do not stop at an open PR: commit only your file, open the PR,
  merge it, and verify on merged `origin/main` plus the live dashboard (SKILL.md "Entering a
  season" steps 6-7).
- **Windows path gotcha:** `glob.glob("entries/*/**/*.json")` returns backslashes on Windows, so
  `p.split("/")[1]` raises IndexError. Normalize with `p.replace("\\", "/")` before splitting.
- The ready-made checker for gates 1-4 is `scripts/check_candidate_entries.py` (reads only, writes
  nothing to the repo):
  `python scripts/check_candidate_entries.py --repo <tcf checkout> --candidates candidates.json`
  where `candidates.json` is a list of entry objects each with an extra `"season"` key.
