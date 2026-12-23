# Semantic log checks — what the run actually did

Pass/fail is the least informative thing in a log. This file is the checklist for the question
"is anything weird in here", and the parsing traps that make a naive scan produce impressive
but false findings. Thresholds and classifications only — no incident history.

## 1. Symbol / resource resolution

A failed lookup means nothing until you know **which resource** rejected it and **which asset
class** the symbol is. Classify both sides, then ask whether that resource could ever serve it.

| endpoint | class | expects |
|---|---|---|
| `api.binance.com`, `data-api.binance.vision`, `fapi.binance.com` | crypto spot / futures | `BTCUSDT` |
| `api.coingecko.com` | crypto by id | `bitcoin`, not `BTCUSDT` |
| `query1/2.finance.yahoo.com` | multi-asset | equity, `^GSPC`, `EURUSD=X`, `ZW=F`, `BTC-USD` |
| `stockanalysis.com`, `finnhub.io`, `polygon.io`, `tiingo.com`, `alphavantage.co`, `stooq.com` | equities | `AAPL` |
| `api.stlouisfed.org`, `fredgraph.csv`, `cftc.gov` | macro | no symbols at all |

**The status code decides the diagnosis** — these four are routinely collapsed into "symbols
not found" and need opposite fixes:

- `451` → egress-IP geo-block. Retrying and renaming the symbol both change nothing. A 451 on
  `symbol=BTCUSDT` cannot be a listing problem: BTCUSDT exists everywhere.
- `404` + `Quote not found for symbol: X` → genuinely delisted or renamed (the ticker is gone).
- `-1121 Invalid symbol` (Binance) → that venue does not list it, though another may.
- `429` → rate limit, not a symbol at all.

**Format traps** are the real "crypto asked of the wrong resource" bug class:

- Binance wants `SUIUSDT`; a Yahoo-style `SUI-USD` sent to `fapi` returns nothing even when the
  IP block lifts.
- CoinGecko takes ids, never pairs.
- Yahoo crypto is `BTC-USD`; `BTCUSDT` there is a symbol error.

## 2. Parsing traps that produced wrong first reports

- **Prose words pass as tickers.** `symbol may be delisted` yields `MAY`; `not found` yields
  `NOT`. Keep a stopword set (`MAY, NOT, THE, AND, NONE, EMPTY, NULL, DATA, INFO, TRUE, FALSE,
  WARN, ERROR, MISSING, FAILED, ...`) and drop anything in it.
- **Price-table rows look like failures.** `ZW=F $586.5000 pnl=9.4557 replay=...` is a normal
  data row. Require an error verb or HTTP status on the same line before counting a symbol.
- **3-letter-3-letter is not automatically FX.** `SUI-USD` and `APT-USD` are crypto,
  `TLT-USD` is an ETF, `GBP-USD` is forex. Decide with a currency set and a crypto-base set, and
  test crypto/ETF **before** a generic `[A-Z]{3}-[A-Z]{3}` forex pattern, or everything lands in
  forex.
- **Source echoes are not runtime facts.** `if not df.empty:`, `return`, `print(`, `→ null`,
  `branch] a -> origin/b` are the workflow printing its own script or a git transcript.
- **Only marked lines are errors.** Count `##[error]`, logger `ERROR`, and tracebacks; a plain
  substring scan matches prices, ids and echoed script.

## 3. Impossible metrics

Flag and quote the source line; these cannot be real results:

| metric | impossible when | usual cause |
|---|---|---|
| max drawdown | `abs(v) > 100%` | running sum of per-trade percentages instead of a compounded equity curve |
| Sharpe | `abs(v) > ~10` | near-zero-variance series, or computed on `n` of 2-3 |
| win rate | outside 0-100 | mixed units (fraction vs percent) |
| profit factor | `<= 0` or `> ~100` | degenerate win/loss sums |

A metric with `n` in the same line is worth reading: `sharpe=-203.47 ... (n=2)` is a published
number computed from two observations, which is the defect, not the value.

## 4. Green but produced nothing

These lines mean the job succeeded and wrote no data — a silent no-op is worse than a red build
because the board stays green:

`scanner SKIPPED`, `fail-open`, `no model .joblib`, `0 rows`, `upsert affected 0 rows`,
`matched 0`, `nothing to display`, `No picks found`, `using seeds`, `offline/empty`,
`ledger is empty`.

**A fresh artifact is not evidence of work** — `updated_at` minutes old proves the job executed, and
nothing more. When a producer genuinely ran and still emitted nothing, suspect a threshold above the
attainable range before a quiet market. Measure both sides from the same run:

1. the highest score the producer actually printed (its own top-N table, or a `top_probability` field);
2. the decision threshold, plus any fallback floor applied when nothing passes.

When `max(score)` is below BOTH, the output is **structurally empty**: no scan can ever emit an item
until one of the two moves. Two fingerprints that this has happened before — a source comment
recording an earlier empty stretch ("unreachable, 0 picks for N days"), and a fallback that was
*raised*, i.e. the guard built to prevent the empty period lifted back above the ceiling it was meant
to clear. A fallback below the primary threshold but above the observed maximum does nothing at all.

**Fix the legibility, not the threshold.** Choosing a new threshold is an owner/strategy decision —
relaxing it admits precisely the items the old configuration existed to reject. The defect is that a
green run and an unexplained empty artifact are indistinguishable, so have the producer warn with the
threshold, the floor and the observed maximum, and persist `empty_reason` / `top_probability` in the
artifact. Consumers then separate "nothing qualified" from "producer healthy" without reading logs.

## 5. Before publishing any count

Print one or two **sample lines per class** and read them yourself. If the sample is prose, a
price row, or a script echo, the class is wrong — fix the extractor and re-run rather than
reporting a number that cannot survive one question about it. Disclose any class you dropped for
this reason instead of quietly removing it.
