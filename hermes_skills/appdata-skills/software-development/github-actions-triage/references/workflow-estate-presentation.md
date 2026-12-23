# Presenting a workflow estate to a human (purpose + schedule)

A status table answers "is it green?". The question a human actually asks of a 400-workflow estate is
"what does this thing do, and how often does it run?". Both are derivable from the repo — no prose written
by hand, no guesses.

## Purpose per workflow, per job

Derive, in this order, and record which source produced the sentence so the page can say so:

1. **The file's own header comment** (the contiguous `#` block above `name:`/`on:`). This is the human's "why".
2. **A comment block immediately above the job key** under `jobs:` — these are indented (`    # # Stage 1: SCOUT`),
   so strip the *run* of leading `#` and whitespace, not just one marker; join lines with `. ` when the previous
   line does not end in punctuation, or the result reads as one run-on sentence.
3. **Job `name:` plus what it actually invokes** — `run:` blocks scanned for `*.py`/`*.sh` filenames, then
   substantive step names.
4. Otherwise state the mechanical facts ("3 jobs; triggered by schedule; cron …") and label the sentence derived.

Pitfalls:

- **Boilerplate steps drown the signal.** `Checkout`, `Set up Python`, `Install dependencies`, `Cache`, `Upload artifact`
  and `uses actions/*` labels are not purpose. Filter them or every purpose reads "18 steps: Checkout repository;
  Setup Python".
- **Runner labels are often variables** (`${{ vars.ACTIONS_RUNNER_LABEL }}`). Print "label from repo vars" instead of
  leaking a truncated expression into a table cell.
- **Do not invent prose for a row with no YAML.** Say the YAML was not captured and link the metadata you do hold.
  A fabricated purpose is worse than an honest gap.

## Cron lines: 5-field vs 6-field is the trap

GitHub accepts `sec min hour dom mon dow` **or** `min hour dom mon dow`. Decide by field count before anything else:
parsing `26 */3 * * *` as a 5-field line reads the seconds field as minutes and shifts the whole schedule.

Explain by **simulation, not a phrase table**: expand each field to its allowed values (support `*`, `a-b`, `*/n`,
`a-b/n`, comma lists), walk one reference week, and count matches. That walk yields, in one pass:

- runs per day (or `runs/week` when the rate is below 1/day — `Mon–Fri` daily means 5/week, not 0.7/day);
- the first few occurrences, printed in UTC as the examples;
- a cadence phrase with the offset included: `Every 10 minutes starting at :06`, `Every 3 hours at :26`,
  `Every minute at second 26`, `2 times an hour at :10, :40`.

Rules learned the hard way:

- **Singular/plural and dedupe.** Dedupe example times (a once-a-day schedule printed the same time four times) and
  print `1 run/day`, never `1 runs/day`.
- **Say which clock each number is on.** Cron is UTC; a "latest run" timestamp in the operator's zone is a different
  claim. Label both (`UTC; 8 runs/day`, `2026-… EST`).
- **Precompute server-side into one JSON** (a build script next to the data generator) and have the page fetch it
  separately and lazily. A missing or broken explanation file must never blank the main table.
- **Fail visible, not silent, on an unparsed line.** Emit `unrecognised cron (n fields)` and count them — a build that
  reports `0 unrecognised over N crons` is the evidence the humanizer covers the whole estate.

## UI shape that works

- One twist/chevron per row that expands a detail row keyed by slug; render the detail lazily on first open and keep
  an open-set in state so sorting/filtering does not collapse what the reader opened.
- Detail panel: purpose + source badge, job table (id | what it does | steps · runner), then facts (triggers, cron
  expression + explanation, latest run with a link to the run id, average minutes per run, links to the raw YAML).
- Put the short schedule phrase under the workflow name in the list, so frequency is answerable without expanding.
- Lazy-render must pass the row object itself, not just the explanation entry: a panel filled from the derived JSON
  loses every field that lives in the main table (costs, last run) and silently prints blanks.

## Verify the published page, not the local one

After pushing: wait for the Pages build run to reach `conclusion=success`, then load the live URL in the browser and
assert on the rendered DOM (row count, expanded panel text). A local HTTP server render and a green build run together
still do not prove the deployed bytes — check the live page, then report the run id.
