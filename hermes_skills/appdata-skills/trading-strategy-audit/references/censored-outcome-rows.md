# Censored Outcome Rows: Why a Class WR/PF Can Be an Artifact

Use before quoting win rate or profit factor from an outcomes table that records TP/SL resolved picks.

## Split the population before quoting a number

- Group by `resolution_method` first. `TP_HIT` and `SL_HIT` rows are structurally deterministic: `TP_HIT` rows are ~100% WON and `SL_HIT` rows are ~0% WON by construction. A class WR that averages them measures TP/SL geometry and the mix of the two, not skill.
- A PF computed over TP/SL-capped rows explodes (can reach the thousands) because the loss denominator only sums the rows that reached SL. Never quote it as edge.
- Judge edge on the non-capped subset (MANUAL / time-exit / live-price rows) and always state that subset's n. If that subset is small, the honest verdict is NOT_PROVEN, not a class-level number.

## Never assume the table preserves the resolution basis

The resolver may distinguish intrabar OHLC replay (first touch of TP or SL), live-price resolution and close-approx fallback via `exit_reason` suffixes (`_REPLAY`, `_RESOLVED`). That suffix is frequently dropped at the MySQL sync, leaving `resolution_method` with only `TP_HIT | SL_HIT | TIME_EXPIRED | MANUAL`. Before claiming "every pick resolved by first touch", check whether the basis is a stored column; if it is not, report the basis as unpersisted instead of assuming intrabar.

## Calibration is blocked by sparse inputs

TP/SL calibration per asset class needs per-row volatility (e.g. ATR). Count non-null values first; when ATR covers a small fraction of rows, say calibration is blocked by data coverage rather than fitting multipliers on a biased subsample.

## Reporting shape

For each class: n by resolution_method, WR and PF per method, the non-capped n and its WR/PF, and the one-line caveat about censoring. One table, no claims that outrun the subset sizes.
