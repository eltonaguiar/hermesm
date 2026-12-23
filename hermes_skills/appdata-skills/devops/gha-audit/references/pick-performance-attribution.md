# Judging whether a financial workflow's output is actually profitable

Use when the question is "is this solid enough that trading it would be profitable" rather than
"does the job run". A workflow can be green at 0% failure for hundreds of runs and still be the
largest source of realised loss — the run conclusion says nothing about the picks.

## Where the numbers are

The performance payload is usually **not committed** (it is generated and FTP'd/Pages-deployed), so
the repo cannot answer this. Fetch the published URL. Typical shape: a top-level `picks` dict with
`active`, `active_raw`, `recent_closed`, and `asset_class_summary`; rows carry `pnl_pct`,
`asset_class`, `source_system`, `strategy`, `symbol`, `direction`, `status`, `shadow`, `paper_trade`,
`after_cost_net_per_trade`, `closed_at`.

Read the `generated_at` stamp first. If it predates the change you are judging, you are reading
yesterday's answer.

## The headline is a window — read its basis fields before quoting it

The payload usually publishes **several numbers for the same ledger**, and the one rendered as the
headline is the most flattering window. Look for a self-describing block (typically
`summary.pnl_headline`) carrying a `primary_basis` string and a `values` dict:

```json
"primary_basis": "rolling-100 compounded equal-weight (bounded)",
"values": {"rolling_100_compounded_ew": -11.25, "raw_additive_sum": -2096.46,
           "full_ledger_compounded_ew": -99.0, "annualized_geomean": -99.9}
```

Its own note said *"last 100 resolved trades, 10 % per-trade cap; the headline"*. So the published
figure is a 100-trade window over a ledger that compounds to **−99 %**.

- **Quote three things together or the number is unfalsifiable**: the basis string, the window
  length, and the full-ledger counterpart. A headline without its window is a selection, not a track
  record.
- **Prove the window is a window by sampling it twice.** The same metric on the same basis read
  **+250.18 %** and **−11.25 %** 18 h 41 m apart, while `full_ledger_compounded_ew` was −99.0 and
  `annualized_geomean` −99.9 in **both** snapshots. Instability under a window and stability under
  the full ledger is the whole finding, and it needs two reads, not inference.
- **Report the excluded share with it.** `total_closed_picks` 17,546 against
  `closed_excluded_from_headline` 7,961 (**45.4 %**, 6,173 of them `integrity_excluded`) means the
  headline describes the surviving half. The arithmetic may be defensible and still be the thing a
  reader needs told.
- **A string in the HTML is not text on the page.** These pages usually *inline* the payload, so
  `rolling-100`, `additive` and `basis` all appear in the served source while the visible page shows
  none of them — the only "rolling" on the rendered page referred to unrelated walk-forward windows.
  Grep the **rendered** text (strip `<script>`/`<style>`, unescape, collapse whitespace) before saying
  a disclosure exists or is missing, and check the field name itself (`full_ledger` appeared 0 times
  in the HTML).
- **The fix is usually template-only — and still not yours to take unilaterally.** All four numbers
  already exist in the payload the page is built from, so rendering them beside the headline is a
  small change; but if the surface is mid-regen or needs a visual check, record the exact field paths
  and hand them over instead of editing a live consumer.

## The split that decides the verdict

1. **Separate live from shadow/paper before computing anything.** Rows flagged `shadow` or
   `paper_trade` never traded; including them reports a system nobody ran. Measured on one payload:
   3,500 closed rows, **2,035 shadow (58%)**, 1,465 live. The all-rows view and the live view can
   differ by an order of magnitude in total PnL.
2. **Group by `source_system` and by `asset_class`** and compute n, win rate, mean per-trade, the
   cumulative sum of `pnl_pct`, and profit factor (`sum(wins)/abs(sum(losses))`). Require n ≥ 20
   before naming a group; below that it is an anecdote.
3. **Attribute the aggregate, don't just report it.** The useful finding is concentration: measured,
   one source was `-437` of `-447` cumulative — **98% of the entire live loss** — while EQUITY was
   `+49` at PF 1.03. A diffuse "the book loses" is unactionable; "one source is the book" names the
   fix.

```python
live = [r for r in rows if not r.get("shadow") and not r.get("paper_trade")]
def stats(rows):
    n = len(rows)
    w = [r["pnl_pct"] for r in rows if r["pnl_pct"] > 0]
    l = [r["pnl_pct"] for r in rows if r["pnl_pct"] <= 0]
    return dict(n=n, wr=100 * len(w) / n, mean=sum(r["pnl_pct"] for r in rows) / n,
                total=sum(r["pnl_pct"] for r in rows),
                pf=(sum(w) / abs(sum(l))) if l and sum(l) else float("inf"))
```

## Three caveats that bound what the numbers can support

- **Check whether the cost-adjusted field is populated before calling anything profitable.**
  `after_cost_net_per_trade` exists in the schema and was **null in all 3,500 rows** in one payload.
  Report the gross figure and say it is gross — a field named "after cost" that is empty makes the
  displayed performance structurally flattering, and nothing in the run log will mention it.
- **A cumulative sum of `pnl_pct` is not a portfolio return.** It is the right statistic for "does
  this source find edge" and the wrong one for "what would the account have done": it sizes nothing
  and compounds nothing. Say which question you are answering.
- **Rows with `pnl_pct` exactly 0.00 are placeholders.** They count as closed (inflating n) and as
  losses under a `> 0` win rule (depressing WR). One source had 29 of them at exactly `+0.00`.

## Cross-check the claim the workflow makes about itself

A workflow's header comment often states the performance it was re-enabled for, e.g. *"RE-ENABLED:
System F has 52.5% WR, +41% PnL wrongly killed in a blanket disable. This is a SYNC job only
(fetches from an external repo), not a scanner."* Measure it: over 198 live closed picks the same
source returned **28.3% WR, −2.21%/trade, PF 0.46, 71.7% stopped out**.

Two rules fall out:

- **A re-enable justification is a snapshot with no expiry.** Quote its number, the window you
  measured, and the gap; suggest that a re-enable carry the sample size and measurement date.
- **A `source_system` label may not be generated in this repo at all.** An hourly sync job that
  downloads another repo's `docs/*.json` and relabels it is a supply-chain path: upstream controls
  what is displayed and traded here within the hour, and the local workflow is green because it only
  proved it fetched something.

## Read the exit and direction mix — it explains the win rate

Win rate alone hides the mechanism. `exit_reason` counts (`SL_HIT` 142 / `TP_HIT` 56) agreed exactly
with a 28.3% WR, so the number was not a classification artifact. And **198/198 LONG** across
blue-chip crypto only, with a per-day series that is bimodal — whole days at 0% WR, whole days at
100% — is one batch of same-direction brackets resolving on a single market move, not selection
skill. Say that, because it predicts the behaviour will continue.

## What to recommend, and what not to do

- Prefer **mechanisms that already exist**: if the repo shadows a large share of one class, and has a
  per-class forward-WR floor that applies "once `forward_trades >= 20`", extending that floor to the
  class in question needs no new machinery. Name it.
- Shadowing at ingestion (one predicate on `source_system`) preserves the data for evaluation without
  letting it into the live book.
- **Do not flip product flags or edit a gate because the numbers are bad.** Shadowing a source, or
  demoting verdicts, changes what the product shows; the measurement is the case for the change, not
  the authority to make it. Publish the numbers with the recommended lever and leave the switch to the
  owner — then the next pass can verify the decision instead of arguing about it.

## The verdict-language trap

`GREEN_VERIFIED` says the job runs, writes, and masks nothing. It does **not** say the output is
worth producing. When a green emitter is the dominant loss source, the honest sentence is: *the rubric
has no way to see this, and that is the rubric's blind spot, not a corpus error.* Do not downgrade
its verdict to express dissatisfaction — the run really is green; the finding is a separate class
(output quality, not run quality).
