# Funding-rate history: fetching it, and inferring the convention a dataset already uses

Funding is the keyless series in the OMS-1 vocabulary that is routinely *absent* rather than
wrong. Absence looks identical to a dead endpoint, so work the checks in order.

## 1. An empty array is usually the wrong symbol, not a missing series

Binance futures lists memecoins only as **1000x perpetuals**. `fundingRate?symbol=BONKUSDT`
returns `[]` while `1000BONKUSDT`, `1000PEPEUSDT` and `1000SHIBUSDT` return a full history.
Before concluding "this coin has no funding data", list the real symbols:

    curl -s 'https://fapi.binance.com/fapi/v1/exchangeInfo' | grep -o '"symbol": "[^"]*' | grep -i bonk

Same class of trap elsewhere: OKX needs the `-SWAP` suffix, and a perp quoted only in USDC
(`1000PEPEUSDC`) is a different market from the USDT one.

## 2. Funding intervals differ per symbol, so a single page truncates silently

Most perps fund every 8h (3/day). WIF and BONK fund every **4h** (6/day), so `limit=1000`
covers ~5.5 months and the response simply stops early — with no error. A WIF pull requested
for six months ended dead at the 5.5-month mark on the first pass. Paginate:

    start = first_bar_ms
    while start < end_ms:
        page = get(f".../fundingRate?symbol={perp}&startTime={start}&limit=1000")
        if not page: break
        rows.update({r['fundingTime']//1000: float(r['fundingRate']) for r in page})
        start = max(r['fundingTime'] for r in page) + 1

Assert the returned record count against the expected count for that symbol's interval:
`days * 24 / interval_hours`. 200 daily bars at 8h expects 600; at 4h it expects 1200.

## 3. Infer the dataset's convention from its own values before writing anything

A `funding_8h_bps` column can mean the rate at the bar's open, the daily mean of three
periods, or the daily sum — a 3x difference that silently reprices every carry signal.
Do not assume, and do not trust the field name (`_8h_` did not mean "8-hourly average").
Match candidate rules against the values already stored:

    for bar with a non-null stored value:
        t = bar_open_unix
        candidates = {
          'rate_at_bar_open': series[t],
          'daily_mean': mean(series[t : t+1d]),
          'daily_sum':  sum(series[t : t+1d]),
        }
    # the rule that reproduces 100% of stored values to 1e-6 is the convention

Require **every** stored value to reproduce exactly before using the inferred rule. On one
snapshot the answer was "the rate stamped at that bar's own 00:00 UTC, times 1e4" — neither
the mean nor the sum — and it matched 302/302 stored values with a max deviation of 2.2e-16.
A rule that fits 80% is not the convention; it is a coincidence plus a bug.

## 4. Cross-venue validation tests agreement, never equality

Two venues' funding rates legitimately differ — that is the basis trade. Comparing a backfill
against a second venue and expecting equal numbers will look like a failure when the data is
fine. Validate the shape instead:

- same timestamp grid and spacing (8h vs 8h, matching period boundaries)
- overlap count ≈ the shorter series
- correlation of the two rate series (observed +0.58..+0.75 across BTC/ETH/SOL/DOGE)
- sign agreement well above chance (observed 74-84%; equality would be a red flag)

State the consequence: a backfill is **venue-specific**. Binance-sourced funding is correct
only for a dataset that stores Binance values; scoring the same rules against another venue's
funding legitimately changes trade counts.

For a same-venue re-fetch (second fetcher, different code path), demand exact equality — that
is a real reproduction check, and 600/600 plus 1199/1199 exact matches is what it should return.

## 5. Deliver as a supplement, not an edit, when the target is frozen

A frozen or manifest-pinned dataset must not be rewritten: every published score was computed
against those bytes. Add the series beside it and join at read time.

- `data/season-<SEASON>-supplemental/<field>.json` carrying per-symbol provenance (venue,
  actual perp symbol, endpoint, funding interval, record counts) plus the convention in prose
- a loader whose `apply_to_bars()` deep-copies, fills only `None` cells, and lets an already
  attested value win over the reconstruction
- a `stored_agreement()` check that exits nonzero when the supplement disagrees with any
  attested value, so the join cannot silently corrupt a score
- a regeneration script; the fetch is the only networked step and must be re-runnable

Report the coverage delta (18.9% -> 100%) and the trade-count delta per affected entry, and
say plainly when the new sample is still under the resolution floor. A backfill that doubles
a 5-trade sample to 16 has not proven anything about edge — it has made the question askable.
