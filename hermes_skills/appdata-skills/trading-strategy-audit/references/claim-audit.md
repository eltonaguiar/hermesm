# Auditing a claimed result (document, trade report, model plan)

Use when the evidence is prose rather than a repo: a model-written "challenge" document, a trade log pasted into
chat, a plan that claims executed rounds, a vendor case study. The goal is a verdict that names the artefact each
claim was checked against — and a taxonomy that separates incompetence from invention.

Order matters: cheap structural checks first, then prices, then code, then statistics. Most documents die at
step 2 or 4, and you will have spent no model tokens.

## 1. Does the claim exist in time?

- Read the stamp, then the brief. A document dated before the question it answers cannot contain an execution.
- A model name/version can post-date the document's own stamp — that is the tell that a template was reused.
- Check for **completion claims without artefacts**: "Round 1–5 ✅ Complete", "All files ✅", with no committed
  run file, ledger row, or transcript. That is the single most common failure in this genre and it survives
  every price check.

## 2. Do the prices exist?

For every claimed fill, entry, exit or mark, fetch the bar that covers the stated minute from the named venue:

```python
import json, urllib.request, datetime as dt
ts = int(dt.datetime(2024, 6, 15, 19, 0, tzinfo=dt.timezone.utc).timestamp() * 1000)
u = f"https://api.binance.com/api/v3/klines?symbol=BTCUSDT&interval=5m&startTime={ts}&limit=8"
with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "curl"}), timeout=25) as f:
    for b in json.load(f):
        print(b[1], b[2], b[3], b[4])          # open high low close
```

Also pull the daily bar for the range. A claim fails if the fill lies outside `[low, high]` of the bar it says it
executed in. Two rules that catch most fabrications:

- **A take-profit that the day's range never reached did not hit**, whatever the prose says.
- **A position cannot both take profit and stop out.** "TP hit, profit secured" followed by "SL not hit" followed
  by a separate "failure-mode test where the SL hit" is not a sequence — it is three drafts.

A real historical price does **not** validate the trade: check that the *stamp* is plausible too. Documents are
routinely dated months before the brief and quote a genuinely accurate price for that earlier date.

## 3. Are the named tools real, and under what licence?

```bash
gh api repos/<owner>/<repo> --jq '[.license.spdx_id // "none", (.stargazers_count|tostring), .pushed_at, .archived]|@tsv'
gh search repos "<name>" --limit 3 --json fullName,stargazersCount,license
```

- A name with no repository is an **invented tool**; say so and name the nearest real project instead. The same
  invented name tends to recur across documents in one batch (a detailed feature list for a project that does not
  exist is the signature).
- **Licence decides what may ship.** "backtrader, MIT-licensed" is wrong (GPL-3.0); "vectorbt is Apache" is
  unverified (GitHub reports NOASSERTION). Check the SPDX field rather than the project's reputation.
- **Liveness matters as much as existence.** A library whose last push is two years old can be read but should
  not anchor a multi-round build; prefer it as a reference implementation and say why.

## 4. Six static gates — grep the code that produced the number

All six are cheap, need no data, and each has caught a real document in practice.

| # | Gate | What to look for | Failure means |
|---|---|---|---|
| S1 | Causality | signal index < fill index (`sig.shift(1)`, fill at `open[i]` from `close[i-1]`); a fill at `close[i]` from a signal computed on `close[i]` is look-ahead | numbers are fiction |
| S2 | Exit ordering | SL/TP tested against `low`/`high`, not `close`; stop booked when both are touched | optimistic bias |
| S3 | Annualisation | `sqrt(bars_per_year)` derived from the interval; hard-coded `sqrt(252)` on hourly bars is off by `sqrt(24)` | Sharpe meaningless |
| S4 | Trials | every sweep counts and reports variants evaluated, and the winner is judged against the distribution | selection effect |
| S5 | Schedule | cron expressions are UTC and described as UTC | job runs at the wrong time, silently |
| S6 | Landing | `permissions: contents: write` present and the artifact verifiably lands | green run, nothing written |

Two more greps worth adding when the code emits metrics: profit factor computed from **gross** PnL while equity
applies fees (they disagree), and integer position sizing (`int(capital/price)`) on a fractional-asset venue.

## 5. Is the claim arithmetically possible?

Before any statistics, check that the experiment could have produced a trade at all:

- **Indicator warm-up vs session length.** A 30-period SMA needs 30 closed bars. 09:30–16:00 on 15-minute bars is
  26 bars, so the slow average never initialises and the trade log is empty by construction.
- **Stop distance vs the day's range.** A 0.9% stop inside a 5.3% daily range, against a 2.2% target, is roughly
  `0.9/(0.9+2.2) ≈ 71%` to be stopped first on a driftless walk. Report the base rate instead of arguing about
  the signal.
- **Targets inside the observed range.** A take-profit below the day's low requires a fresh extreme; say so.

## 6. When the numbers come from a dashboard

A JS-rendered evidence page usually ships its data as JSON. Grep the HTML for `.json` references and fetch the
ledger directly rather than parsing rendered text:

```python
import re, urllib.request
h = urllib.request.urlopen("https://<host>/<page>/").read().decode("utf-8", "ignore")
print(sorted(set(re.findall(r"[A-Za-z0-9_./-]+\.json", h))))
```

Then quote the JSON's own `generated_at`, and recompute aggregates from rows instead of repeating the site's
headline. Deflated Sharpe, selection alpha and the forward-gate state are usually all in that one file.

## 7. Verdict taxonomy (use these words, not "looks wrong")

| Verdict | Meaning |
|---|---|
| **verified** | every quoted number reproduced from the cited artefact |
| **unverified** | plausible, no artefact reachable — say what would settle it |
| **anachronistic** | real data, wrong period: the execution predates or postdates the brief |
| **false completion** | real data, unrun work marked done ("✅ Complete", rounds checked off) |
| **invented** | prices, trades, or tools that do not exist |
| **impossible** | arithmetically cannot occur (warm-up, fill outside the bar, contradictory exits) |

Keep the original document next to the audit, unchanged, so each quote can be re-checked later; store it under
an `inputs/` path rather than paraphrasing it into the review.

## 8. What to write

One line per claim: `claim | verdict | the artefact that settled it`. Then a short "what to keep" section —
most of these documents contain one genuinely reusable idea (a schema, a fee calculation, a gate list) even when
the result is worthless, and naming it is what makes the audit useful rather than merely destructive. End with
the scoreboard position relative to the other documents in the batch, so a reader knows which one to open first.
