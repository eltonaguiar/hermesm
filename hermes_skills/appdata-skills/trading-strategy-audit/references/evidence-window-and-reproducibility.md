# Evidence window, costs, execution and reproducibility

The steps that turn "a backtest said so" into "this number can be checked by someone else". Run them in this
order — each one can invalidate everything computed before it, so doing them last wastes the whole audit.

## 1. Ask when the data starts, before computing anything

- Print the first and last date of every input file, and the row count. A panel that begins 2005 for all 17 symbols
  is a data boundary, not a design choice — and any "max drawdown" measured inside it excludes every earlier crash.
- Compare **data coverage** with **first signal**. A 12-month warm-up means the first tradable signal is later than
  the first row; state both, never one as if it were the other.
- Look for a second data path in the same repo. A ledger reaching 1981 while the strategy's own panel starts 2005 is
  a real, common inconsistency: whichever path the claim happened to use decides the answer. Prefer the deeper path,
  and if you cannot, say which one you used.
- The decisive test is cheap: re-fetch the full history independently (e.g. `yfinance` with `auto_adjust=True`),
  re-run the identical rule, and compare. A claim that survives 2005-2026 but not 1994-2026 is a window artefact.
  Measured example: "drawdown halves the crash" (−22.6% vs −50.8%) became −52.1% vs −50.8% on full history, with the
  worst stretch 2000-03..2002-12 and 2001 at −28.4% against SPY's −11.8%.
- Check the registration's own veto against the widest window. If the rule says "withdraw above 35% drawdown" and the
  full-history figure is 52%, the correct status is WITHDRAWN — an "OK" computed on a truncated window is a false
  green, and every downstream report inherits it.

## 2. Charge the cost the registration declares

- Read the declared round-trip cost from the registration rather than hard-coding it, so editing the registration
  changes the charge. Emit **gross and net** series and put the net figure in the headline with gross in parentheses.
- Report turnover. The number that matters is turnover × bps: a 0.9/month turnover book loses ~1.2 pp a year at
  10 bps, which is often larger than the claimed edge.
- Sweep the cost (0 / declared / 2.5× / 5×). Where the edge dies tells you what the claim is: an edge that only
  survives at zero cost is a story about frictions, not a strategy.

## 3. Execute the way the registration says, not the way the code happens to

- If the rule says "rebalance at the next session's open", model open-to-open from daily OHLC; do not silently use
  month-end close-to-close. Report the convention next to the number.
- Run all plausible conventions in one table. A drawdown defence that holds across close-to-close, open-to-open and
  open-to-close is robust; a return edge that flips sign between them is not there at all.

## 4. Reproducibility: pin the inputs, fingerprint them, prove the run is deterministic

- Copy the exact input files the rule reads into the repo with a manifest: per-file sha256, bytes, source mtime, the
  window (`window_start` / `window_end`) and the expected output numbers. A claim whose inputs live in a directory
  another process writes is not yet evidence.
- Emit a per-run input fingerprint (sha256_16 + bytes for every file used) in the output JSON. Then a changed number
  can be tied to a changed input instead of being a mystery; before this existed, a headline that moved 12.6 → 12.4
  with unchanged mtimes could not be attributed to anything.
- Determinism probe: run the same command three times and hash the whole payload. Byte-identical payloads prove the
  tool is deterministic *given fixed inputs*; it does not prove the inputs are stable — check both.
- Distinguish "input changed" from "run changed". A live-vs-pinned comparison is only meaningful on the overlapping
  window; if the pinned vintage deliberately reaches back further, comparing hashes is red every month by design and
  must be reported as not-compared, with the reason, rather than as drift.

## 5. Multiple testing, done in the right order

- Dedupe identical series first (identical windows, n and t are one series, not two).
- Apply the overlap correction, then Bonferroni over the number of *distinct* trials, and report both the plain and
  the corrected t so the reader sees how much work the correction is doing (measured: 39 strategies clear plain
  t ≥ 3.70 against 9 under non-overlap — a fourfold difference).
- Treat a correction that *raises* significance with suspicion. Non-overlap resampling normally lowers t by discarding
  data; if t rises, the retained subset is unrepresentative. Confirm with a block bootstrap before believing it.

## 6. Bootstrap p-values: two ways to be confidently wrong

- Compare the bootstrap distribution to the **null**, not to the observed statistic. Counting draws at least as
  extreme as the observation returns ≈0.5 by construction and makes every result look like a failure.
- Make the draw count able to resolve the threshold. With Bonferroni α = 0.05/231 ≈ 2.2e-4, B = 2,000 gives a floor of
  5e-4 — it cannot certify a pass. Use B such that `1/B < α` (20,000 is enough here) and say so.
- Report the bootstrap CI of the mean and the two-sided p; a CI excluding zero at 95% but failing α=2.2e-4 is a real
  and useful verdict ("positive, not corrected-significant").

## 7. What the deliverable looks like

- One page per claim, generated from tool output, never hand-transcribed: the status line verbatim, the window, the
  guard self-test result, the exit-code contract, and the falsifier text.
- Refuse to render when any upstream check fails, and prove the refusal by breaking the input and showing the page's
  hash unchanged. A page that can be regenerated over a failing state is advertising, not evidence.
- State the shape of the claim in one sentence a non-quant can check: "it halves the crash and costs you half a point
  a year against holding the index" beats any table.
