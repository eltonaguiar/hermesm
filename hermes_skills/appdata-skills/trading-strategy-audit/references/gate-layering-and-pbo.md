# Gate layering, per-row PBO, price-basis resolution, and bypass auditing

Depth for auditing whether a "CANDIDATE" status survives its own declared gates, and whether the
ledger it is computed from can be reproduced at all. Apply after the control battery, before any
promotion claim.

## 1. Verify a PBO gate by recomputing per-row PBO, not by reading the summary

A CSCV artifact usually ships one headline `pbo` plus a matrix. The headline is dominated by whichever
config was selected; the gate acts per row, so recompute per row.

Recipe (`pbo_cscv_matrix.csv` = months x configs of per-period returns):

1. Split the T months into 8 **contiguous** groups — never shuffle; CSCV blocks must preserve time order.
2. Reduce each config to 8 block means.
3. Enumerate all C(8,4) = 70 in-sample / out-of-sample combinations.
4. Per split, rank configs by OOS block mean; count a strike when that config sits **below the median**.
5. Per-row PBO = strikes / 70.

Report the demoted rows' values to four decimals — if the gate says "pbo above 0.05", the recomputed
numbers must reproduce. When they do not, the gate is computing something else (different block count,
shuffled splits) and the statuses are unfounded.

### Publish the distribution, not only the survivors

A pass/fail count hides whether the gate does any work. Report the buckets:

| per-row PBO | what it means |
|---|---|
| exactly 0.000 | never in the bottom half of any split |
| (0, 0.05] | passes |
| (0.05, 0.5] | fails, mid-pack |
| (0.5, 1] | fails, at or below chance |

Median per-row PBO near **0.500** means the pool sits at chance and the gate discriminates; a median
near 0.02 means nearly everything passes and the gate is a rubber stamp.

### Pitfall: PBO 0.000 is not a magnitude claim

