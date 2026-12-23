---
name: ledger-residual-attribution
description: Use when ledger rows do not reconcile to prices or a copy.
---

# Ledger residual attribution

Diagnostic ladder for "engine rows no fill convention reproduces". Run it in this order; each rung is a
measurement, not an assumption.

## 0. Make the comparison like-for-like before calling it a fill defect
A gap between a bar-derived return and the ledger's `net_pct` is not evidence of a bad fill until the
quantities match. Two scale errors masquerade as exactly that (measured 2026-12-08: a 17.6% pass rate
became 89.5% with no threshold change):

- **Leverage.** `gross_pct` is the price-only return scaled by the row's `lev`; `net_pct = gross_pct -
  cost_bps_rt`. An unlevered bar return compared to `net_pct` is wrong twice. Multiply the bar return by
  `lev` and compare gross-to-gross (recorded costs cancel on both sides). One vol-scaled crypto engine read
  8.8% under its own exact same-bar-close convention this way and 99.5% once leverage was applied.
- **Sample size vs an evidence floor.** A draw can be too small to reach a `matched >= N` floor even when
  coverage is fine: 29% of rows legitimately have no bar after entry+exit, so a 600 draw tops out near 380.
  A larger draw is more evidence, not a looser gate.

Then measure the convention **per engine on rows held out of the scoring sample** (fit on the complement,
score on the sample) and publish both numbers. Selecting the best of N conventions on the same rows you
score is how a per-engine convention table becomes an overfit; the held-out share is the check.

**Compute the ceiling before calling a low score a data defect.** When scoring against `net_pct`, count
the rows whose recorded `cost_bps_rt` already exceeds the tolerance: those rows can never pass even with
a perfect price convention. Measured 2026-12-08: 70 of 314 cost-bearing rows carried cost > 25 bps, so
the gate's basis capped the draw at 307/377 = 81.4% against an 80% threshold — one point of headroom,
which cannot separate a good ledger from a bad one. Also report the per-row best-of-N (in-sample oracle):
if an oracle over the documented conventions reaches ~92%, the residual is a convention-assignment
question, not missing price data; if the oracle itself is far below the threshold, the data really is
defective. The oracle is an upper bound, never the score of record.

`references/ledger-mirror-verification.md` = proving a "mirrored" ledger matches an upstream copy
(multiset diff, silent cost/net rewrites, dropped columns) - use it before accepting a "counts now
agree" claim.

## 1. Split the residual by `exit_reason` first
One `groupby(exit_reason)` on the per-trade reconciliation usually separates the shapes:

- intrabar `exit_px` (stop/target/trail) is never an OHLC level, so no (entry, exit) bar-convention
  sweep can reproduce it, and it looks bimodal (most rows exact, a stop minority far off).
- If every far-off row is a stop/target exit and every non-stop row is exact, the "different bar
  vintage / cache refresh" hypothesis is dead. Prove it by grouping far-off rows by year and symbol:
  no cell may have a higher far-off share than its stop share.

## 1b. A mean-only tolerance failure is an attribution, not noise

A gate that compares the replay's MEAN (and PF) to the hub's and refuses past a tolerance fails on a
**deterministic replay** only when a fill convention differs. Sampling error cannot produce it, so
`sd/sqrt(n)` — however large next to the delta — is never the explanation, and widening the tolerance
hides however many bad fills produced that delta. Attribute first:

1. Join the two trade lists on `(symbol, entry_ts, exit_ts)`. Same dates and count with a differing
   minority of `net_pct` is a fill-convention defect; differing dates or counts is a rule defect.
2. Group the differing rows by `exit_reason`. All-STOP ⇒ compare stop fills only.
3. Diff the replay's fill against the REFERENCE implementation that built the ledger, not against the
   ledger's numbers alone. Measured case: the replay filled a stop at the stop LEVEL while the reference
   (and the ledger built from it) fills a bar that gapped through the stop at `min(stop, open)`. 14 of
   218 trades were overstated by up to 3.27pp, and the mean by exactly 0.0522pp against a 0.05 tolerance
   — the tolerance was right and the fill was wrong.
4. Port the convention, then re-measure per trade, not just the mean: 218/218 identical to 1e-6 and mean
   delta 0.0000, with the tolerance left untouched.
5. Prove the gate still has teeth with a negative control — re-run with a deliberately wrong input (cost
   doubled, stop multiple shifted) and quote the refusal. A fix that removes the red and can no longer
   fail is a disarmed gate, not a fix.

## 2. Fit the stop level, don't just label it
A stop commonly sits at `entry -/+ K * ATR14`, ATR14 = mean true range of the 14 bars BEFORE the
entry bar. Measure K = median implied multiple per engine, then reconstruct
`exit = entry -/+ snap(K, 0.5) * ATR14` by side and score the share of rows landing within 1 bp.

Three rules separate an attribution from a label:

- **Resolve the data panel per ENGINE, not per ledger or per symbol.** Price basis is an engine-level
  property in these repos: one engine's rows reproduce only on the adjusted panel and another's only on
  the raw panel. Scoring every engine against one panel gave 29% reproduction where per-engine panel
  choice gave 100% on the same rows - the pooled figure is a measurement error, not a finding.
- **A snapped K with no reproduction is a label, not an attribution.** Report per-engine
  `(panel, fitted K, share within 1 bp)` and name every engine below ~95% as unresolved, including
  every engine at exactly 0%.
- **Publish the fitted K, not only the half-multiple.** Fitted multiples of 2.19-2.27 and 3.19-3.40
  snapping to 2.5 and 3.0 mean the ATR definitions differ by 10-20%; the snap hides that and makes two
  differently-scaled engines look identical.

Identify the window instead of assuming it: recompute with the entry bar included. If reproduction
collapses (100% to under 7% on some engines), the 14-bars-before window is a measured result. Use the
same window for every ATR variant - a Wilder comparison run on a different window is void.

Residuals then mean a trailing ratchet (implied multiple below K) or a close-evaluated stop (exit
within a few bps of a bar open/close) - name them individually.

## 3. Then test intraday, not a day shift
For engines whose prices sit inside the bar's [low, high] but equal no O/H/L/C:

- check the timestamp time-of-day (2h sessions, 4h grid, session close, 24h hold) - a daily panel
  cannot express the fill;
- test feasibility: the stamped move must fit inside the high/low envelope of the bars the hold spans;
- reject a UTC-vs-exchange day shift by scanning +-4 bars for an OHLC match. A shift would land on
  another bar's open/close; only 00:00Z boundary stamps do, which is the boundary price itself;
- watch the vendor alias trap: a USDT pair resolved to a USD pair is a proxy series, so exact bar
  levels can never match.

## 3b. Composite labels are two-leg rows, not unpriceable symbols
A symbol containing `+`, `/` or `pair` that resolves to no price CSV is a two-leg row: decompose it into
legs and reconstruct `Σ wᵢ·rᵢ` from each leg's own series. Score against `gross_pct`, never `net_pct`.

- **Weights must be signed and explicit.** `side="BOTH"` is not a direction. Re-deriving a pair's
direction from its own rule lifted reproduction from 32.4% (fixed long/short) to 68.4% on the same rows;
the missing direction field, not the fill, was the defect.
- **Fill all legs on the same timestamp.** Staggering leg 2 to the next bar reproduced 18.2% versus 86.8%
for both legs on the same bar: staggering books the one-bar leg divergence as return, so it is a new
position, not a fill convention. Do not offer it as a repair.
- **A single-leg price column with a spread return is a price-identity failure, not a fill defect.** Check
is `entry_px`/`exit_px` against the leg (or the ratio level) on the stamped bar; 0 bps means the column is
exactly one leg and the row is UNEVALUABLE until the synthetic level or null replaces it.
- **Identify the emitter per strategy.** Some composites stamp signal dates and price both legs close→close;
others stamp fill dates and price open→close. One global convention will not fit both; declare
`stamp_semantics` per row.

## 4. Check duplicated engine ids and small samples
`n < 50` engines are usually "unresolved" only because the identification rule needs a sample; they
reproduce 100%. Compare trade tuples across ids: the same (symbol, entry, exit, prices) under two ids
is a double count, and one copy may have dropped `side`.

## 5. A guard says two ledgers disagree
A red "json_equal" / "row_counts" guard card is a claim about a PAST run until you re-measure it.

1. **Recompute the content hashes first.** Hash each guarded file (sha256, first 12 hex) and compare with the
   values recorded in the guard card. A value matching nothing current means the card is stale - re-run the
   guard before diagnosing, and never reconcile against a stale figure.
2. **Read the derived artifact's own metadata.** Canonicalized views embed `source.sha256`, `generated_at` and
   `counts {raw, canonical, undated, duplicates, identity_holds}`. If the source's current hash differs from the
   recorded one, the artifact is stale: the disagreement is drift since generation (e.g. +9 rows), not corruption.
3. **Establish whether equality is even possible.** A canonical view re-derives fills (next-bar-open prices,
   fill-mint fields dropped, undated rows dropped) - so most shared rows differ on prices BY DESIGN and a
   full-JSON equality guard can never pass. The meaningful invariant is identity + counts, and the guard spec,
   not the data, is the defect.
4. **Characterize identity drift before calling it corruption.** Compare `(strategy, symbol, side, entry_ts,
   exit_ts)` multisets with `Counter`; then attribute each unmatched class: placeholder fills (`n/a` for a
   missing symbol), timestamp normalization, exit stamps rewritten after generation. Count each cause - an
   attributed mismatch is a canonicalization transform, an unattributed one is a real divergence.
5. **Verdict shape:** name the source side and the derived side (the metadata's `source.path` proves the
   direction), recommend regenerate + re-spec the guard to identity+counts, and do not regenerate or commit
   the canonical ledger without the owner's approval.

## 5b. Two versions of one ledger (raw vs curated): reconcile, then measure the exclusion's SHAPE

When a raw ledger and a curated one exist side by side (`x` and `x_v2`), neither is authoritative by name.

1. **Join on the identity key and account for every extra row.** Left join the curated onto the raw; check
the shared rows for status/pnl disagreements (should be zero) and attribute each raw-only row to a
documented exclusion class (zero-pnl FLAT, sign-flip purge, direct-linked non-clean pick, fuzzy-linked
non-clean pick). An unexplained residual is a real divergence; a fully explained one is a curated view.
2. **Read the producer and the project's own plan before naming the canonical one.** The script that builds
   the curated ledger encodes the exclusion rules, and a MASTERPLAN/README line usually declares which
   source analytics must read. A first verdict from row counts alone is routinely backwards - correct it
   in the record, not silently.
3. **Quantify the removed set overall**: n, win rate and mean pnl of removed rows vs kept rows. If the
   removed rows are ordinary (similar WR, mean near zero), the curated view is close to the raw one; if
   they are systematically better or worse, every magnitude from the curated ledger carries that bias.
4. **Measure the removed SHARE per entity and per period, not just in total.** A 2% global exclusion can
   be 30% for six strategies and 100% for the oldest month. Per-strategy concentration means magnitudes
differ by up to ~2x between the two ledgers for those rows; per-period concentration means the current
   month (the one decisions are made on) can lose rows that are ABOVE average, so the curated view is
   most misleading exactly where recency matters.
5. **Check whether the ORDER survives, with a rank correlation** over entities above a minimum n
   (Spearman on mean pnl), plus top/bottom-quartile overlap and a count of sign flips. High correlation
   means the exclusion moves magnitudes but not rankings - say that, and name every sign flip.
6. **Quoting rule:** never a bare curated magnitude. Either quote the raw ledger with the justified
   exclusions applied explicitly, or quote the curated figure together with the subset share
   (`WR 39.9% on 90% of rows`). For the current period and any window spanning the heavily excluded
   ends, prefer the raw ledger.

## Pitfalls
- On a giant checkout, both `search_files` and a raw `rg` time out (minutes, even with `--max-filesize 5M`);
  `git grep` reads packed objects and answers in seconds. When locating a symbol or guard id in a huge repo,
  run `git grep` first and only search untracked content afterwards, scoped to one directory.
- Resolve the price panel per ENGINE and state which one you used. A raw-panel engine scored against
  the adjusted panel reproduces 1-6% of its rows and reads as a fill defect; the same rows hit 100% on
  their own panel. One symbol legitimately carries both bases under different engines (21 raw / 21
  adjusted was a per-symbol artefact of which engine dominated each symbol's trade count), so never
  convert a whole ledger on a per-symbol assumption.
- Gap = panel return - stamped return; costs cancel in the gap, so a cost-convention mismatch cannot
  create one - don't chase it there. The one place cost does bite is a comparison against `net_pct`:
  that field already has the round-trip cost deducted, so a bar return compared to it is charged twice.
- Price-panel resolution is a per-checkout property in these repos. Older revisions hardcode
  `dirname(ROOT)/diag/edge/data`, so running the reconciler from a git worktree measures nothing and the
  containment block degrades to 0/0 without failing; run it from a checkout whose sibling `diag/edge`
  exists, or point the panel env vars at the real cache and assert the panel file count before trusting
  any number.
- Relative price equality for "this IS that bar price": 1e-5; a second 5 bps band catches
  close-evaluated stops stamped with rounding.
- Masked index positions are easy to get wrong: build the panel key first (`panel[symbol]`), then the
  date list from that same dict, or you silently compare across panels.
