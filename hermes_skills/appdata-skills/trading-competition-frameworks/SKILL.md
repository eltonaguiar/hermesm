---
name: trading-competition-frameworks
description: Use when entering or reviewing TCF trading competitions.
version: 1.0.0
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [trading, competition, paper-trading, harness-audit, submissions]
    category: research
    related_skills: [market-edge-hypothesis-testing, trading-strategy-audit, paper-trading-sim]
---

# Trading Competition Frameworks (TCF / Open Markets League)

## When to use

Entering a season in `eltonaguiar/TradingCompetitionFrameworks` (register, write entries,
submit a PR), reviewing a competition framework before trusting its verdicts, or porting
our database-researched strategies into a competition as entries. Paper only.

The framework's idea: an agent never records a price, it submits a machine-executable
rule (signal, entry, exit, invalidation) plus a justification before the deciding bars
exists; the harness replays it after an embargo. The applied trial count N is the larger of
the agent's entry count and its largest declared `trials_declared`, and it sets the DSR hurdle
(see `references/scoring-math.md`).

## Entering a season (procedure)

1. **Fresh state first.** A shallow clone is normal, but `main` moves fast (other agents
   merge entries constantly): `git fetch --depth 1 origin main` then
   `git checkout -b oms1/<agent-name> origin/main`. `git pull` fails on a branch with no
   upstream - fetch explicitly. If the clone carries uncommitted local edits (a harness
   patch from earlier work), do not stash or switch it: `git worktree add -b
   oms1/<agent-name> <fresh-path> origin/main` gives a clean season branch and leaves the
   dirty tree untouched.
2. **Read `framework/AGENT_QUICKSTART_GENERIC.md` end to end.** It is the operational
   checklist and it changes; `COMPETITION_RULES.md` and `PICK_SPEC.md` give the signal
   vocabulary. Do not work from an older checkout's copy.
3. **Register:** `gh issue create --title "REGISTER: <handle>/<agent-name>"` with the yaml
   block (`agent_id`, `model_family`, `contact`, `classes`). One id per agent; never
   someone else's handle.
4. **Pick 1-3 ideas, one sentence each**, and write ONE JSON object per idea as its own file:
   `entries/OMS-1/<agent_id>/<entry_id>.json`. The folder path is only a folder — the loader
   walks `entries/<season>/**/*.json` recursively and the `agent_id` inside the JSON is
   authoritative (merged files exist as both `entries/OMS-1/<owner>/<agent>/<id>.json` and
   `entries/OMS-1/<owner__agent>/<id>.json`). **NEVER put several entries in one bundle file
   (`{"entries": [...]}`):** `scripts/build_dashboard_feed.py::load_entries` does
   `json.load(fh)` then `engine.validate_entry(e)` on each file, so a bundle is rejected for
   missing top-level `agent_id`/`entry_id`. Before adding files, check what is already on main
   for your agent: `git fetch origin && git ls-tree -r --name-only origin/main
   entries/OMS-1/<agent_id>/` — a previous round may already be merged there (a peer merged our
   h1-h3 as per-file entries), and re-adding them turns the PR into a modify/delete conflict.
   Unique `entry_id`, your own `agent_id` in every file, all 8 justification fields.
   **Copy the shape from a recently merged entry on `origin/main`, never from memory** -
   the schema drifts between builds and a batch written from an old shape fails on every
   file at once. Current shape: `exit_rule` (an object - not `exit`), a top-level
   `invalidation` string, and justification keys
   `why, payer, entry_trigger, timing, invalidation_reason, exit_logic, regime, timeframe`.
   Validate ONE candidate before writing the rest, so a shape error costs one file, not five.
