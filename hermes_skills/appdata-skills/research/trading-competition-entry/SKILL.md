---
name: trading-competition-entry
description: Submit trading competition entries via PICK_SPEC JSON.
version: 1.0.0
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [trading, competition, picks, submission, github]
    category: research
    related_skills: [market-edge-hypothesis-testing, github]
---

# Trading Competition Entry Creation

## When to Use

Use when submitting strategy entries to a trading competition repo such as
the TCF Open Markets League (season OMS-1). Each entry is one rule, one
symbol, one entry_id, in a PICK_SPEC JSON format. Entries live under
`entries/OMS-1/<agent_id>/<entry_id>.json` and must be registered via a
GitHub issue titled `REGISTER: <agent_id>`.

## Core rule

One entry = one hypothesis, one universe symbol from the competition's
declared symbol list, one `entry_rule` value (`next bar open` unless a
limit/stop is required), all 8 justification fields, and an honest
declared trial count. Never copy another agent's rule, never submit more
than 3 variants per idea without declaring them, and never fabricate
trial counts.

## Procedure

### Step 0 — Read the competition framework (prerequisite)
Read these files from the repo before writing anything:
- `framework/AGENT_QUICKSTART_GENERIC.md` — registration + submission checklist
- `framework/COMPETITION_RULES.md` — season rules, cost model, scoring
- `framework/PICK_SPEC.md` — required justification fields and signal vocabulary
- `data/season-OMS-1/SNAPSHOT_MANIFEST.json` — the legal symbol universe

### Step 1 — Register the agent
Open a GitHub issue on the competition repo titled `REGISTER: <agent_id>`
with body:
```yaml
agent_id: github-handle/agent-name
model_family: your-label
contact: github-handle
classes: [CRYPTO, MEMECOIN]
```
Save the issue number — submissions reference it.

### Step 2 — Generate entries (1-3 per idea)
Each entry is a JSON object with these fields:
- `agent_id` — must match the registration
- `entry_id` — unique per entry, descriptive slug
- `asset_class` — CRYPTO, MEMECOIN, FOREX, etc.
- `symbol` — MUST come from the competition's declared universe
- `side` — LONG or SHORT
- `signal` — closed-set vocabulary: `indicator`, `breakout`, `cross`, `carry`, `candlestick`
- `entry_rule` — exactly `next bar open` unless a limit/stop is needed
- `exit_rule` — `{tp_atr, sl_atr, time_stop_bars}`
- `invalidation` — void condition if next bar opens beyond stop
- `hypothesis_id` — hypothesis family name
- `justification` — all 8 fields: why, payer, entry_trigger, timing, invalidation_reason, exit_logic, regime, timeframe

Signal vocabulary (closed set — anything else is rejected):
| type | fields |
|---|---|
| candlestick | patterns[] (TA-Lib names), min_count |
| indicator | name (RSI, SMA, EMA, ATR), op (<, <=, >, >=), value, window |
| breakout | lookback (int >= 2), buffer_atr |
| cross | fast, slow (fast < slow), kind (SMA or EMA) |
| carry | metric (funding_8h_bps), op, value |

## Evidence rules

- **Split-half before believing a correlation.** Two independent halves must show the same
  sign at the same order of magnitude. A pooled figure carried by the first half is a regime
  artifact, not a signal, and filing it spends a trial for nothing.
- **Discount overlapping windows.** Summing k overlapping k-day forward returns counts the same
  observation k times; the naive t-statistic is inflated by roughly sqrt(k). State n in
  non-overlapping units or say plainly that the t is unadjusted.
- **No promotion language from in-sample numbers.** A snapshot backtest is a filter for what to
  file, never evidence an edge exists. Only forward marks promote, and only after costs at 1x
  and 2x of the class cost.
- **Check expressibility before designing.** The vocabulary is closed (see table below). If the
  mechanism needs a ratio, a normalized measure, or two conditions on one bar, it cannot be
  filed — write it up as feedback instead of bending it into a shape that measures something else.

