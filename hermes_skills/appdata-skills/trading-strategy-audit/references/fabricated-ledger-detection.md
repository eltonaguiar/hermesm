# Fabricated-ledger detection & live-market validation

Use when auditing a strategy hub / backtest repo whose claims come from embedded
trade ledgers (evidence.trades[]). The goal is to separate real ledgers from
manufactured ones before trusting any headline stat.

Companion: `references/ledger-forensics.md` covers the statistical half — row census,
duplicate signatures, timestamp provenance, day-block bootstrap, why a per-trade return
series must never be compounded, and how to grade an outside reviewer's claims.

## Mechanical fabrication signature: cross-symbol identical trades

A real ledger cannot produce IDENTICAL (entry_px, exit_px, entry_ts, exit_ts,
side, cost_bps_rt, gross_pct, net_pct, tier, exit_reason) tuples across
different symbols. Stamping one price series onto many symbols is the classic
fake. Detection:

```python
from collections import Counter
def sig(t): return tuple(sorted((k, v) for k, v in t.items() if k != "symbol"))
by = Counter(key(t) for t in trades)
for s, syms in by.items():
    if len(syms) > 1:  # identical trade on >1 symbol -> manufactured
        print(syms)
```

- Flag the row, do NOT delete/edit silently — surface it and let the owner fix
  the source submission.
- An ELIMINATED/RETIRED row with a fabricated ledger does not pollute live
  candidates, so report it as a warning, not a deploy-blocking error. A
  fabricated ledger on a live CANDIDATE/FORWARD row is critical and must gate.

## Tier-vocabulary anomalies

Expected tier values in a real ledger: BACKTEST, LIVE_PAPER, PAPER_FORWARD.
Odd values (e.g. "pivot", "loss", or null) indicate a mapping/formatting bug
in the submission generator, not real trade provenance — count the distribution
and report the unexpected values.

## Declared n vs embedded ledger

- declared n > 0 but trades[] empty: a disclosed data gap (trend as NOT
  TRACKABLE on the page), not proof of fabrication. Report, but don't block.
- declared n != len(trades) with a non-empty ledger: an inconsistent record —
  critical, should not be deployed unexamined.
- Recompute n / mean_net_pct / PF from the embedded trades and compare to the
  declared headline; divergences > tolerance are audit findings.

## Pre-launch dates (strong signal)

Trades dated before an instrument existed = fabricated. Known launches:
SOL-USD 2020-03, ETH-USD 2015-08, BTC-USD 2011-06, DOGE-USD 2013-12,
XRP-USD 2013-08. Check entry_ts against these.

## Live-market validation (keyless, no API key)

Validate a sample of recent (current-2y) ledger prices against real market
ranges. Works with no credentials:

- Yahoo chart API: `https://query1.finance.yahoo.com/v8/finance/chart/{SYM}?range=5y&interval=1d`
- Binance klines: `https://api.binance.com/api/v3/klines?symbol={SYM}USDT&interval=1d&limit=10`

Rule of thumb: a ledger entry/exit price within +/-30% of the real daily range
for that date is plausible; off by orders of magnitude (e.g. BTC at $90 when
real BTC was $40k) or before the instrument existed is impossible. Also fetch
the current price and record the as-of timestamp for the report.

Symbol mapping: verify every non-composite symbol resolves to a real instrument
(Yahoo or Binance). Composite/pair strings ("GLD+BIL", "NQ=F/ES=F",
"GLD/SLV") are not single instruments — treat them as synthetic and exclude
from single-instrument price validation. Known composite pattern: `A+B`,
`A/B` where A and B are both real symbols.

## Delegating the audit

When you delegate a code-fabrication audit to a subagent, the child must READ
the generator source files on disk. A child that "fetches the hub JSON over
HTTP and re-checks it against itself" validates nothing — a self-consistency
check against the same artifact cannot detect fabrication. Pass the explicit
repo paths and require file:line citations for every claim.