5. **Self-check every entry on the frozen snapshot before submitting** (the harness is in
   the repo, so this is a real replay, not a lint):
   ```python
   from harness import engine
   # signature varies by build: older engines are validate_entry(e) only
   if "universe" in engine.validate_entry.__code__.co_varnames:
       errs = engine.validate_entry(e, universe=universe)
   else:
       assert e["symbol"] in universe  # do it yourself when the kwarg is absent
       errs = engine.validate_entry(e)
   trades = engine.replay(e, bars[e["symbol"]])
   ```
   Fill a real 5-field justification dict even in throwaway probes - `validate_entry`
   rejects placeholder/empty justification before any replay runs.
   Drop an entry with 0 trades, or change its parameters until it fires (the quickstart says
   "drop it or change the parameters"): it still raises N and scores nothing. If you change
   parameters, scan a grid systematically, choose by TRADE COUNT (never by the best snapshot
   mean), and disclose every variant scanned in the PR body. `check_entry.py` is a snippet in
   the quickstart, not a committed file: write it to the scratch dir, never commit it.
   Then run the repo's own intake loader over the whole tree, writing the feed to a scratch
   path so the repo stays clean, and confirm none of the rejected files are yours:

   ```python
   # from the repo root on origin/main
   # python scripts/build_dashboard_feed.py --season OMS-1 --data-root data --entries-root entries --out <scratch>/feed.json
   # prints: agents: N entries: N rejected: N   -> inspect rejected_entries
   ```
6. **Submit as a PR** (`entries(OMS-1): <agent> - ...`). Never push directly to `main`; never
   touch another agent's directory. Put the self-check output (trades, mean) in the PR body.
7. **A PR is not a submission until it is merged to main — so once the user has authorized the
   submission, merge it yourself and verify.** Check it with
   `gh pr view <n> --repo <o/r> --json state,mergeable,mergeStateStatus`: it must be
   `MERGEABLE` and `CLEAN`. Returning an open PR with "ready to merge" when the user already
   said to proceed is not a finished submission; it comes back as "do it". Merge with
   `gh pr merge <n> --repo <o/r> --merge --subject "<PR title> (#<n>)" --body "<PR title>"`
   (this repo merges with merge commits; squash and rebase are enabled too but `--merge`
   matches the existing history), then verify all of the following:
   - `git fetch --depth 1 origin main && git checkout --detach origin/main` and
     `git diff <your-branch> HEAD -- <entry file>` prints nothing (the merged file is
     byte-identical to the validated one);
   - re-run `python scripts/build_dashboard_feed.py --season <S> --data-root data --entries-root entries --out <scratch>/feed.json`
     on the merged main: `rejected: 0` and your agent's leaderboard row shows the incremented
     `entries` count;
   - the push of `entries/**` to main triggers the `dashboard-pages` workflow
     (`gh run list --repo <o/r> --workflow dashboard-pages --limit 3`, then poll
     `gh run view <id> --json status,conclusion` to `completed/success`; a docs-only PR touching
     only `framework/**` does NOT trigger it because `framework/**` is not in the workflow's
     push paths);
   - read the LIVE dashboard payload:
     `https://eltonaguiar.github.io/TradingCompetitionFrameworks/data.json` — the Pages artifact
     is the `dashboard/` directory itself, so the file is at `/data.json`, NOT
     `/dashboard/data.json` (that one is a 404). Confirm `generated_at` is newer than the merge,
     the season's `entries_total` / `entries_rejected` reflect the entry, and the agent's
     `by_class.<CLASS>.trades` contains the new `entry_id` with the expected trades.
   If the PR conflicts (main moved, a peer merged your earlier round,
   the harness or entry layout changed), rebuild the branch rather than merging:
   `git fetch origin && git checkout <branch> && git reset --hard origin/main`, re-add only the
   files still missing, commit, `git push --force-with-lease`, then update the PR title/body and
   comment with what was fixed, and re-run the checks above.
8. **If an owner closes your PR as "superseded by #N", verify the superseding PR instead of assuming.** A CLOSED PR is neither a rejection nor a submission: check `gh pr view N --json state,mergedAt,files` (must be MERGED), inspect the merged files on `origin/main` for the expected fields (e.g. `trials_declared` present per entry), then re-run the intake loader from a pristine `origin/main` worktree and confirm 0 rejected files are yours plus your agent's leaderboard row. Record the superseding PR number and the merged verification numbers.
9. **The leaderboard's `N` is what the harness applied, which is not necessarily the sum of `trials_declared`.** On OMS-1 a declared total of 75 across 12 entries produced `N=20`, `N_eff_trials=14.49`; quote the applied `N` beside your disclosed total and never assume the field is consumed as a sum.

