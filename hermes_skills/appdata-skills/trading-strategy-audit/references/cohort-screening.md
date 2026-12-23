# Screening a strategy cohort for real edge

Use before quoting any average out of a pick ledger (`trading_picks`-style tables, outcome ledgers,
backtest result tables). Every step exists because skipping it produced a "winner" that was an
artefact. Order matters: over-emission first, because it changes every number downstream.

## 0. Reaching a database you cannot connect to

When the DB is only reachable from a runner (no local client, no local creds), use a temporary
workflow — and **read an existing workflow that already connects** rather than guessing secret names.
Copy its `env:` block verbatim (host, user, the `secrets.A || secrets.B` password expression). Guessing
costs runs: `secrets.DB_HOST` and `secrets.DB_USER` were empty while the password JSON existed and
turned out to hold plain strings, not per-database dicts, so three runs died before the repo's own sync
workflow revealed the real host/user/secret expression.

Pattern:
- commit `.github/workflows/_tmp_probe_<scope>.yml` — **unique filename per concurrent agent**
- `gh workflow run`, poll the run, read `gh api repos/<o>/<r>/actions/jobs/<id>/logs`
- **the log echoes your whole heredoc before it runs it**, so a grep for an output phrase matches the
  source line first; anchor on a `^`-anchored output line or slice from a marker only the runtime prints
- read-only queries only, then delete the workflow and verify it is gone

## 1. Over-emission — the test that kills most "winners"

Compute per strategy: `n / COUNT(DISTINCT DATE(created_at))`.

- A ratio well above ~1 means one underlying event is being re-emitted as many picks. Dedupe to **one
  row per (symbol, direction, date)** before computing anything else, and report raw n vs deduped n.
- Calibration: a 5,433-pick cohort emitting ~21 picks per unique day collapsed from +0.103% mean to
  **+0.016% mean, −1.050% median, negative trimmed mean** once deduped — no edge at all. A separate
  source that emitted 38 signals from 6 unique reference dates (6.33x) had its published high-confidence
  result formally falsified for exactly this reason.

## 2. Median and trimmed mean, never the mean alone

A fat right tail fabricates a positive average. One 435-trade cohort showed **+0.158% mean against a
−1.160% median**, and **97.5% of its entire P&L came from 5 trades**; trimming the top 1% left +0.021%.
Report raw mean, median, and trimmed mean dropping the top 1% (add 5% and 10% when diagnosing tail
dependence). A strategy whose median is negative is a lottery-ticket distribution being reported as an
average.

## 3. Split-half out of sample

Sort the deduped rows by date, split at the midpoint, report mean + trimmed mean for each half.
Stability across halves is the cheapest available evidence of not-overfit.

- Credible shape: halves of **+0.846% / +0.831%** on a deduped n=139 — a 1.5 bp spread between
  out-of-sample halves, with a positive median and trimmed mean.
- Suspect shape: **+1.111% / +0.838% with a +0.014% median** — positive both halves but the mean is
  carried by a tail, so size it for the tail, not the average.

## 4. Concentration

Distinct symbols and the single largest symbol's share of rows. One instrument above ~30% of rows is an
instrument result, not a strategy. A top symbol at 6% of 109+ symbols is the healthy shape.

## 5. Costs

State the assumption per asset class and never silently use zero. Equities/ETFs: 8 bps round trip is the
convention in this repo. Futures (commission + tick), FX (spread), and crypto (fee + funding) differ —
quote the number you applied and recompute the mean net of it.

## 6. Data defects that manufacture edge

- **Rows with `NULL created_at` cannot be dated.** Exclude them from split-half and report how many you
  dropped: a 340-row cohort at 66.8% win was contributing to an aggregate while being undateable.
- **Exit-reason mix.** If nearly every row exits `TP_HIT`, the number may measure where the take-profit
  was placed rather than the entry signal. Check the horizon (`closed_at - created_at`) to confirm the
  result is tradeable and not a seconds-long artefact.
- **Blank strategy names** aggregate into one giant "cohort" with no owner. Attribute by `source_system`
  and `category` before drawing any conclusion from it.

## 7. Evidence tiers — discovery is not confirmation

Read the repo's own ledger for counts such as `n_proven`, `n_candidate`, `n_confirmatory_cells` and the
gates behind them (minimum n, FDR q, a deflated-Sharpe threshold). If the ledger reports zero
confirmatory cells, every quoted cell is discovery-tier and must be described that way rather than
promoted to "edge". Say which gate a cohort has failed, not just that it looks weak.

## 8. Auditing an agent's strategy report

Subagent summaries are self-reports; verify each number against the artifact before repeating it.

- A claimed **"Sharpe 9.91 → MEASURED-EDGE"** came from a file that actually read **sharpe 0.051,
  win rate 0.293, profit factor 1.33, n=184**. Recompute, do not relay.
- Watch for **category errors** dressed as verdicts: an overfitting-measurement tool graded as a
  strategy, a ledger *file* graded as "having edge", the same component listed twice under the same
  name. A verdict whose evidence is a file path must be re-read from that path; if the file contradicts
  the claim, discard the verdict whole rather than salvaging the parts that sound reasonable.
- A candidate reported as "tested" may be untested in production: check the forward ledger for the
  strategy name (zero rows = backtest only), and label it as such.
