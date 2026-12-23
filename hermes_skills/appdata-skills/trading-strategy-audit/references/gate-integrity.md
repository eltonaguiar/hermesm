# Gate integrity: ordering, bypass, silent defaults, multi-port mirrors

When a pipeline assigns a verdict (`CANDIDATE` / `BLOCKED_ON_DATA` / `OBSERVE` / `PROMOTED`) from a
ladder of gates, the failure mode that matters is not a wrong threshold. It is a gate that never
runs, or an input a submitter can shape to skip it. Audit these four things before auditing any
statistic.

## 1. Ordering: a gate below an early exit is an opt-out

Find the function that assigns the verdict and list, in line order: (a) every `continue`/`return`
inside its loop, (b) every assignment to the verdict field.

**Rule: no early exit may precede the first verdict assignment in the same loop.** An exit above
the gates converts each downstream gate into something the row can avoid, and the row keeps whatever
verdict it shipped with — the ladder, the data-integrity blocks and the demotions all silently do
nothing.

A realistic shape: a new precondition (declared cost, schema version, provenance stamp) is added at
the top of the loop and raises on rows that lack it; the handler sets a flag and `continue`s. Every
gate underneath is now disabled for exactly the rows that declared least. Check whether the flag is
consumed anywhere that reclassifies: if its only other reader is a display branch that prints
"unavailable", nothing does.

## 2. Precision: measure the rule before widening it

An ordering rule applied to every verdict-assigning function will fire on legitimate input guards
("no trades", "no measurable returns"). Measured on a real module: 11 functions assigned a verdict
and looped, 33 exits preceded the first assignment, and after classifying each exit by its guard
expression exactly **1** was submitter-controlled. Blanket gates at that precision train people to
allowlist them.

**Rule: classify exits by whether their condition is a field the SUBMITTER controls (a declared
cost, a declared status, an evidence shape) or a property computed from the data. Gate only the
former.** The narrow, high-precision rule is:

> `except <Name>Error: ... continue` inside a loop that assigns the verdict.

A named error raised because a declared field is missing is, by construction, an opt-out. Broad
`except Exception: continue` inside the same loop is a *different* risk class (a row swallowed by a
catch-all); record it as an observation, do not gate it, because a broad catch is sometimes correct
at an ingest boundary.

## 3. Make the ordering check runnable, not prose

Describe an ordering defect twice and it will recur on the next precondition. Ship an AST check
instead: parse the module, locate the function, walk its loops, and report any `continue`/`return`
whose line is below the first `<row>['status'] = ...`. Two practical details:

- Do not descend into nested loops when judging a loop — an inner loop's exits belong to the inner
  loop. (Walking nested nodes inflates the count by ~4x and buries the real finding.)
- A second check for `except <Name>Error` + `continue` inside any verdict-assigning function is worth
  running module-wide: it costs a fraction of a second and fires once on a clean module.

Both checks go green from the same edit that fixes the ordering, so no allowlist or baseline is
needed — prefer gates that have no baseline to shrink.

## 4. Silent-disable defaults

`params.get("threshold_key", 0) or 0` followed by `if threshold > 0 and value < threshold` means the
gate **turns itself off** when the config key disappears. That is the intended legacy-compat shape
and also the exact way a floor vanishes without a red test.

Pair every such gate with one key-presence assertion (`assert "threshold_key" in params`) whose
comment states why: without it, both implementations disable the gate and the bug returns unnoticed.
Prefer raising (`params["key"]`) over a sentinel default when the key is supposed to exist.

## 5. Multi-port mirrors: find the port the parity job actually watches

When a canonical implementation (usually JS in the dashboard) is mirrored by Python tools, count the
ports before concluding anything about test coverage. A repo can carry two independent Python ports
of the same evaluator with three different guarantees:

| port | has the gate | has tests for it | measured by a parity job |
|---|---|---|---|
| canonical JS | yes | n/a | n/a |
| port A | yes, added recently | 5 tests incl. a live-config key check | weekly parity vs JS |
| port B | yes, correct | 24 tests, **zero** mentions of the gate | a differently-named daily workflow |

Rules that follow:

- Grep the parity workflow's `paths:` filter to learn which port it compares; the other port is
  unmeasured no matter how many tests exist elsewhere.
- A test suite that pins its parameter cache to a fixture ("deterministic regardless of live
  config") is correct for semantics and **blind to live-config drift by design**. The key-presence
  guard has to be duplicated per port, not assumed to travel.
- Path filters usually name the config file that holds the threshold. If the filter lists
  `config/*_tiers.json` but not `config/*_gate_params.json`, a PR that deletes the key does not
  trigger the check at all.
- Verdict per port, not per gate: `correct but untested`, `tested but unmeasured`, `measured but
  fixture-pinned` are three different states that all read as "we have this covered".

## 6. A 0-of-N result under a conjunction: tabulate per-gate pass counts before believing either story

"No candidate passes all four gates" is produced equally by a real absence of edge and by one gate
no candidate can ever clear. The cheapest discriminator is not a power study (§2 above) but a count:
for each gate, how many candidates pass it *individually*.

- If every gate has at least one passer, no gate is impossible-by-construction and the 0/N is a
  property of the **conjunction** (and of the joint distribution of the metrics), not of one broken
  gate. Say exactly that: "each gate is individually satisfiable (a/N, b/N, c/N, d/N) so 0/N is a
  real conjunction failure."
- If a gate has **zero** passers while others have many, that gate is the suspect: check its
  threshold against the metric's achievable range before crediting the verdict (a probability gate
  demanding >1, a sign-inverted comparison, a threshold above every observed value).
- The near-miss pattern is informative too: record for each candidate *which single gate* it fails.
  Several candidates each failing a different gate is a conjunction property; all of them failing
the *same* gate is that gate's problem.

## 7. Recompute the documented formula against the shipped numbers

When a spec or research doc states the formula behind a gate statistic, evaluate it yourself and
compare against the values the artifact actually contains. A silent mismatch means the doc and the
implementation have drifted, and the *direction* of the drift decides whether it matters:

- Worked example: a spec documented a luck-threshold `sr0(n) = ((1-γ)·Φ⁻¹(1-1/n) + γ·Φ⁻¹(1-1/(n·e)))/√TY`
  with `TY = 5` years. Evaluating it (Acklam inverse-normal is accurate enough) gave a daily bar of
  0.09462 at the effective N, while the shipped summary file carried 0.08059. Solving backwards, the
  implementation was consistent with `TY ≈ 6.89`, a 17% gap.
- **Read the sign of the discrepancy.** A *smaller* luck bar makes the gate more lenient, so it can
  flatter candidates but cannot manufacture an all-fail result. A larger bar would be the dangerous
direction (it could manufacture 0/N). State which direction it is.
- Report it as a doc/impl reconciliation item with both numbers, not as a verdict change, unless the
drift flips a candidate.

## Verification order

1. Enumerate verdict-assigning functions and their loops; run the ordering check.
2. Classify every early exit; gate only submitter-controlled ones.
3. For each gated threshold, confirm a key-presence assertion exists **on every port**.
4. Confirm the parity job's path filter covers the config file that carries the threshold.
5. Only then audit the numbers the gates produced.
