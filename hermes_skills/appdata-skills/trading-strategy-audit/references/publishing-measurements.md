# Publishing measured figures from a database to a static page

## The failure class

A builder emits N aggregates. Most use the shared exclusion filter; one or two were written later and average the raw column. The page then carries a number that is arithmetically correct and factually absurd (a positive mean on a series famous for losing), sitting in a table next to cleaned figures. Readers cannot tell which row to trust, so they stop trusting all of them.

Detection: compute every published mean twice — raw and filtered — and diff. A large gap on one series while its neighbours are stable is the signal.

## Filter (this trading estate)

```sql
CLEAN = "pnl_pct IS NOT NULL AND ABS(pnl_pct) <= 50 AND pnl_pct <> 0"
```

- `<> 0` matters because the columns are `NOT NULL DEFAULT 0`: a flat zero is an *unresolved* row, not a flat outcome. Roughly a third of "resolved" rows are zeros.
- `ABS() <= 50` caps instrument-error rows (split-adjusted or mispriced prints) that otherwise dominate a mean.
- Apply it to every return column used in an aggregate (`pnl_pct`, `final_return_pct`, …), not just the headline one.

## Builder rules

1. Every aggregate query is an f-string containing `{CLEAN}`. A literal `{CLEAN}` in a plain string reaches MySQL as text and fails with `SQL syntax ... near '}'`; and `%` must be doubled outside an f-string but single inside one.
2. `AVG()` over an empty filtered set returns NULL — cast with `float(x) if x is not None else None`, or the build dies on a legitimately empty series (which is itself a finding, not a crash).
3. Print the filtered denominator beside every mean, and keep a `data_quality` block reporting raw mean, cleaned mean and zero-row share — the gap between them is the story.
4. Static prose quoting a number (a prediction subject, a headline) must be realigned in the same commit; text saying "101 picks, −5.3%" while the table reads "66 picks, −8.2%" re-creates the original problem.

## Build and deploy recipe

1. Patch the builder locally, then `scp` it to the host that holds the DB credentials.
2. Stage a throwaway repo: `mkdir -p /tmp/build/docs/data`, copy the current `docs/index.html` in (the script rewrites only its marked section).
3. Export the password into the process env from the secrets file in-process (never `grep` it into output); run `python3 docs/data/build_summary_picks.py --repo /tmp/build`.
4. Inspect the generated JSON for the specific series you fixed *before* copying anything back.
5. `scp` the JSON + HTML back to a clean checkout, commit there, push.
6. Verify live: poll `https://<pages>/data/<file>.json` until the new `generated_at` carries the fixed value. Pages can serve the old body for a minute — a repo-side check is not a deploy check.