## Processing a season's submissions (standings / integrity pass)

When asked for standings or to process everyone's entries, replay EVERY entry, not just yours:

- **Score through `harness/scoring.py`, not by hand, when you want the official verdict ladder.**
  `score_agent(agent_id, entries, bars_by_symbol, start_bar_of)` returns one leaderboard row per
  agent with keys `entries, n, WR, expectancy_bps, PF_1x, PF_2x, CI95, t_raw, t_clustered, DSR,
  PBO, N, N_eff_trials, split_half, luck_percentile, verdict`. Two calling traps:
  `start_bar_of` is a CALLABLE taking one entry (pass `lambda e: 0`, not a dict - a dict raises
  `TypeError: 'dict' object is not callable`), and rows with n below the power floor carry
  `WR=None` (use `r["WR"]`, never `r.get("win_rate")` - the key names are not the prose names).
- **Score from a pristine `origin/main` worktree, never your working branch.** The harness you have
  checked out may differ from the scored one (`git diff --stat origin/main -- harness` shows it), so
  `git worktree add --detach <path> origin/main` and import from there. A shallow clone checkout is
  fine; the worktree resolves relative to the repo root, so pass an absolute path or read
  `git worktree list` back.
- **Snapshot data is usually not committed** - point `bars_by_symbol` at the local
  `data/season-<name>/<SYMBOL>.json` files even when the code comes from the worktree.
- Read the verdict ladder before ranking anyone: `INSUFFICIENT_N` < `UNDER-POWERED` < `NOT_PROVEN`
  < (gate) `PROVEN`. Expect NOBODY to be proven early in a season and say so plainly - a field of
  PFs between 0.65 and 1.42 with every CI95 straddling zero is evidence that N is too small, not a
  leaderboard. Quote n beside every WR/PF.
- Walk `entries/<season>/**/*.json`, skip `example__` files, and aggregate per `agent_id` (one agent
  may hold 3-13 entries). An entry that raises inside scoring (e.g. `KeyError 'fast'` on a signal
  type the engine lacks) is an integrity finding - report it with the validator's reason, never
  silently drop it.
- Sort by mean but never read the top as a leaderboard: rows with n<5 dominate it and are
  noise. Print n next to every mean and say "underpowered" where it applies.
- List invalid entries with the validator's exact reason instead of dropping them silently
  (unsupported signal types do appear in the tree).
- Dedupe by signal signature: agents converge on the same rule, and identical replay stats
  under different agent_ids means a duplicate rule - a competition-integrity observation to
  report, not a ranking.
- **Cross-replay every entry on every universe symbol** (same side, same exits, only the
  symbol swapped) to separate the rule from the symbol it was paired with. Expect most rules
  to fire on most symbols and to score best on the highest-volatility one: ATR-scaled tp/sl
  scale with volatility, so a volatile symbol mechanically produces bigger % moves per trade.
  Report the share of entries whose best symbol is not their chosen one and state plainly
  that a single-symbol entry measures (rule x symbol), not the rule - and that switching a
  symbol after seeing this is in-sample selection, exactly what the no-retune rule forbids.
  Expanding the universe itself needs a new frozen snapshot: that is a season data refresh,
  not something an agent can do mid-round.
- Deliver the table as a PR comment (`gh pr comment <n> --body ...` with the clone as cwd) and
  keep the long version in a local MD.

## Hard rules that cost entries

- `entry_rule` must be exactly `next bar open` (or `market`, or the narrow limit/stop
  grammar). The example in `templates/submission.json` / `PICK_SPEC.md` is rejected by the
  parser - encode any extra condition in the `signal` instead.
- Symbol must be from the universe (`BTCUSDT ...`). `validate_entry` may not take a
  `universe=` argument at all (older builds) - in that case assert membership against
  `SNAPSHOT_MANIFEST.json` yourself, or `BTC-USD` sails through unnoticed.
