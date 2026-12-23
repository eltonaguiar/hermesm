# PBO is not a gate

## The defect

`pbo_cscv` returns the mean of a **single boolean per split**.
- With one column: relative rank ω = r/(N+1) = 1/2, λ = 0 exactly
- Output is 0/1 — a coin flip, not a measurement
- At true PBO = 0.4, false-pass rate is ~60%

## Precondition failure

PBO additionally requires a T×N matrix of synchronised periodic returns with:
- N ≥ 5 strategies
- T/S ≥ 20 per slice

No asset class in this repo can form that matrix. Replicating the implementation does not fix a precondition failure.

## Smoke suite (re-enable only behind this)

- 500 iid zero-mean columns → PBO ∈ [0.45, 0.55]
- One planted-edge column → PBO ≤ 0.10
- N = 1 → raise, do not return 0/1
- Shuffled-label control → PBO near 0.5

## Recommendation

Remove PBO from gates.yml pass logic. Label permanently NOT A GATE. Re-enable only behind the smoke suite.
