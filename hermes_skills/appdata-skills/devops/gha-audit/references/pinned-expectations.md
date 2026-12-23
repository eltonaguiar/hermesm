# Pinned expectations vs regenerated artifacts

Use when a gate that pins a canonical magnitude rejects a freshly regenerated artifact, or before you
edit a constant that other files assert.

## The symptom shape

The gate prints a table of `stored` versus `expected` with a tolerance, and the pipeline's own output
is the "stored" side. Example shape:

```
Anchor  | Status   | Stored Bench | Stored Verdict  | Expected Bench | Expected Verdict
PC-09   | MISMATCH | 9.4          | BEATS_BENCHMARK | 10.7           | BEATS_BENCHMARK
```

Two readings are tempting and both are wrong without work: "the artifact is broken" and "the constant
is stale, bump it".

## Adjudication procedure

1. **Read the row the gate is judging.** It usually carries the window the quantity was computed over
   and the series it used (`window`, `bench_series`, `bench_class`, `ann_method`). Extract them; the
   gate often checks only the number and the verdict, never the window.
2. **Classify the window.** If it closed in the past, a buy-and-hold over it cannot legitimately
   change — so a value that moved means the *basis* or the data revision moved, not the market.
3. **Compute the quantity independently.** Pull a daily series from a source unrelated to the
   pipeline and compute both candidate bases over the row's exact endpoints:

```python
# Yahoo chart API, no key. Use explicit period1/period2 for DAILY granularity:
# range=max&interval=1d silently returns MONTHLY bars for long ranges, which shifts the
# endpoints to month starts and moves the answer (9.69/11.02 vs the true 9.41/10.72).
u = f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?period1={p1}&period2={p2}&interval=1d"
# then: cagr = ((p_last / p_first) ** (1 / years) - 1) * 100
# compute once on quote['close'] (price-only) and once on adjclose (total return)
```

4. **Map each number to its basis.** If `stored` matches price-only to rounding and `expected`
   matches total return, both sides are "right" and the defect is that the basis is undeclared.
   State both reproductions and their deltas — that is the evidence, not an opinion about which is
   better.
5. **Establish the declared basis from the code, not from preference.** Grep the generator for
   `adjclose` / `auto_adjust` / the benchmark formula, and read its `measure_note`. Whichever basis
   the code and its own note name is the method-correct one; the other is an undeclared assumption.
6. **Check whether the input panel is committed.** `gh api repos/O/R/contents/data/cache/...`
   returning 404 means the panel is rebuilt per run: the basis can drift with a fetch-path change and
   no diff at all. That is the recurrence mechanism, and it is worth naming in the record.

## Tolerance is the tell

A tolerance far narrower than the plausible spread of the quantity is the structural defect. A gate at
`0.10 pp` on a baseline whose legitimate window-to-window range spans several points will fire on every
refresh. Say that explicitly: the gate is precise about an imprecise quantity, and the durable fix is
recording `basis` (and the window) beside the number so a change is a named event.

## Pin-site inventory

Before editing a canonical value, find everything that asserts it:

```bash
gh api -X GET search/code -f q='"<value>" repo:OWNER/REPO' -f per_page=20 --jq '.items[].path'
gh api -X GET search/code -f q='<ANCHOR-ID> <value> repo:OWNER/REPO' --jq '.items[].path'
```

Expect, at minimum:

| site | what it asserts |
|---|---|
| the gate module | the spec dict the gate compares against, plus a docstring listing canonical values |
| a `*canon.pin.json` | the same value as data, with an authority and a `tolerance_pp` |
| a test | the exact dict, e.g. `assert anchors["X"] == {"bench": 10.7, "verdict": ...}` |
| a prose checker | that docs quote the current value |
| `docs/**/updates/*.md` | prose whose contract may require a superseded notice and an `AUTHORITY_CHANGED` marker inside the first N lines |

If the list is longer than one file, it is a coordinated canon change: write the record first, then do
all sites together, then validate with a fresh anchored run. Do not land half of it.

## What the record must contain

- the row's own window and series, and whether that window is closed;
- both independent reproductions and their deltas against the stored and expected values;
- the declared basis, with the code evidence that establishes it;
- whether the input panel is committed or rebuilt per run;
- the pin-site list;
- an explicit line that the constant was **not** bumped to match CI output, and why the chosen value
  is method-correct rather than merely current.