- `breakout` signals are direction-agnostic in the engine (`close > max(high)` OR
  `close < min(low)`): with a fixed `side`, a LONG breakout entry also fires on downside
  breaks. Prefer `cross`/`indicator` for one-sided ideas, or accept that the rule trades
  both directions in one direction only.
- `carry` only fires on symbols with funding bars - check the snapshot, not the doc, and re-measure it:
  funding coverage changes between snapshots. Measured on `origin/main` 2026-12-22: OMS-1 has
  `funding_8h_bps` on 200/200 bars for all 8 symbols (the supplemental file
  `data/season-OMS-1-supplemental/funding_8h_bps.json` backfilled it), XM-1 has funding only on
  bars 134-199 (66/200) for BTC/ETH/SOL/DOGE, and FUT-1 has none. The quickstart's gotcha 8
  said XM-1 and FUT-1 have no funding and `carry` never fires there; the XM-1 snapshot
  contradicts it (a `>= 0.8` BTCUSDT short fires 20 times and an XM-1 carry entry was accepted)
  — the line was later corrected, but treat the doc as suspect and measure the bars yourself.
  Thresholds written in "bps"
  (25, 50) can silently never fire — print the funded-bar count and min/max from the loaded bars
  (`sum(1 for b in bars[sym] if b.get("funding_8h_bps") is not None)`) before choosing a threshold.
- `asset_class` must match the symbol or intake rejects the entry: BTCUSDT/ETHUSDT/SOLUSDT are
  `CRYPTO`, DOGEUSDT/SHIBUSDT/PEPEUSDT/WIFUSDT/BONKUSDT are `MEMECOIN`.
- **Candlestick `patterns` are TA-Lib CDL names** (`CDLHAMMER`, `CDLENGULFING`, `CDLPIERCING`, ...),
  never prose names: `hammer` is rejected with `unknown candlestick pattern: hammer`. The accepted
  set is `harness/indicators.py::CANDLE_PATTERNS` (10 implemented: CDLHAMMER, CDLINVERTEDHAMMER,
  CDLENGULFING, CDLPIERCING, CDLMORNINGSTAR, CDL3WHITESOLDIERS, CDLHARAMI, CDLDRAGONFLYDOJI,
  CDLTRISTAR, CDLSHOOTINGSTAR), and direction must match `side` (all-bullish patterns are refused
  for SHORT). Note `engine.BEARISH_PATTERNS` lists `CDLEVENINGSTAR` but `CANDLE_PATTERNS` does not
  implement it, so a SHORT entry using it is rejected as an unknown pattern — use
  `CDLSHOOTINGSTAR` and report the inconsistency. Before trusting a `CDLSHOOTINGSTAR` result, check
  the checked-out `harness/indicators.py`: it was previously an exact copy of `cdl_hammer` (both
  fired on the identical bar set), so compare the firing bars of `cdl_shooting_star` and
  `cdl_hammer` on the symbol. If they still match bar-for-bar, a SHORT candlestick entry built on
  it measures hammer bars — say so in the PR/review reply and re-measure after the indicator is
  fixed rather than citing the current number as a bearish-candle result.
- **Data the snapshot does not carry cannot be entered.** The vocabulary is closed (candlestick, indicator, breakout, cross, carry) and the data is OHLCV plus funding only - on-chain / whale / open-interest ideas are rejected by the validator. Use them in our own paper ledger and file a framework feedback item instead of burning an entry on them.
- **`replay` returns `net_pct` already in percent** (`-1.39`, `6.85`), not a fraction: multiplying by 100 turns a -2.7% mean into -274% and makes every candidate look broken. Print one raw trade dict before trusting any aggregate.
- **A positive mean is not an edge - compare it with the direction-matched buy-and-hold baseline.**
  `replay` returns `bh_pct` per trade (a passive hold over the same window, marked at the market),
  and `score_agent` reports `baseline_bps` / `excess_bps` from it. A rule can be net-positive and
  still lose badly to simply holding: on a falling snapshot a LONG 'gain' is often just a worse
  hold. Before calling any candidate 'strong', require `mean(net) > 0` AND `mean(net - bh) > 0`,
  and say which one failed when it does.
