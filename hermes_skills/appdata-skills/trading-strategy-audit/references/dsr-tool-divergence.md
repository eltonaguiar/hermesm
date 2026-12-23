# DSR tool divergence and status provenance

Failure modes measured in the antigravity_review / fte trading hub. Each is a rule, not a story.

## Run the gate that sets status, never the file that describes it

The repo ships two DSR implementations that disagree on the same row at the same N:
`tools/gate_dsr_pbo.py` derives V[SRn] per-row from that row's own skew/kurt/sr and reads
`docs/all_trades_canonical.json`; `tools/build_dsr_sensitivity.py` uses a cross-sectional sd across
strategies and writes `docs/dsr_sensitivity.json`. For one row they reported per-trade SR 0.4048 vs
0.6778, giving DSR 0.4468 vs 0.9815 at N=110 - opposite verdicts. Recomputing from the canonical
ledger matched the sensitivity tool, NOT the gate, yet the gate is what assigns status.

Quoting a survivor from `dsr_sensitivity.json` is a false positive. Always run
`python tools/gate_dsr_pbo.py --trials=<N>` and publish the command line plus its raw output.

## Use `--trials=N`, not `--trials N`

The gate's parser originally accepted only the `=` form. The space form hit argparse, exited 2, and
the run fell through to the default N from the dedupe file - so several "different N" runs were the
same run repeated with the report file overwritten each time. Use `--trials=N` and confirm the header
line echoes the N you asked for.

## Verify a status change against its mechanism field, not the narration

A note claimed "N demotions from the DSR gate". The shipped hub contradicted it: no row carried a
`dsr` value at all, no `status_source` string mentioned DSR, 0 of 18 CANDIDATEs cleared DSR 0.95, the
gate's single best row (DSR 0.9214) sat in OBSERVE, and a row at 0.3445 stayed CANDIDATE. What status
actually tracked was `holdout_verdict` plus trade count (CANDIDATE = OOS_HOLDS/OOS_WEAK with zero
OOS_FAILS and much larger median n).

Before repeating any claimed cause for a status change, read `status_source` per row and cross-tab
status against the metric the claim names. Status being non-monotonic in that metric disproves the
claim on its own.

## A degenerate-shaped row is not "a candidate needing more data"

Check instrument identity and tail symmetry before recommending more observation. A row carrying
`symbol: "n/a"` on every trade, ~1.7 trades/year, a 10:1 tail asymmetry (worst loss ~-10%, best win
~+95%), PF ~10 and top-3 trades at a third of total P&L belongs in the distinct-return-degenerate
class (cf. the PC-01 defect), not a promotion shortlist. "Get it to the sample floor" is the wrong
recommendation for such a row.

## The JSON may be a reduced projection of the page

The review repo's `docs/strategies.json` omitted fields that were rendered in `strategies.html`:
`ledger_twin`, `headline_mismatch`, `winrate_mismatch`, `price_coverage` and `bracket_coverage` were
on zero JSON rows while every one appeared as a chip on the page. Absence of a flag in the JSON is
not evidence the flag was never computed - grep the rendered HTML before concluding a claimed fix
did not ship.

## Dedupe on economic fields, never whole-dict hashes

Duplicate ledgers hide behind schema drift: `exit_reason` case (`HOLD` vs `hold`), `side` vs
`direction`, and extra fields such as `sl_px` / `tie_break` that exist in one copy only. Whole-dict
hashing returns a confident and wrong "no duplicates". Key on
(symbol, entry_ts, exit_ts, entry_px, exit_px, net_pct), normalised. Also separate true duplicates
from same-fills-different-cost pairs: two rows can share every fill and differ only in modelled
cost bps, and can even be filed under different asset classes.

## Benchmark collapse manufactures excess

Compare every row against `max(benchmark, cash)`, and never credit a strategy with positive excess
while its own annualised return is negative. Measured in this hub: bond and FX benchmarks sat near
-0.3 to -0.4%/yr while crypto sat at +55.8%/yr, so strategies returning as low as -12.5%/yr were
shown with positive "excess" purely because their benchmark fell faster. Roughly a third of all
positive-excess rows cleared a sub-2%/yr benchmark.

## Never compound a trade sequence to annualise it

Compounding sequential trades produces astronomic artefacts: a 4,412-trade row implied +204,848%/yr
and made every high-turnover strategy look like a winner by construction. Use additive returns
(sum of net_pct divided by years held) when comparing strategies, and state the basis explicitly.
