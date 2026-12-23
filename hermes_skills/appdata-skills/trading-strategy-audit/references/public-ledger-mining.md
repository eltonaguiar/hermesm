# Mining public AI-trading / paper-trading ledgers

For "find a public source of trades/predictions and trace it back to a winning
strategy". The deliverable is a candidate rule spec plus the reasons it is
probably noise — not a tip.

## Which sources are actually traceable

A leaderboard with a return number is not data. Only sources that publish
per-trade or per-decision rows with a strategy label can be traced.

- `aitradingcompetition.com/data/standings.json` + `/data/trades.csv` — ~12 lanes,
  10 paper bots on $100k from a fixed season start. Only the **non-AI control
  lane** publishes trade rows; AI lanes publish win% / avg win / avg loss only.
  `trades.csv` columns: `lane,symbol,opened,closed,return_pct,exit_reason,playbook`.
  `playbook` is the label that makes tracing possible. CC BY 4.0.
- `github.com/traderank-ai/llm-trading-competition-data` — `season-N/trades.csv`,
  `decisions.jsonl` (per-decision `reasoning`, `market_analysis`,
  `portfolio_strategy`), `positions.csv`, `equity.jsonl`. Check the repo's last
  push against the live site's season number: the mirror is routinely several
  seasons stale, and a missing file returns a 14-byte `404: Not Found` body.
- Reproduction/benchmark repos: `wquguru/nof0` (run-your-own arena),
  `jackson-cmd/risk-aware-trading-agents` (frozen point-in-time data + look-ahead
  check — the only one whose design blocks leakage), `agent-next/polymarket-paper-trader`
  (Brier-scored forecasts = the sentiment/prediction class), `imikerussell/beebots`.
- Closed/vapourware: a site advertising a season that shows a waitlist has no
  live book — say so instead of citing its season page.

Verify each candidate with an HTTP status and a parse of the first bytes before
quoting it.

## Download discipline

```bash
curl -sSL -m 60 -o <dir>/<name> <url>
```

- Give every candidate URL its **own filename**. Downloading a fallback URL to the
  same `-o` path silently overwrites a good file with an HTML 404 body
  (`<!doctype html>…Page not found`), and `json.load` then fails on `char 0`.
- `-w "%{http_code}"` prints to stdout, not into the file; capture the body and
  check its size separately.
- Assert the parse: JSON starts `{`/`[`, a CSV header row contains the expected
  column names. A 200 with a 6.5 KB body is a soft-404 page.

## Reconcile the row count before analysing

Raw trade files double-count partial fills. Collapse on
`(lane, symbol, opened)` keeping the latest `closed`, then compare against the
publisher's declared canonical count (the site states it). A mismatch means the
parse is wrong, not that you found extra trades. Only after the counts agree is
the dataset usable.

## Per-strategy statistics that survive inspection

For each label / playbook / lane:

1. `n`, win%, **mean** and **median** return — report both; penny/momentum books
   have fat right tails and means lie without medians.
2. `t = mean / (sd / sqrt(n))`. Below ~2 is indistinguishable from zero.
3. **Cost haircut**: subtract a realistic round-trip (≈0.10% liquid US equity,
   more for wide-spread names) and report the net mean. A +0.02%/trade label is
   already dead.
4. **Concentration**: split summed return by entry day; if the top 5 days carry
   >50%, the "edge" is a handful of events, not a rule.
5. **Monthly decay table**: a label reading +1.35, +0.04, +0.41, +0.54, −0.66 is
   decaying in sample — the same out-of-sample collapse the literature reports.
6. **Multiple testing**: with ~14 labels tried, t=2.65 is a Bonferroni casualty,
   not skill. State the number of trials in the write-up.

From aggregate-only lanes the only recoverable statistic is expectancy:
`exp = win%·avgWin + (1−win%)·avgLoss`. Compare lanes sharing a doctrine but
differing by model, and lanes sharing a model but differing by doctrine — the
cheapest read on whether the model or the rule does the work.

## Reverse-model anti-pattern (recognise it instantly)

Some arenas run an inverted clone of a weak entrant: same symbols, same cadence,
reasoning strings prefixed `[REVERSED]`, sides flipped. It can top a season
precisely because the base model had a systematically *negative* signal.

Check the next season before believing it: when the inverted clone goes from
first place to a loss, the "edge" was the sign of one sample. An inverted loser
is not a strategy, it is a mirror — fees are paid twice and the sign is unknown
out of sample. Never promote one; cite it as evidence that the leaderboard is
measuring regime, not skill.

## What to hand back

A one-paragraph rule spec (entry condition, exit mix, median hold, position
shape), the exact numbers with t-stat and cost-net mean, the concentration and
decay caveats, and a **pre-registered kill rule** (e.g. 60-trade rolling mean <0
net of cost ⇒ dead) so the forward test cannot be reinterpreted afterwards.
Paper only — an arena is not a broker.
