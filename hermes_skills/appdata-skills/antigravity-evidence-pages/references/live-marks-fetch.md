# Freshening live-pick marks from Yahoo Finance

Live picks keep a mark that goes stale while the tracker waits for a refresh. Fetch current closes
with urllib against the public chart endpoint — no API key, no install:

    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?interval=1d&range=5d"
    # headers={"User-Agent": "Mozilla/5.0"}, ssl.create_default_context(), timeout=15
    # result[0]["meta"]["regularMarketPrice"] = live price
    # result[0]["timestamp"][-1] = recency (Unix s); dates fresh only if last close is current

Then recompute P&L per open pick: `(fresh - entry) / entry` for longs (invert for shorts).

Pitfalls:
- Always send a browser-ish User-Agent; the endpoint 403s bare urllib requests.
- Use `query1.finance.yahoo.com` (primary); `query2` is a fallback mirror — swap if 403 persists.
- Prefer `range=5d` for a short recency lookback; the close series also lets you sanity-check the
  latest bar against `regularMarketPrice`.
- Mark every figure with its fetch timestamp — a weekend/holiday fetch returns Friday's close, and
  quoting it as "now" is a stale-mark repeat.
- Record results to a JSON in the review scratch dir so the aggregation and COMS note are read from
  disk, not from memory.
