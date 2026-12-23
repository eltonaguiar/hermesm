# Multiplicity, DSR vs PBO, and report provenance

Rules for any gate that decides whether a strategy is a candidate, and for the report it emits.

## 1. DSR and PBO answer different questions — never let one stand in for the other

- **DSR** = "is this Sharpe distinguishable from the best that N zero-skill trials could produce?"
- **PBO** = "how often does the in-sample winner rank below median out of sample?" It needs the COMPLETE
trial-return matrix and CSCV splits.
- **`1 - DSR` is not PBO.** A report that prints the complement under a `pbo` heading is mislabelled and
  will be quoted as an overfitting estimate by the next reader. Emit `dsr_complement` and `pbo: null` with a
  `pbo_status` string instead, and put the same disclaimer INSIDE the JSON — a warning that exists only on
  stdout does not travel with the file.
- **A PBO computed from a degenerate matrix is a false-pass generator, not a weak gate.** One column, or a
  matrix of identical rows, has a relative rank fixed by construction. If the matrix is incomplete, publish
  `PBO: unavailable` and cap status at research-only rather than emitting a number.

## 2. N is the count of INDEPENDENT evidence, and it must be named

- Row counts inflate N and over-penalise every candidate. Deduplicate on the evidence payload
  (family + params hash); one registry of ~536 rows collapsed to ~110 distinct payloads — a ~4.9x
  inflation when rows were used as the denominator.
- A key that includes a round id is row multiplicity in disguise: it is unique per round by construction, so
  it reproduces the row count exactly. Say which key you used whenever you quote N.
- **Prefer the smaller, evidence-keyed count as the gate denominator, and publish it as a range with named
  endpoints** rather than one number: `N_independent` (selection count — status is set here),
  `N_rows` (upper bound, labelled "not an independent-trial count"), and any legacy bar only with its
  provenance. An unexplained middle number is worse than two endpoints because it reads like a finding.
- **A dedupe snapshot goes stale.** Validate the snapshot against the live registry (row count and/or the
  chain tip hash) before trusting its N; if it disagrees, warn and fall back rather than silently gating on
  a frozen denominator.

## 3. Report margins, not the pass/fail word

- Publish the DSR and its margin to the hurdle. A set where several rows clear 0.95 by 0.010–0.017 is decided
  by rounding, not by evidence, and quoting "N survivors" invites a claim the data cannot carry.
- **Check the passers for duplicate evidence before counting them.** Two rows with identical n and identical t
  (to the digits the gate prints) are one payload counted twice: that is a duplicate ledger pair, not two
  survivors. Report distinct payloads and say how many you could not distinguish.
- State the N at which the claim holds: "k clear at N_independent, collapses to j at N_rows" is the honest
  sentence; "k survivors" is not.

## 4. Stamp the report's inputs so drift is attributable

An unexplained drift of a few rows between two runs is usually the DATA moving under a fixed formula, not a
formula change. Make that visible instead of debuggable:

```json
"inputs": {
  "hub": "strategies_hub.json", "hub_generated_at": "...", "hub_rows": 296,
  "hub_sha256": "...", "ledger": "all_trades_canonical.json", "ledger_sha256": "..."
}
```

Then a re-run that differs by 5 rows in `sr_obs` is obviously a new ledger, and a re-run with identical
inputs and different output is obviously a regression.

- **Always write the report file, even when every gated row passes.** A gate that only writes on failure
  makes "no report" ambiguous between "all passed" and "nothing was evaluated", and downstream consumers
  read the missing file as success.
- **A missing report must never be interpretable as a pass** — include `evaluated` and `failures` counts in
  the header so zero-evaluated is visible as zero.

## 5. Validate the gate's own knobs

- `--trials 0` or a non-integer must ERROR, not be ignored: a falsy override that silently falls back to the
  default produces a run that looks like the value was applied. A negative value reaching the statistic can
  make every row raise, get caught, and be skipped — an exit-0 pass with zero rows evaluated.
- **Accept both `--flag=N` and `--flag N`.** A gate that parsed only the `=` form exited 2 on the space form
  and fell through to the default, so three "different N" runs were the same run three times and the report
  file was overwritten each time. And after changing a knob, assert the OUTPUT changed — two different inputs
  producing identical numbers means the knob is not wired.

## 6. Never restate a peer's number as your own

A survivor claim inherited from another agent's note was contradicted by the local tool at every denominator.
Re-run the computation in the same turn and quote the command; when it disagrees, retract before anyone builds
on it. The same discipline applies to any figure in prose: copy it from output still on screen.
