# IRE: why a CI was inserted, updated, or duplicated

Use this when the symptom is "it created a new CI instead of updating", "attributes were ignored",
"it updated the wrong CI", or "duplicates keep appearing". Identify **which IRE branch ran** before
changing any rule.

## 1. Establish the branch first

| Evidence | Meaning |
|---|---|
| `discovery_device_history.Completed activity` = `Created CI` | IRE found 0 matches and inserted |
| `... = Identified CI` / `Updated CI` | Match found; update path |
| `... = Classified, couldn't identify` | Identification failed (no match, no create) |
| IRE response contains `INSERT_NOT_ALLOWED_FOR_SOURCE` | An IRE data source rule blocked the insert |
| A de-duplication task exists | >1 identification match (or configured lookup/related duplication) |
| `duplicate_of` is set on the CI | It is not the main CI; IRE filters it out of matching |

## 2. IRE order of operations

1. Data source builds a JSON payload (Discovery, SCCM, Import Sets, Service Mapping, third party).
2. Payload validation (structure, required attributes).
3. Identification: match `cmdb_identifier` rules for the class, walking identifier entries by
   priority; parent-class rules may apply.
4. Match count decides: 0 → insert, 1 → update, >1 → duplicate handling.
5. Lookup / related / dependent items are inserted or updated.
6. Reconciliation — **updates only**; inserts never run reconciliation.
7. Commit (sys_id returned).
8. Response with per-item results and errors.

`createOrUpdateCI()` fails the whole payload on one bad item; `CreateOrUpdateCIEnhanced()` supports
partial payloads, partial commits and payload deduplication.

## 3. Identification rules

Configured at **All → Configuration → CI Class Manager → Hierarchy → <class> → Class Info →
Identification Rule** (`cmdb_identifier`, `cmdb_identifier_entry`).

- One rule per class. A child class inherits the parent's rule, entries and related entries;
  defining a child rule **replaces** the inherited rule — entries must be re-added.
- Identifier entries have a priority (lower number = higher priority); ties are applied randomly.
- Entry types: **regular** (main-table attributes), **lookup** (related table referencing
  `cmdb_ci`), **hybrid** (both). Lookup tables must reference `cmdb_ci`.
- `Enforce exact count match` (lookup) requires all payload lookup items to match records
  referencing the same CI; otherwise one match is enough.
- `Allow null attribute` lets a match proceed when some criteria are null (at least one non-null).
  If the criteria are `sys_class_name` plus one other, the other cannot be null.
- `sys_class_name` cannot be a criterion attribute for an independent rule such as Hardware.
- Advanced filters require `glide.identification_engine.enable_identifier_optional_condition=true`.

Rule hygiene: prefer independent rules, minimise dependent rules (two levels max), limit entries
per rule (ideally one), strongest entries at highest priority, avoid lookup entries for performance,
keep serial numbers intact (never rewrite them in sensors/patterns).

## 4. Insert vs update decision table

| Situation | Result |
|---|---|
| Valid `sys_id` in payload | Direct match → update |
| `source_name` + `source_native_key` match an existing source record | Fast-path match → update |
| 0 identifier matches | Insert (unless blocked by a data source rule) |
| 1 identifier match | Update; reconciliation picks attribute winners |
| >1, `skip_duplicates=true`, count < `skip_duplicates.threshold` (default 5) | Oldest CI updated; others `duplicate_of` = main CI; de-duplication task created |
| >1, `skip_duplicates=true`, count ≥ threshold | No duplicate processed; task still created |
| >1, `skip_duplicates=false` | Matching fails with an error; nothing updated; task still created |
| Matched CI is `duplicate_of` another CI | Filtered out of matching; the main CI is the target |
| Insert blocked by IRE data source rule | Insert fails; enhanced API stores a partial payload; classic API fails the whole payload |
| Any non-`duplicate_of` attribute later updated | CI stops being a duplicate; `duplicate_of` cleared |

## 5. Duplicates

- `glide.identification_engine.skip_duplicates` (default true) and
  `glide.identification_engine.skip_duplicates.threshold` (default 5) control the branch above;
  a de-duplication task is created in every >1 case.
- Main CI has empty `duplicate_of`; every other CI points at it. No chains: setting a duplicate of a
  duplicate re-points to that CI's main CI; a main CI cannot be deleted until duplicates are
  re-pointed/removed; duplicates cannot cross domains.
- Lookup/related duplicates produce tasks only for tables listed in
  `cmdb_duplicate_lookup_related_allowed_class` (empty in the base system).
- A large duplicate count usually means weak identification rules — fix the rule, do not just clear
  tasks. Check for rewritten/missing serials, hostname case/domain drift, IP reuse, and multiple
  sources writing the same class without reconciliation rules.
- Remediation: CMDB Workspace → Governance → De-duplication Dashboard/Templates (bulk) or the
  Duplicate CI Remediator (single task). `glide.duplicate_ci_remediator.max.cis` default 1000, hard cap
  5000.

## 6. Reconciliation (updates only)

Configured at **CI Class Manager → <class> → Class Info → Reconciliation Rules**
(`cmdb_reconciliation_definition`, `cmdb_dynamic_reconciliation_definition`).

- Static rules authorize a discovery source for all attributes or a specific list, with a priority;
  a source may only be overwritten by itself or a higher-priority source, unless it was first and the
  CI is stale per the data refresh rule.
- Child-class rules override parent rules; a specific-attribute rule beats an "apply to all"; dynamic
  (CMDB 360) rules beat static ones.
- `Update with Null` is required to blank a non-null value.
- Last source per attribute is in `cmdb_datasource_last_update`, only from when the rule is enabled.

## 7. Data source rules (insert control)

**All → Configuration → Identification/Reconciliation → IRE Data Source Rule**
(`cmdb_ire_data_source_rule`): Active, Applies to (class + children), Data source, Insert Not
Allowed. One active rule per class/source pair; no effect when a dynamic reconciliation rule applies.
Blocked inserts log `INSERT_NOT_ALLOWED_FOR_SOURCE Insert into [x] is blocked for data source [x]`.

## 8. Diagnostic levers

- `glide.discovery.debug.ci_identification=true` → CI Identification Log entries.
- `glide.identification_engine.*` debug/skip properties; IRE error messages table.
- Identification Simulation (**All → Configuration → Identification/Reconciliation → Identification
  Simulation**) to test a payload without committing.
- `cmdb_ire_partial_payloads` (+ `_index`), `cmdb_ire_incomplete_payloads`, `cmdb_duplicate_*`,
  `sys_object_source`, `cmdb_datasource_last_update`.

## 9. Ordered triage checklist

1. Read the device/CI outcome (`Created` vs `Identified`) — do not guess.
2. Re-run the payload through Identification Simulation; compare payload attributes to the class's
   criterion attributes (nulls, wrong attribute set, lookup count).
3. Check whether the expected CI is a `duplicate_of` another CI.
4. Check class: the rule may live on a sibling; `sys_class_name` is special.
5. Check source identity (`source_name`, `source_native_key`) and any recent source rename.
6. Only then inspect reconciliation: it cannot explain a wrong insert, only ignored/overwritten
   attribute values on an update.
7. If duplicates: fix the identification rule before bulk-remediating, or they return.
