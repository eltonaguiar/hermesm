---
name: market-data-failover
description: Use when a market-data feed dies or needs keyless sources.
version: 1.0.0
author: Hermes Agent
license: MIT
platforms: [windows, macos, linux]
metadata:
  hermes:
    tags: [market-data, failover, keyless, yfinance, binance, quotes]
    category: research
    related_skills: [strategy-cost-survivability, forward-trade-recorder, github-actions-log-access]
---

# Market-data failover

## When to Use

A trading/research pipeline is silently producing nothing, or producing picks with empty fields,
because an upstream feed changed (geo-block, key revoked, endpoint retired, 401 instead of 404).
Also use before promising a data source in a new pipeline: probe it first, then wire it.

## Procedure

1. **Probe before designing.** Fetch the exact endpoint from the host that will run it, print
   `status / latency / first 100 bytes`, and record the result. A vendor page saying "free, no key"
   is a claim; 48 of 66 probed endpoints answering live is evidence. If the job runs on GitHub
   Actions, remember that runner geography differs from yours: Binance answers 200 from a Canadian
   host and 451 from a US runner in the same hour. Probe from the runner (dispatch a throwaway job)
   or state that the risk is unproven.

2. **Build the failover as an adapter, not a fork.** Keep the primary provider's payload shape and
   translate the alternate venues into it, so callers never learn a second schema:
   ticker `{symbol,lastPrice,openPrice,highPrice,lowPrice,volume,quoteVolume,priceChangePercent}`,
   klines `[[openTime,o,h,l,c,vol,closeTime,...]]` oldest-first, funding `[{fundingTime,fundingRate}]`.
   Return `None` when every venue fails. Never raise from a fallback layer.

3. **Order the chain by measured reliability from the runner, and make it inspectable.** Match on the
   requested path, keep an env kill-switch (`VENUE_FALLBACK=0`), and log which venue answered:
   `logger.warning("primary unavailable for %s; served from %s", path, venue)`. A fallback that
   silently succeeds is indistinguishable from the primary working — that ambiguity is what makes the
   next debugging session expensive. List payloads (klines, funding rows) carry no venue field, so
   keep a module-level `LAST_VENUE` and read the label from there.

4. **Make the caller fail loud when nothing arrives.** A loop that returns silently on a failed fetch
   burns the whole job timeout and reports success. Count attempts and successes per cycle; after two
   cycles with zero successes, `raise SystemExit(1)` with the counts. Prove it with a stubbed dead feed
   before shipping.

5. **Apply the failover at the shared helper, then verify every consumer inherits it.** Patching one
   script leaves the other ten on the dead feed. Check which module each caller imports
   (`grep -rn "binance_get\|get_price\|fetch_klines\|fetch_binance_json"`) and patch the lowest common layer.
   Confirm the helper runs the venue chain for **spot klines/ticker as well as futures** — a
   `futures=True`-only fallback leaves `/api/v3/klines` dead while premiumIndex looks handled.

## Pitfalls

- **"Keyless" and "alive" are different claims.** Retired or key-walled endpoints still appear in
  public-apis style lists: DNS-dead hosts raise `getaddrinfo failed`, retired ones 302 to a signup
  page, and several now answer 401/404 to anonymous callers. Probe, then keep only what answered.
  See `references/keyless-endpoints.md` for the verified set and the dead list.
- **A 401 on one symbol class does not mean the endpoint is dead.** Yahoo `quoteSummary` answers
  `Unauthorized` for funds (SPY/IVV/VOO) while returning full fundamentals for ordinary equities in
  the same run. Before declaring a provider retired, test one symbol from each class you consume and
  read the generated artifact: if the picks still carry the field for the classes that matter, the
  defect is wasted requests plus a latent outage, not lost signal. Say so plainly in the review —
  overstating it is a retraction waiting to happen.
- **The noisy call site is rarely the one you patched first.** In yfinance, `Ticker.info`,
  `insider_purchases` and `fast_info` each hit the same failing endpoint, so guarding `.info` leaves
  the request count unchanged. After a patch, re-count the error string in the run log; a flat count
  means the caller is elsewhere. Find it by the symbols in the remaining messages and by grepping every
  accessor (`\.info\b`, `insider_purchases`, `fast_info`, `Ticker\(`) — not by re-reading code you
  already fixed.
- **Cap the fan-out.** Per-symbol calls at 2-4 s each over a few hundred symbols outlive the job. Put
  a module-level time budget and a per-symbol cache in the adapter, and skip classes that cannot have
  the data at all (funds have no fundamentals; crypto/forex/commodity have no insider filings) — that
  skip alone removed 207 wasted requests per run in one pipeline.
- **Batch endpoints beat per-symbol loops.** One multi-symbol quote request covering 40 tickers in
  ~85 ms makes a per-symbol loop indefensible for last-price work; reserve per-symbol calls for
  analyst/fundamental payloads that genuinely differ per name.
- **Ship the fix in this order: guard, breaker, fail-loud, measure.** Guard the call site
   (funds/non-equity), add an N-consecutive-failure breaker so a dead provider is dropped for the rest
   of the run, fail loud when a cycle gets nothing, and only then quote before/after error counts as
   the evidence.
- **On US GitHub-hosted runners, try Coinbase before Bybit.** Bybit often 403s from the same IPs that
   451 Binance; Coinbase Exchange `products/<BASE>-<QUOTE>/candles` still answers. If `USDT` is empty,
   retry `USD` — they are different products, not aliases.
