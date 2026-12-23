# Payload population invariants

`dashboard_data.json` publishes the same quantity on several surfaces. They disagree, all of them are rendered,
and none of them is labelled with the population it counts. This file is the measured depth behind the
"two counts of the same quantity" rule in SKILL.md; run `scripts/check_payload_invariants.py --payload <file>`
(and `--self-test`) to re-measure on a current payload.

## Measured on one payload (28,950,071 bytes)

| quantity | surface | value |
|---|---|---|
| active picks | `summary.total_active_picks` | **16** |
| active picks | `len(picks.active)` | 16 |
| active picks | `sum(performance.by_asset_class[*].active)` | **218** (CRYPTO 111, EQUITY 73, FOREX 15, ETF 12, BOND 3, COMMODITY 3, SPORTS 1) |
| closed picks | `summary.total_closed_picks` | 15,808 |
| closed picks | `summary.valid_closed_picks` | 8,917 |
| closed picks | `len(picks.recent_closed)` | 3,500 |
| closed picks | `sum(performance.by_asset_class[*].closed)` | 5,511 |

Per class, `by_asset_class.closed` against the number of rows of that class in `recent_closed`:

| class | table | rows | ratio |
|---|---|---|---|
| ETF | 3 | 593 | **197.7x** |
| EQUITY | 10 | 801 | 80.1x |
| BOND | 1 | 36 | 36.0x |
| COMMODITY | 2 | 9 | 4.5x |
| FOREX | 55 | 165 | 3.0x |
| CRYPTO | **5,440** | **1,896** | **0.3x** |

## Why CRYPTO is the deciding row

Five classes have the table counting *fewer* than the ledger, which is what a filtered subset looks like. CRYPTO
counts *more*. So the two fields are not one population filtered two ways: they count different windows or
definitions, nothing here is a subset of anything, and no figure can be derived from another.

The consequence that matters: `recent_closed` is capped (3,500 rows), so a class table computed over a month of
resolved picks and a ledger showing the newest 3,500 rows are answering different questions with the same class
label. A reader comparing FOREX (1.8 % WR) to EQUITY (50 % WR) is comparing 55 rows to 10.

## The wrong conclusion this produced, and the rule that prevents it

`by_asset_class.FOREX` read `closed 55, wins 1, PF 0.05, WR 1.8 %`, which reads as a broken signal path. The rows
said otherwise: 165 FOREX rows, 30.9 % WR, −0.05 % mean, with `SL_HIT 73 / TP_HIT 43 / TIME_EXIT 34` — a weak,
slightly losing FX book. The "broken path" was the population, not the strategy.

Rule: **a derived summary is a claim about an unstated population; the rows are the evidence.** Quote the surface
with every figure (`from by_asset_class, which counts N`), and when a conclusion depends on a class-level number,
recompute it from `picks.recent_closed` before publishing.

## HARD vs SOFT in the checker

- **HARD** (exit 1) — two counts of the *same* thing: `summary.total_active_picks` vs `len(picks.active)`,
  `total_active_raw_picks` vs `len(picks.active_raw)`, `sum(by_asset_class.active)` vs the summary total,
  `len(picks.recent_closed)` greater than `valid_closed_picks`, `wins + losses > closed` in any class.
- **SOFT** (printed, exit 0) — a per-class population difference between the table and the ledger. Deciding which
  population is canonical is a generator change, and a checker that silently picked one would be inventing policy.

Adding a class to the SOFT list without stating why in the report is how a real contradiction becomes background
noise, so keep the count in the write-up.

## What would actually settle it

The payload already carries three different closed totals (15,808 / 8,917 / 3,500) and the class table matches none
of them cleanly. The fix is a producer change, not a checker change: state the population per figure, or compute
`by_asset_class` from the same rows the page lists. Until then the honest reading is "the ledger rows are the
evidence; the class table is a derived view of an unstated subset".

## Do not gate on a live fetch

A per-push workflow cannot host this check: a 29 MB fetch that fails is indistinguishable from a clean payload.
Either run it on a schedule with a tri-state outcome (pass / fail / **unverified — fetch failed**) or have the
producer publish the `summary` + `performance` blocks into the repo where the check reads them for free.
