# Making a delivered number reproducible, and turning it into evidence

Two separate questions after a claim survives the control battery:

1. Can someone else get the same number? (reproducibility)
2. Is the number going to become evidence over time, or stay a backtest? (forward record)

## Pin the inputs, hash both sides

A monitor that reads prices from a live working directory another agent also writes is not reproducible, even
when the arithmetic is right. Observed shape: default panel was a 164-file directory outside the repo, being
mutated by other agents mid-investigation, and a headline number moved ~0.2 pp with no code change and no
mtime evidence.

- Copy the exact input files into the repo (`data/panel/<claim>_<period>/`) with a `manifest.json` carrying
  per-file `sha256`, bytes, source mtime, and the expected outputs.
- Deliver the number from the **pinned** copy and treat the live directory as a dependency to report, not a
  source to trust.
- Emit an input fingerprint in every run: per-file `sha256_16` + bytes, the panel path, and a file count. Then a
  moved number is attributable instead of a mystery.
- The comparison must hash **both** sides (live vs manifest *and* pinned dir vs manifest). A one-sided compare
  reports REPRODUCED on a tampered vintage - it only proves the live side matches a manifest anyone could edit.
- Perturbation probes must change a *return*: multiply one bar (e.g. last close x1.20), not the whole series.
  Scaling a price series by a constant leaves every return identical, so the test looks broken when it is fine.
- Run the monitor three times and compare payload hashes; determinism is one assertion, not five runs narrated.

## Independent implementation: what it does and does not prove

A second implementation (own loader, own period aggregation, own drawdown routine, importing nothing from the
monitor) that lands on the same figures shows the arithmetic is not a coding accident. Say precisely that.
It does **not** validate the specification: both read the same registered rule and the same prices, so a wrong
rule or a bad series is reproduced faithfully by both. A second implementation is not a second dataset - write
that sentence into the artifact rather than letting a reader infer more.

## Forward record: append-only, or it is not evidence

- One JSON object per period in a `.jsonl`, keyed on the period. Never rewrite a recorded period. When today's
  numbers disagree with a stored period, **report the disagreement and leave the record standing** - a record that
  can be improved after the fact is not out-of-sample.
- Store the input hashes on each line so a future period can be tied to the exact files used.
- State that a seeded line covering an already-elapsed period is **not** out-of-sample. Real evidence starts with
  the first period that closes after the log exists, and say when that is.
- Idempotency is part of correctness: rerunning the same period prints `SKIPPED already recorded (matches)`.

## Staleness: check before the append, and check from outside

A log that stops growing looks exactly like a quiet market. Two ordering rules and one layering rule:

1. **Check before append.** A staleness check placed after the append is refreshed by the same run and can
   never fire; order is `verify -> mutate -> record`.
2. **A monthly job cannot detect its own failure to fire.** Put the staleness check in an independent job on a
   different schedule and a different code path (a daily script-mode cron, no LLM turn).
3. **Name the remaining single point of failure.** Both jobs depend on the scheduler being alive; if it dies
   after a host restart, the log silently stops and nothing complains. Write that down as an open gap instead
   of implying coverage.

Tolerate exactly one period of lag (a month is not late until the next one closes); fail loudly (nonzero exit,
surfaced as a cron incident) beyond that, and on a missing/empty log.

## What the human-facing surface must carry

The status line and page are the only thing anyone will read. Each must show: net figures with the cost and
convention named, the falsifier status, the input drift verdict (`live panel: REPRODUCED`), and the forward
record's period count (`forward log 1mo`). A page that cannot say how many out-of-sample periods exist invites
the reader to assume more than there are.

Regenerate such a page only from tool output, and have the renderer refuse to write when any upstream step
exits nonzero - a stale page advertising a green state it never observed is worse than no page.
