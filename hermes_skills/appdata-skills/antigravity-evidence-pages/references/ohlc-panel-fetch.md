# Daily OHLC panel fetch (Yahoo chart API) + reproduction proof

Use when building or extending `data/cache/hub_scan/<SYMBOL>_1d.csv` (the forward-clock price panel) for the antigravity repo, or any task that needs a daily price series for a strategy universe.

## Cardinal pitfall: `range=max&interval=1d` returns QUARTERLY bars

The Yahoo chart API silently downsamples long ranges: one request with `interval=1d&range=max` for AAPL
(1984–2026) came back as **170 bars**, one per quarter (~Dec/Mar/Jun/Sep), not ~10,000 daily bars. Any
strategy/backtest built on that panel uses 4 bars/year and is silently wrong.

**Fix: fetch in ~5-year chunks with explicit `period1`/`period2`, then merge and dedupe by date.**
```python
import time, urllib.request, json, ssl, csv
ctx = ssl.create_default_context()
def fetch_chunk(sym, p1, p2):
    url = (f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?interval=1d"
           f"&period1={p1}&period2={p2}&auto_adjust=true&events=div%2Csplit")
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30, context=ctx) as r:
        res = json.loads(r.read().decode())["chart"]["result"][0]
    ts = res.get("timestamp", []); q = res["indicators"]["quote"][0]
    adj = res.get("indicators", {}).get("adjclose", [{}])[0].get("adjclose")
    return [{"date": time.strftime("%Y-%m-%d", time.gmtime(t)),
             "open": q["open"][i], "high": q["high"][i], "low": q["low"][i],
             "close": q["close"][i], "volume": q["volume"][i],
             "adjclose": adj[i] if adj else q["close"][i]} for i, t in enumerate(ts)]

allrows = {}
p2 = int(time.time())
for start_year in range(2026, 1979, -5):          # or from today back to data start
    p1 = int(time.mktime(time.strptime(f"{start_year-5}-01-01", "%Y-%m-%d")))
    for r in fetch_chunk(sym, p1, p2):
        allrows[r["date"]] = r                     # dedupe on date
    p2 = p1
rows = [allrows[d] for d in sorted(allrows)]
```
- Pre-IPO chunks raise HTTP 400 — harmless, skip them (the later chunks still cover the live period).
- Persist as `data/cache/hub_scan/<SYMBOL>_1d.csv` with columns `date,open,high,low,close,volume,adjclose`.
- `auto_adjust=true` gives split/dividend-adjusted prices; use it for backtests.

## Prove reproduction before counting any forward bar

Pick a symbol with rows in `docs/all_trades_canonical.json` (e.g. GLD) and compare the ledger's `entry_px`/
`exit_px` against the panel close on `entry_ts`/`exit_ts`, tolerance ~2%. Report the match rate:
- GLD measured: 1,340/1,414 rows (94.8%) matched both entry and exit within 2%.
- Mismatches concentrate in pre-2010 monthly-rebalance rows and a few split-adjusted edges — cite that when
  reporting, don't just quote the pass percentage.

Write the pipeline+reproduction result to `docs/review_<date>/forward_price_pipeline.json` (symbols, bar
counts, first/last date, reproduction match %, and the exact fetch command used).
