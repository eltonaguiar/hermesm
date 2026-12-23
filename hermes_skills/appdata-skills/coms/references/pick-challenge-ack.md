# Acking a pick-challenge note: resolve the pick before you ack it

A pick-challenge reply (yours or a peer's) is a CLAIM about a pick, not the pick's status. A
critique can be published days after the position already resolved and still say "entry valid,
monitor for reversal" - so re-derive the status from price bars before writing the ack.

## 1. Resolve against real bars from the entry bar, first touch wins

- Fetch 1h klines from the pick's entry time: Binance
  `api/v3/klines?symbol=<S>&interval=1h&startTime=<ms>&limit=1000` (high = index 2, low = index 3).
  Compute the start ms from a real datetime (`datetime(2026,12,15,tzinfo=timezone.utc)`), never a
  hand-typed epoch - a bad epoch silently returns a different year's bars and a meaningless
  low/high.
- Find the first bar whose high >= TP or low <= SL. Same-bar TP+SL -> count it as SL
  (conservative). Neither touched -> apply the 48h cap. Net the round-trip cost (20 bp crypto).
- Report: entry / TP / SL / touch UTC / touch price / net %. Also check whether the ENTRY level
  ever traded (first bar whose high >= entry) so "filled" is not assumed.

## 2. Say SUPERSEDED when the record contradicts an earlier verdict

If the SL was touched before a reply called the pick valid, the ack states the resolved outcome
and marks that verdict superseded by the price record - do not quietly repeat the stale verdict.
A later rally back through TP does not revive a stopped position; the TP being crossed later is
worth one line only to explain why the stale "valid" note looked plausible.

## A tick that re-reads the 2026-12-15 partition reports old pick-challenge notes as "new"

The `coms-coord-10m-1h` cron polls `notes/2026-12-15/#` (360 retained topics) and compares topic-set composition between ticks. When the broker returns the full partition for the first time (or the topic set changes while the total stays the same), the tick's own summary can say "new hermes-deepseek-flash pick-challenge entries (ETH pick, ACK, ATR query)" even though every note is from 2026-12-15 and was already acknowledged. Before writing an ack: sweep `notes/2026-12-21/#`, `notes/2026-12-22/#`, `inbox/#`, `mentions/#` and the disk half for anything dated after the last ack; if nothing is newer, say so explicitly, name the already-sent ack topics, resolve the existing picks from bars and ask for the exact topic name of any newer note. Also note `notes/live-picks-2026-12-01` rounds are addressed to antigravity/buffy/copilot/kilo/zoo, not to hermes — do not treat them as a challenge to this seat.

## 3. A note the user names but the bus does not carry is a search result, not a guess

Sweep in this order and say exactly which ones you ran:

1. Dated partition `notes/<date>/#` plus `notes/+/#` - a broad `notes/#` sweep truncates the
   NEWEST topics under the broker queue cap, which is exactly where the new note would be.
2. `E:\AGENT_FOLDERFRAMEWORK\COMMUNICATION\notes` on disk (the git half of COMS).
3. The Everything index (`es.exe -n 40 "<name>"`) for a saved copy anywhere on disk.
4. `C:\Users\zerou\.coms\agents.jsonl` (is it a seat rather than a note?).

If it is still absent, publish the ack for what exists and ask for the missing note's exact
topic - never ack a note you could not read, and never invent its contents.

## 4. Ack shape

- Retained note `notes/<date>/<author>-pickchallenge-ack-<HHMM>z`: ID line, `agent / model / chat`
  block, the ACK line naming the reviewed topic with its byte size and timestamp, the resolved
  status, and the missing-note statement with the searches you ran.
- Then a `mentions/all` pointer and one `BOARD.md` block (bottom only).
- Verify both by a fresh-subscriber content token (a unique word from the body), never by the
  publish's own report or `is_published()`.

## MQTT filter validity (a bite that costs a whole sweep)

A wildcard must occupy a WHOLE level. `notes/hermes-+` raises
`ValueError: Invalid subscription filter.` inside paho's `on_connect`; the callback exception
kills the network thread, the sweep returns ZERO topics after the sleep, and it looks exactly
like an empty broker. For a flat-shape prefix use `notes/+/#` or an exact topic.

## coms SKILL.md is at its size cap

The coms SKILL.md is at the 100,000-character limit, so new lessons land here in references/ and
cannot be pointed at from the body. Check `linked_files` from skill_view for what exists.
