# Ledger-level headline checks

Run these five before quoting any performance number off a trade ledger. Each is cheap, and each has
produced a materially wrong published headline when skipped.

## 1. Partition the book by each strategy's CURRENT status

A single average blends cohorts with opposite meaning. In one ledger the published +1.011%/trade was
**61.1% trades belonging to strategies the hub itself marked ELIMINATED** (+0.299%/trade, WR 48.6%,
PF 1.21) and only 23.9% in OBSERVE/CANDIDATE (+2.80% / +3.14%). No live subset realised the headline.

Publish three numbers, not one:

| cohort | definition |
|---|---|
| all rows | every closed trade, matches the published aggregate |
| live | excluding ELIMINATED / RETIRED / QUARANTINED |
| live-recent | live cohort bucketed on `exit_ts` over the last 90 days |

They can differ by >2 pp *and by sign* — a live cohort at −1.954%/trade (PF 0.45, t=−3.25, n=192) over
30 days against an all-rows +1.345% (t=+3.34) is the same book described two ways.

Watch for the inversion: when eliminated strategies' recent rows are positive and the live ones are
negative, the aggregate is being carried by the dead cohort. That is the number a reader would never
infer from "+1.01% per trade".

## 2. Report profit concentration beside the mean

Sum net return per strategy and quote the top-8 share plus the largest single contributor **with its
current status**. One ELIMINATED strategy supplying 13.5% of total profit — removing it moves the
headline 1.009% → 0.910% — means the headline is one backtest wearing an average's clothes.

## 3. Include `strategy_id` in the dedupe key

Keying on `symbol + entry + exit + side` reports thousands of "duplicates" that are different
strategies trading the same instrument over the same window: one pass read **14,051 duplicates**, and
adding `strategy_id` reduced it to **79 genuinely identical rows**.

- Always state the key you used.
- Re-run the headline with and without the duplicate rows and show the sensitivity (79 rows moved the
  mean by 0.006 pp — immaterial, but now demonstrated rather than asserted).
- Separate "exact duplicate row" from "near-duplicate trades" (two strategies, same fixed stop, many
  of the same dates is a strategy-design fact, not duplication).

## 4. A per-class mean must name its construction — or be called unreproducible

Recomputing ten class means reproduced five exactly and missed five, always in the same direction
(published lower by 0.007–0.111 pp). Constructions tested and rejected:

1. raw per-trade mean (5/10 matched)
2. exclude rows with an empty `exit_ts` (4/10)
3. exclude rows with null `gross_pct` (0/10)
4. subtract `cost_bps_rt` a second time (0/10)
5. an older ledger vintage (2/10)
6. trimmed mean at 0.5 / 1 / 2 / 5% (1 / 0 / 0 / 0 of 10)

The honest output is **"cannot reproduce; the construction is unpublished"** — never a guessed
estimator fitted until the number lands. Ask for the construction to be published beside the figure,
the same rule already enforced for DSR and PBO.

## 5. Bucket recency on `exit_ts`, disclose the rows without one

Closed-trade ledgers carry rows with an empty exit; dropping them silently changes every recent-window
statistic. Quote the counts explicitly (e.g. 1,752 of 106,781 rows had no `exit_ts`, so the window ran
on 105,029 priced rows) and pair each window's mean with `n`, sd and t so a small-window result cannot
pose as a large one.

## Two supporting habits

- Compute aggregates from the ledger file itself, joined to the strategy→class map. Never quote a page,
  a note or a dashboard: those are outputs of unknown vintage. In one repo the review hub's own count
  was two trades behind the upstream ledger, and pages citing either number were both "correct"
  against their own basis — the defect was that neither stated it.
- Treat `generated_at` as a *generation* stamp, not a freshness proof. A hand edit can change an
  artifact without touching the stamp (see the artifact-stamp probe in `github-actions-triage`).