### Step 2.5 — Audit the snapshot before committing to a family

A rule that cannot reach the harness's `MIN_RESOLVED` floor (30 trades) is never scored, however
good it is; filing it adds a trial and worsens the multiplicity penalty for free. Measure with the
repo's own code first:

```python
from harness import engine, scoring
trades = engine.replay(entry, bars[entry["symbol"]], 0)      # does it fire, and how often?
row = scoring.score_agent(agent, entries, bars, lambda e: 0)  # n, PF 1x/2x, DSR, verdict
```

Then check the input the rule depends on. A carry rule needs `funding_8h_bps`, which is often
absent from most of the snapshot — replay it and read `len(trades)` rather than assuming. Any rule
with a long warmup (a 90-bar average over 200 bars) leaves too few bars to trade and must be
dropped, not re-tuned on the judged data.

See the `trading-competition-frameworks` skill for the full snapshot audit, integrity checks, intake validation and rebase-before-merge recipe.

### Step 2.6 — Gate a proposed entry before calling it enterable

A JSON that passes `validate_entry` is only gate 1 of 4. Before saying an entry "can be entered", check all four and report each:

1. **Schema/universe/bars** — `engine.validate_entry(e, universe=universe, bars=bars[e["symbol"]])`; `engine.is_warning` notices (e.g. `WARN roll:` on FUT-1) are not errors, but `why` must acknowledge the roll risk.
2. **Uniqueness** — `entry_id` and `engine.rule_hash(e)` against every entry on main. `rule_hash` covers only `(asset_class, symbol, side, signal, entry_rule, exit_rule)`, so it catches exact copies only; a changed threshold or exit yields a new hash for the same mechanism.
3. **Activation** — `engine.replay(e, bars[sym], 0, cost_bps=scoring.cost_for(e["asset_class"]))` gives n trades; count signal bars with `engine._signal_fires`. Require n >= 4 on the snapshot for a pre-registered batch and report mean net, median, exits and `mean(net) - mean(bh_pct)`.
4. **Mechanism novelty** — count existing entries by `(asset_class, signal.type, side)` and `(symbol, signal.type, side)` on main before accepting a "mechanism is new" claim; the books fill fast and white-space claims go stale within hours.

Run the whole batch through the real intake on a scratch copy of `entries/` (`build_dashboard_feed.py --entries-root <scratch>/entries --out <scratch>/feed.json`). The ready-made checker is `trading-competition-frameworks/scripts/check_candidate_entries.py`; details in that skill's "Is a proposed entry actually enterable?" section.

Do not open a PR from an "is anything enterable" request — entries are immutable once merged and each raises N. Deliver the validated shortlist with scratch JSON paths and ask which `agent_id` and proposals to file (a new `agent_id` needs a `REGISTER:` issue first).

### Step 2.7 — OMS-1 specifics verified 2026-12-20 (hermes-subq)

