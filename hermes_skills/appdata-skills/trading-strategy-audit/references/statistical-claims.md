# Statistical claims: never quote a number you did not compute

Every headline gate number is contested by construction, so the rule is mechanical: run the gate
YOURSELF, paste the command and its output, and only then quote the result.

## A peer's number is a claim, not a measurement

A peer note reported a candidate surviving at "DSR 0.982 at N=110". The repo's own gate, run on the
repo's own hub, gave **0.4468** for that row at the same N — and 0.3224 at N=296, 0.2601 at N=536, with
**8 rows passing, not 1**. Repeating the peer figure would have shipped the session's only false positive
(the earlier corrections were overstatements, not fabrications).

When a survivor is named, cite:

```
python tools/gate_dsr_pbo.py --trials=<N>
  -> evaluated=<n>, failures=<n>, PASS=<n>
  -> the named row's DSR at that N
```

## Verify the denominator from the REPORT, not from the command you think you ran

A gate that parsed only `--trials=N` treated `--trials 110` as an argparse error, fell through to the
default N, and produced three IDENTICAL reports that looked like a sensitivity analysis. The tell is not
the command: it is the report's own recorded `n_trials` / `n_source` field. If three runs at three N values
return the same failure count, suspect the flag before you suspect the statistic.

Accept both `--trials=N` and `--trials N`, and reject 0 / negative / non-integer explicitly instead of
falling back silently.

## N must be the count of INDEPENDENT trials

- Deduplicate the trial registry on its evidence payload (family + params hash) BEFORE deflating.
  Measured on one registry: 536 rows collapse to 110 distinct payloads (4.87x); using the row count inflates
  the denominator and over-penalises every candidate.
- A key that includes a unique per-round id makes every row its own trial by construction, so that count is
  a ROW UPPER BOUND, not an independent-trial count — label it as such and never present it as a peer of
  the deduped number.
- A number inherited from a hub row count (e.g. "N=296") is a different object from a trial count. Do not
  print it inside a sensitivity table unless you can name its provenance.
- Publish the STATUS at the defensible N only; put the other denominators in the same row as clearly
  subordinate sensitivity values. An interval printed as equals becomes a menu people pick from.

## `1 - DSR` is not PBO

DSR asks whether a Sharpe is distinguishable from the best a chance process could produce across N
trials. PBO is estimated from the relative OUT-OF-SAMPLE ranks of the selected strategy across CSCV splits
of the COMPLETE trial-return matrix. Consequences:

- If the complete matrix does not exist, PBO is **UNAVAILABLE**. Emit `null` plus a `pbo_status` string
  and state it in the artifact, not only on stdout — a JSON consumer must not be able to read the DSR
  complement as a PBO figure.
- PBO's chance baseline is ~0.5, not a universal release cutoff; set any cutoff through documented risk
  policy and test it in validation.
- A PBO implementation that can only return 0 or 1 (single-column matrix) is a false-pass generator, not a
  weak gate.

## Gates must fail loudly on an empty evaluation set

An invalid denominator can make every row skip through `except ValueError: continue`, yielding
`evaluated=0, failures=[]` and exit 0 — a clean pass over nothing. Validate the argument, ALWAYS write the
report (so a missing report file cannot be read as "all passed"), and treat zero evaluated rows as an
error condition.

## Snapshots go stale; check freshness before trusting them

A dedupe/dispersion snapshot is a one-off file. Compare its recorded row count against the live registry
line count on every run and fall back (loudly) when they disagree — otherwise an append leaves the old N in
force indefinitely, which understates the denominator and inflates every DSR (fail-open for a hard gate).
