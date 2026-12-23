# Field-Specific Reconciliation Precedence Pattern

Different sources can own different fields on the same CI record. Do not pick one source to win all fields on a table.

## Scenario: `cmdb_ci_computer` with SCCM and Soroc

- **SCCM** = authoritative for `name` (priority 100)
- **Soroc** = authoritative for `serial_number` (priority 200)
- **Discovery** = fallback for everything else (priority 300)

## Configuration Steps

| Step | Action | Detail |
|------|--------|--------|
| 1 | Open Reconciliation Rules | All > Configuration > Identification/Reconciliation > Reconciliation |
| 2 | Create SCCM rule | Table: `cmdb_ci_computer`, Source: `SCCM`, Priority: `100`, Fields: `name` |
| 3 | Create Soroc rule | Table: `cmdb_ci_computer`, Source: `Soroc`, Priority: `200`, Fields: `serial_number` |
| 4 | Create Discovery fallback | Table: `cmdb_ci_computer`, Source: `Discovery`, Priority: `300`, Fields: all remaining fields |
| 5 | Activate all rules | Only active rules participate in reconciliation |

## Per-Field Result

| Field | Winner | Loser (discarded) |
|-------|--------|-------------------|
| `name` | SCCM (100) | Soroc's `name` ignored |
| `serial_number` | Soroc (200) | SCCM's `serial_number` ignored |
| `os`, `ip_address` | Discovery (300) | — |

## Staleness / Refresh

- Default is priority-based, not time-based: stale priority-100 beats fresh priority-200.
- Configure per reconciliation rule (not per table): Refreshable = true + stale threshold (e.g., 90 days).
- Strict priority for identity fields (serial number, name); staleness-aware only for non-identifying attributes to avoid ping-pong.

## Cross-Reference

See procedure step 5 in SKILL.md: "CMDB / IRE documentation patterns — Field-specific reconciliation precedence" and "Data refresh & staleness rules."