- **Do not treat BUY/SELL (or similar) as tickers** when grepping logs, and do not call Yahoo 404s the
   root cause until you prove the fetcher asked Yahoo. Strategies that store one Binance frame under
   both `BTCUSDT` and `BTC-USD` fail as a single provider outage, not as two symbol maps.
- **Yahoo v8 silently downgrades `range=max&interval=1d` to one bar per month.** The request succeeds with no error, so a monthly series flows into a "daily" backtest: 408 rows spanning 34 years, and every per-month loop with a `len(days_in_month) < 15` guard skips all periods and returns n=0. Use a bounded range (`range=25y&interval=1d`) for daily history, and assert the row count against the calendar span (rows/span_weeks ≈ 5 means daily) plus `assert len(periods) > 0` before reporting any statistic.
- **Yahoo v8 daily can omit today's session even a day later.** Quote the last timestamp in the series, not the calendar end date you requested. A 5-bar "Mon–Fri" week that ends Thursday is a feed lag, not a holiday unless you prove the exchange was closed.
- **A fund with a later inception silently truncates the panel.** One range request across a mixed symbol list returns fewer rows (or nothing) for young tickers, so a requested 15y pull that includes a 2020-launched ETF is really a 6y panel. Intersect the date sets across every symbol and print the common window before computing any statistic, and state the window the artifact actually covers.
- **Yahoo index symbols are keyless yield proxies when a rates feed is unavailable.** `^TNX` (10y) and `^IRX` (13w bill) give a curve slope without any API key, and `^VIX`/`^VIX3M` give the vol term structure. Confirm the quote scale before differencing (a symbol quoted as yield×10 makes every slope positive); print the median and latest value of each series first.
- **Micro-priced coins round to a 0% hold at 6 decimal places.** Rank SHIB/BONK-class names from raw prices (scientific notation), not rounded percents.
- **A 200 with `n=1` or a `-USD` series longer than the token's life is a collision or a stub — drop it.** Same for equity tickers reused after mergers (`GOLD` = Barrick, not bullion). Identity-check before ranking.
- **CoinGecko free tier 429s hard; chain a second source and persist last-known prices.** A per-cycle fetch that depends on one free feed dies the whole monitor when that feed is limited. Chain CryptoCompare `min-api.cryptocompare.com/data/pricemulti` ahead of CoinGecko (it answered for 7 coins in a live run while CoinGecko 429'd — but an earlier probe recorded it as 401/key-required, so re-probe before trusting long-term) and fall through to CoinGecko, then serve last-known prices on total failure instead of failing the cycle. A monitor must degrade to stale, never to dead.
- **OKX instrument ids differ by product: funding history and perp candles need the `-SWAP` suffix (`BTC-USDT-SWAP`), not the spot pair (`BTC-USDT`) — the spot id errors on the funding endpoint. Daily candles paginate oldest-back with `after=<oldest_ts>` at `limit=300` (6 pages ≈ 1,440 days); return rows are newest-first, so reverse before building a chronological panel.
- **An empty funding array usually means the wrong symbol form, not a missing series.** Binance
  futures lists memecoins only as 1000x perpetuals: `fundingRate?symbol=BONKUSDT` returns `[]` while
  `1000BONKUSDT` returns the full history (same for PEPE/SHIB). Grep `exchangeInfo` for the real
  symbol before writing "this coin has no funding data" into a report.
- **Funding interval varies per symbol, so one page truncates silently.** WIF and BONK fund every
  4h (not 8h), so `limit=1000` stops at ~5.5 months with no error. Paginate with
  `startTime=last_funding_time+1` and assert the count against `days * 24 / interval_hours`.
- **Infer a stored funding convention by reproducing the existing values, never by its name.**
  `funding_8h_bps` meant "the rate at that bar's own 00:00 UTC × 1e4", not a daily mean or sum — a 3x
  difference. Require the candidate rule to reproduce **every** stored value to 1e-6 before using it;
  a rule that fits 80% is a coincidence plus a bug.
- **Cross-venue funding comparison tests agreement, not equality.** Venues differ by design (that is
  the basis trade), so expect correlation ~0.6-0.8 and 74-84% sign agreement with identical timestamp
  grids; equal numbers would be the red flag. A same-venue re-fetch is the opposite — demand exact
  equality. Either way, state that a backfill is venue-specific.

See `references/funding-history-backfill.md` for the full funding recipe: symbol forms, pagination,
convention inference, cross-venue validation, and delivering the series as a read-time supplement
to a frozen dataset instead of editing it.
- **A short reply is a failed source, not weak support.** Gemini-flash returned ~74 chars (a fragment) and Kimi returned 5xx in the same round; count only bodies that read as sentences and list sub-100-char replies as failed sources, never as agreement.

- **When the code sandbox has no outbound network, fetch through the web tool and spill to disk.**
  Direct `urllib` calls raise `WinError 10060`, but `web_extract` reaches the endpoints; call it with a
  low `char_limit` (~2000) so each long result is truncated and the complete text is persisted under
  the hermes web cache (`...\hermes\cache\web\<host>-<hash>.md`), then parse that file in code. Inline
  results live only in the conversation and are unusable to code; the saved file is the data handoff.

## Verification

- [ ] Every wired endpoint probed live, with status + latency + sample recorded
- [ ] Fallback returns the primary's payload shape (one test per shape, network stubbed)
- [ ] Fall-through proven per venue (kill venue A -> B answers; kill A+B -> C answers)
- [ ] Dead feed raises SystemExit(1) instead of looping to the timeout cap
- [ ] Defect string counted in the caller's run log before/after; unchanged count treated as a miss
- [ ] Generated artifact still carries the fields the change touched (no clean log with an empty payload)
