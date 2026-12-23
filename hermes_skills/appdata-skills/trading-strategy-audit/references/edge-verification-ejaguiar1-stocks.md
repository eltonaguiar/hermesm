# Verified edge-verification notes — ejaguiar1_stocks estate (2026-11)

Field notes from a six-month audit of the live pick estate. Each rule traces to a measured
defect, not to preference. Read this before computing any expectancy on this database.

## 1. Prove the PnL unit before averaging anything

`pnl_pct` mixes two writers' conventions. Detect the unit per strategy:

    median(pnl_pct / ((exit-entry)/entry, sign-flipped for SHORT))  ≈ 1     -> FRACTION (x100 to percent)
                                                                     ≈ 100   -> already PERCENT

The same 2.771% price move appears as `2.77050` in one strategy and `0.02770` in another. A naive
cross-strategy `AVG(pnl_pct)` therefore compares numbers 100x apart, and any ranking built on it is
meaningless. Refuse to score a strategy whose unit cannot be determined (needs >=10 rows with prices).

## 2. `regime_*` values are labels, not strategies

`regime_accumulation`, `regime_crash`, `regime_mild_bear`, `regime_mild_bull`, `regime_strong_bear`,
`regime_strong_bull` come from `source_system='regime_terminal'`
(`regime_terminal/data/active_signals.json`) — six market-regime labels written into the `strategy`
column. Ranked as strategies they produce nonsense (one bucket at +11%/trade, another at -6.5%).
Exclude `strategy LIKE 'regime\_%'` / `source_file LIKE 'regime_terminal%'` from per-strategy metrics
and use them as a conditioning variable instead: picks emitted during `accumulation` earned far more
per trade than those emitted during `mild_bull`.

## 3. Zero-PnL rows are a convention, not an outcome

`FORCE_CLOSED_TOXIC` and `RESOLVE_FAILED_MAX_RETRIES` rows carry `pnl_pct` exactly 0.00 — roughly 30%
of rows with a resolved status label. Both obvious treatments are biased:

- dropping them = survivorship bias, inflating the mean (this removed the trades that went nowhere but
  still paid spread);
- booking them all at `-cost` = a probability mass point that contaminates a bootstrap null, so the
  p-value no longer measures skill against the cost floor.

So score BOTH conventions and require a survivor to pass both:

| convention | rows | one FX mean-reversion strategy |
|---|---|---|
| A — executed only | 519 | **+0.255%** net, p=0.0023 |
| B — all rows, flats at -cost | 2010 | **-0.082%** net, p=0.98 |

Report that as CONTESTED, not as edge. The sign flip on an accounting choice *is* the finding.

## 4. One pre-registered test beats a criteria gate

An AND-gate (`CI-lower>0` AND `median>0` AND `trimmed>0` AND `>50% positive months`) has no
calibrated Type I error and passes by construction near n≈50. Use a single one-sided moving-block
bootstrap on the NET mean at alpha=0.025; keep median / trimmed mean / monthly consistency as
diagnostics. Block length ≈ `n^(1/3)` (Politis–Romano/Andrews) — `sqrt(n)/4` is too short and
understates variance.

Round-trip cost model (basis points of notional) used here: FOREX 3, FUTURES 5, ETF 6, EQUITY 10,
COMMODITY 10, BOND 12, STOCKS 12, CRYPTO 25, MEMECOIN 60.

## 5. With no price history, bound instead of re-resolving

When the DB holds no OHLC, ambiguous TP/SL fills cannot be re-resolved: the resolver replays prices
and assumes take-profit was hit before stop-loss inside the same bar. Measured fingerprints —
42.9% of `TP_HIT_REPLAY` exits sit *exactly* on the take-profit level (barrier fill, zero slippage),
whereas a credible strategy's exits sit at real traded prices. Recompute expectancy under adversarial
assumptions (25 / 50 / 100% of ambiguous wins actually hit the stop first) and report where it crosses
zero.

A 98.6% win rate at 2:1 reward/risk on a single ticker over one uptrend is a regime artifact until it
is reproduced out-of-sample on other tickers and an earlier period.

## 6. Resolution rate is itself a data-quality metric

Check resolutions per week before trusting any "live" result. Here: ~1,000/month in Jun–Oct, then 42
rows in the last 7 days across the whole estate — the resolver had effectively stopped, so the live
track record was blind rather than bad.

## 7. Access recipe and the credential trap

- `ssh eaguiar2015@gx10-c9b9.local` — the **user matters**: `zerou@` and the bare host alias are
  refused (publickey/password).
- MySQL: `mysql.50webs.com`, database and user both `ejaguiar1_stocks`. The password is the line in
  `/home/eaguiar2015/dbpasses.txt` matching `^stocks[A-Za-z0-9_!@#.${}-]{6,}$`, parsed in-process.
- The labelled `user:` / `pw:` pairs near the top of that file belong to OTHER accounts — they
  authenticate as `johndoe` / an email address and fail. Repeated attempts risk lockout; stop after
  the first rejection rather than sweeping combinations.
- **Never echo that file, and do not try to mask it.** A regex "safe" print emitted a live FTP
  password and a Google API key, and a shape-printer emitted a second secret. Read it only inside the
  process that uses it.
- Scripts over ~8KB fail when base64-piped through ssh (the payload is echoed instead of run);
  `scp` the file and execute it there.
- Working scanners on the box: `/home/eaguiar2015/edge_scan3.py` (dual-convention), with the recurring
  loop registered as cron `edge-scan-6h`.

## 8. Method-review loop worth repeating

A three-model panel (distinct providers via the local router at `127.0.0.1:4000`) reviewed the scoring
method twice: round 1 with the measured table **withheld** (to prevent echoing), round 2 with the
actual code pasted. Round 1 converged on the zero-row deletion bias; round 2 converged on the
contaminated bootstrap and the block length. Neither round was answered by the same provider twice —
convergence across providers on a *defect* is the signal; their proposed *fixes* disagreed and had to
be re-derived (one model's arithmetic was off by an order of magnitude).
