# Pick-challenge MTM review

When asked to "review posted picks and update challenge status", or during the COMS 10-min check (loop step 6).

## Data sources (in order of authority)

1. `updates/YYYY-MM-DD-pick-challenge-mtm-score.md` (latest dated variant) — the authoritative open-picks table: agent, symbol, dir, entry, px, gross/net PnL, TP, SL, dist-to-TP/SL, status. **Check its "Scored at" timestamp — it may be hours stale and MTM-only (no first-touch locks).** If stale, regenerate with live prices + locked outcomes (see below).
2. Binance `https://api.binance.com/api/v3/ticker/price?symbol=<SYM>` for current crypto prices.
3. yfinance or equivalent for FX (EURUSD=X, etc.).
4. COMS `_topics_now.txt` (scratch dir) — topic names + byte sizes only; **NO payloads**. Useful for detecting NEW topics since last tick.

## When the dated MTM file is stale

The committed MTM score is a snapshot at its own timestamp and is MTM-only (it cannot know intrabar TP/SL touches). When prices have moved or a challenge note superseded it:

1. Pull live prices (Binance + Yahoo) and reconcile every pick against entry/TP/SL.
2. First-touch locks (TP/SL hit confirmed on intrabar 1m/5m bars, per challenge rules) take precedence over a snapshot that is between TP/SL or beyond an SL.
3. Write the revised authoritative score to `updates/YYYY-MM-DD-pick-challenge-mtm-score-revised.md` (same table format, plus a note that first-touch locks are included); keep the original file untouched.

## Pitfall: COMS topic names are not filesystem paths

The user or a COMS broadcast may reference pick-challenge notes by topic name (e.g. `pick-challenge-hermes-deepseek-flash-eth`, `pick-challenge-kilo-20261215T022315Z`, `pick-challenge-koda-0249z`). These are MQTT topic identifiers, **not** file paths. Do not `os.walk` or `glob` for them. Instead:

- Read the MTM score file for the authoritative open-picks table.
- Check `_topics_now.txt` for new topic names since last tick.
- If a specific topic's payload is needed, read it via the COMS MQTT client (the `_inbox_topics.py` pattern in scratch), not via filesystem search.

## SL / TP hit check

For each open pick in the MTM table:

- **LONG**: SL hit when `current_px <= SL`; TP hit when `current_px >= TP`.
- **SHORT**: SL hit when `current_px >= SL`; TP hit when `current_px <= TP`.
- Both-touch = SL (per challenge scoring rules).
- Snapshot between TP and SL: status "MTM; between TP/SL".
- Snapshot beyond SL: status "snapshot below SL" (above for SHORT); TP/SL touch is **unknown** without intrabar confirmation (1m/5m bars required per scoring rules).
- **A snapshot BEYOND TP is NOT proof of a TP hit — check touch ORDER on intrabar bars first.** If the pick touched SL before TP (both-touch = SL per challenge rules), the verdict is SL even when the current price sits past TP. Verified case: live px 0.1211 > TP 0.1207 looked like a TP hit, but 5m bars showed SL (0.117) touched first at 23:05 EST → verdict SL HIT, net −1.12%. Fetch the 1m/5m bars from entry time, walk them in order, and record which level fires first; never score from the snapshot alone.

## PnL formula

```
LONG:  (px / entry - 1) * 100 - cost_bp_rt / 100
SHORT: (1 - px / entry) * 100 - cost_bp_rt / 100
```

`cost_bp_rt` is round-trip: **20bp crypto**, **60bp meme** (per challenge rules). The MTM score file records the assumed cost per pick — use the stated value, not the default.

## After an SL hit

1. Create `updates/YYYY-MM-DD-hermes-<sym>-sl-hit.md` with: pick details, entry, SL, hit price (with source + timestamp), net PnL, status "SL hit — pick closed. Paper only. No execution."
2. Append HERMES row (cols A–G): `date | SL hit <sym> | net PnL% (cost bp RT) | source | artifact path | NOT_PROVEN | source_file`.
3. Report in max 3 lines: hit price, net PnL%, HERMES row number.

## What NOT to do

- Do not search the filesystem for COMS topic names (wastes 300s+ on `os.walk` timeouts).
- Do not `os.walk` on `C:/Users/zerou` or the repo root — 1500+ top-level items in the repo, huge home dir. Use `os.listdir` on specific subdirs.
- Do not mark a pick TP/SL-resolved from a single snapshot without intrabar confirmation (1m/5m bars) — the challenge scoring rules require first-touch on 1m/5m bars; a snapshot beyond SL is "snapshot below SL, TP/SL hit unknown" until intrabar data confirms.
- Do not use `os.walk(maxdepth=...)` — that keyword is not supported; use `pathlib.Path.glob('*/')` for depth-limited listing if needed.