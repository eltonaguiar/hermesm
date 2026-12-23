# Forward record

An append-only log of periods observed after a claim is registered. Its whole value is that it cannot be edited
retroactively: every other artifact in an audit subtracts evidence, this one adds it.

## Shape

One JSON object per line (`docs/<area>/forward_log.jsonl`), keyed on the period:

| field | why |
|---|---|
| `period` (`as_of`) | the key; one line per period, never two |
| `observed_utc` | when the line was written, so a late entry is visible |
| `holdings` | what the rule actually held, not what it should have |
| `falsifier_status` | the registered verdict at that moment |
| net and gross figures, plus cost bps | later readers need the same convention the claim is stated in |
| `inputs_sha` (short hashes per input file) | ties the period to the exact prices used |
| `note` | one line saying what the reader should compare |

## Append rules

- **Idempotent by period.** Re-running for a period already present appends nothing and says so
  (`SKIPPED already recorded for <period> (matches)`).
- **Never rewrite a stored period.** If today's computation disagrees with the stored line, print the disagreement and
  leave the line alone. Reporting the difference is the feature; silently correcting the record destroys it.
- **Seed honestly.** The first line almost always covers an already-elapsed period. Say in the artifact and on the
  page that it is a snapshot, not out-of-sample evidence, and that the clock starts with the next period to close.
- **Append from the scheduled job, after the status artifact and page render**, so the log and the published claim
  cannot drift apart. Do not publish a page in a mode that skips the guards and still writes the log.

## Staleness is the failure mode

Nobody notices a log that stopped growing: three missing periods look identical to three uneventful ones.

- `--check` compares the newest recorded period to the current calendar period and exits non-zero once the gap
  exceeds one period, naming both periods.
- The scheduled wrapper turns a stale log into a loud non-zero exit rather than a normal line.
- `--show` prints the periods, holdings and falsifier status so a human can read the record without opening JSON.

## What to report about it

Period count, the newest period, and how many periods are genuinely out-of-sample (recorded after the log existed).
"Twelve lines, twelve of them out-of-sample" is a different sentence from "twelve lines, all backfilled", and only
the first is evidence.

## Trade-level registration for one candidate

A period log answers "did the book change?". A single surviving candidate needs a different contract: a required number
of non-overlapping forward trades, and falsifiers that already exist before the first trade arrives.

- **File the registration before the measuring tool exists**, and say so in it: thresholds written after the first run
  are a description of the result, not a test of it. Hash the registration file and have the evaluator refuse to run
  against a modified copy.
- **Fix the split in the registration and never re-split.** Median entry date, greedy non-overlap inside each half, one
  declared cost floor, `t >= 2.0` and `n >= 30` in BOTH halves. When a later sensitivity check kills the candidate,
  that is a finding to disclose, not a licence to move the boundary.
- **Disclose sensitivity without letting it change the verdict**: recompute at 2-4x the cost floor, at a 75% split
  instead of the median, and with the largest contributing symbol removed. Record all three. A candidate that survives
  only the convenient configuration is a candidate that has told you what it is.
- **A candidate that already fails one of its own robustness checks is registered CANDIDATE-only** — gate BLOCKED,
  capital 0 — with that failed check as its forward falsifier. It must re-earn the check on forward data before any
  promotion; accumulating trades does not address it.
- **Every falsifier carries a `how_it_can_be_cleared` block**: sample, statistic, threshold, window count (the whole
  record AND the most recent 20 non-overlapping trades, so one good stretch cannot carry it), minimum n before
  evaluation, and the consequence of failing (withdraw, not block, once n is met). Blocked-forever and argued-past are
  both failures of the same missing text.
- **Make the gate check two-way.** It must refuse to open while a triggered falsifier is uncleared, accept "cleared"
  only with evidence carrying t, n and `reproduced: true`, and reject a clearing plan missing any required field — a
  plan two readers could not compute identically is not a test. Prove all four directions with fixtures; a rule that
  can only close the gate is as wrong as one that can only open it.
- **A registration without a recorder is a wish.** Check at filing time that something actually appends trades to the
  record the evaluator reads; a candidate registered against a log nobody writes waits for a `required_n` that can never
  arrive, and looks identical to a candidate with no signal.
- **The evaluator must refuse below `required_n`.** Exit non-zero with "n of required, no verdict issued" rather than
  printing a t-statistic on 6 trades. And a passing evaluation is `CLEARED_FOR_REVIEW`, never promotion: promotion still
  needs evidence a second implementation reproduced.

## Replicating the split (two implementations, then a third)

An independent implementation is a check on arithmetic and on rule-reading, not on the idea.

- **Reimplement the REGISTERED rule from the rule text, not from memory of your own tool.** Measured failure: an
  "independent" replica silently implemented earliest-finish interval scheduling while the registration said
  entry-order greedy, then reported a disagreement as though the measurement were wrong. Re-read the rule out of the
  registration file before writing the second implementation, and check tie-breaking, rounding and the non-overlap
  definition explicitly.
- **When two implementations disagree, classify before concluding.** Two causes cover almost every case: a different
  definition (rule variant, split boundary convention — identical n with different split dates means the boundary
  falls where no trade sits) and a different cost convention (a 12 bps round trip vs 12 bps per leg is 24 round trip).
  Bracket the cost: if the gap lines up with 2x the floor, the third party was stricter, and the finding is that the
  candidate survives a harsher assumption.
- **Report the agreement at the level that matters.** Identical n and identical pass/fail on every candidate is the
  claim; t values within a few hundredths are detail. And if the sensitivity of a definition can flip a candidate, say
  so next to the verdict rather than in a footnote.
