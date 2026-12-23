# Price basis, dividends, and per-class means

Defects that let a ledger look fine while its class means are wrong. All three were found by
recomputing from the shipped data rather than from any page or note.

## Measure bytes, not decoded text

Comparing a live page to the repo by downloading the body into a Python string and re-encoding it to
UTF-8 changes the byte count (cp1252 decode -> utf-8 encode) and invents staleness. Download to disk
and compare `os.path.getsize`, or take `Content-Length` from a `HEAD`. On a 14-file publish set this
turned three "stale" files into one real mismatch plus two measurement artifacts.

Also distinguish **which path** a deploy writes: the same filename uploaded into `/audit/` leaves an
older copy still served at `/audit_dashboard/`. That reads as a failed upload but is a legacy
duplicate path — check `Last-Modified` per URL, not just the repo side.

## Classify the price basis per symbol before anything else

For each symbol: join `entry_ts` to the same date in the **raw** panel and the **adjusted** panel, then
take the median of `entry_px / panel_close`. A symbol priced on that panel's basis lands at 1.0000.

- equities/ETFs came back 0.996-0.999 against raw while the adjusted ratio sat at 1.03-1.23 -> raw
- bond ETFs came back 0.771-0.857 against raw while adjusted sat at 1.0002-1.0012 -> adjusted
- symbols with no distributions are identical in both panels; their "closest" label is arbitrary

Result was a **21 raw / 21 adjusted split**. Consequence: no single-panel reconciliation can pass, and
switching the gate from one panel to the other moves the pass rate by ~0.1 pp because it fixes half the
symbols and breaks the other half. A blanket "the ledger is raw" claim is wrong as stated — and a
retracted conclusion should be marked superseded in the new artifact, not silently overwritten.

## The dividend-exclusion signature

The discriminating test is **signed deviation by holding-period bucket**, not a per-trade winner count.

    mean(gross_pct - raw_return) vs mean(gross_pct - adjusted_return), bucketed by hold days
    raw-only series:  g - raw ~ 0 (+0.05..+0.24 pp)   g - adj negative and widening with hold

Observed `g-raw` +0.05/+0.14/+0.07/+0.24 and `g-adj` -0.25/-0.18/-0.28/-0.59/-1.48 as hold grows. That
monotone widening is the signature of a series that excludes distributions.

A per-trade "which panel is closer" count came out 3,730 vs 3,627 — a coin flip — because per-trade
noise (0.4-1.5 pp) dwarfs the dividend component (0.1-0.3 pp). Do not use the per-trade winner count as
evidence; use the aggregate sign by holding period.

## What the basis costs each class

Multiply the per-trade dividend component by whether the symbol is actually raw-priced, then average
within the class:

- BOND: measured +0.10 pp/trade -> +0.36 on an adjusted basis (**+259 %**) — about half its trades sit
  on raw prices with long holds
- ETF +13 %, EQUITY +4 %; CRYPTO/MEMECOIN/COMMODITY/PENNY/FOREX/FUTURES/OPTIONS ~0

The class that reads as dead is the one most distorted, and every page publishing class means from a
mixed-basis ledger inherits it. The correction raises returns, so it can re-rank classes but can never
promote a strategy — say that explicitly.

## Class means need their construction

Recomputing `class_performance` from the shipped ledger: five classes matched the published value to
**four decimal places** (anchoring that the block comes from this same ledger and field) while five sat
lower by 0.7-11.1 bps. Sixteen constructions were tested — net/gross, per-trade vs equal-weight per
strategy, all vs quarantined-valid rows, n>=30, status filters, trimmed means, an older ledger vintage —
and none reproduced the divergent five.

Use the exact matches as the anchor and report the rest as **unverified**, not wrong. Rule out mechanisms
explicitly: a second cost application shows up as a constant shortfall/cost ratio (observed 0.12-0.63, so
no); splitting the divergent set by dividend-payer status is suggestive but breaks on classes with no
distributions.

## Reconciliation gates: check the tolerance is reachable

Before rebuilding anything to satisfy "within N bps", measure the noise floor: median |ledger return -
panel return| under the best convention. Observed 0.4-1.5 pp against a 25 bps tolerance means the gate
is arithmetically unreachable for this data, and a basis fix will not change that. Report the floor,
not just the pass rate.
