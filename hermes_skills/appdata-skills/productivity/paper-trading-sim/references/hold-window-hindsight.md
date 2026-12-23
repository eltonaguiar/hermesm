# Hold-window hindsight scans

Use when ranking names by buy-and-hold return and path pain over named calendar windows. Output is a **description of selected paths**, not a pick list.

## Bar convention

- Source: Yahoo v8 daily chart (`interval=1d`, browser UA). Probe `/v8/finance/chart/<sym>` — do not use `/v7/finance/quote` for this (funds 401).
- Entry: first session **open** on or after the window start (fall back to that bar's close if open is missing).
- Exit: last session **close** on or before the window end.
- Always print `buy_date → sell_date` and `n_bars`. If the last equity bar is not the Friday the user asked for, say so; do not silently treat it as Friday EOD.
- Paper: no commissions, no slippage, no shorts unless asked. Do not size.

## What to report (never a single composite as "least risk")

- Terminal return.
- Close-to-close max drawdown from the running peak of closes (starting at entry).
- High-low MDD (peak of highs vs subsequent lows) — this is the intra-bar pain close MDD misses.
- Ann. vol of daily close returns when `n_bars` is large enough.
- `return / |close MDD|` is optional **only when close MDD is strictly negative**. A 0% close MDD makes the ratio infinite and must not win a ranking. Prefer least |MDD| among **positive** returns as the low-pain sleeve.

## Universe honesty

- A hand-picked liquid list is a convenience sample. State that delistings and failed tickers never appear (survivorship).
- Split groups: majors, meme coins, penny/low-price, "cheap" (low dollar price ≠ value), mutual funds. Do not mix a $30 reverse-split name into pennies.
- Drop: HTTP 404, `n_bars==1`, prices that do not change at the feed's precision (quote the raw px), ticker collisions (`MEME-USD` with a history that predates the token; `GOLD` as a miner vs bullion; `X` as a 404).
- Funds: raw close understates total return vs adj close. Name the field.

## Validation that would make it a strategy (this scan is none of these)

- Universe frozen **before** inspecting winners; include dead names.
- Signal time vs next-bar fill; costs; OOS window unused in ranking.
- Dividends/splits explicit; second venue for a sample of winners.

Until those exist, the bottom line is: historical description, not a forecast or a size.
