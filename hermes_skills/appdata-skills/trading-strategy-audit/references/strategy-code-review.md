# Reviewing strategy code after the audit

The inventory says *what* was tried. This is how to read the code that emits the picks, and find the defects that make a live scanner lie about itself. Run this before blaming the market for a class's poor results — several of these produce a scanner that is provably not doing what its name, schedule, or log claims.

Work file by file, and for each finding record: file path, line number, the actual code, and whether it changes behaviour or only presentation.

## 1. Cross-check the schedule against in-code time guards

The highest-yield check in the whole file. Scanners often guard themselves:

```python
if not (7 <= now.hour < 16):
    print("Outside session window. Skipping.")
    return
```

Now compare with the workflow cron. If the cron fires at hours the guard rejects (`0 2,6,10,14,18,22` against a 07-16 window), those slots are **guaranteed no-ops** — and because a bare `return` exits 0, GitHub paints them green. Two-thirds of the advertised cadence did not exist.

Do this as a table: every cron slot → is it inside the accepted window → what actually runs. Also check weekday guards (`weekday() >= 5`) against `* * 1-5` crons, and any holiday/blackout logic.

Fix both halves: narrow the cron to slots that can run **and** emit `::warning::` on any future skip, so a silent no-op becomes visible in the Actions UI instead of looking successful.

## 2. Chained guards hide each other

A scanner that opens with two exits ("weekend" then "outside window") can be dead for whole days with zero runs and zero errors. Count how many independent early-return conditions sit between the cron and the first real work; each one is a way for the job to report success while producing nothing.

## 3. Distrust a Sharpe that is too good for the asset class

Scalars baked into the source:

```python
STRATEGY_STATS = {"ig_contrarian_sentiment": {"wr": 0.583, "sharpe": 5.87}, ...}
```

A Sharpe near 6 on a single retail FX rule is not a discovery — it is a small-sample artifact or a leak. The mechanism: rules that fire only on rare conditions (RSI extremes *with* a confirming slope) produce a handful of trades, and a handful of trades can manufacture any Sharpe. Demand the **trade count** behind every supplied statistic. Treat WR/SR pairs that arrive without `n` as unverified, and check whether the strategy carries the highest confidence in the file — an artifact with top confidence dominates all emitted picks.

## 4. Verify each strategy reads the data its name claims

`check_ig_contrarian` is named for IG retail positioning and reads no sentiment data at all — it is RSI(14) plus an SMA(50) slope. Grep each strategy body for the input its name promises. When the name overclaims, the stat attached to that name was computed on something else entirely, and every downstream attribution is wrong. Correct the docstring; do not silently delete the strategy while parallel agents may be measuring it.

## 5. Frozen macro constants inside live scoring

```python
PAIRS = {"USDJPY=X": {"carry_yield_diff": 4.5}, ...}
score = carry + mom_20d * 10
```

A hardcoded rate differential that never updates will silently dominate the live term it is added to, forever. Grep for dicts of yields, spreads, funding rates, tax rates and vol targets; anything representing a *market* quantity that is a literal in source is a stale input. Correct fix is a dated data source with an `as_of` stamp and a staleness cutoff — not a fresh guess at the number.

## 6. Read the gate, then list what survives it

```python
bt_stats = STRATEGY_STATS.get(strat_name, {"sharpe": 0})
if bt_stats["sharpe"] < 0:
    continue
```

A `< 0` gate passes Sharpe 0.17 and 4.9% below-coinflip win rates. Enumerate every strategy that clears the gate and state each one's edge honestly — "enabled" is not "has an edge". Note the ones already removed with a reason comment (that pattern is the precedent to apply).

## 7. Performance claims printed at runtime

```python
print(f"Backtest: Sharpe 2.06 | WR 45.9% | PF 1.30 | PnL +20%")
```

A literal in a log line reads as current status to everyone who sees the output, including whoever triages the run six months later. Replace it with values read from the same table the code actually gates on, labelled as backtest and not forward-tested.

## 8. Verify, then separate fixed from advised

- `python -c "import ast; ast.parse(open(path).read())"` for the module; `yaml.safe_load` for the workflow (and print the parsed cron back).
- State explicitly which findings you **changed** and which you only **documented**, with a reason. Behavioural changes (deleting a strategy, re-weighting confidence, re-enabling a disabled workflow) are decisions for the owner, not drive-by edits — especially when other agents are measuring the same thing.
- Failures needing a credential you do not have (re-enabling a disabled workflow needs `workflow` scope) are reported as such, with the exact permission required, never worked around by editing the YAML (editing does not re-enable a manually disabled workflow).

## 9. Reviewing a proposed audit / telemetry step

When a change adds a "validate proof metadata" or "audit" step to a workflow, review it as an **instrument**: does it measure, and can it fail? These defects are common and each one makes a green run meaningless.

- **A check whose every error path exits 0 cannot fail.** `except: print("::warning::..."); sys.exit(0)` on an unreadable file, plus "missing keys → warning only", means the step is green with zero metadata present. Decide and say which it is: telemetry (rename it, a green run proves only that it ran) or a gate (add a threshold that fails once the pipeline is actually emitting picks).
- **Print the count examined.** A loop over an empty collection falls through to the success branch and prints "all picks compliant" — an affirmative claim about nothing. Emit `checked N picks` and treat N=0 as vacuous, never as compliant. `d.get("picks", [])` on a payload that has no `picks` key is exactly this trap.
- **Normalise the shape before iterating.** Artefacts are usually dicts, not lists: `{"picks": [...]}`, `{"strategies": ...}`, `{"top": ...}`, `{"all_scores": ...}`. `enumerate(dict)` yields key *strings*, and `k not in key` is a substring test that never raises — so you get one bogus warning per top-level key instead of an error. Do `picks = d if isinstance(d, list) else d.get("picks") or d.get("strategies") or d.get("top") or []`, and print which shape was found.
- **Per-pick vs strategy-level metrics.** Requiring `oos_pf`, `sharpe` or a sample-size `n` on every pick guarantees permanent warnings: those belong to a strategy. Put `strategy_id` on the pick and resolve strategy metrics from a table.
- **Check the PR body's provenance claims against the base branch.** "Preserves existing concurrency settings" can be false — verify with `git show <base>:<path> | grep -n concurrency` before believing a change is a no-op. Diff the claim; do not read it.
- **`cancel-in-progress: true` on a job that deploys is a partial-deploy generator.** A second run kills the first mid-upload, leaving half-written state. Prefer queueing unless cancellation is genuinely safe.

Verdict wording that forces the fix: state the count examined, name the reachable false-pass path, and ask for either a rename to telemetry or a threshold that fails. A merged audit step that cannot fail will be cited later as evidence of compliance it never tested.
