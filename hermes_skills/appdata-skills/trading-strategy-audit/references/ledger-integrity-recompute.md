# Recomputing a trade ledger: integrity, statistics, gates

Use when a repo publishes a trade ledger (CSV/JSON) and claims performance from it.
The deliverable is not an opinion; it is a script in the repo that recomputes every
headline number, plus a page that shows the defects beside the results.

## 1. Never compound a per-trade ledger

Rows usually carry `net_pct` = return on a notional, not a portfolio return. There is no
position size, no capital, and entries overlap. Compounding it either overflows or
crosses zero. Check for rows below -100%: if any exist, equity crosses zero and the
curve is **undefined**, not merely bad. Publish that sentence instead of a chart.

- Compute mean, median, win rate, profit factor, sd on the trade set — those are valid.
- Do **not** publish CAGR, Sharpe, or max drawdown from compounding unless a NAV column exists.
- A drawdown worse than -100% is proof the schema lacks position sizing, so report it as a
  schema defect, not a risk statistic.

## 2. Integrity checks to run before any statistic

Signature for exact duplicates: `row_id+symbol+entry_utc+exit_utc+side+entry_px+exit_px+net_pct`.
Report BOTH numbers: excess duplicates (rows removed) and rows sharing a signature.
They differ by roughly the group size and quoting the wrong one invites a correction.

Report, with share of ledger:

| Defect | Why it matters | Disposition |
|---|---|---|
| exact duplicates | inflates n and every independence claim | drop |
| return present, `exit_px` empty | return not re-derivable from the row | quarantine |
| return < -100% or > +100% | leverage or bad price in the feed | flag, exclude from headline |
| `stamp_kind=date_only` | cannot prove the signal avoided the same bar's close | flag, bar from promotion |
| `hold_days == 0` | same-bar entry/exit | flag unless exit_reason says time |
| `entry_utc > exit_utc` | construction error | drop |

Write the cleaned ledger to a NEW file (`trade_log_clean.csv`) and never mutate the raw one,
so a reviewer can diff the two.

### The selection bias nobody expects
Quarantining rows that lack an exit price usually **raises** the mean, because unverifiable
rows skew to losers. Compute before/after and state the direction. The cleaned number is the
one that can be re-derived; it is not automatically the truthful one, and the gap is itself a
finding worth publishing. Never present the cleaner figure as "the real result" without that caveat.

## 3. Cost realism repricing

The ledger's own cost column is usually optimistic. Reprice every row as
`gross_pct - realistic_cost_bps/100` and recompute per class:

- 26 bp round trip for equities/ETF/bond/commodity/options
- 40 bp for crypto, memecoin, penny
- 10 bp FX, 8 bp futures (institutional)

The promotion test is **median vs its own hurdle**, not mean vs zero. A class whose median
trade does not clear cost cannot compound no matter how good the mean looks. Quote how many
classes clear, and how far the ledger's recorded cost sits below the realistic assumption.

## 4. Regime and structural break

CUSUM of standardised daily means: raw cumulative sums grow with sample length, so raw values
of 300+ over 6,000 days are not a breach. Compare `peak / sqrt(days)` to the 5-unit control limit.
When a subagent reports raw peaks, normalise before quoting — otherwise every class looks broken.

Report the class nearest the limit and its break date; the class with the best backtest mean is
often the one with the largest regime shift, which is the finding.

## 5. Multiple testing

Deflated Sharpe needs the true trial count, and the registry usually cannot state it (counts
of 120 / 154 / 362 / 658 for the same programme are a finding in themselves). Compute DSR at
the largest plausible N and report how many rows clear 0.95; "3 of 129" is more persuasive
than any adjective. If PBO is not computed anywhere, say so explicitly.

## 6. Evidence page structure that survives review

1. Banner: what the per-trade number is NOT, and that compounding is undefined.
2. KPI row: mean, median, win, PF, bootstrap CI, duplicate count.
3. Integrity table (defects above) with dispositions.
4. Statistics table with the exact formula/route for each figure.
5. Cost repricing table.
6. "What this page does not claim" — three bullets, one of which says the record is too weak
   to decide either way, not that the strategies lose.

Bootstrap: resample **exit-date blocks**, not individual trades, to preserve same-day clustering.

## 7. Pre-registration registry (tamper evidence without a blockchain)

Reduce each rule to a canonical spec (sorted JSON, no whitespace), hash it, and chain:

    chain_hash = sha256(prev_chain_hash + spec_sha256 + id + registered_at)

first prev = 64 zeros; publish `head_hash`. On every rebuild, compare each entry's spec hash to
the previous published file and badge UNCHANGED / NEW / MUTATED. A MUTATED badge is the artifact
that makes "we did not tune it afterwards" checkable.

- Disambiguate duplicate ids with an occurrence suffix (`ID#2`), or the second run reports
  false mutations on rows that share an id.
- Register the full trial space including eliminated variants; registering only active rows
  leaves the deflated Sharpe without a denominator.
- State plainly that the chain proves consistency across publishes, not priority in time.

## 8. Publication gate in CI that does not block the team

Absolute thresholds fail immediately on a repo that already has defects, so gate on a **ratchet**:
record current metrics in `docs/quality_baseline.json`, then fail only when a metric regresses
beyond a tolerance (5%) or when the registry chain/head hash does not verify.

- Hard-fail: registry integrity (recompute every spec hash, chain and head).
- Ratchet: duplicates share, null-price share, date-only share, rows without code_path,
  unparsed falsifiers, DSR pass count, classes clearing cost, registry entry count.
- Re-record the baseline only as a reviewed change (`--update`), never to make a run pass.
- Wire as a step in the Pages build so a row cannot be published as a candidate while the record
  is weaker than the baseline.

## 9. Scorecard gate that answers "are we closer?"

One row per gate with four columns: criterion, status (PASS / FAIL / NOT WIRED), computed
evidence, next action. Include gates for forward pace (a test with zero closed trades gets
NO RATE, not a projection), code_path resolvability, label hygiene, concentration
(top 5% of trades share of P&L), and CI enforcement itself. Refresh the page every build even
when nothing improves: an unchanged dated scorecard is stronger evidence of honesty than a
rising one that cannot be reproduced.