`pbo = 0` means "never ranked below the median in 70 splits" — nearly automatic for any config with a
large positive mean. It says nothing about *how far* above. Pair it with a magnitude statistic (the
selected config's OOS mean against the cross-sectional median) or a row with a huge block mean reads
as bulletproof on a statistic that never tested it.

## 2. Price basis is an ENGINE property, not a symbol property

When a ledger will not reproduce against a price panel, do not classify symbols as raw or adjusted.
Group by `(strategy_id, symbol)` and take the median of `entry_px / panel_close` against **both**
panels. A cell whose two medians agree within ~0.002 is *identical* — the symbol never had an
adjustment, so it carries no information and must be left alone.

What this usually reveals:

- Basis is constant **per engine** across every symbol that engine trades. Zero engines mix bases.
- A per-symbol map is an artefact of *which engine dominates that symbol's trade count*: the symbol
  looks raw because the raw-pricing engine carries most of its trades while another engine prices the
  same symbol adjusted.
- Prefixes are not engines. Ids sharing a prefix split across bases, so key on the full strategy id.

Consequence: a symbol-level conversion corrupts every mixed symbol by converting its already-correct
half. Convert per engine (or per engine+symbol), skip identical cells, then recompute class-level
aggregates — class weights move when mixed symbols split.

## 3. Layer the gates and report which one actually binds

A status like CANDIDATE is usually justified by several independent conditions. Evaluate each
separately, then intersect: the count passing *all* of them is the only honest "promotable" number,
and the per-layer counts say where effort pays.

| layer | test | typical failure |
|---|---|---|
| cost | mean net per trade still > 0 under a punitive bps/side stress | thin edge on a large sample |
| benchmark | beats its own buy-and-hold over the same window | strategy trails passive |
| sample | `n >= required_n` as declared on the row itself | row promoted below its own rule |
| falsifier | the row's falsifier clause is evaluable | "not yet evaluable" on a promoted row |

Rules that keep the result honest:

- Read every gate from **the row's own declared fields**, not an external standard — the audit is "does
  it satisfy what it claims", and a row can fail its own rule while passing yours.
- A promoted row whose falsifier reads "not yet evaluable" is a contradiction on one line; report it as
  such instead of resolving it either way.
- Say plainly when cost is *not* the binding constraint. If most rows clear a 50 bps/side stress, a
  cost-cutting programme moves almost nothing and the benchmark / holdout gaps are the real work.
- Per-trade breakeven in bps/side = `mean_net_pct * 100 / 2` (a round trip is two sides). Use it to rank
  fragility; the `strategy-cost-survivability` skill carries the full turnover-based sweep.

## 4. Ledger and hub field quirks

- Rows in a generated hub JSON may carry nested objects (`evidence`, `hold`, `benchmark`) as **JSON
  strings**, so `row["evidence"].get(...)` raises `AttributeError: 'str' object has no attribute 'get'`.
  Coerce: `json.loads` when the value is a string, else fall back to `{}`.
- Integer keys become strings after a JSON round-trip: a cost grid written as `{50: ...}` reloads as
  `{"50": ...}`. Re-key with `int(k)` before indexing.
- Two artifacts from the same generator can disagree on row and status counts when one is the published
  hub and the other a thinner strategy list. Name which file each number came from, every time, or the
  next reader reconciles two different objects.

## 5. A gate below a precondition is an opt-out, not a gate

Layering asks *which gate binds*. This asks *whether the gate ran at all*. They fail separately: a gate
can be perfectly correct in its own body and never execute for the rows that need it.

### Symptom

An acceptance test asserts a row must be reclassified (e.g. `BLOCKED_ON_DATA`) and the row still holds
its submitted status. The gate body looks right, the thresholds are right, and the row's data does meet
the blocking condition. Look **above** the gate instead of inside it.

### Cause class

A precondition inserted above the gates that leaves the iteration early — `continue` on an exception,
`return` on a missing field, `continue` on an empty derived list. Every status transition below it
(the ladder, both blocking gates, the significance demotion) is then skipped, and the row keeps
whatever status it shipped with. Common trigger: a new cost/declaration restatement step that raises
when a row omits a declared field, with its handler doing `continue`.

### Find it mechanically

Use AST, not grep — indentation and nesting are what you are testing:

1. Select every function that assigns a status (any `row["status"] = ...`).
2. Inside each loop of that function, find every `continue` / non-trivial `return`.
3. Compare its line with the first status assignment in the same loop body.
4. Any exit above it means: this iteration can end without classifying anything.

Skip descending into nested loops when judging a loop, or an inner loop's legitimate exits are charged
to the outer one.

### Measure precision before generalising the rule

A blanket "no early exit before a status assignment" rule is unusable. In one 178-function module the
strict scan found 33 such exits across 8 functions (129 including nested subtrees) and **exactly one was
a defect** — a 1-in-129 hit rate. Classify each exit by *who controls the condition*:

| guard provenance | example | verdict |
|---|---|---|
| submitter-declared field | `except MissingCostError` on a row that omits its cost | **bypass — fix the ordering** |
| computed from the data | `if not nets`, `n < 10`, empty join | legitimate guard |
| test/environment plumbing | monkeypatch, path missing | not a gate concern |

Report the counts per class. A rule whose precision is under ~5% must stay scoped to the function and
defect it was written for; widening it trains readers to allowlist it, which is worse than no gate.

### Separate "latent" from "live" before assigning severity

Recompute the gate's own rule from the data and compare with the statuses:

- 0 mismatches → the gate is correct **today**; the defect is latent. State the exposure explicitly
  ("0 of 237 rows currently take either exit") so nobody hears "the board is misclassified".
- any mismatch → live misclassification; the bypass is already costing you rows.

Either way the fix is the same ordering change, and a test that pins the gate must not be loosened to
get CI green: the test is the only thing that reported the hole.

### Remedy

1. Run the ladder and the data-integrity gates **before** the declaration/cost restatement, so a missing
   declaration cannot suppress them.
2. Convert the missing-declaration case into an explicit status (`OBSERVE`, or `BLOCKED_ON_DATA` with a
   `status_source` naming the cause) instead of skipping the row.
3. Do the same for the empty-derived-list case: a row with trades but no measurable returns should be
   blocked, not left at its submitted status.
4. Ship the check as a runnable gate scoped narrowly, and prove it in **both** directions — exit 1 on the
   real module naming the offending lines, exit 0 on a correctly ordered loop. A checker that only fires
   on the current defect cannot be trusted after the fix.

`scripts/check_gate_bypass.py` is that checker, ready to run: `python check_gate_bypass.py <module.py>`
with `--func NAME` (ordering check, default `reclassify_from_trades`) and `--status-key status`. It
reports `[ordering]` and `[declared-field]` findings separately so the two precision classes stay
distinguishable, and prints only the scoped function's loops rather than the whole module's.
