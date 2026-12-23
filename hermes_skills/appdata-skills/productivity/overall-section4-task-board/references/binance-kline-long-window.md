# Binance kline long-window fetch + first-touch harness

## When to Use

- Strategy-rule validation needing a window beyond 1000 bars (e.g. 330d of 4h), or any first-touch TP/SL forward test on Binance data.
- R2/R4 regime tests (RSI2 long vs regime, short-rule validation), and any "does this rule have edge" question.

## Pagination (kline cap = 1000/request)

Binance `GET /api/v3/klines` returns at most 1000 bars. For windows longer than that (e.g. 330d of 4h = 1980 bars), loop:

```python
def fetch_klines(sym, interval, start_ms, end_ms):
    out = []; cur = start_ms
    while cur < end_ms:
        url = f'https://api.binance.com/api/v3/klines?symbol={sym}&interval={interval}&startTime={cur}&endTime={end_ms}&limit=1000'
        batch = get(url)
        if not batch: break
        out.extend(batch)
        cur = batch[-1][6] + 1   # last close time + 1
        if len(batch) < 1000: break
    return out
```

- `get()`: urllib with `User-Agent` header, retry (3-4 tries, backoff 1.5-2s).
- Window: `start_ms = int(time.time()*1000) - days*24*3600*1000`; `end_ms = int(time.time()*1000)`.
- 4h bars: 330d ≈ 1980 bars; 8 majors fetched in ~1.5-6s.

## First-touch harness (strategy validation)

Used for R2/R4 regime tests and rule validation. For each bar `i` (need EMA warmup + ATR):

- Regime: `up = c[i] > ema20[i] > ema50[i]`; `down = c[i] < ema20[i] < ema50[i]`. EMA computed over the full close series.
- Long trigger e.g. RSI2 < 10 on the 4 closes ending at `i`; short trigger e.g. RSI14 in [30, 45] with `down` regime.
- Entry = close at `i`; TP = entry ± 2×ATR14 (bar `i`); SL = entry ∓ 1×ATR14; forward window 48h = 12×4h bars.
- First-touch: walk `j` from `i+1` to `min(i+13, len)`, first bar crossing TP → win, SL → loss; none → open.
- Report trig / wins / losses / opens, hit_rate = wins/(wins+losses), PF = wins/losses. Report opens explicitly; do not fold them into losses.

## Indicator precompute (critical)

Compute RSI and ATR over the whole series once, then index per bar:

```python
atr_arr = atr_series(klines, 14)   # list aligned to bar index, None until bar 14
at = atr_arr[i]
```

Never pass a short slice to an ATR14 helper — it returns None on <14 bars and silently skips every trigger.

## Pitfalls

- Use how open (float(kl[i][4])) for RSI/EMA; ATR uses high/low/close.
- `kl[i][6]` is close time (ms); advance pagination from it.
- Bounds: `range(21, len(kl)-13)` — needs 20 EMA warmup + 14 ATR, and 12 forward bars.
- A `rsi(...)` helper taking `n+1` closes is fine; ensure it uses Wilder smoothing for RSI2 to match TradingView.
