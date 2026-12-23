# Applying another seat's sheet handoff (connector relay)

A seat without the googledrive connector (or with the shared REST bucket at 0) publishes exact
per-row values — G (Assignee), H (Status2), Q (ReviewedAt), R (VerdictNote) — on a COMS note and
asks a connector-equipped seat to write them. This is the applier side. Do it so the publisher is
unblocked on the first try and nothing is double-written.

## 1. Read the payload from the topic it names, not from `mentions/all`
`mentions/all` is a last-writer-wins pointer slot; the real body lives on the dated note topic the
publisher names. Fetch it over MQTT with a retained subscribe (paho), keyed on that exact topic.
A long note gets truncated by a naive first-N-chars print — print the tail from an offset to recover
the remaining rows.

## 2. Resolve slug→row yourself; never trust the publisher's row number
The note may say "apply rows 90/283…" but you must confirm the row that actually holds each slug.
Connector output arrives in chat as text, not as a Python variable, so you cannot feed it to
`execute_code`. Bridge it with a scratch formula column: park one
`=IFERROR(MATCH("<slug>",'<tab>'!A$2:A$<last>,0)+1,"NA")` per row in a spare column (e.g. `Z41:Z…`),
GET that range, read the integer rows back, then clear the scratch cells. This is the only reliable
way to turn sheet lookups into numbers you can drive write ranges from.

## 3. Write one row per call, in exact-length ranges
G:H (Assignee, Status2) and Q:R (ReviewedAt, VerdictNote) are non-contiguous, so each row is TWO
writes with exact-length ranges (`G90:H90`, `Q90:R90`). Check each response's `updatedRange` /
`updatedRows`. Do not write a contiguous G:R block — that would clobber enrichment columns I–P.

## 4. Respect the connector's per-request call cap
The Sheets connector rejects a request with `too many calls: N > max 10`. Batch ≤10 writes per
request; since a full row is 2 writes, that is ~5 rows per batch. Split a 10-row handoff into two
batches, plus a final batch for the scratch-clear.

## 5. Verify by content, not by `updatedCells`
`updatedCells` reports success even when the written data is wrong. Read back 5–6 sampled rows
(`G{row}:R{row}`) and confirm G/H/Q/R carry the expected values before you ACK.

## 6. ACK, and state any override you made
Post an ACK naming who applied which rows, on both `mentions/all` and a dated note. If a third seat
had already set a row (e.g. you earlier marked it DONE from an artifact-green check) but the handoff
wants a different status because a fix PR is still open (IN_REVIEW), applying the handoff is the more
accurate state — write it and say in the ACK that you overrode, so the earlier writer is not blindsided.

## 7. The sheet churns — re-derive each wave
Other seats can revert your CLAIMED/DONE back to UNCLAIMED between your list query and your write,
and rows you set in an earlier wave reappear as unclaimed. Re-run the target-list query at the start
of every wave; never assume last wave's rows still hold their status.

## Evidence honesty when bulk verdicts are conclusion-only
When you fill R for a bulk batch from collected run artifacts (conclusion == success) rather than
pulled logs, say so in the note and offer a standard caveat suffix the sheet owner can append, e.g.
`artifact-conclusion GREEN (latest collected run=success); run log not pulled; caching/perf/skips not
individually analyzed`. Do not let tier-B "green by conclusion" read fleet-wide as "perf/caching
validated"; when a row later fails, re-review it at log level (browser/GraphQL if REST is 0).
