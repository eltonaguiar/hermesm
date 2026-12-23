# Making one surviving claim tamper-evident, reproducible and cost-honest

After 231 candidates reduce to one, the remaining risk is not the arithmetic — it is provenance. A
claim is only evidence if an outsider can (a) see what would falsify it, (b) confirm nobody edited the
rule, (c) re-derive the number from inputs that still exist, and (d) see it priced the way the
registration says it is priced. Build these in order; each one is cheap and each has bitten.

## 1. Registration + exit-code contract

One JSON registration holds the rule, the falsifiers and the declared costs. The monitor pins the same
parameters in code and refuses to run when they disagree. Give each failure its own exit code and never
reuse one — a collapsed code hides which layer noticed:

| code | meaning |
|---|---|
| 0 | OK |
| 1 | falsifier alert / WITHDRAWN |
| 2 | code changed (checksum drift) / unparseable output |
| 3 | rule vs lock disagree — the registration was edited |
| 4 | anchor mismatch — rule edited and lock updated to match |
| 5 | code thresholds differ from the registered text |
| 6 | input drift against the pinned vintage |

Ordering matters: check the anchor **before** the lock. If the lock check runs first it masks the anchor
verdict and every anchor test returns 3 instead of 4.

## 2. Three layers, each catching what the previous cannot

- **lock file** — hash of the registered rule; catches a rule edit that forgot the lock.
- **anchor** — the same hashes held outside the repo (a retained inter-agent note is enough); catches a
  *consistent* rule+lock edit. State the limit honestly: if the only anchor copy lives in the same repo,
  a determined editor re-anchors and the layer is decorative.
- **threshold assertion** — parse the falsifier text (`"exceeds 35%"`) and compare to the constant the
  code actually enforces. The anchor hashes JSON, not the numbers inside the code, so without this the
  withdrawal trigger can be edited in code while every other layer stays green.

## 3. The rule that keeps mattering: a check that never runs is not a check

Defining a guard is easy; wiring it is where it fails. In this work the same bug appeared four separate
times — a helper written, tested by eye, and never called from `main()`, so the run stayed green.

- Every guard ships with a **negative fixture** that expects failure. Write the test first, with the
exit code you expect, then make the code produce it.
- Wire the check where the value is consumed, not where it is convenient.
- Adversarial self-test as one command, run at render/publish time: clean tree → 0, whitespace-only
  reformat → 0 (canonicalisation must ignore formatting), rule edit → 3, consistent rule+lock edit → 4,
  code-threshold edit with hashes re-recorded → 5. A guard you cannot make fail is decoration.

## 4. Pre-flights must not call their own guard

A wrapper that runs the self-test, where the self-test ends by running the wrapper to prove the tree is
restored, recurses until it hangs. Give the guard a caller identity:

```python
if os.environ.get("SKIP_GUARD_SUITE") == "1":
    return 0, "skipped (invoked from the suite itself)"
e = dict(os.environ); e["SKIP_GUARD_SUITE"] = "1"   # set it on every child call
```

Corollary: a **test invocation must not publish**. If the skip flag is set, return before writing the
status twin and page — otherwise a guard-less artifact replaces a good one and the renderer refuses,
leaving a half-state.

For a monthly cron, use a read-only `--check-clean` pre-flight instead of the mutating suite.

## 5. Interruption safety for mutating self-tests

A suite that edits the real registration will eventually be killed mid-scenario and leave the repo
edited. `finally` is not enough when the process is hard-killed.

- Copy the guarded files to a backup dir with a sha256 manifest **before** mutating.
- Install SIGINT/SIGTERM handlers that restore and clear.
- `--restore` writes each file and **verifies its hash**, and only clears the backup when every file
  verified; on failure keep the backup and exit non-zero.
- `--check-clean` with no backup must fall back to verifying the anchor, not report clean. Absence of a
  backup is not evidence of cleanliness.
- Normalise manifest keys to forward slashes and rebuild paths with `os.sep`; a backslash/underscore
  mismatch makes restore write nothing while reporting success.

Prove it by killing the suite at ~a second and running check-clean → DIRTY → restore → CLEAN.

## 6. Pin the inputs; fingerprint every run

A monitor reading a live data directory is not reproducible: other processes rewrite the files and no
record says which vintage produced a number.

- Copy the exact input files used into the repo (`data/panel/<claim>_<vintage>/`) with a manifest of
  sha256, byte size, source mtime and the expected numbers.
- Emit a fingerprint on every run: sha256_16 + bytes for each input, plus the panel path and entry count.
  Then a moved number is attributable instead of mysterious.
- Deliver the headline from the **pinned** vintage and report the live panel as a dependency:
  `... | live panel: REPRODUCED` or `DRIFT`. Never silently mix the two.
- A drift comparison must hash **both** sides (live files against the manifest *and* the pinned
  directory against the manifest). Comparing only the live side reports REPRODUCED on a tampered vintage.

## 7. Testing sensitivity: perturb one bar, not the series

Scaling an entire price series leaves returns unchanged, so the numbers do not move and a working
harness looks broken. Perturb a single observation (the last close ×1.2) when you want to prove the
pipeline reacts to inputs.

## 8. Charge the declared cost in the delivered number

If the registration declares `cost_bps_rt`, the monitor must charge it. A gross number next to a
registration that specifies costs is a claim the code does not support.

- Read the cost from the registration, do not hard-code it; editing the registration must change the charge.
- Emit gross **and** net; deliver net with gross in parentheses.
- Turnover is the decisive variable. ~0.9/month (the book replaced monthly) means 10 bps costs about
  1.2 pp of CAGR and 25 bps can erase the whole edge. Compute the sweep (0/10/25/50 bps) before
  describing an edge; the shape is usually "halves the crash, does not pay extra".

## 9. A second implementation reproduces arithmetic, not the specification

Rewrite the computation from scratch — own CSV loader, own monthly aggregation, own drawdown routine,
importing nothing from the monitored tool — and require exact agreement (DD, CAGR, month count,
holdings). Then state plainly what it does not prove: both read the same registration and the same
prices, so a wrong rule or a bad series is reproduced faithfully by both. One implementation agreeing
with itself is not reproduction.

## 10. Render the claim for a human, from tool output

Generate the status page from parsed tool output, never by transcribing numbers. The renderer must
refuse to write when any layer is non-zero and leave the existing page untouched (verify the page sha
and mtime are unchanged after a forced failure). A stale page that still claims green is worse than no
page. Keep a machine-readable twin (JSON) so the page can be refreshed by the cron without calling the
program that calls it.
