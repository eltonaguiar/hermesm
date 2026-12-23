# Measuring a live resolved book (not a backtest)

For auditing the *published* book behind a dashboard: `recent_closed` rows in a payload, a closed-picks ledger, a win-rate table. Different job from `control-battery.md` (which is about backtest proof).

## State the construction before any number

Every mean quoted from a resolved book needs four things or it is an anecdote:

- **V** — the value: which field, in what unit (e.g. `pnl_pct` = percent per closed pick).
- **N** — rows actually carrying a numeric V (print how many rows were dropped for non-numeric).
- **Weighting** — equal per pick, no compounding, no sizing, and whether costs are applied.
- **Test** — one-sample `t = mean / (sd / sqrt(n))` against zero, two-sided.

Then two corrections that decide whether the result survives:

- **Multiplicity.** A per-source or per-class table tests many hypotheses. With k groups, the threshold is Bonferroni `|t| > NormalDist().inv_cdf(1 - 0.05/(2k))` — about 2.58 for five groups, not 1.96. Say which groups clear it.
- **Overlap.** Picks on the same symbol and time are not independent, so effective N < row count and the t is optimistic. Report `t / sqrt(2)` alongside `t` as the half-sample sensitivity; if the sign and significance survive both, the finding is robust without needing the true effective N.

## Flat is not safe

A class or source with n in the hundreds and `|t| < 0.3` is a **precise zero**, not a mildly positive one. Quote the zero with its n and |t| instead of letting a neutral mean read as "fine" — and note that costs move a gross zero to negative, so "flat" and "losing after fees" are the same disposition for a gross-only book.

The best-looking number in a table is usually the smallest sample. Print n next to every mean; a `+1.6 pp` on five rows (t ≈ 1.2) is noise and must never be summarised as "the strong class".

## Aggregate before decomposition — always both

A negative aggregate can be one class diluted or many classes mildly negative; those imply opposite actions. Report the whole book **and** the per-class / per-source split with the same construction, then state which group drives the aggregate. The same applies the other way: a source-level table can hide that two sources carry most of the loss.

## Join the display to the book by SOURCE, not by count

The decisive structural measurement: how many distinct sources appear in the active/displayed pool vs in the resolved book, and what share of displayed rows come from a source that has **any** resolved history.

```python
act_src, cls_src = Counter(r['source_system'] for r in active), Counter(r['source_system'] for r in closed)
share_ungradable = sum(n for s, n in act_src.items() if s not in cls_src) / len(active)
```

A pool several times wider than the book (e.g. 85 sources vs 19, overlap 18, 80 % of displayed rows from never-resolving sources) means the display and the evidence are **different populations**, not two views of one. Say that plainly: those rows cannot be graded — `pf`/`sharpe`/`n`/`wr` do not exist for them and cannot be computed from the payload.

Then do the per-row version for the handful of actually displayed picks: for each, print the emitting source's closed n, mean and t. Expected outcome of that table is often "most ungradable, one from a significantly negative source, none positive-and-significant" — which is a far more useful answer than any aggregate.

Also check the inversion: the sources that generate most of the book may contribute almost none of the pool. Emitters that decide P&L and emitters that fill the display being disjoint is the single most informative structural fact about such a system.

## Provenance joins break on label drift

Before joining rows to code by a `source_system`-style label, confirm the producer writes that exact string:

```bash
rg -n "['\"](label)['\"]" --type py          # who NAMES the label
rg -n "source_system.*=\s*['\"]" <producer>.py   # what the emitter actually assigns
```

Emitters routinely write one spelling and the display layer renames it at ingest (singular vs plural is the common case). Consequences: the join fails by name, and a rename is not a one-line fix — grep **both** spellings across `.py`, `.js`, `.html` before changing either, because the render layer may key a badge on the display spelling while a mutation/kill-switch branch keys on the producer spelling.

## Confirm the cost field is populated, not merely present

A field in the schema is not a measurement. Count it:

```python
have = sum(1 for r in rows if r.get('after_cost_net_per_trade') is not None)
```

`have == 0` means every published figure is gross; state that explicitly rather than reporting a "net" number that was never computed. Costs can only deepen a negative book — they never rescue one.

## A displayed pool may be mostly below-gate coverage

Payloads that serve a dashboard often carry their own admission verdict per row (`_gate_passed`, `_below_gate`, or a "visibility floor" tag). Before treating the display as recommendations, count them: it is common for a majority of displayed picks to be gate **failures** surfaced by a per-class floor so no asset class renders empty.

- Report the split (e.g. 7 of 9 below-gate) and the mechanism by name.
- A pick from a source with no resolved history is a hypothesis, not a position; a pick from a source with `t < -2.58` is a warning printed as a recommendation.

## Report order that holds up

1. Construction (V, N, weighting, test, multiplicity, overlap sensitivity).
2. Whole book, then per class, then per source — each with n, mean, t.
3. Pool-vs-book join (share ungradable) and the displayed-rows table.
4. Costs: populated or not.
5. One-line verdict per class: negative / no evidence / indistinguishable-from-zero-before-costs.
