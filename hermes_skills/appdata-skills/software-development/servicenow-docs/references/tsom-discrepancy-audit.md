# TSOM / Telecom Discrepancy Audit Patterns

Four recurring discrepancy types for telecom service providers using TSOM + CMDB. Each includes examples and ServiceNow-endorsed prevention.

## Type 1: Inventory-to-CMDB Mismatch

**What it is:** OSS/BSS inventory (ONTs, modems, SIMs, circuits in `sn_tsom_inventory_item` / `sn_tsom_circuit`) doesn't match `cmdb_ci` / `cmdb_ci_network` / `sn_tsom_network_element`.

**Examples:**
- Fiber ONT provisioned in OSS but no `cmdb_ci_network` CI — TSOM service activation has no CI to relate.
- Circuit decommissioned in OSS but `cmdb_ci` CI still `install_status = production` — false alarms.
- Modem MAC changed (swap) but CMDB holds old MAC — Discovery can't re-identify, duplicate CI created.

**Fix:** CMDB Health + Data Manager dashboards per CI class; IRE identifier rules on `cmdb_ci_network` (serial/MAC/circuit ID); transform map syncing inventory lifecycle to `cmdb_ci.install_status`; Flow Designer provisioning/decommissioning hooks.

## Type 2: Circuit Topology / Termination Mismatch

**What it is:** `cmdb_rel_ci` paths don't match actual SD-WAN/MPLS topology.

**Examples:**
- `sn_tsom_circuit` shows termination A at Node X / B at Node Y, but Discovery sees path via Node Z — impact analysis wrong.
- Alarm on `sn_tsom_network_element` Node X not linked to affected circuit/service — wrong or no incident.
- Circuit re-provisioned (new path) but `cmdb_rel_ci` still references old path — stale change risk.

**Fix:** Discovery/Service Mapping patterns populating `cmdb_rel_ci` (`Connected to::Connects to`); telecom-specific CI Relationship Types (keep stable — renaming breaks references); periodic reconciliation job comparing `sn_tsom_circuit` terminations to `cmdb_rel_ci` paths.

## Type 3: Service-to-Resource Alignment (CSDM Gap)

**What it is:** `sn_tsom_service` / `cmdb_ci_service` not `Realized by::Realizes`-linked to delivery CIs.

**Examples:**
- Broadband service Active but no `Realized by::Realizes` to ONT/OLT CIs — alarm correlation can't scope customer impact.
- New VPN activated but no `cmdb_ci_service` CI — invisible to impact analysis and change risk.
- DSL→fiber migration: old service never retired, new service unlinked — duplicate/confusing records.

**Fix:** CSDM design pattern (`cmdb_ci_service` realized by `cmdb_ci_network` / `sn_tsom_network_element`); CMDB Health correctness dashboards for orphaned services; Service Mapping ADM; mandatory service→resource mapping in activation Flow Designer.

## Type 4: SD-WAN Discrepancy Audit

**What it is:** vManage-discovered SD-WAN edges (vEdge, vSmart, WAN edge routers) lack consistent CMDB audit trail linking to circuits, sites, services.

**Examples:**
- vManage discovers new edge at Branch X but no `cmdb_ci_network` CI — can't activate SD-WAN service.
- Edge removed from vManage but CMDB CI still `production` — false service-impact incidents.
- SD-WAN overlay shows Branch X ↔ Hub Y over Circuit C, but `cmdb_rel_ci` references old MPLS path — stale topology.

**Fix:** Discovery/Service Mapping to vManage/vSmart; IRE identifier rules on `cmdb_ci_network` (serial/device ID/mgmt IP); CMDB Health dashboards filtered for SD-WAN class; periodic vManage-vs-CMDB reconciliation job routed to Data Manager; Flow Designer create/retire CMDB CI on provision/decommission triggered by SD-WAN orchestrator webhook/REST.

## Cross-Reference

See procedure step 6 in SKILL.md: "TSOM / Telecom discrepancy audit."

## Per-Attribute Discrepancy Detection

A discrepancy can exist at the **attribute level** — not just "does a CI exist?" but "does this field on the CI match the authoritative source?"

**Examples of per-attribute discrepancies:**
- `hostname` on `cmdb_ci_computer` says `WEB01`; SCCM says `WEB01-PROD`
- `serial_number` on the CI is blank; Soroc has `SN-999`
- `model.model_number` says `ISR-4331`; the physical device is actually `ISR-4431` (model mismatch)
- Custom CI field vs asset record mismatch (e.g., `u_slots` says `2`, asset says `4`)
- `install_status` = `production`; the OSS shows the circuit decommissioned

**How to quickly identify discrepancies (OOB features):**

| Method | What it does | Best for |
|---|---|---|
| CMDB Health dashboards | Completeness / correctness / compliance per CI class | Bulk data-quality scan across all CIs |
| Data Manager | Side-by-side compare of source vs target field values; bulk remediation | Per-attribute field conflicts |
| Identification / Reconciliation rules | Surfaces CIs where sources disagree on identifier fields | Identity-critical attributes (serial, name, MAC) |
| CI List filters | `[field] [is not] [source value]` on `All > Configuration > CI List` | Ad-hoc spot checks |
| Report / Metric | Report on `cmdb_ci` where field differs from transform-map staging value | Scheduled discrepancy detection |
| Business Rule / UI Policy | Flag a CI when a manually edited field diverges from the trusted source | Real-time detection on forms |

**TSOM note:** For telecom assets (ONT, OLT, circuit, SD-WAN edge), model attributes (`model.model_number`, `model.manufacturer`) drive CSDM resource mapping. If a model attribute disagrees with Discovery/OSS, service-to-resource alignment breaks — treat model-attribute discrepancies as seriously as CI-attribute discrepancies.
