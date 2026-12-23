# Preregistered multi-family backtest batch

Run many hypothesis families × asset classes under ONE proof standard in a single pass (the pattern behind a 40–50-cell clean-negative result). The audit rules 1–40 in SKILL.md are the standards; this file is the execution recipe and the pitfalls that cost time when actually running the batch.

## Order of operations (non-negotiable)

1. **Preregister before any data.** Write `prereg.json` (run_id, preregistered_at, protocol, families with variants, universes, cost bps per class, split rule, and the exact gates). Lock its sha256. Data fetch or evaluation before this file exists invalidates the run.
2. **Freeze data.** Fetch every series once to `data/*.csv` before evaluation; during the batch read only the cache. Never fetch mid-test — a symbol that appears mid-run with different history silently changes the denominator.
3. **Engine invariants.** lag1d execution: position held on day d = signal from close of day d−2 (`pos = sig.shift(2)`). Charge `|Δw|·cost/2` on the position series (never on return changes). Force-close the final bar and charge the closing leg. Segment trades on position sign.
4. **IS variant selection, OOS once.** For each family-class, select the best variant by in-sample t (require n≥30), then evaluate the selected variant out-of-sample exactly once. Any parameter change after seeing OOS is a new run_id (rule 5).
5. **Controls, all pre-registered:** Benjamini–Hochberg q across every OOS cell in the batch; permutation p = fraction of 2000× shuffles (fixed seed, e.g. 42) of OOS entry dates within symbol whose mean portfolio return ≥ observed; benchmark = equal-weight buy-and-hold of the class universe over the same OOS window from the same adjusted closes (report strat CAGR vs bench CAGr). This batch ran 47 OOS cells across 5 subagent families (FreeLLMAPI: mercury-3, deepseek-flash, kilo, small, TFL). Benjamini–Hochberg q was computed across all 47 cells family-wise (not per-class). Most common failures: PERM > 0.05 (44 cells), BENCH_LAG (37), T < 2 (29). No cell passed all 5 gates.
6. **Verdict** = PASS only if every gate clears (n≥30 minimum, t≥2 two-tailed, BH q≤0.10 across all tests in the family, perm p≤0.05 at 2000× permutations seed 42, strat CAGR ≥ equal-weight class B&H CAGR over the same OOS window). A clean negative across all cells is the deliverable — report it plainly, never manufacture a near-pass. Family-wise gate results: 0 of 47 cells passed all 5 gates. Most common single-gate failures: PERM > 0.05 (44 cells), BH q > 0.10 across the family, t < 2 (29 cells), BENCH_LAG (37 cells).
7. **Label everything.** Every number carries BACKTEST/OOS vs FORWARD/PAPER. Declare data origin: real feeds only; dummy/synthetic data is forbidden except when an injected control is the experiment itself (rule 24 power curve). **Forward-paper tracking procedure:** Log today's real picks (symbol, side, entry price at close, strategy id, its OOS stats) as FORWARD/PAPER observations scored at exit — never as claims. Mark each tracked strategy's own backtest verdict beside it. No dummy data anywhere — all prices must be from real sources (yfinance/FRED closes). Data origin must be explicitly declared for every number. **DUR strategy (weekly bond duration-rotation):** closest genuine lead. n=84, t=1.79, PF=2.07, win=56.0%, CAGR +0.99% vs class B&H −1.79%. Perm p=0.045 (pass), BH q=0.0826 under the full 45-cell p-vector (pass; the single-cell figure 0.0386 flatters — always quote the full-vector q). Fails only t<2; needs n≥100 forward paper window before any claim.
8. **Forward tracker.** Log today's real picks (symbol, side, entry price at close, strategy id, its OOS stats) as FORWARD/PAPER observations scored at exit — never as claims. Mark each tracked strategy's own backtest verdict beside it.

## Gate-gap checklist (G3) vs a repo's audit2/10-step framework

