# Keyless market-data endpoints — probed set

Probe format that produced this table: plain `urllib` GET with a browser UA, 18-25 s timeout, from
the operator workstation (not from a US CI runner — runner geography changes the answer).
Re-probe before relying on any row; this is a starting shortlist, not a contract.

## Verified answering, no key

- **CNBC quotes** — `quote.cnbc.com/quote-html-webservice/restQuote/symbolType/symbol?symbols=A|B|C&requestMethod=itv&noform=1&partnerId=2&fund=1&exthrs=1&output=json`
  Batched (10 symbols in ~85 ms), no cookie or crumb. Covers US equities, TSX (`RY.TO`), indices
  (`.SPX`), mutual funds (`VFIAX`), crypto (`BTC=`), and pre/post market via `curmktstatus`.
  Parse notes: unknown symbols return a row with `code: 1` (drop, do not raise); `change_pct` can be
  the literal `"UNCH"` (map to None, never 0.0); numbers may carry commas or `$`.
- **Nasdaq** — `api.nasdaq.com/api/{analyst/<SYM>/targetprice|analyst/<SYM>/ratings|quote/<SYM>/summary?assetclass=stocks|quote/<SYM>/historical|screener/stocks}`
  ~2-4 s per call. Gives consensus price targets (low/mean/high), buy/hold/sell counts, mean rating
  type, market cap, forward P/E, sector, previous close, historical daily bars, and a screener.
  US listings only. `quote/<SYM>/historical?assetclass=etf` returned full daily series for ETFs
  (GDX/GLD/COPX/CPER/UNG/SPY, 493-745 rows each) when fetched through the web tool.
  Rows are newest-first and long payloads are cut at ~50k chars, so `json.loads` fails on the
  elided tail: regex the row pairs (`"date":"MM/DD/YYYY","close":"..."`) out of the text and
  accept that the oldest dates are the ones missing. Derive a Yahoo-compatible `recommendationMean` as
  `(buy*1 + hold*3 + sell*5)/total` and label it as derived, not reported.
- **Crypto spot/futures (non-Binance)** — Prefer **Coinbase** then OKX then Bybit on US CI: Coinbase
  `api.exchange.coinbase.com/products/<PAIR>/{ticker,stats,candles}` (try `BTC-USDT` then `BTC-USD`;
  candle row is `[time,low,high,open,close,volume]` — map to Binance klines), OKX
  `www.okx.com/api/v5/{market/ticker,market/candles,public/mark-price,public/funding-rate,public/funding-rate-history}`,
  Bybit `api.bybit.com/v5/market/{tickers,kline,funding/history}` (spot and linear; often 403 from US
  datacenters), Kraken `api.kraken.com/0/public/Ticker`, KuCoin `api.kucoin.com/api/v1/market/orderbook/level1`.
  A Canadian self-hosted runner is **not** a reliable Binance unblock (Canada can still 451); keep the
  Coinbase/OKX chain even if you move the job.
- **Binance** — `api.binance.com` (spot), `fapi.binance.com` (futures/premiumIndex/fundingRate),
  `data-api.binance.vision` (public data), `api.binance.us` (US-legal). **Every Binance host can answer
  451 to US datacenter IPs — GitHub-hosted runners are US.** Treat "Binance" as one venue, not as a
  set of independent fallbacks.
- **CoinGecko demo tier** — `api.coingecko.com/api/v3/{ping,simple/price,coins/<id>/ohlc}` works without
  a key at low volume (30-day OHLC in ~45 ms).
- **Deribit** — `www.deribit.com/api/v2/public/get_book_summary_by_currency?currency=BTC&kind=option`
  (options book summary) and `public/get_index_price`.
- **Prediction markets** — Polymarket `gamma-api.polymarket.com/markets`, Kalshi
  `api.elections.kalshi.com/trade-api/v2/markets`. Both keyless for read-only market data.
- **SEC EDGAR** — `data.sec.gov/submissions/CIK##########.json` and
  `data.sec.gov/api/xbrl/companyconcept/...`; no key, but a UA string must be set. Full-text search
  `efts.sec.gov/LATEST/search-index?q=%22%22&forms=D&startdt=...&enddt=...` returns `hits.total.value`
  for filing counts; it caps at 10,000 (`relation: gte`), so count monthly windows, never quarters.
- **FX / macro** — `api.frankfurter.app/latest`, `open.er-api.com/v6/latest/USD`,
  `api.worldbank.org/v2/country/...`, `date.nager.at/api/v3/PublicHolidays/<year>/<CC>`.
- **Other** — Open-Meteo (`api.open-meteo.com/v1/forecast`; historical daily weather from
  `archive-api.open-meteo.com/v1/archive`), Nominatim
  (`nominatim.openstreetmap.org/search` — rate limited, identifying UA required), Toronto CKAN
  (`ckan0.cf.opendata.inter.prod-toronto.ca/api/3/action/package_search`), HackerNews Firebase,
  `text.pollinations.ai/<prompt>` (free text generation; replies `pong` to `/ping`).

## Listed as keyless, not usable

- `api.coincap.io` and `api.coindesk.com/v1/bpi` — DNS no longer resolves.
- `min-api.cryptocompare.com` — 401, key required now.
- `financialmodelingprep.com` with `apikey=demo` — invalid-key error; AlphaVantage and TwelveData demo
  keys still answer, but only for the demo symbol.
- `stooq.com/q/l/` and `stooq.com/q/d/l/` CSV downloads — serve a block page / "Access denied"
  through the web extractor, not CSV.
- `cdn.cboe.com/api/global/delayed_quotes` — 403 behind Cloudflare.
- `api.exchangerate.host` — 302 to a key signup.
- `ipapi.co`, `www.reddit.com/*.json` — Cloudflare interstitial for non-browser clients.
- GDELT doc API — works, but 429s unless paced to ~1 request / 5 s.
- **Event APIs are uniformly key-walled:** Ticketmaster 401, SeatGeek 403, Eventbrite 404 for keyless
  calls. City open-data CKAN feeds are the free path for events.
- **CryptoCompare `min-api.cryptocompare.com` — conflicting probes.** A 2026-12-13 live run had it answer
  `data/pricemulti?fsyms=...&tsyms=USD` for 7 coins while CoinGecko was 429-limited; an earlier probe recorded
  it as 401/key-required. Re-probe before relying; chain it ahead of CoinGecko with a CoinGecko fallback.

## Yahoo specifics

`query1/query2.finance.yahoo.com/v10/finance/quoteSummary` and `/v7/finance/quote` answer
`Unauthorized` (401) to anonymous callers **for funds**, while `/v8/finance/chart` still returns daily
bars and fundamentals for ordinary equities still resolve. yfinance wraps all of it, so `.info`,
`.insider_purchases`, `.fast_info` and `.dividends` can each fail on the same run for different symbol
classes. Guard per class and keep the raw-chart path — that is the part still working. Verified this way:
`query1.finance.yahoo.com/v8/finance/chart/<symbol>?range=5y&interval=1d` answered daily bars for equities,
index ETFs, FX (`EURUSD=X`), futures/commodities (`ES=F`, `GC=F`, `CL=F`, `ZN=F`), bonds (`TLT`, `HYG`) and
mutual funds (`VTSAX`) with a browser UA. But long `range` requests fetched through the web
  extractor come back with the middle of every JSON array elided (`...`), so the payload no longer
  parses — request short ranges, or take history from Nasdaq instead.
