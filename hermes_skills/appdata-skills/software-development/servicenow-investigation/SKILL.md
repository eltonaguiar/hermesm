---
name: servicenow-investigation
description: Use when debugging ServiceNow CMDB or SG Connector issues.
---

# ServiceNow Investigation

## When to Use
Use this skill when investigating missing records, partial imports, or `MISSING_DEPENDENCY` errors in the CMDB, particularly when using Service Graph Connectors.

## Procedure

1. **Initial Evidence Gathering**:
   - Check `cmdb_ire_partial_payloads` for records reporting `MISSING_DEPENDENCY`.
   - Identify affected classes (e.g., `cmdb_ci_nic`, `cmdb_ci_storage_volume`) and their identifiers.

2. **Prerequisite Verification**:
   - Review documentation to identify prerequisite scheduled imports.
   - Query `scheduled_import_set` to verify these prerequisites are configured and active.
   - Inspect execution history for the prerequisites to ensure they processed the target account/region.

3. **CMDB Verification**:
   - Use Table API to check if the missing dependencies actually exist in the CMDB.
   - Search by `correlation_id` or `name`.

4. **API Diagnostics**:
   - When using Table API, use `requests` with `HTTPBasicAuth` in `execute_code` for reliable authentication.
   - **Verification Gate**: For API calls, inspect the HTTP status, `Content-Type`, final URL, and response body. Distinguish between:
     - `401 Unauthorized`: Auth failure.
     - `403 Forbidden`: Permission denial.
     - `302 Found`: Redirect to login page (indicates session loss).
     - `200 OK` with empty `result` array: Record not found.
     - `400 Bad Request`: Invalid table name or query syntax.

5. **Insert-vs-update / duplicate triage**:
   - When a CI was created instead of updated, or duplicates keep appearing, first establish which IRE
     branch ran (device history `Created CI` vs `Identified CI`, de-duplication task, `duplicate_of`).
   - Identification rules, duplicate thresholds, reconciliation precedence and data source rules are
     laid out in `references/ire-identification-and-duplicates.md`; work its ordered checklist instead
     of changing rules speculatively.

## Pitfalls

- **Incorrect Table Names**: Do not assume all tables start with `sys_`. For example, use `scheduled_import_set`, not `sys_scheduled_import_set`.
- **Session vs Basic Auth**: Browser-based session cookies can be unstable for API calls; prefer explicit Basic Auth via `execute_code`.
- **Read-Only First**: Always identify the root cause using read-only probes before modifying mappings, changing identification rules, or manually running imports.
- **Reconciliation cannot explain an insert**: reconciliation runs only when identification matched an existing CI. If the record was created, look at identifier matching, class, `duplicate_of` filtering and data source rules — not at attribute precedence.
- **`skip_duplicates` defaults to true**: with multiple matches the oldest CI is updated and the rest are tagged `duplicate_of`; setting it false makes matching fail rather than fall back to insert. A de-duplication task is created either way.

## User Preferences

- **API Reporting**: When reporting API results, provide the status code and a redacted version of the response body to ensure clarity on whether the result was empty or the call failed.
