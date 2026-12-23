# Regime-gate counterfactual on a live paper book

Use when a class/book keeps losing and you must decide between "the strategy is bad" and
"the book was on the wrong side of the market". Paper only.

## 1. Pull the book

```python
sqlite3.connect(DB)  # e.g. diag/sample_picks/sample_picks.db
# picks(id, symbol, asset_class, direction, strategy, entry_price, take_profit, stop_loss, opened_at, status, ...)
# snapshots(ts, id, price, pnl_pct, pnl_pick_pct, mfe_pct, mae_pct)
```

Take the latest snapshot per pick:

```sql
select p.*, s.pnl_pick_pct, s.mfe_pct, s.mae_pct from picks p
join snapshots s on s.id = p.id
where s.ts = (select max(ts) from snapshots where id = p.id)
```

## 2. Tape-relative attribution (the key split)

For each pick, market move = (last snapshot price - first snapshot price) / first price.

- LONG/BUY and market fell while PnL < 0  -> beta loss
- LONG/BUY and market rose while PnL < 0  -> strategy/exit failure
- SHORT/SELL mirrors it

If nearly all losing picks are beta losses, a regime gate is the fix; stop tuning is not.
Cross-check with mean MFE vs mean MAE: MFE << |MAE| means entries go against you immediately.

## 3. Worst cells

Aggregate mean/win by (strategy, direction), keep n >= 4. A cell negative in BOTH directions
is a kill candidate regardless of regime (it is not a direction problem).

## 4. Honest gate test (no lookahead)

Daily bars: `yfinance` works and takes the same tickers the picks use (`ZW=F`, `AUDUSD=X`,
`COST`). Stooq's CSV endpoint is JS-walled and returns a browser-check page, not CSV.
USDT pairs (BTCUSDT...) are not on Yahoo -> excluded; state the coverage and what it excludes
(typically the profitable crypto rows).

```python
hist = close[close.index.date < entry_date]   # strictly before entry
up = hist.iloc[-1] > hist.tail(200).mean() and (sma20 - sma20_prev) > 0
dn = hist.iloc[-1] < hist.tail(200).mean() and (sma20 - sma20_prev) < 0
```

Gate LONG only when `up`, SHORT only when `dn`. Compare the kept subset's total PnL with
the full book's. Run variants (sma200 only, slope only, sma20 only) as a robustness set:
if every variant improves the book, the DIRECTION is robust; if the best variant is far
better than the rest, that is post-hoc selection and must be reported as not established.

## Reporting

State baseline total, gated total, vetoed total, and coverage (symbols with data / total).
A gate that removes most of a loss without turning the book positive is still a real result;
say so instead of quoting only the best variant.
