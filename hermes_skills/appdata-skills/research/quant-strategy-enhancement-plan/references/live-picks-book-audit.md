# Auditing a live picks / open-positions book

Use when a repo publishes a tracker of CURRENTLY-OPEN positions (`live_picks_tracker.json` or similar) and
you must say whether the book is sound. This is a different question from whether the strategy is good,
and the second one is usually unanswerable — answer the first one properly instead of implying the second.

## 1. Verify the marks before judging anything

Re-pull every mark from an independent quote source and compare against the tracker's own field. A few
cents of difference on a three-digit price is agreement; a systematic offset means one side used a
different bar or a stale close.

If the marks agree, SAY SO explicitly and move on. Mispricing is the least likely defect, and proving the
marks sound is what earns the right to criticise how the book is governed.

## 2. Count real positions, not rows

- **Rows with a null entry price are not positions.** Currency-base rows, index levels and summary rows get
  swept into position arrays. Each one dilutes the mean toward zero and inflates the count.
- **Duplicate instruments are one bet, not several.** Count exposure per INSTRUMENT. Three rows of the same
  broad index ETF at three different entries is one ~25% position, not a diversified book of twelve.
- Report "N rows, M real positions, K distinct instruments" so the reader can see the collapse.

## 3. Check whether the book's own rule ever fires

If rows carry a stop and a target, compute the distance to each and report breaches. A breach that is
recorded but produces no action means the rule is decoration, and the published P&L describes positions
the rule says should already be closed.

- Publish **pre-exit and post-exit books side by side.** The blended number hides that the worst positions
  are exactly the ones the rule says to close: the realised loss on the exits is usually LARGER than the
  book average while the survivors average a smaller loss.
- **A touch is not a stop-out.** If a breach sits inside the instrument's print noise (cents on a
  three-digit price) the rule needs a confirmed close, or it liquidates on a rounding artefact. Report the
  margin to the stop to one decimal and flag anything within 1.0 as AT_RISK rather than BREACHED.

## 4. Benchmark every P&L against a rate, never against zero

A bare "+0.4% since entry" is not a result. Quote the book against the dated risk-free rate the repo
already uses as its hurdle and state the gap in percentage points. A book that is flat is LOSING to cash,
and no reader can see that from a P&L column alone.

## 5. Ask whether the picks were generated or chosen

Hand-picked names inside a tracker are opinions wearing a system's clothes. If a documented rule exists in
the same repo, run it over the same universe and compare its ranking to the held names:

- consistent, and the rule is not significant → the picks look right for the wrong reason. Freeze the
  rule's output as a pre-registered test rather than keeping the hand-picked set.
- inconsistent → the tracker is not implementing the rule it claims to implement.

## 5b. Preserve the bracket's own ATR, and keep exposure separable

**Re-marking a position must not rewrite the field the bracket is defined against.** When a row stores a
stop and target built as `entry - 2*atr` / `entry + 3*atr`, the `atr` field is the ATR **at entry**, not
today's. Writing today's ATR into it breaks the identity every downstream checker asserts (stop must equal
`entry - 2*atr14`), and the failure surfaces as a burst of bracket-integrity FAILs rather than as anything
that looks like your edit. Derive the entry ATR from the bracket itself — `atr14 = (entry - stop) / 2` —
which is exact and self-consistent, and if you want current volatility as context, put it in a separately
named field that no invariant reads. Same rule for any derived column: do not overwrite an input of a
checkable identity to carry new information.

**Re-normalising checkers can rewrite your output.** Some repo checkers re-emit the tracker as a side
effect. After running them, re-read the file: a re-mark can come back with mixed `mark_date` values or a
freshly added field, and a summary block that agreed before the run may not agree after. Verify the
post-checker bytes, not the bytes you wrote.

**A field you hand-add to a generator-owned block is deleted by the next run — patch the generator.** If a
tool rebuilds `summary` from a `derive_summary()`-style function, writing your new key into the JSON is a
half-life-of-one-regeneration fix: it survives your edit, then vanishes on the next regeneration and the
published page silently loses the disclosure you thought you shipped. Put the computation in the generator
(helper + call inside the summary function) so it is DERIVED on every run, then **run the generator twice
and confirm the field is identical both times** — one run proves it emits, two runs prove it persists. Re-run
the other checkers afterwards, because a generator edit can break an invariant elsewhere in the same file.
When the derived value comes out `null`, check the input's SHAPE before the arithmetic: a hurdle that lives on
the outer document as `{"pct": 4.235, ...}` is not a number, and an `is_num()` guard silently nulls it instead
of raising.

**Separate market beta from the strategy book before reporting a mean.** A tracker can be dominated by
index exposure without saying so: count the legs whose symbol is a broad index ETF and report their share.
Two signals make it concrete — a single instrument carried by several different strategies (one ETF serving
as equity beta, bond proxy and control simultaneously), and a "strategy" whose entire universe is broad
index ETFs, which is beta by construction rather than an edge.

- Recompute the mean with and without those legs and report both, plus the delta.
- Expect exclusion to improve the mean without rescuing the book: removing a large beta block can close a
  third of a shortfall against the cash hurdle and leave the remainder. Say that plainly rather than
  presenting the improvement as a fix.
- Check what concentration does after exclusion. If every surviving leg belongs to one strategy, the
  concentration MOVED rather than disappeared, and the ex-beta mean is not a diversified result.
- Recommend reporting beta as a separate exposure line, justified by legibility — a beta-heavy average
  credits market direction to skill and lets a market decline read as strategy failure — not by the number
  the exclusion happens to produce.
- **Judge a de-duplication by the WEIGHT it corrects, not by how far it moves the mean.** Consolidating
  duplicate legs usually leaves the average almost untouched precisely because the duplicates sit near the
  book's own mean: collapsing three legs of one index into a single line took the book from 11 to 9 lines and
  moved the mean by 0.033 pp, while that instrument's apparent share fell from 27.3% to 11.1%. A reviewer who
  asks "did de-duplication change the P&L?" will hear "no" and conclude it was pointless; the correction is
  to concentration, which is what governs every risk statement made about the book. Report both the mean delta
  and the share change, and keep the merged legs' strategies attached so attribution is not destroyed by the
  consolidation.

**Then verify the SURVIVORS exist as strategies — an exclusion filter cannot tell tested from untested.**
Removing legs by symbol only separates index from non-index; it says nothing about whether what remains has a
record. Measured on one book: after excluding the index block, 100% of the remainder belonged to a single
strategy with ZERO rows in a 105,026-trade canonical ledger and ZERO in the 37.8 MB raw ledger — it was a
same-day screen with three open marks, no exit prices and no recorded entry timestamps. The ex-beta figure was
mark-to-market on an idea, not a track record, and the correct label was UNVERIFIED rather than "a smaller
losing book". Before quoting any surviving subset: grep the canonical ledger for each surviving strategy id,
count closed round trips, and confirm entry timestamps exist. If a survivor has no ledger rows, say so and
refuse to quote its P&L as a result — and note that neither PROVE nor KILL is available in that state, because
killing it would assert a negative nobody measured.

## Output shape

One row per defect: id, severity, finding, evidence (the numbers that show it), impact, fix.

Reserve HIGH severity for defects that change what the published number MEANS — a row that is not a
position, an instrument concentration the row count conceals, a rule that never fires, or a P&L quoted
against nothing. Cosmetic inconsistencies and missing labels are not high severity, and inflating them
dilutes the case that the real defects are real.
