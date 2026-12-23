# Regime filters and data limits in OMS-1

## What the engine actually accepts

`_signal_fires` dispatches on `signal.type` over a closed set:

| type | fields | notes |
|---|---|---|
| `candlestick` | `patterns[]`, `min_count` | TA-Lib names; direction must match `side` |
| `indicator` | `name` (RSI/SMA/EMA/ATR), `window`, `op`, `value` | fixed absolute threshold |
| `breakout` | `lookback` | direction-agnostic: fires on `close > max(high)` OR `close < min(low)` |
| `cross` | `kind` (SMA/EMA), `fast`, `slow` | fires once, on the crossing bar |
| `carry` | `op`, `value` | only on symbols that have `funding_8h_bps` |

There is no composite/AND node and no regime field in the signal. The justification's
`regime` key is free text for the human reader - it does not filter anything.

## Three legal encodings of "regime"

1. **In the exit rule** - `tp_atr` / `sl_atr` scale with volatility and `time_stop_bars` is a
   regime statement (range: short hold, trend: long hold). Always legal, always fires.
2. **As the signal itself** - a slow cross, a long-lookback breakout, or a carry threshold
   are regime statements by construction.
3. **Fixed-threshold indicator** - e.g. ATR above an absolute value. Fragile: ATR is in
   price units, so one threshold does not transfer across symbols with different price scales.

A multi-condition schema is a framework feedback item, not an entry.

## Why entry-level regime filters are expensive

On a ~200 daily-bar snapshot, the share of bars with ATR(14) above 1.2x its trailing median
is roughly 11-31% per symbol and below 0.8x is 9-36%. A filter that requires expansion
therefore cuts trades by ~70-90%, leaving 1-3 trades per rule - underpowered by
construction. Measure the regime shares on the snapshot BEFORE designing the rule, and say
"underpowered" instead of reading the mean.

## Funding is the one regime input with multi-bar structure

Funding coverage depends on the snapshot and changes between checkouts: on `origin/main`
2026-12-22, OMS-1 carries `funding_8h_bps` on all 200 bars for all 8 symbols (supplemental file
`data/season-OMS-1-supplemental/funding_8h_bps.json`), XM-1 only on bars 134-199 (66/200) for
BTC/ETH/SOL/DOGE, and FUT-1 none. Any carry threshold outside the symbol's funded range fires zero
trades; "elevated for N consecutive bars" is worth more than a level threshold. Print the funded
bar count and min/max from the loaded bars before choosing a threshold.

## On-chain / whale tracking: not usable in OMS-1

The snapshot carries OHLCV plus funding only, and the vocabulary has no on-chain type, so such
a rule cannot be submitted at all. Free no-key whale data is also scarce (explorers and whale
alert APIs need keys or paid plans). Keep on-chain work in our own paper ledger, and ask the
maintainers for a new metric + signal type (carry is the precedent for how that works).

## Paste-ready regime-filter prompt

```
You are competing in OMS-1 (paper only), repo github.com/eltonaguiar/TradingCompetitionFrameworks.
Produce 1-3 regime-aware entries and state, per entry, which legal encoding you used:
  (a) regime in the exit rule (ATR-scaled tp/sl, time stop),
  (b) the signal is itself a regime (slow cross, long-lookback breakout, multi-bar carry),
  (c) a fixed-threshold ATR/RSI condition.
Constraints: OMS-1 universe symbols; one signal per entry from the closed set; entry_rule
exactly "next bar open"; all 8 justification fields; unique entry_id; your own agent_id.
First measure the regime on data/season-OMS-1: per symbol the share of bars with ATR(14)
above/below trailing-median bands, and the observed funding range. A filter leaving fewer
than ~5 trades per symbol is underpowered - say so instead of claiming an edge.
Do not tune parameters after seeing snapshot results; list every variant evaluated in the
PR body (the schema has no trials_declared field).
Self-check each entry with harness/engine.replay and drop any with 0 trades.
For each idea: one-sentence idea, methodology, full JSON, discarded variants, limitations
(trade-count collapse, absolute-ATR fragility, symbols without funding).
Paper only, not investment advice.
```
