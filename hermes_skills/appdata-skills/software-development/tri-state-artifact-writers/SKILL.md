---
name: tri-state-artifact-writers
description: Use when a gate publishes true/false/unknown state.
version: 1.0.0
author: hermes-agent
license: MIT
metadata:
  hermes:
    tags: [gates, artifacts, state-machines, regression-tests]
    related_skills: [regression-test-verification, scheduled-script-deploy-integrity]
---

# Tri-state artifact writers

Topic depth: `references/publish-gates-and-green-runs.md` — the rewritten-vs-published flag taxonomy, the
two-call detection recipe (green runs since the artifact's last commit), why an over-budget step is not a hung
step, and why commit rate is measured on the branch rather than from workflow runs.

## When to Use

- A gate/check publishes `true` / `false` / `null` into a shared JSON artifact.
- A published artifact and its evidence file can disagree.
- A "last measured" / history field is copied from an artifact field rather than
  from a run that measured something.
- Fixing a defect where a value survives past the run that produced it.

When a check publishes a state into a shared artifact (JSON audit, status file,
dashboard data), a *writer that skips a state* leaves an older value standing.
The stale value then gets promoted into history fields by a later run that
measured nothing, so the artifact agrees with itself but not with its source.

## Rules

1. **One writer.** Extract the artifact write into a single function that takes
   `(state, verdict, error, history)` and call it on *every* measured path:
   `0 -> true`, `1 -> false`, `2 -> null`. A gate error measured nothing and
   must write nothing.
2. **History comes from the measurement, not from the artifact.** On a measured
   path write `last_measured_*` (value, timestamp, provenance) from *this* run.
   Only the null path may bootstrap history, and only from a value already
   recorded as a measurement - never promote a null into history.
3. **Do not write false on unknown.** Unknown is a third state: publishing
   `false` claims a disagreement nobody observed.
4. **A failed read is not an empty result.** A `fetch_*` helper must return
   `None` when the request did not succeed (non-200, empty body, missing payload
   key) and `[]` only when a successful response actually returned zero rows.
   Classify `None` as its own unverified state (e.g. `RUN_QUERY_FAILED`) and
   count it separately. `if not rows:` is the exact line that turns a transient
   API failure into a permanent "never seen" claim. Reraise when the failure is
   budget exhaustion, so the census stops instead of marking every remaining row
   unverified.
5. **Write every per-run field unconditionally, from this run.** Pinned/stale
   comparison blocks, unavailable timestamps, error strings and attempt histories
   belong to the run that produced them. Emit each one on *every* measured path
   (`error = None` when the source was read, `attempts = this run's history`),
   not only on the path where it applies — writing it conditionally is exactly
   how a previous run's value survives, and a stale error string sitting beside a
   correct state reads as a contradiction to whoever opens the file. Popping the
   key explicitly is the fallback when the field genuinely has no meaning here;
   omitting it is the worst option, because absent reads as unknown.
6. **A derived value must fail to UNKNOWN, never to the last value it could
   compute.** When a threshold, excess or ratio is computed from a block in the
   source, a missing block must render `UNKNOWN - <block> absent` (and ideally
   exit non-zero), never fall back to an earlier computation. A fallback number
   is indistinguishable from a measured one, and because the inputs it depends on
   usually only grow, it is systematically *less strict* than the truth: a bar
   computed when a family held 2 trials read 2.24, while the same family at 5
   trials required 2.58 and its strictest member required 2.87 - so every row
   looked closer to passing than it was. Recompute from the source on every
   render (`max(bonferroni(family_trials[f]), max filed t_min)`), never inherit
   the value from a previous artifact and never hardcode it in a template.
7. **Restoring a file to match its declared hash proves consistency, not
   correctness.** When a committed artifact fails its own sha256 check and the
   repair is "rewrite the file until it hashes to the declared value", the
   result is a self-consistent pair - nothing was recomputed. Label it exactly
   ("the matrix matches the sha the artifact declared") and keep the underlying
   statistic UNVERIFIED until something recomputes it independently. The
   inviting misreading ("the check passes now, so the value is right") is the
   error this repair creates.
8. **A snapshot that loses fields is lossy, not lagging.** Before reporting a
   stale copy as "drifted by N bytes", diff its key set against the source. A
   mirror that has lost the policy block (trial counts, superseded entries,
   provenance flags) cannot produce the right state no matter how often it is
   copied - and a consumer that then falls back to a default number turns a
   missing input into a plausible-looking measurement. The remedy is a sync
   *plus* a consumer that refuses to invent (rule 6), not more copying.
9. **A field name that asserts a comparison must compute it.**
   `bool(a.get("x")) and bool(a.get("y"))` tests *presence*; publishing it as
   `x_reconciled` makes `{"x": 1, "y": 999999}` read as reconciled. Either
   publish the real comparison, or publish presence under a name that says so
   (`x_present`) and keep the two questions as separate fields with a basis
   string. Factor the comparison into one helper the gate and the display path
   both call, so the artifact and the check cannot drift; a display path must
   not read a live source the gate does not, or its answer is unreproducible
   in CI.
10. **A verdict must read the flag that decides publication, not the flags that
    say the producer ran.** A run can rewrite its artifact, have the commit step
    refuse it ("stale ... blocked from this commit"), and still conclude
    success, because the verdict checked the *rewritten* flags and never the
    gate output that authorises the commit. Rewritten is not published. When a
    publish step is gated on an output, that output gets its own failing check
    in the verdict, with an error title that names the frozen surface and says
    the green run means the surface did not advance. Detect the class
    mechanically: list the producer workflow's runs created after the
    artifact's last commit; two or more successes with an unmoved artifact sha
    is a masked publish path, so grep the newest green run's commit step for its
    refusal string. Do not "fix" the refusal itself - withholding a
    non-canonical artifact is correct, and the defect is always the missing
    check that let the withholding pass silently.
11. **A gate whose assertion is conditional on a claim passes VACUOUSLY when
    nobody makes the claim.** A consistency check shaped "for each entry
    declared X, verify Y" prints `no X declared — PASS` and has compared
    nothing. That is the right state to be in, but the green badge then reports
    *no claim*, not *claims verified*, and the two get quoted interchangeably.
    Publish the population beside the verdict (`checked: 0 of N declared`) and
    state which of the two a pass means whenever you report it. The companion
    trap is staleness: a `paths:`-filtered gate whose watched files did not
    change shows a green badge that can be many hours old, so quote the run id
    and its age next to any "green" claim rather than the badge alone. When a
    check has been vacuous or stale for long enough that nobody knows the code
    still works, dispatch it once on the current head and record that run as
    the evidence.
12. **When a gate cannot be satisfied honestly, add a declared-absence token -
    never loosen the predicate.** A check that requires a field some legitimate
    records cannot carry (a completion claim holding a verdict and a run id but
    no evidence path, because no review cites that run) has three options: fail
    forever, drop the requirement, or let the record *declare* the gap. Dropping
    the requirement removes the only thing separating a silent completion from a
    verified one; failing forever trains everyone to ignore the gate. So the
    record carries `evidence_path_missing: true` plus a note naming exactly what
    is missing and why, and the gate downgrades **that** record to advisory while
    the undeclared case stays fatal - the same declared-vs-undeclared split the
    run-id rule already uses. Pin both directions in the self-test (declared gap
    passes; the declaration set to `false` or absent still fails), or the carve-out
    silently becomes a blanket waiver. Never author the missing evidence to
    satisfy the checker: fabricated evidence passes the gate and corrupts the
    artifact, which is the failure the gate exists to prevent.

## Tests that actually catch it

- **Unverified vs zero**: stub the fetch at 404 / empty body and assert the row
  gets the unverified state and is counted separately, while a 200 with an empty
  list still produces the never/zero state. Keep both tests, or deleting the
  never class will silently pass.
- **Chain test, not single cases**: `good -> drift -> unavailable`, asserting the
  final artifact's `last_measured` is `false`, never the stale `true`.
- **Agreement test**: parse both published artifacts (evidence JSON + audit
  artifact) on all three paths and assert the state values are identical.
- **Single-writer recorder**: replace the writer with a recorder that does *not*
  write; run each path; assert it was called exactly once with the expected
  `(state, verdict)` (zero times for gate error) and the artifact bytes are
  unchanged - proving nothing else writes it.
- **Key-diff after each path**: a chain test can pass while a field from the
  previous run still sits in the file. Dump the artifact's key set and its
  per-run values after *each* path and diff them — any field whose value is
  identical across two different paths was not rewritten by the second one.
- **Fallback test**: delete the input block the derived value depends on from a
  scratch copy of the source and assert the renderer emits UNKNOWN (failing or
  warning) rather than any previously computed number. Then assert the published
  value equals the formula while the block is present, so the test cannot pass
  by always saying UNKNOWN.
- **Absurd-value test**: feed the comparison extremely wrong numbers (1 vs
  999999) and assert the published field is `false` while the presence field
  stays `true`; then feed matching numbers and assert both. A presence test
  wearing a comparison's name passes the second case and fails only the first.
- **Prove the tests catch the defect**: temporarily restrict the writer call
  back to the old path, run the suite, confirm the new cases fail, then restore
  and verify the file hash matches.
- **Publish-refusal test**: assert the verdict exits non-zero when the publish
  flag is false and zero when it is true. A verdict that reads only the
  producer's flags passes both cases - that is the defect, not a passing test.
- **Declared-absence test, both directions**: a record carrying the declaration
  must pass, and the identical record with the declaration set `false` or absent
  must still fail. One direction alone proves nothing - a carve-out that checks
  only the passing case is indistinguishable from a deleted check.

## Pitfall

A measured path usually runs the downstream audit tool right after, which may
rewrite the artifact from a fresh payload and drop your history fields. Verify
the rewritten state is still freshly measured (bootstrap then reconstructs
faithfully), and never label history with a timestamp the artifact did not
record.