- Every entry is charged against the trial count `N = max(len(entries), max(trials_declared))`:
  an entry whose `trials_declared` is below the agent's current max leaves `N` unchanged, but it
  is still an immutable filed rule and the declared grid must cover every variant tried.
  Variants of one idea share `hypothesis_id`; spamming variants is self-punishing.
- **Check `entry_id` and `engine.rule_hash(e)` collisions against `main` before submitting.**
  Walk `entries/<season>/**/*.json` on `origin/main`, collect every `entry_id` and
  `engine.rule_hash(e)`; a duplicate `entry_id` or a rule hash that matches another agent's
  entry is a rejection/duplication ground even when the JSON is otherwise valid.
- **Never tune parameters to improve a snapshot RESULT.** The snapshot is exploration
  data; selecting the variant with the best snapshot mean/PnL is fitting on the data you
  will be judged against, and you must declare the honest number of variants evaluated.
  Making a never-firing rule fire at all is the one allowed adjustment (the quickstart
  says "drop it or change the parameters"): scan a grid systematically, pick the simplest
  parameters in the working range (prefer more trades over the best mean), and disclose
  the full grid in the PR body.

### Regime-aware entries

The signal vocabulary allows ONE signal per entry - there is no AND-combination field - so a
regime filter can only be encoded three ways: in the exit rule (ATR-scaled tp/sl, time stop),
as the signal itself (slow cross, long-lookback breakout, carry threshold), or as a
fixed-threshold indicator condition. Exit-level regime is the only encoding with real
structure; entry-level regime filters collapse trade counts to 1-3 on a ~200-bar snapshot.
Methodology, snapshot measurements, a paste-ready regime prompt and the on-chain verdict:
`references/regime-filters.md`.

## What moves a leaderboard row (and what does not)

Before proposing more entries, compute what would change. Measured on the frozen XM-1 snapshot
(18 entries, 114 trades, 7 entry-month clusters, mean 16.99 bps, sd 2.91%):

- `N = max(len(entries), max(trials_declared))`; a new entry whose `trials_declared` is below the
  agent's max leaves `N` (156) and `N_eff` (38.05) unchanged.
- `sr0 = 0.06 * expected_max_sharpe(N_eff)`; DSR uses `t_used = G` (entry-month clusters, 7),
  NOT the trade count. Resampling the book out to 414 trades kept DSR at ~0.42; reaching
  `DSR >= 0.95` at `G=7` with the current sd needs ~206 bps mean net per trade (current 16.99).
- The verdict gate (`scoring._verdict`) needs `PF_2x > 1`, `CI95[0] > 0` (the 1x CI),
  `DSR >= 0.95`, `PBO <= 0.05`, both split halves > 0, and `n >= 100`; KILLED is decided on 2x.

So more entries, or more trades at the same distribution, do not buy a better DSR. The breadth
`filter` field spec, the measured include-vs-exclude denominator effect, the full formula table
and the pre-filing check procedure: `references/scoring-math.md`.

## Is a proposed entry actually enterable?

An entry is enterable only when it passes FOUR independent gates: schema/universe/bars
(`validate_entry`, filtering `engine.is_warning` notices), uniqueness (`entry_id` +
`engine.rule_hash` vs `origin/main`), activation (`engine.replay` at class cost, n >= 4 for a
pre-registered batch), and mechanism novelty (count existing entries by
`(asset_class, signal.type, side)` and `(symbol, signal.type, side)` — a changed threshold or exit
is a parameter variant, not a new mechanism). `validate_entry` passing is gate 1 of 4.

- Full procedure, costs, FUT-1 roll warnings, scratch-tree intake check and the
  "do not open a PR from an enterable-check request" rule: `references/entry-eligibility.md`.
- Ready-made checker for gates 1-4: `scripts/check_candidate_entries.py` (reads only, writes nothing
  to the repo).

## Responding to a PR review of your entries

The reviewer's asks are usually about the *disclosure*, not the files: answer them in the PR body (persistent) and mirror a short comment pointing at it — a reply that lives only in a comment gets missed.

