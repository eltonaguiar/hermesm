# Pre-registration, falsifiers and the promotion gate

How to turn "this strategy might work" into a record that can be judged, and how to keep a survivor from being promoted
by attrition. Use with the split/cost battery in `control-battery.md`; this file is the registration and verdict layer.

## Register before you measure

- Write the thresholds, the split rule, the cost floor and the falsifiers into a JSON registration **before the
  measuring tool exists**, and record a lock file holding its sha256. A threshold chosen after seeing the number is not
  a threshold; the lock is what lets a later reader prove the order.
- State the split explicitly and forbid re-splitting in the same paragraph: "chronological at the median entry date; no
  second split". Otherwise the temptation to try a kinder boundary is unbounded and invisible.
- Both halves must clear the bar. A candidate that clears the full sample and fails its holdout is the ordinary case —
  most of a bootstrap-survivor set dies here on a point-in-time re-run.
- Charge a cost floor to **every** trade regardless of what the ledger recorded: restate `net` at the floor
  (`net - max(0, floor - recorded)/100`) rather than trusting a 0-cost row.

## Falsifiers: dependency as well as significance

Significance over the whole record hides concentration. Add the dependency test at registration time:

- **Symbol-drop**: recompute the statistic after removing the single largest contributing symbol *of that same record*.
  Recompute which symbol from the record you are judging — carrying the holdout's top name forward means the test keeps
  pointing at a name that is no longer the largest.
- **Window rule**: require the full record AND the most recent N trades to clear, so one good stretch cannot carry it.
- **Floor before meaning**: refuse to evaluate below the registered `required_n` (e.g. 40 non-overlapping trades) and say
  so on stdout — a number computed on 3 trades is not a weak answer, it is not an answer.

Measured shape: a candidate cleared 2.26 first-half / 3.19 holdout at 12 bps, then fell to 1.86 when its best name was
removed. That is a candidate, not an edge, and the difference belongs in the record.

## Every falsifier needs clearing terms

"It is blocked" with no exit is the same failure as "it is fine" with no test: one can never be assessed, the other can
never be closed. For each falsifier record the fields a second reader would need to compute the same pass/fail:

| field | answer it must give |
|---|---|
| sample | which trades/rows, and how non-overlap is defined |
| statistic | the exact formula and cost basis |
| threshold | the number |
| windows | one record or several (full record + last N) |
| minimum n before evaluation | below this, no verdict is issued |
| consequence of failing | WITHDRAWN vs stays BLOCKED |

Then make the gate **two-way**, not a permanent veto:

- Refuse promotion while any falsifier is triggered and not cleared.
- Accept "cleared" only with evidence carrying the statistic, the n **and** a reproduction flag — otherwise "cleared" is
  a word.
- Refuse a clearing plan that omits any of the six fields: two readers could not compute the same verdict from it.
- Prove all four directions by planting them: gate open + uncleared → fail; open + cleared-with-evidence → pass;
  open + unreproduced → fail; incomplete plan → fail naming the missing field.

## Definition and convention sensitivity

Two defensible choices move the statistic by more than rounding, so quantify both and say which one the verdict uses:

- **Non-overlap rule.** Entry-ordered greedy (accept when entry ≥ latest accepted exit) versus earliest-finish-first (the
  maximum disjoint set) gave identical numbers on one strategy and changed another's holdout t from 1.00 to 0.22. Use the
  rule the registration names; report the other as a sensitivity, never as a contradiction.
- **Cost convention.** A t gap between implementations (2.26 vs 2.19) was the floor charged per leg rather than round
  trip — i.e. twice the cost. Recompute across a cost ladder to bracket the other number before calling it an error; a
  stricter reading that still passes strengthens the candidate and belongs in the memo.

## The forward record has a subject only if the universe is enumerated

A registered forward test whose rule says "equity universe" without tickers can be satisfied by any universe. Before
any forward observation counts, enumerate: tickers, admission rule, point-in-time rule, survivorship posture. Say plainly
when the in-sample work used a different universe (single names) than the forward test (ETFs) — the forward result then
corroborates the rule family, not the original universe-specific claim.

## Verdict files are generated, never assembled

- Build the verdict from its sources with a builder that stamps each input's hash and a `content_sha256`; `--check`
  compares the whole body so staleness is visible without trusting anyone's memory. Hand-editing it produces
  "differs from its sources" plus a page that no longer cites the verdict's timestamp.
- Put a new finding in the **source** the builder reads (a registration revision), then rebuild — never in the output.
- Generate the human-facing status sentence from the same JSON (`render_*_summary.py`), and let the consistency test assert
  the memo *states* each fact rather than merely not contradicting it.
- Withdrawals are revisions: bump the registration revision, restate `survivors.after_withdrawal` with its count and ids,
  and keep the old ids quoted only as history. A count that silently drops from 5 to 0 with no revision text is
  indistinguishable from a bug.
