# PBO/DSR artifact forensics

Use when a repo ships a deflated-Sharpe or probability-of-backtest-overfitting (PBO) artifact and you
are asked whether its verdict means anything. Verify the artifact, then interrogate what it measures.

## The config set decides what PBO means

- Read `selected_by_split`: which config wins in-sample in each split. If buy-and-hold/benchmark
  configs (`BH-*` or similar) win most splits, then `pbo ~ 0` certifies that **the benchmark persists
  out of sample**, not that any strategy has skill.
- Publish the benchmark share and the benchmark's own out-of-sample rank (mean and minimum across
  splits) beside `pbo`. A strategy ranked third of 219 when first and second are buy-and-hold is not
  evidence of edge.
- The same trap applies to row-level gates: a statistic on which a benchmark scores identically to
  your best strategies cannot separate edge from beta. Say so before quoting it as a pass.
- The fix is never "regenerate the artifact" — it is to separate benchmarks from strategies in the
  config set, or to have the gate read a benchmark-relative statistic.

## A gate-status string is not evidence — validate the artifact itself

- A status document (e.g. `gate_thresholds.json` reporting `UNAVAILABLE` / "no complete trial-return
  matrix") can be **stale relative to the artifact**: the doc was frozen before the artifact landed,
  or the artifact was regenerated after the doc's last edit. Never conclude a gate is RED from the
  status string alone — locate the artifact (`pbo_cscv.json` + its matrix CSV, which may live in a
  *different repo* than the gate doc) and run the repo's own validator against it.
- **Run the validator against the committed blobs, not your working-tree checkout.** On Windows,
  `core.autocrlf` rewrites the matrix CSV to CRLF, so a sha256 of the working-tree file mismatches
  the artifact's recorded hash even though the bytes are identical on the LF canonical copy — the
  gate then reports UNAVAILABLE for a perfectly valid artifact. Fetch the file raw from GitHub
  (`gh api repos/O/R/contents/<path> -H 'Accept: application/vnd.github.raw+json'`) or hash
  LF-normalised bytes, then validate. Pin `*.csv`/`*.json` to `eol=lf` in `.gitattributes` so
  checkouts stop producing the false mismatch.
- The validator's own contract is the checklist: schema match, method names CSCV, threshold equals
  the pre-declared value, `n_splits >= 8`, matrix block has sha256/path/rows/cols, matrix-file hash
  matches, and `len(config_ids) == matrix.cols`. Run `validate_pbo_artifact` against the raw-fetched
  artifact and let its return value decide — not the status doc, not the filename's presence.

## Verify the artifact reproduces before interpreting it

- Re-implement the generator's digest recipe from its own source and recompute it from the data it
  claims to read. A match proves the artifact is current and not hand-edited, and it separates
  "the construction is wrong" from "the measure is uninformative" — different owners, different fixes.
- Digest recipes usually hash integer counts and month keys, not float sums (float sums are not
  round-trip stable through JSON). That makes them cheap to recompute exactly.
- Check the combinatorics: `n_splits` must equal `C(n_blocks, n_blocks/2)`; a mismatch means the
  documented split design is not the one that ran.
- Check the exclusion rule is stated and reproducible (e.g. rows with fewer than N dated trades),
  and whether any *promoted* row falls inside the excluded set — that is a silent gate bypass.

## Survivor counts are construction-bound

- The same rows yield very different passer counts depending on the deflation term: cross-sectional
  dispersion vs a sampling null (`E[max]/sqrt(n)`), with or without a skew/kurtosis denominator, and
  whether dispersion is normalised by `sqrt(n)`. One hub can yield single-digit, tens, or ~1 passers
  under four defensible-looking constructions of the same data.
- Quote the construction every time: V, SD, N, and how the hurdle was derived. A count without its
  basis is not comparable across seats or across notes.
- A hurdle built from the observed spread of *submitted* strategies rather than from a null is
  unclimbable and reports zero survivors. Check where the dispersion came from before believing a
  "0 survive" headline, and check whether `sr0` is a published per-row field or a recomputation.
- Entry-month clustering and overlap-adjusted `n_eff` can disagree by 3-5x on the same trades. Report
  both values and label boundary rows INDETERMINATE rather than quoting the flattering `t`.

## Benchmark each survivor against the universe it trades

- A broad index is the wrong yardstick for a strategy that trades six crypto majors or three
  mega-caps. Benchmark against buy-and-hold of its own universe, and against equal-weighting it,
  before calling a result an edge: a large index excess can be pure universe selection performed with
  hindsight.
- Compute the margin against several plausible benchmarks and compare it with the spread between
  them. If the excess is smaller than the benchmark-choice spread, skill is not established.

## Reporting

- Separate "the artifact is faithful" from "the measure is meaningful" in the write-up; they fail
  independently and readers conflate them.
- When a regeneration is pending, publish the prediction (e.g. expected survivor count and the ids
  that should demote) so the next run either confirms the gate is wired or proves it is not called.
