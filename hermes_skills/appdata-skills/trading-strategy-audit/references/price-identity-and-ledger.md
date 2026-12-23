# Trade-level price identity, ledger membership, beta strip

Cheap tests that decide whether a strategy's numbers may be quoted at all. Run them BEFORE any Sharpe, DSR, PBO or capital discussion — a corrupt price column invalidates every downstream statistic no matter how good the t-stat looks.

## 1. Side-aware price identity

The recorded per-trade gross return must be reproducible from the recorded prices, accounting for side:

```
implied_pct = side_sign * (exit_px / entry_px - 1) * 100      # LONG +1, SHORT -1, BOTH = unusable
pass        = abs(implied_pct - gross_pct) <= max(0.05pp, 2% of gross_pct)
```

Report per strategy: `n`, usable fraction (rows with prices and gross), `identity_pass_pct`, mean recorded vs mean implied, and sign agreement. A short-side trade that looks wrong against `exit/entry - 1` is the most common false positive — check side first before calling a book broken.

Interpretation:

- ~100% pass → prices and P&L are internally consistent; the strategy is quotable **on this test only**.
- Single-digit pass → the price column does not describe the P&L (wrong leg of a spread, a damped index return, a copied entry price). Quarantine the strategy; the t-stat is meaningless.
- `side = BOTH` rows cannot be tested with one sign — mark inconclusive rather than pass or fail.

Passing identity is necessary, not sufficient. A large mean return at a huge t-stat still needs a slippage, fees and selection-bias audit before any claim of edge.

## 2. Ledger membership comes first

Before quoting a strategy's statistics, confirm it has rows in the canonical trade ledger at all:

```python
in_ledger = any(r["strategy_id"] == name for r in ledger["trades"])
```

A strategy that is absent has **no trade-level evidence** — call it UNVERIFIABLE, never "weak" or "thin". This bites hardest on the apparent winner: a strategy can survive every filter, be the only survivor of a beta strip, and still have zero rows in the ledger, in which case nothing about it is checkable and the book resting on it rests on nothing.

## 3. Do not condemn a family from one member

A data-quality defect found in one strategy is not evidence about its siblings. Test every member of the family with the same identity check before generalising: measured, one member passed 6.6% while two siblings passed 100% on ~1.7–1.9k trades each. The correct statement names the failing member, not the family.

## 4. Beta strip

When a book's picks are mostly index instruments, separate market return from selection:

```
whole book            mean pnl, excess vs cash hurdle in pp
book minus index set  same metrics on the remainder
removed legs          mean pnl of what was dropped (is it worse than what stayed?)
```

Rules that survived contact:

- Deduplicate repeated symbols by **averaging** a symbol's legs, not by keeping the best leg. Best-leg dedupe flattered the mean by ~1.9 pp in one measured book.
- Report the treated exposure as an explicit line (`market_beta_exposure`) so the headline cannot masquerade as alpha.
- State concentration after dedupe: how much of the book a single strategy can move. If the survivors are all one strategy, concentration moved rather than disappeared.
- A book that is 70%+ one index family is one market bet that has already hit its stops twice, not a portfolio of picks. The defensible paper action is mark-exited and observe, not re-enter or average down.

## 5. Reporting shape

One artifact per check, JSON, with `schema`, `checked_utc`, `source` (file + row counts), per-strategy results, and an explicit `verdict` naming what is quotable and what is not. Reparse the file after writing it and state its byte size — an artifact that cannot be read back is not evidence.
