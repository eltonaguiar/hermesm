---
name: cmdb-rest-integration
description: RESTMessageV2 vs IntegrationHub Spoke decision table, authentication setup, and end-to-end example recipe for CMDB REST documentation.
tags: [rest, restmessagev2, integrationhub, cmdb, authentication]
related_skills: [servicenow-docs]
---

# REST Integration — RESTMessageV2 vs IntegrationHub Spoke

When CMDB or another ServiceNow module needs to send or receive CI data via REST, two patterns are supported:

## Decision Table

| | RESTMessageV2 (`sn_ws.RESTMessageV2`) | IntegrationHub REST Spoke |
|---|---|---|
| What it is | Server-side API for making REST calls from scripts | Low-code spoke for REST-based integration flows |
| Best for | Custom logic, Business Rules, Script Includes, one-off callouts, dynamic endpoints | Reusable integration flows, Flow Designer, non-developer maintenance |
| Where configured | System Web Services > REST Messages (`sys_rest_message` table) | IntegrationHub > Spokes > REST Message Spoke |
| Authentication | Set on the REST Message record (Basic, Bearer, OAuth, API Key) | Set on the Spoke / connection configuration |
| Response handling | Parsed in script: `response.getBody()`, `response.getStatusCode()` | Mapped via output variables in Flow Designer |
| CMDB use case | Business Rule that pushes CI changes to an external system on insert/update | Scheduled flow that pulls external inventory and creates/updates CIs via Transform Map |

## Authentication — Where It Is Set Up and How

Authentication is configured **once on the REST Message / Spoke**, not per call. All calls using that message inherit the auth.

### RESTMessageV2
Navigate to **System Web Services > REST Messages** (or `sys_rest_message` list), open the message, and set:

| Auth type | How |
|---|---|
| Basic Auth | Authentication type = `Basic`; enter username/password; optionally select a credential record |
| Bearer Token | Authentication type = `Bearer Token`; paste the token or reference a credential / secret store |
| OAuth 1.0 / 2.0 | Authentication type = `OAuth`; configure consumer key/secret, token, signature method |
| API Key | Authentication type = `None` + add header `X-API-Key` via `message.setRequestHeader()` in script |

### IntegrationHub REST Spoke
Navigate to **IntegrationHub > Spokes > REST Message Spoke**, configure the spoke, then set authentication on the **connection** or spoke input (Basic, Bearer, OAuth, or API Key header) before the flow can use it.

> Store secrets in **System Definition > Secrets** (Credential record), never hard-coded in the REST Message or script.

## End-to-End Example — Push a New CI via RESTMessageV2

**Scenario:** When a new Server CI is inserted, POST `name`, `serial_number`, `ip_address` to an external CMDB endpoint.

**Steps:**
1. Create the REST Message: Name = `External CMDB - Create CI`, Endpoint = `https://api.external-cmdb.com/v1/cis`, Method = `POST`, Authentication = `Basic`
2. Add request header: `Content-Type` = `application/json`
3. Create a Business Rule on `cmdb_ci_server` — After, Insert, Advanced = true
4. Script:
   ```javascript
   (function rule(current, previous) {
       if (!current.serial_number) return;
       var payload = JSON.stringify({
           name: current.name,
           serial_number: current.serial_number,
           ip_address: current.ip_address,
           data_source: current.data_source,
           source_sys_id: current.sys_id
       });
       var sm = new sn_ws.RESTMessageV2('External CMDB - Create CI');
       sm.setRequestBody(payload);
       try {
           var response = sm.execute();
           var httpStatus = response.getStatusCode();
           var body = response.getBody();
           if (httpStatus == 200 || httpStatus == 201) {
               gs.log('CI pushed to external CMDB: ' + current.name + ' (HTTP ' + httpStatus + ')');
           } else {
               gs.logError('External CMDB reject: HTTP ' + httpStatus + ' — ' + body);
           }
       } catch (ex) {
           gs.logError('REST call failed: ' + ex.getMessage());
       }
   })(current, previous);
   ```
5. Test: insert a Server CI, check System Log for `CI pushed to external CMDB`.

## Key Differences to Remember

- **RESTMessageV2** — code-level control (Business Rules, Script Includes, custom error handling, dynamic endpoints).
- **IntegrationHub REST Spoke** — low-code, reusable flow operations teams can maintain without JavaScript.
- For CMDB **inbound** (external → ServiceNow), prefer Service Graph Connector or Import Set + Transform Map over pushing via REST, so IRE and reconciliation run natively.

## Cross-Reference

See procedure step 7 in SKILL.md: "REST Integration Documentation."