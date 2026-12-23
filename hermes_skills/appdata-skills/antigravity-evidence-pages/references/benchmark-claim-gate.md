# Benchmark-claim gate (`tools/claim_benchmark_gate.py`)

Fail-closed scan that refuses to let a JSON artifact assert a return without benchmark context anywhere in the file.

## Run it

```
python tools/claim_benchmark_gate.py --json-artifacts docs
```

Exit 0 = every return object has a benchmark sibling; exit 1 = FAIL with a per-file count and first offenders. The final line `FAIL: N JSON artifact(s) assert returns with no benchmark sibling` is the count to track.

## How it decides (read the regexes before "fixing")

- `RETURN_KEYS = ^(mean_net_pct|mean_pct|net_cagr|cagr|ann_return|annualised_return|annualized_return|excess_pp|excess_sharpe|edge_pct|edge)$` — an object asserting a return must carry a sibling key matching `BENCH_KEYS`.
- `BENCH_KEYS = (buyhold|buy_and_hold|benchmark|oos|out_of_sample|excess_pp|excess_sharpe|vs_spy|spy_cagr|b_and_h|bh_)` — substring match, case-insensitive.
- The check is ANCESTOR-AWARE: a return object passes if it, a parent, or a sibling object of either already carries a benchmark key. So adding one key high in the tree clears every descendant offender.

## The fix that clears an artifact

Add an explicit `no_benchmark_reason` key (the name contains `benchmark`, so the regex matches) with an honest one-line reason for why this artifact does not claim a benchmarked return — e.g. `"price-identity verification — no return-vs-benchmark claim"` or `"non-overlap t audit — statistical screening, not a return claim"`. Put it at the top level when the whole file is one audit; a file whose returns genuinely are benchmarked should carry a real `benchmark`/`oos` key instead.

- NEVER invent a benchmark value just to go green. The field is a disclosure, not a fabricatable comparison; a fake `benchmark: null` is no better than nothing.
- After the edit, re-run the gate and require the FAIL count to drop by exactly the number of files you touched. Then `git status` to confirm only those files changed — the shared repo moves under you and a peer may have edited other offenders in the same minute.
- The gate scans directories; a file you do not own (another seat's lane) will show up in your run. Fix only your lane, and leave `fte_actions_audit`-style artifacts to their owner.

## Why this gate exists

The site publishes hundreds of strategy rows; a mean return with no benchmark is unreadable (is +1%/trade good? against what?). The gate is the mechanical enforcer of the "benchmark every long-only rule against buy-and-hold of its own instrument" rule — run it before any page-build claim, not after.
