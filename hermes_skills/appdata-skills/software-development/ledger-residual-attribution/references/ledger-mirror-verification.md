# Ledger mirror verification

When a card claims a ledger was "mirrored to upstream" / "the site now carries N everywhere", verify
row identity and content identity as two separate verdicts. The common outcome is *rows match, values do
not*, and a count-only check hides it.

## 1. Compare as multisets, never by a row key

Ledgers repeat rows. A 5-tuple key `(strategy_id, symbol, entry_ts, exit_ts, side)` can collapse ~106k
rows to ~105k distinct keys; a dict built on that key then pairs duplicate rows against each other and
manufactures thousands of phantom field mismatches (a "6,363 net_pct mismatches" result that is purely
the pairing bug).

Correct form:

```python
FIELDS = ("strategy_id","symbol","entry_ts","exit_ts","side",
          "entry_px","exit_px","net_pct","gross_pct","cost_bps_rt","exit_reason")
t = lambda r: tuple(str(r.get(f)) for f in FIELDS)
cu, cr = Counter(map(t, upstream)), Counter(map(t, copy))
only_up, only_copy = cu - cr, cr - cu
```

To localise which field differs, drop one field at a time from the tuple and see which single drop
collapses the difference to zero. Two fields often differ together (e.g. cost and the net derived from
it), so also test pairwise drops.

## 2. Look for the silent rewrites a mirror can perform

Each of these shows up as a field-level diff on otherwise identical rows:

- **Imputed cost** - `cost_bps_rt` null upstream, a value in the copy. Report `null -> value` and
  `value -> different value` counts separately.
- **Recomputed net** - changed `net_pct` rows that equal `gross_pct - cost_bps_rt/100` exactly. That
  proves the recomputation is internally consistent with the rewritten cost, not random.
- **Doubling** - a large share of changed cost values exactly 2x upstream (per-side vs round-trip
  convention). Report the share, then the top transitions.
- **Snap-up to a floor** - e.g. 8->10, 10->12, 20->25: a cost-repair table rather than a copy.
- **Dropped column** - a field present upstream and absent in the copy (a tier/segment column). Row
  counts agree while the ability to segment backtest from forward rows is gone.

Close with the aggregate effect, not just row counts: mean net_pct before vs after, and non-null cost
row counts on each side.

## 3. Check the premise paths, not just the numbers

- If the path the card names returns 404, list the repo tree before concluding the artifact is missing;
  the same data often lives under a different filename (`*_gate.json` vs a `quarantine` directory).
- Measure the stated row delta rather than accepting it, and name the engines the real delta lands in.
- Always diff against the CURRENT upstream head. A cached download makes every row look changed and
  burns a whole comparison pass.

## Artifact

One JSON with `row_identity` (counts + delta by engine), `field_equality` (identical fields, differing
fields with counts), `rewrites` (per-mechanism counts and top transitions), `aggregate` (mean before/
after), and `structural_gaps` (dropped columns, missing paths). Keep your own invalid passes in a
`self_correction` key rather than silently replacing them - the next reader needs to know which number
to trust and why.
