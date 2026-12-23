# Data provenance and live guards

Depth for the two failure modes that pass every statistical control: **the data window you never stated** and **the guard
that cannot fail**. Both are cheap to check and expensive to miss.

## 1. State the window and the data path before computing anything

A backtest result is a claim about a window, not about a strategy. If two data paths exist in one repo, the study is
silently built on whichever one the tool happened to open.

- Print `min(date)` and `max(date)` of the exact files the tool reads, and the directory it read them from, in the same
  artifact as the numbers. Do this before the first result, not after a reviewer asks.
- Grep the repo for a second price source (`*_1d.csv`, `data/`, `diag/*/data`, ledger exports). If the ledger trades reach
  1981 and the study panel starts 2005, the repo disagrees with itself about how much history exists — resolve that first.
- A window that starts at the first date a vendor returns is not a design choice. Check whether the rule's failure mode
  lives before the cutoff: for drawdown claims, always extend the panel back through the worst known bear market, then
  re-run the identical rule.
- Report the result for both windows side by side. A claim that only survives the short window is a property of the
  window, and saying so is the finding.
- Pin the vintage: copy the exact input files into the repo with a `manifest.json` (sha256, bytes, source, expected
  numbers, and a `window` field). Deliver the number from the pinned vintage and report the live directory as a
  dependency, never as the source.

When the pinned vintage deliberately reaches back further than the live directory, skip the live-vs-pinned hash
comparison and say why in the output. A check that is red every month by construction trains people to ignore checks.

## 2. Prove every guard can fail, by making it fail

A guard that has never gone red is a comment. Each control needs one deliberate defeating edit, run for real, with the
observed output quoted:

- Edit the rule only → expect the lock/registration check to stop the run.
- Edit the rule **and** update the lock consistently → expect the off-repo anchor to catch it.
- Change a threshold in code and re-record every hash → expect a threshold-assertion layer to catch it; if nothing does,
  that layer is missing.
- Interrupt the harness mid-run (hard kill, not Ctrl-C) → expect a dirty-state marker and a restore path.

Wiring errors are the norm, not the exception. Observed shapes, each of which passed review while being inert:

- the check function exists and is never called from `main()`;
- the check runs *after* the step that repairs the condition it tests, so it can never observe the failure;
- the comparison is against the wrong reference (bootstrap distribution compared to the observed statistic instead of the
  null returns ~0.5 for everything);
- a recovery path reports success without verifying what it wrote, then deletes the backup, so the dirty check reports
  clean because nothing is left to compare.

For each one the fix is the same: make the failing path the first thing you run, and quote its message.

## 3. Resampling must be able to resolve the threshold

When correcting for multiple testing with a resample, the number of draws bounds the smallest p you can report:

- require `1/B < alpha` before interpreting any p-value; with `alpha = 0.05/N` over a few hundred strategies that means
  20,000+ draws, not 2,000;
- compare the resample distribution to the null, not to the point estimate;
- use block resampling when trades overlap in time, and treat a *rise* in t under non-overlap resampling as a warning
  about the retained subset, not as stronger evidence;
- report plain and resampled statistics side by side for anything that survives. A survivor that only passes one method
  is provisional, and saying so costs nothing.

## 4. Verify the thing that actually runs

Scheduled jobs execute a copy, not the repo file. Every hash, anchor and suite check covers the source; none covers the
copy unless you add it.

- Compare the deployed copy against the source by hash, normalised for line endings.
- Classify small files that name the source path and delegate to it as **shims**, not stale copies — a basename match alone
  produces false alarms.
- Treat "no source with this basename anywhere" as **unprovable freshness**, not as verified. Report the count; it is
  usually the real finding.
- Run the deployed file from its own directory, exactly as the scheduler would, and quote the line it prints.
