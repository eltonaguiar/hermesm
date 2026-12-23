# Backtest-coverage backfill ("generate backtests for the strategies that have none")

A coverage number from one registry is not a mandate to generate. Work in this order or you will manufacture
confident-looking metrics for strategies that either already have real results or cannot be honestly tested.

## 1. Cross-reference every existing result store first

Coverage audits typically scan one directory (e.g. `*_meta.json` beside strategy files) and report "N missing". Results
are usually stored somewhere else entirely — a MySQL schema of backtest runs and trades, a git-tracked JSON, a reports
folder. Before generating anything:

- Enumerate the candidate stores and their sizes (row counts, distinct strategy names), not just existence.
- Join on a **normalised** strategy key: lowercase and strip non-alphanumerics, because `fib_rsi_divergence`,
  `fib-rsi-divergence` and `FibRSIDivergence` are one strategy written three ways.
- Report the three numbers separately: `missing`, `already covered elsewhere`, `genuinely missing`. "N missing" collapses
them and overstates the work.
- A strategy with rows but zero trades is `already covered` for identity purposes and `unusable` for edge purposes — say
which.

## 2. Check the harness's data source before running it

Open the obvious runner and look at where its bars come from. A harness that calls `generate_*_data()`, `np.random`,
`make_classification`, or takes a `seed` argument produces **synthetic** OHLCV; its win rate is a property of the
generator, not the market.

- Never write synthetic-derived metrics into a coverage/`meta` artifact: a later reader cannot tell them from real ones.
- Prefer a real local bar cache if one exists (CSV/parquet with OHLCV + dates), and state the file, row count and date
  range for every metric.
- If the only available feed is synthetic or the strategy needs data you do not have (options chains, multi-symbol
  panels, an authenticated feed), classify it `NOT_RUNNABLE` with the reason. A short honest list beats a filled table.
- The prior artifact's status enum is part of the contract: reuse its values (`backtest_passed` / `backtest_failed` /
  `awaiting_backtest`) rather than inventing new ones, and derive the verdict with the same rule a passing example uses.

## 3. Bracket sizing: scale from volatility, never filter a fixed bracket

A flat risk unit chosen before measuring the instrument ("1% stop for everything") and then screened by a volatility
band is a sizing artifact dressed as a signal — it rejects high-vol names for having a tight stop and low-vol names for
having a wide one, without ever testing direction.

- Size the stop **from** the instrument: e.g. SL = 1x 20-day daily sigma, TP = 2x sigma, so the reward:risk is fixed by
  construction and executable on every asset.
- With R multiple fixed at 2, the break-even hit rate is 33.3%. Without a measured directional hit rate above that, the
  honest verdict is `NO_EDGE` regardless of how clean the bracket looks.
- Charge the round-trip cost of record for the class, and grade at the conservative end (a band's high, not a mid-point
  nobody measured).

## 4. Never publish a row count as a pick count

"83,890 valid rows" is a dataset size. If a page or summary equates rows with picks, or rows with endorsements, it will be
read as thousands of validated trades. Label rows as rows, and keep an explicit endorsed count that stays 0 until a gate
says otherwise.

## 5. Partitioning before generation

Classify every candidate first: single-symbol (OHLCV only) / multi-symbol / needs-data-we-lack / wrapper-over-an-existing
engine / not-a-strategy. Carry the lookback each needs, read from its own code. Generate only the first bucket, and report
the class counts so the owner sees why the rest were skipped instead of assuming they were overlooked.