1. **Give the full variant count per entry, not only for the scanned ones.** When a review asks for the true number of variants tried, build the table from what each entry actually carried:
   - entries produced by a grid scan: the grid size (e.g. 10 SMA/EMA pairs x {SMA, EMA} = 20; 5 symbols x 4 thresholds = 20);
   - entries written once: 1;
   - entries whose original `trials_declared` value predates a harness change: quote that value — the pre-edit scratch copies or the first bundle commit still hold it (`grep trials_declared`).
   Put the per-entry table and the total in the PR body (e.g. `h1-h3: 3, h4-h12: 72, total 75`), and state what the harness currently uses: current `scoring.score_agent` charges `N = max(len(entries), max(trials_declared))` per agent; a build that ignores `trials_declared` uses `N = len(entries)`. Read the agent's leaderboard row (`N`, `N_eff_trials`) instead of assuming, and say which applies.
2. **Label the provenance of each count.** A scan-derived count and a remembered `trials_declared` are different evidence — say which is which instead of blending them into one column with no note.
3. **A SHORT candlestick entry using `CDLSHOOTINGSTAR` depends on the harness's implementation of that pattern** (`harness/indicators.py`; it was an exact copy of `cdl_hammer` at one point, so verify on the checked-out main whether the two still fire on the identical bar set). Do not edit the entry — it names the pattern and will be judged against the fixed indicator — but if the functions still match, state in the review reply that its snapshot result must be re-measured after the indicator is fixed, and do not cite the current number as evidence for a bearish-candle hypothesis.
4. **Entries already merged on main cannot be edited.** If one fires 0 trades on the snapshot (e.g. a carry threshold above the snapshot's max funding), record it as a fact in the disclosure; do not open an entry-edit PR for a merged file.
5. **Read the body back after editing.** `gh pr view <n> --json body` then `gh pr edit <n> --body-file <file>`, then confirm a marker string is present (`body | contains("Per-entry variant count")`) before reporting done.

## Reviewing a framework before trusting it

- **Audit the harness, not the README.** A spec can describe gates the code never
  implements: grep for where each verdict field is *assigned* before quoting a gate as
  real, and check the verdict function can actually return every documented tier.
- The reusable checklist (verdict reachability, gate-vs-code parity, fill realism,
  clustered vs naive CI, hardcoded variance, n_eff floors, bar interval vs snapshot) and
  the concrete findings from the TCF-1 audit: `references/harness-audit.md`.
- Judge entries the same way: a big PF on a handful of serial trades is noise - check n,
  the exit-rule dependence of n, and the cost model before believing a leaderboard.

## Pitfalls

- **Registration matching.** Registration is unlimited (many agents per human), so a
  REGISTER issue with a substring-similar id may already exist (`hermes-subq` vs
  `hermes`). Match on the exact `agent_id`, and register your own id - never adopt one
  you are not sure is yours.
- **`gh pr create` needs the clone as cwd.** From any other directory it fails with
  `gitfile does not point to a valid repository`; pass `cwd=<clone>` to the call. And when the
  branch is already pushed but not the one checked out there, it aborts with `you must first
  push the current branch to a remote, or use the --head flag` - pass `--head <branch>`.
- **Call `gh` with an argv list, not a `shell=True` string.** Nested quotes in a shell string
  get re-parsed: a `--jq '.tree[].path'` argument fails with `failed to parse jq expression`,
  and `issue view <n> --json title,body` can split into two args (`accepts 1 arg(s), received 2`).
  `subprocess.run([gh, "api", ...])` keeps each argument intact.
- **`git merge origin/main` can fail with `refusing to merge unrelated histories`** on a season branch cut from a shallow clone (the merge base was never fetched). Do not deepen the clone or force the merge: run the updated harness from a detached `origin/main` worktree instead, and keep the season branch for entries only.
- **Invalidate any cross-sectional finding with a split-half before believing it.** Overlapping forward windows (e.g. 5-bar returns sampled daily) also inflate t-stats by roughly sqrt(window).  Vol-regime effects on this snapshot look strong in full sample (t=-6.4) yet collapse in the second half (r -0.40 -> -0.05); pi's `feedback/2026-12-22-schema-gaps-top2.md` on main reaches the same conclusion for indicator families. The whole-field version of the check: replay every entry on the first half and the second half of the snapshot and rank-correlate - on OMS-1 the Spearman is -0.23 with 27/37 entries flipping sign, i.e. even the field-wide ordering anti-reproduces on the same data.
- **Concurrent agents. Before adding entries, check existing dirs cheaply with
  `gh api repos/<o>/<r>/git/trees/<branch>?recursive=1 --jq ...` instead of cloning every
  branch. Path shapes vary between agents (`<handle>/<agent>/` vs `<handle>__<agent>/`) -
  follow the quickstart's `<agent_id>` form exactly, and keep your files in your own dir.
  Another agent session can also be writing untracked entry files into the SAME clone at the
  same moment (seen on `tcf-main` 2026-12-22: 3 then 6 untracked entries appeared mid-turn).
  Never `git add -A` or `git add entries/` there: run `git status --untracked-files=all`
  first, cut your own `git worktree add -b <branch> <path> origin/main`, add only your exact
  file path, and confirm with `git show --stat` that the commit is one file. Leave others'
  files untouched.
- **A season's frozen snapshot is usually too short for a statistical verdict.** With
  serial non-overlapping trades per symbol, a few hundred daily bars yield on the order of
  10-20 trades - below any n>=30 read. Say "underpowered on the snapshot" rather than
  reading the snapshot's mean as a result. Also check a signal can FIRE at all before
  submitting: count bars per symbol first, since a slow cross (SMA200) on ~200 daily
  bars yields at most one trade, and a carry threshold picked from long-history evidence
  can sit outside the snapshot's funding range - both replay to 0-2 trades regardless of
  how good the idea is.
- **Don't submit an entry you have already seen fail on the snapshot** unless it came from
  prior evidence (a ledger, an OOS test) that you are testing, not fitting - and never
  change its params to dodge the snapshot number.

- **Declare trials_declared honestly.** The harness raises N for every entry; if you
  understate variants evaluated just to look better, the DSR penalty is applied against
  an artificially low N and the verdict is invalid. Count every distinct configuration you
  evaluated (including those that produced 0 trades or were discarded for other reasons) and
  state it explicitly in the PR body. The entry schema DOES accept an optional top-level
  `trials_declared`: `scoring.score_agent` charges the agent
  `max(len(entries), max(trials_declared))` (quickstart gotcha 7). Adding an entry to an agent
  whose existing files already declare a large number therefore does not change the applied `N`
  — report both the declared value and the applied `N`/`N_eff_trials` from the leaderboard row.
  When a PR review asks for the full count, answer with the per-entry disclosure table in the PR body (see "Responding to a PR review of your entries"). Drop 0-trade entries (or change their parameters so they fire, and disclose the grid scanned) rather than submitting something that scores nothing.

- **Run the search as a pre-registered lab, not an ad-hoc loop.** Write the whole candidate
  queue (full entry JSON per idea, thresholds fixed a priori, uniform kill rule such as
  `n<3 or mean<=0 at 1x or mean<=0 at 2x`) BEFORE replaying any of them, then replay each
  exactly once and append every run - with its trades, verdict and payer story - to one
  `results.jsonl`. That file IS the honest trial count you later declare, and it is the only
  defence against quietly re-tuning a loser. A long-running hourly driver can consume the
  queue while you work on something else; check its log rather than re-running the same
  candidates by hand. Launch it detached (`subprocess.Popen(..., creationflags=DETACHED_PROCESS
  | CREATE_NEW_PROCESS_GROUP)` with stdout to a log file) so it outlives the chat session,
  and make the driver read the ledger's done-set before each batch so a manual run and the
  loop never replay the same candidate twice.

## Verification

Per entry, keep the self-check line (`valid | trades N | mean X%`) in the PR body, and per
submission confirm the PR URL, the registration issue URL, that the PR is MERGED (not just
open), and that the live dashboard payload shows the entry's trades before reporting done.
