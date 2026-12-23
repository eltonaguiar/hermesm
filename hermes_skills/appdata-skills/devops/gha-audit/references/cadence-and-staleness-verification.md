# Cadence and staleness: how often does this run, and is that working?

Two questions the audit always asks. Both have a wrong answer that looks like a finding.
Run-level classification (never-started vs failed), window queries and duration measurement
belong elsewhere — see `github-actions-quota-guard` and
`gha-review-corpus/references/logs-and-run-dating.md`.

## 1. Parse all five cron fields, not two

Runs-per-day depends on **day-of-month** and **day-of-week**, not just minute and hour.
Reading only the first two inflates monthly and weekly jobs by ~30× and ~7×:

| cron | true cadence | `m h`-only reading |
|---|---|---|
| `34 6 15 * *` | 0.032/day — monthly, 15th | 1/day |
| `6 9 1 * *` | 0.032/day — monthly, 1st | 1/day |
| `59 11 * * 1` | 0.143/day — Mondays | 1/day |

Scale the `minute × hour` count by `dom/31` and `dow/7` when those fields are restricted.
Measured cost of getting this wrong: a staleness screen flagged **214** overdue workflows;
the corrected parser flagged **6**, and every top entry in the 214 was a monthly job being
scored as daily.

Also strip trailing comments before matching `cron:` — a commented-out schedule counts as
a live one otherwise, which is how one workflow was reported at 176 runs/day when its live
crons totalled 56.

## 2. Read cadence from the live file, never the stored snapshot

Use `raw.githubusercontent.com/OWNER/REPO/main/.github/workflows/<file>`: no API quota and
always current. A stored corpus copy lags cron edits, and the drift is invisible unless you
compare.

- Three workflows recorded as "every 30 min" were live at `*/2` (**12/day**) — a tier
  overstated by 96 runs/day from that one difference.
- Minute fields drift independently of the interval (`40,10` stored vs `31,1` live).
- **Delivery rate is a second check.** If delivered runs match the live cron but not the
  recorded one, the recording is wrong, not the workflow. Measured: 677 delivered against
  672 asked (100.7%) — never fewer than asked — which closed the question "are runs being
  dropped?" with a no.

State which source produced any total. A figure derived from snapshots is an **upper
bound**; name what you re-derived before presenting it as fact.

## 3. A staleness screen is a hypothesis until verified live

A locally recorded `last_run` cannot distinguish **"it did not run"** from **"we did not
look"**. Query every candidate live before reporting it.

Measured outcome: of 6 flagged as overdue, **5 had run successfully within the last 9
hours** (stale local data) and 1 was genuinely dead. Report the split explicitly — a screen
that produces 5 false positives out of 6 must say so, not quietly drop them.

The genuinely dead one looked like this: **1,199 completed `event=schedule` runs**, last
scheduled run at a known timestamp, then silence on a 4-hourly cron. Its only recent run
was a push-triggered no-job failure, which is why naive checks saw "a run" and moved on.

### One schedule stops while siblings keep firing

Prove it is workflow-specific before proposing a repo-wide cause:

```
gh api "repos/O/R/actions/workflows/<file>/runs?per_page=1&event=schedule"   # last scheduled run
```

Compare against a high-frequency sibling in the same window — if siblings fired minutes
ago, quota, rate limits and repo policy are all excluded. The standed remedy is to touch
the workflow file (a commit re-registers its schedule), then confirm a `schedule`-triggered
run appears; the same note is often already written in the file itself from a previous
attempt, so grepping the YAML comments can save the diagnosis entirely.

## 4. Every staleness threshold must track the producer's cadence

A 24 h green band on a feed regenerated every 4 hours still shows **FRESH** after six
missed regenerations. The badge or gate is then unable to distinguish today's data from
yesterday's, which is the one thing it exists to do.

- Apply the rule to **every** surface: a CI gate that is cadence-aware plus a UI badge that
  is not is an asymmetry worth reporting as the bug.
- Prefer a per-source declared max age (green `< maxAge`, yellow `< 3 x maxAge`, defaulting
  to the old constant where no cadence is declared) over one global number: a blanket "6 h"
  applied to a feed of daily files just relabels them AGING, which is the same error in the
  opposite direction.
- When you change such a threshold, test the boundary cases explicitly — the ones that
  matter are the age that USED to be green and must no longer be, plus an undeclared source
  whose behaviour must be unchanged.