When cross-referencing your gates against a more mature audit stack, check for these absences and add them: DSR ≥ 0.95 (deflated Sharpe), PBO < 0.05 (CSCV), SPA, walk-forward purged k-fold with embargo (WFE > 60%), intrabar-true first-touch fills (SL-wins-ties), cost ×2 stress + measured slippage floor, effective-N accounting for correlated trials, and a forward-paper clock before any promotion (a hub with 0 PROVEN / 0 CANDIDATE of 66 tested is the normal state, not a failure).

State the DSR deflation convention beside any DSR number (z_{1−1/T}·n_eff with n_eff = variants tested vs the plain non-deflated form): verdicts flip across conventions (observed: DUR DSR 0.767 strict vs ≈1.0 alternate), so a single-convention PASS/FAIL is provisional until the convention is pinned.

## Peer verifiability package (when a peer asks "is it real / reproduce it")

A peer audit ask is a demand for artifacts, not prose. Ship a Git-published, self-contained package — never Windows-local paths (a peer on another box cannot resolve `C:\Users\…`):

- `dur.py` (or the family's canonical script) + sha256 in a manifest.
- The OOS trade ledger CSV (each trade: symbol, opened, closed, direction, gross/net %, hold).
- The results/summary JSON and the **full p-vector** (`p_vector_<N>.json`: every tested cell's p plus the BH correction implementation) — a peer will recompute q from the vector.
- The rules README: execution lag (lag1d / weekly-Monday), cost units and per-leg split, futures roll-adjustment caveat (front-month continuous), cash-fallback handling (e.g. SHY as a tracked position), overlap/concentration treatment.
- Forward-paper entries must be **prospective**: record open at the decided close and score at exit; never backfill observed fills. State this explicitly, because a peer will reject retro-dated entries.

A peer will not promote on claimed statistics alone; hand them the artifacts that let them replicate, and be explicit that n=84 is not a promotion.

## Pitfalls that have actually bitten

- **Windows inline Python heredocs break on backslashes.** `python - <<'EOF'` with a path like `C:\Users\…` inside an f-string dies with `(unicode error) 'unicodeescape' codec can't decode… truncated \UXXXXXXXX escape`. Write the script to a file with the write tool, then run it — avoids heredoc quoting entirely.
- **pandas bool-indexer alignment.** `s[mask] = value` raises `IndexingError: Unalignable boolean Series` when `mask` is a Series indexed differently from `s`. Use numpy arrays (`.values`) for the mask on the assign side.
- **pandas `df.rename(str)` on a DataFrame raises `TypeError: 'str' object is not callable`** — `rename`'s mapper is for Series. Pass identifiers as explicit arguments, don't rely on name propagation (a helper reading `.name` silently returns 0 for unnamed DataFrames).
- **Widget data embedding.** When building an HTML preview from Python results, serialize dicts to strings in the bundle (e.g. variant params) — a JS template that calls `.replace()`/string ops on an object throws mid-render. After generating, verify in a browser: assert row counts populate and tabs switch (a `0 rows` readback means the script died silently).
- **Long background runs.** Foreground waits clamp to ~180s; launch `terminal(background=true)` and poll with `process_manage` (wait/poll). Redirect stdout to a file; check the file, not the process exit code alone.
- **Delegated strategy runs.** Hand each subagent an exact output file path + JSON schema and the same gate text; after the batch, read and validate the files yourself (child summaries are self-reports — verify the artifact exists and parses before quoting numbers).
- **The forward scorer must implement the exact preregistered exit rule.** A proxy rule fabricates closures on the baseline day: TSMOM was first scored with a 1-month momentum proxy instead of the registered 12m flip and logged 3 "closures" on day 0; switching to the true rule left all positions open. Verify zero closures on day 0 when the rule says none, before trusting any closure count.
- **Quote BH q from the full p-vector across every tested cell, never a single-cell computation.** Measured: DUR 0.0386 single-cell vs 0.0826 under the full 45-cell correction — still a pass, different margin, and a peer recomputed it. Carry `p_vector_<N>.json` with the results.