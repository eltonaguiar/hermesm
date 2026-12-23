# Phase ordering decision table

Run phases in this order unless the population dictates otherwise:

| Condition | First phase | Rationale |
|-----------|-------------|-----------|
| Hub rows exist, benchmarks untrusted | Phase 4 (own-universe benchmark) | Removes ~56% of rows with no new infrastructure, no cost model, no forward book |
| Price feeds connected, benchmark data available | Phase 4 → Phase 1 | Benchmark discipline before statistical gate hardening |
| P0 fixes not yet committed | Phase 0 (P0 mechanical fixes) | All 8 P0 fixes are preconditions for trusting any gate output |
| P0 complete, no price data | Phase 1 (trial registry + honest DSR) | Ledger and DSR work without price feeds; Phase 4 blocked until prices connect |
| Forward book candidates exist | Phase 2 (forward validation) | Requires pre-registration ledger from Phase 1 first |
| Gates not yet wired into CI | Phase 3 (CI/CD hard gates) | Requires DSR/PBO reconciliation from Phase 1.1 first |

Never run Phase 1 before Phase 4 when price data is available — hardening gates for rows that fail the own-universe test wastes effort.
