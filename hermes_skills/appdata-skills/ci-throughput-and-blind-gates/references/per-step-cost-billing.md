# Billing one long step from its own timestamps

For a gate whose problem is a cancelled share, use `references/cancellation-and-run-storms.md`. This file covers
the other shape: **one step eats the wall clock**, where "the pipeline is expensive" is true but useless.

## The log is the ledger

Runner log lines start with an ISO timestamp, so a step can be billed section by section with no extra API calls:

1. Keep lines matching `^(<ISO ts>)\s+(.*)$`.
2. Mark the section boundaries the program prints itself (`--- SOURCE ---`, `##[group]...`, `=== STAGE ===`).
3. A section's cost is its boundary timestamp to the line before the next boundary; the last section runs to the
   final line. Sort descending.

**Truncate fractional seconds before parsing** — `s.split(".")[0]`. Runner timestamps carry 7 fractional digits
(`2026-12-09T07:55:40.0172653Z`) and `strptime(...%f)` rejects them outright.

Emit a decision table, not a paragraph:

| section | min | rows produced |
|---|---|---|
| CoinGlass | 9.68 | 5 |
| Hyperliquid | 6.45 | **0** |
| OKX | 1.18 | 53 |

State a multiplier only when the cadence is known (`x24 runs/day` -> `~155 min/day`), and bill sections against
the step's measured span, not its timeout cap.

## Two traps that invert the conclusion

- **A stale output file is not a starved source.** A source that runs and returns 0 rows writes nothing, so its
  JSON's last-commit age (`/commits?path=<file>&per_page=1`) looks exactly like a dead one. Confirm with the
  source's own log line (`X: 0 picks`) before calling it starved; commit age is a second signal, never the first.
- **A sequential chain under a step timeout starves its tail.** With N sources in one process and a cap on the
  step, one slow early source truncates everything after it, so late sources look dead for reasons unrelated to
  their own health. **Position in the chain separates dead from starved**: an early source that has produced
  nothing for months was reached and failed; a late one may never be reached at all — and a section header absent
  from the log entirely is the proof it was never reached.

## What to do with the result

Sort the zeros by cost and classify each by *why* it is zero: missing secret, unreachable host, retired endpoint,
or simply no qualifying rows. The structural ones (a secret CI cannot have, a host that blocks runners) are
removable without touching the pipeline's value; "no qualifying rows" needs a product decision, not a retry.
Report per-source minutes and rows, and say explicitly when output still reaches its consumer — a pipeline that
produces real data while burning half its time is an optimisation, not a removal candidate.
