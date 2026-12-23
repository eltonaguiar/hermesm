# Fair-comparison protocol for strategy cohorts

Run these in order. Each test kills a specific way a "winner" is fake, and skipping any one of
them is how a +0.3%/trade strategy gets reported for one that is actually flat.

## The eight tests

1. **Raw aggregate** — n, win%, mean, median, and a **trimmed mean dropping the top 1%**. Report
   median next to mean always: a positive mean with a negative median means a handful of outliers
   are carrying the result.
2. **Dedupe to one row per `(symbol, direction, DATE(signal))`** — this is the over-emission test.
   A strategy that emits 20-70 picks per unique day inflates `n` and the mean; report raw n and
   deduped n side by side. A real case: 5,433 picks collapsed to 4,330 and the mean fell from
   +0.329% to +0.016%, with the trimmed mean turning negative. Another: 38 signals from 6 unique
   weekly releases (6.33x) produced a "104 trades, 86.5% win, DSR 1.0" claim that died on dedupe.
3. **Split-half out-of-sample** — sort deduped rows by signal time, split at the midpoint, report
   mean and trimmed mean for each half. Halves within a few basis points of each other is the
   minimum bar for "stable"; halves of -0.569% and +0.378% is a failed strategy with a lucky
   second half.
4. **Concentration** — count distinct symbols and the top symbol's share of rows. **One symbol at
   90-100% is not a strategy**, it is one instrument. Above ~30% deserves a warning.
5. **Costs, class-appropriate** — equities/ETFs 8 bps round trip; futures commission + slippage
   (2-8 bps, state which); FX spread is material and a 2 bps assumption is optimistic; crypto and
   meme coins are their own case. Never leave cost at zero, and report the mean AFTER cost.
6. **Undated rows** — rows with `NULL created_at` cannot enter a time-based test. Exclude them and
   say how many you dropped. A cohort with 340 of 340 rows undated cannot be evaluated at all, no
   matter how good its win rate looks.
7. **Artefact checks** — three that have each produced a false winner:
   - **TP-share**: if nearly every exit is `TP_HIT`, the edge is the take-profit placement, not the
     signal. If most exits are `TIME_EXIT_*`, the signal is doing the work.
   - **Holding period**: a median hold of seconds is not tradeable; a median of ~35 days is.
   - **Impossible win rate**: 99-100% win on a directional strategy means losers are censored, not
     that the strategy never loses.
8. **Factor adjustment** — subtract the same-day class/market mean from each trade to separate beta
   from selection. Measured effect: a crypto cohort at +1.94% raw kept +0.90% excess with the win
   rate *rising* to 63.7% — that residual is the candidate; the rest was the market.

## Verdict vocabulary — use these exact four

| Verdict | Meaning |
|---|---|
| `EDGE` | survives dedupe, both halves positive, positive after cost, no concentration |
| `NO-EDGE` | flat or negative after dedupe/cost |
| `UNINFORMATIVE` | n < 30 after dedupe, or most rows undated |
| `ARTEFACT` | fails a structural check (single symbol, censored losers, TP placement, over-emission) |

`ARTEFACT` matters more than `NO-EDGE`: a strategy that looks spectacular for a structural reason
will keep reappearing in dashboards until the reason is named.

## Where the data lives (this user's book)

The database is **not reachable from the working machine** — there are no local credentials. Query
it through a temporary GitHub Actions workflow in the repo, which is where the secret lives:

```yaml
name: _tmp probe <class>          # name: MUST start at column 0
on:
  workflow_dispatch:
jobs:
  probe:
    runs-on: ubuntu-latest
    timeout-minutes: 15
    steps:
      - name: probe
        env:
          DB_HOST: mysql.50webs.com
          DB_PORT: '3306'
          DB_USER: ejaguiar1_stocks
          DB_PASS: ${{ secrets.MYSQL_PASSWORD || secrets.AUDIT_DB_PASS }}
        run: |
          python3 -m pip install --quiet pymysql
          python3 - <<'PY'
          import os, pymysql
          cn=pymysql.connect(host=os.environ['DB_HOST'], port=int(os.environ.get('DB_PORT') or 3306),
                             user=os.environ['DB_USER'], password=os.environ['DB_PASS'],
                             database='ejaguiar1_stocks', connect_timeout=20)
          PY
```

Getting this wrong costs runs:

- **The host/user are not in secrets.** `DB_HOST`/`DB_USER` secrets come back empty, so the script
  silently defaults to `localhost` and dies with `Connection refused`. Copy the env block from the
  repo's own `mysql-trading-sync.yml` instead of inventing secret names.
- **Commit through the contents API with the payload JSON-stringified**, or the API rejects it with
  `Body should be a JSON object (HTTP 400)`.
- **Expect stale-sha conflicts**: hourly scans commit to the same repo. On `409`, re-fetch the sha,
  confirm the remote still contains your own earlier patch, then retry — never blind-overwrite.
- **Delete the workflow when done and verify it is gone.** Agents and humans both leave `_tmp_*`
  litter that later shows up as red runs in fleet monitoring.
- **Print only aggregates.** Never echo connection strings or passwords.

## Schema notes that save a probe run

`trading_picks` carries: `symbol, direction, strategy, source_system, category, status, pnl_pct,
entry_price, exit_price, created_at, closed_at, exit_reason, intrabar_status, execution_slippage_pct`.
Resolved statuses include `TP_HIT, SL_HIT, TIME_EXIT, LOST, EXPIRED`.

Two schema traps:

- **`strategy` can be empty while `source_system` is populated.** Rows grouped by strategy land in a
  blank bucket that can look like the best cohort in the book; always attribute by `source_system`
  before drawing a conclusion.
- **A large share of rows never resolves**: measured 64.7% null `pnl_pct` in FX, 60.9% in
  commodity, 43% in equity, 36% in crypto, and 100% of prediction-market rows. Report that share
  beside any class-level verdict — the measurable minority is a biased sample, not a random one.