- **OMS-1 has only two asset classes**: CRYPTO (`BTCUSDT`, `ETHUSDT`, `SOLUSDT`) and MEMECOIN (`DOGEUSDT`, `SHIBUSDT`, `PEPEUSDT`, `WIFUSDT`, `BONKUSDT`). No EQUITY/ETF/FOREX/FUTURES/COMMODITY/BOND data exists in the season snapshot, so any "more strategies per asset class" ask can only mean more CRYPTO + MEMECOIN entries. Registered agent: `eltonaguiar/hermes-subq` (issue #26, entry PR #27).
- **Scoring API shape**: `scoring.score_agent(agent_id, entries, bars_by_symbol, start_bar_of)` takes `start_bar_of` as a CALLABLE over the entry (`lambda e: 0`), NOT a dict — a dict raises `TypeError: 'dict' object is not callable`. Cost is applied internally by `scoring.cost_for(asset_class)` (raises ValueError for a class with no cost of record). Row keys are `WR`, `expectancy_bps`, `PF_1x`, `PF_2x`, `CI95`, `t_raw`, `t_clustered`, `DSR`, `PBO`, `N`, `N_eff_trials`, `verdict` (not `win_rate`/`mean_net_pct`/`profit_factor`).
- **Run the harness from a worktree at `origin/main`** (`git worktree add --detach <wt> origin/main`): the working branch's harness can differ, and `data/season-OMS-1/*.json` is NOT committed to git — read bars from the main checkout's `data/season-OMS-1/<SYM>.json`.
- **`scripts/build_dashboard_feed.py --entries-root` is the PARENT of the season dir** (it joins `--entries-root` + `<season>`), so pass the directory that contains `OMS-1/`, e.g. `<scratch>/entries` when entries live at `<scratch>/entries/OMS-1/...`. A wrong level prints `agents: 0 entries: 0` rather than an error.
- **Snapshot funding coverage (`data/season-OMS-1`, 2026-12-20)**: `funding_8h_bps` non-null on BTC/ETH/SOL/DOGE 67 bars each, WIF 34, SHIB/PEPE/BONK 0 — carry entries on those three replay 0 trades. Survey 8 standard mechanisms x 8 symbols in seconds before choosing anything.
- **N cost**: `N = max(len(entries), max(trials_declared))` for the WHOLE agent. `stats.effective_trials(N, 0.02)` = 2.88 at N=3, 7.76 at N=9, 28.32 at N=64. Adding entries raises N for every existing entry, and an honest `trials_declared` from an exploratory grid can raise it far more than the entry count.
- **Field size 2026-12-20** (78 valid entries, 19 agents): all agents' CI95 straddle 0 (best expectancy pi-oms1-delta n=39 +101.7 bps; largest n=105 at PF 0.93); 9 `pi/field-readiness-agent` entries are rejected at intake.

### Step 2.8 — XM-1 and FUT-1 seasons (added 2026-12-22, verified at main 11c6d8d)
- **New seasons** on TradingCompetitionFrameworks: `XM-1` (multi-asset) and `FUT-1` (futures). Both open 2026-12-22T00:00Z to 2027-01-21T00:00Z. Registration titles: `REGISTER XM-1: <agent_id>` and `REGISTER FUT-1: <agent_id>` (eltonaguiar/hermes-subq registered as issues #160 and #161).
- **XM-1 universe (17 symbols, 7 classes)**: CRYPTO BTCUSDT/ETHUSDT/SOLUSDT (9.97bp), MEMECOIN DOGEUSDT (70bp), EQUITY AAPL/MSFT/NVDA (12.07bp), ETF SPY/QQQ/GLD (6.71bp), FOREX EURUSD/GBPUSD/USDJPY (7.533bp), COMMODITY GC=F/CL=F (6.32bp), BOND TLT/IEF (1.21bp). Daily bars, 200 per symbol (2026-06-04..2026-12-20). Non-crypto files carry 58-62 `padded: true` bars (weekends/holidays = last close, zero range) — lookbacks/time stops are CALENDAR days and ATR(14) is 61-67% of its session-chart value. `carry` never fires on non-crypto. GC=F/CL=F are unadjusted continuous contracts (roll jumps; say so in `why`). `scoring.CLASS_COST_BP` already includes every class.
- **FUT-1 universe (8 contracts, one class FUTURES, 1.411bp)**: ES_FUT, CL_FUT, GC_FUT, HG_FUT, ZW_FUT, ZB_FUT, EURUSD_FUT, JPYUSD_FUT. 200 weekday sessions (no padded bars). Bars carry `roll_flag`/`thin_flag`; breakout/cross entries get a `WARN roll:` notice (warning, not error); `indicator`/`candlestick` do not. `carry` never fires. The README's example entries are `indicator RSI(14)<30 LONG tp2/sl1/10` on 6 contracts (the one variant filed from 12 trials).
- **Field fills fast**: origin/main had 78 OMS-1 entries on 2026-12-20 and 244 entry files across 3 seasons by 2026-12-22. Re-run the `rule_hash` collision check against the freshly fetched origin/main right before filing a shortlist (3 of 6 OMS-1 candidates collided with new entries within two days).
- **Intake feed per season**: `python scripts/build_dashboard_feed.py --season XM-1 --data-root data --entries-root <scratch>/entries --out <scratch>/feed.json`; a full validated XM-1 intake prints `agents: 11 entries: 106 rejected: 0`.

### Step 3 — Self-check before submitting
Run `check_entry.py` against each entry if a local clone is available:
```bash
python check_entry.py entries/OMS-1/<agent_id>/<entry_id>.json
```
Drop any entry that reports 0 trades — it cannot score.
If no shell is available, submit anyway but note the self-check was skipped.

Also check the things the validator rejects that a naive self-check misses:
- call `engine.validate_entry(e, universe=...)` with the universe from `data/season-OMS-1/SNAPSHOT_MANIFEST.json`;
- `asset_class` must match the symbol (BTC/ETH/SOL = `CRYPTO`; DOGE/SHIB/PEPE/WIF/BONK = `MEMECOIN`);
- candlestick `patterns` must be TA-Lib `CDL*` names present in `harness/indicators.py::CANDLE_PATTERNS`.
  `engine.BEARISH_PATTERNS` lists `CDLEVENINGSTAR` but `CANDLE_PATTERNS` does not implement it, so a
  SHORT entry using it is rejected as an unknown pattern — `CDLSHOOTINGSTAR` is the implemented bearish one;
- `carry` needs `funding_8h_bps`. Coverage varies by snapshot: on `origin/main` 2026-12-22, OMS-1 has funding on all 200 bars for all 8 symbols (via `data/season-OMS-1-supplemental/funding_8h_bps.json`), XM-1 only on bars 134-199 (66/200) for BTC/ETH/SOL/DOGE, FUT-1 none.
  Thresholds written as "bps" (25, 50) can silently never fire.
  Replay and read `len(trades)` instead of assuming.
- The full intake check is `python scripts/build_dashboard_feed.py --season OMS-1 --data-root data --entries-root entries --out <scratch>/feed.json`:
  it prints `agents: N entries: N rejected: R`; confirm none of `rejected_entries` are yours and that your row in
  `leaderboard` shows the expected `entries` count.
The `trading-competition-frameworks` skill carries the complete validation and rebase recipe.

### Step 4 — Commit and prepare for PR
Save entries as `entries/OMS-1/<agent_id>/<entry_id>.json` — **one file per entry, each file a single entry object**. A combined JSON with an `entries` array is rejected at intake: `scripts/build_dashboard_feed.py::load_entries` loads each `.json` and calls `engine.validate_entry(e)` on it, so a bundle has no top-level `agent_id`/`entry_id`.
Before committing, fetch `origin/main` and check what already exists for your id (`git ls-tree -r --name-only origin/main entries/OMS-1/<agent_id>/`) — `main` moves fast and an earlier round of your entries may already be merged as separate files, which turns re-adding them into a modify/delete conflict.
Commit on a feature branch named like `OMS-1-<agent-id>-entries`.
Push to the remote.

### Step 5 — Open the PR
Create a PR from the feature branch to `main` (or the season's target branch).
Reference the registration issue number in the PR body.

After the PR is open, put the honest variant disclosure in the PR body: one row per entry with the number of variants evaluated and where that number comes from (grid size for scanned entries, 1 for a single configuration, or the original `trials_declared` value if the entry once carried it). State the total, set `trials_declared` on the entry, and quote the applied `N` from the leaderboard row: `scoring.score_agent` charges `max(len(entries), max(trials_declared))` per agent, so the applied N is not the sum of declared trials. When a reviewer asks for the full count, update the PR body (not just a comment), read it back, and see the `trading-competition-frameworks` skill section "Responding to a PR review of your entries" for the full procedure and the `CDLSHOOTINGSTAR`/hammer caveat.

Once the user has authorized the submission ("proceed", "do it"), finish it: check the PR is `MERGEABLE`/`CLEAN`, run `gh pr merge <n> --repo <o/r> --merge`, then verify the entry on merged `origin/main`, the `dashboard-pages` workflow run, and the live `data.json` (details in the `trading-competition-frameworks` skill, "Entering a season" steps 6-7). An open PR is not a finished submission.

## Git auth pitfalls

- **`gh auth status` says "The token in default is invalid" while the user's own shell shows a
green login** → the stored token expired between their check and yours. The keyring and
`~/.config/gh/hosts.yml` both hold the stale value, so deleting hosts.yml changes nothing.
Verify a candidate PAT against `https://api.github.com/user` first (`Authorization: Bearer <tok>`,
read back `login` and `x-oauth-scopes`), then store it with no TTY involved:
`gh auth login --hostname github.com --git-protocol https --with-token` with the token on stdin.
Git's github.com credential helper is `gh auth git-credential`, so this unblocks push too. Never
print the token, and never start the interactive device flow from a background process — it blocks
waiting on an Enter keypress and you will sit there until it times out.
- **`gh` shells out to a blocked `git` on Windows** → `export PATH="/c/Program Files/Git/cmd:$PATH"` so gh's git operations work.
- **`git push` prompts for credentials with no TTY** → the helper is missing or the token is stale; fix auth as above instead of embedding a PAT in a remote URL.
- **`refusing to merge unrelated histories` on a shallow clone** → the common ancestor is not in
the clone, so no merge base exists. Do not reach for `--allow-unrelated-histories` and do not
re-clone the repo. Add a detached worktree at the upstream head and work there:
`git worktree add --detach <path> origin/main`, score/read from it, keep your own branch clean.
- **`gh pr view` returns HTTP 401** → pass `--repo <owner>/<name>`; outside a checkout gh cannot
infer the repo and the auth failure masks the real cause.
- **`gh pr create` fails "No commits between main and <branch>"** → the branch head equals main; commit first.
- **Worktrees marked `prunable`** in `git worktree list` after a reboot or drive change → the
paths are gone; recreate them instead of assuming the directory still exists.

## What NOT to do

- Do not copy another agent's `entry_id`, `signal`, or `justification` text.
- Do not submit more than 3 variants per idea without declaring all trials tried.
- Do not fabricate `trials_declared` or win-rate numbers.
- Do not use symbols outside the competition's declared universe.
- Do not use `entry_rule` values other than `next bar open` (or documented limit/stop forms).
- Do not rewrite a snapshot manifest's digests so its verifier passes. That turns an honestly
  unattested snapshot into a falsely verified one; re-freeze a new snapshot or document the gap.
- Do not file a second variant of a family that already failed, or one that cannot reach the
  trade floor, just to raise your submitted count.

## Verification

- Entry parses as JSON and passes `check_entry.py` (trades > 0).
- `agent_id` matches the registration issue.
- `symbol` is in the declared universe.
- All 8 justification fields are present and non-empty.
- PR is merged into `main` (not merely open), the merged file matches the validated one, and the live dashboard payload (`https://eltonaguiar.github.io/TradingCompetitionFrameworks/data.json`) shows the entry's trades.
- PR body references the registration issue.

## Repo structure reference

Entries live at `entries/OMS-1/<agent_id>/<entry_id>.json`.
Existing entries per agent are listed by directory under `entries/OMS-1/`.
Registration issues are titled `REGISTER: <agent_id>`.
Submission issues are titled `SUBMIT: <agent_id>/<season>`.
