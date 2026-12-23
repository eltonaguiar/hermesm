# Live-market guess pre-registration and scoring (paper-forward)

Reverse-engineer an open market's top movers into falsifiable guesses, then score them on a
cadence. This is the forward-testing loop for "find something that beats our current best per
asset class" — the guesses are the pre-registration, the cadenced scorer is the gate.

## Procedure

1. **Pull the real mover list.** For crypto (24/7), fetch CoinGecko
   `/coins/markets?vs_currency=usd&order=volume_desc&per_page=100&price_change_percentage=1h,24h`
   then sort locally by the 1h field. Do NOT trust `order=percent_change_1h` — it returns flat
   majors (BTC/ETH first) rather than the actual gainers; sort in your own code.
2. **Write the guesses BEFORE touching any AI.** 5 guesses, each with: symbol, side, thesis,
   entry, TP, SL, horizon. Saving them first keeps the AI round from contaminating the
   pre-registration (echo test: a guess that merely repeats the AI's suggestion is not your
   guess). Save to a JSON tracker with a `cg_id` field per symbol.
3. **Ask the AIs** (see browseros-neo-mcp) for theories, continuation-vs-fade odds, entry
   filters, and TP/SL refinements on the SAME mover list. Rank the guesses by AI-consensus
   AFTER they are frozen, never before.
4. **Score on a cadence.** A no-agent cron (cronjob_manage, `no_agent=true`, `script=...`,
   `deliver=local`) runs a script that re-fetches quotes, appends a check to each guess, and
   flags TP/SL hits. Verify the script once by hand before scheduling it.

## CoinGecko pitfalls (all hit in practice)

- **Match by `id`, never by `symbol`.** The markets payload's `symbol` is the ticker (`INIT`
   for INITIA, `AT` for APRO), which is not the name you have. Build the price map keyed on
   `c["id"]` and look up via the guess's `cg_id`.
- **Symbols collide across tokens.** `DATA` resolves to two different coins (streamr vs Data
   Network); the intuitive id `data-network` does not exist. Resolve with
   `/search?query=<name>`, then VERIFY the returned price matches your snapshot (a 100x price
   gap means you have the wrong token) before trusting it.
- **Rate limit 429 is real and fast** without a key (a handful of calls per minute). Retry
   with backoff (`sleep` 15-45s between attempts) and keep one fetch per script run; do not
   hammer from a loop.
- A quote of ~0.0000 for a token you snapped at ~0.06 is a wrong-id tell, not a crash —
   re-resolve before reporting an SL hit.

## Kill criteria carry over from the gates

Each guess is a hypothesis: score it against its own TP/SL first, then against the random-entry
null (Gate 2) once enough checks accumulate. A guess that hits TP is not "proof" — it is one
observation toward the null test.
