# Measurement resolution: five checks before any ledger number is published

Each check exists because the headline it guards was wrong at least once. Run them in order on any new
ledger or stats artifact; each is cheap and each can change the conclusion.

## 1. Resolution before impossibility

A date-only timestamp cannot distinguish an intraday round trip from a zero-duration trade.

- Histogram the timestamp length across the ledger (`Counter(len(ts))`). Mixed lengths (10 vs 19/20/25)
  mean some rows carry times and some do not.
- Split any "impossible duration" claim into three buckets and report them separately:
  identical timestamps (genuinely zero-duration), same date with distinct times (legitimate intraday),
  and date-only same-day (**ambiguous** — the fill rule can be neither applied nor refuted).
- The defensible statistic is the **date-only share** of the ledger ("the convention is unverifiable in
  principle for N% of the book"), not "N% of trades are impossible".

## 2. Compare against the side the row claims

When auditing whether a recorded side is right, the expected return is `raw` for LONG and `-raw` for
SHORT. Comparing `sign(net_pct)` to `sign(price_move)` directly flags **every SHORT strategy** as
contradictory — a short's positive P&L on a falling price is correct.

- Per row: `expected = raw if side.startswith('L') else -raw`; contradict when
  `sign(net_pct) != sign(expected)`.
- Require n>=20 and flag a strategy only above a stated share (20% is workable).
- A high share means any recomputation that flips returns on `side` is wrong for those rows; use
  price-implied sign for that strategy and say so in the artifact. A strategy whose rows are all stamped
  one side but whose price-implied side is ~44% the other is a labelling bug, not a trading result.

## 3. Naive t vs clustered t

`t = mean/stddev*sqrt(n)` over trades that overlap treats concurrent positions as independent samples
and inflates significance by roughly an order of magnitude (observed 10.4 naive vs 1.36 clustered on the
same 4,400 rows).

- Prefer the repo's published clustered t; if you compute your own, label it "naive (assumes independent
  trades)" beside the number.
- Overlap share and mean concurrency are the diagnostics: at 70-98% overlap the naive t is evidence of
  nothing.

## 4. Calibrate a gate before trusting its rejects

A multiple-testing gate that reports zero survivors is indistinguishable from one that cannot pass
anything. Simulate before publishing the rejection.

- Generate a known edge (true annual Sharpe 0.5 at 25 trades/yr = per-trade 0.1), run it through the
  gate at several n, and record the pass rate. Pass rate 0 with a null pass rate of 0 means the gate has
  no power: a wall, not a filter.
- Publish the power curve next to the survivor count, and derive the affordable trial count from it (at
  n=300 and 80% power at DSR 0.95, an annual Sharpe of 1.0 supports only ~2 pre-registered trials, so a
  hub running hundreds of strategies cannot prove anything regardless of skill).
- Freeze thresholds prospectively in a timestamped file (DSR level, trial count N, non-overlap floor,
  regime rule) **before** inspecting survivors, else the threshold is tuned to the answer.
- Disqualified or withdrawn trials still count toward N; dropping them is how a correction leaks.

## 5. Coverage denominator

Every "reconciles" or "verified" claim needs the base it was measured on.

- Count how many strategies actually have a price series; normalise the obvious aliases first
  (`=X`/`=F` → `_X`/`_F`, `BTCUSDT` → `BTC-USD`). Strategies with no series are **unverified**, not
  passed.
- Cheap aliases are not guesses: an exact mapping (a coin, a pair) belongs in an explicit table in the
  code; anything looser converts a real data gap into a false verification.
- Check the ledger's own accounting identity: raw rows = scored rows + quarantined rows, with the
  quarantine retaining every removed row. A gate that reads the report's own counts proves nothing;
  recompute from the raw file and compare.
- State the split in the artifact — measured on X of Y strategies, Z unverifiable — so a later reader
  cannot quote the percentage without the base.

## Reporting rule

When a check changes a number already published, republish on the same topic with the old value, the new
value, and the mechanism that differed. A silent edit leaves peers quoting the dead number.
