# Bidirectional Sync: Events, Ownership, Guards

How the EBOND loop is wired, and how to diagnose "I edited the Incident and the Case never changed".

## The event model (why it does not loop)

A loop needs two edges that both fire on **update**. This design has one create-edge and one update-edge:

| # | Automation | System | Type | Fires when | Guard |
|---|---|---|---|---|---|
| 1 | `EBOND Case to Incident` | Salesforce | Record-Triggered Flow, async path | Case **created** — never on update | The entry condition itself |
| 2 | `Ebond Salesforce Incident Async` | ServiceNow | Business rule, `async`, after **update** | Incident **updated** (Insert unchecked) | Filter: `u_ebond_sf_case_id` is not empty |
| 3 | `EBOND Salesforce Case` / HTTP method | ServiceNow | REST Message + HTTP Method | Called by row 2 only | None — a pipe, not a trigger |

A loop only appears if row 1 becomes an update trigger. Then both sides need guards, and they must test the **writer**. See "Writer guards" below.

## Field ownership

| Field | Owner | Why |
|---|---|---|
| Subject / short description | Last writer | Lab 2 sets it at creation; the Lab 3 body sends `short_description` on every update, so a human edit wins |
| Priority | Salesforce | The Lab 3 body does not include it, so ServiceNow never overwrites. If added, map High/Medium/Low to urgency 1/2/3 — `priority` and `urgency` are different fields |
| State, assignment group, work notes | ServiceNow | Never sent to Salesforce, never read back |
| Description | Last writer | Both directions copy it; no echo exists because neither side re-triggers on the other's write |

## Guards: event-based vs data-based

| | Correct | Wrong |
|---|---|---|
| ServiceNow | Update-only rule + `u_ebond_sf_case_id` not empty | `if (current.u_sync_source == 'salesforce') return;` |
| Salesforce | Entry condition “A record is created” | A field test on `Snow_Sync_Source__c` when the Flow is create-only (harmless, but it hides the real reason) |

Why the field guard fails: `u_sync_source` is a **birth label**. The inbound Flow writes `salesforce` at creation and nothing ever changes it, so the rule returns on every later human edit. The symptom is the worst kind — the page documents a guard that looks correct, the rule is active, and the Case simply never updates.

### Writer guards (only if both sides fire on update)

```javascript
// ServiceNow: skip the integration's own write, allow humans
if (current.getDisplayValue('sys_updated_by') === 'ebond.integration') { return; }
```

The Salesforce Named Credential must authenticate as that same user, otherwise every write looks human. On the Salesforce side the equivalent is `Snow_Sync_Source__c != 'servicenow'`, because the write-back always stamps that value.

## Diagnostic ladder: "the Case never updated"

Stop at the first step that changes the answer.

**1. Isolate the REST call from the rule.** `System Definition → Scripts - Background`:

```javascript
var r = new sn_ws.RESTMessageV2('EBOND Salesforce Case', 'patch_case_test');
r.setStringParameterNoEscape('snow_sys_id', 'THE_32_CHAR_INCIDENT_SYS_ID');
r.setStringParameterNoEscape('subject', 'probe');
r.setStringParameterNoEscape('description', 'probe');
r.setStringParameterNoEscape('number', 'INC0010010');
r.setHttpTimeout(20000);
var resp = r.execute();
gs.info('STATUS=' + resp.getStatusCode());
gs.info('BODY=' + resp.getBody());
gs.info('ERR=' + resp.getErrorMessage());
```

| Result | Cause | Fix |
|---|---|---|
| `200` / `204` + `"success":true` | REST path healthy | The fault is the rule — go to step 2 |
| `405 METHOD_NOT_ALLOWED` | `snow_sys_id` was empty, so the URL ended at `/Snow_Sys_Id__c/` (the collection) and PATCH is illegal there | You passed no parameter. In the **Test** form the `Parameters` box needs `snow_sys_id=…&subject=…&number=…`; the background script supplies them via `setStringParameterNoEscape` |
| `404` | External-ID value matches no Case, or wrong My Domain | Compare the Case's ServiceNow Sys Id with the Incident `sys_id` exactly |
| `400 INVALID_CONTENT_TYPE` | Missing `Content-Type: application/json` HTTP header on the method | Add the header, then re-save |
| `401` | Token expired / client credentials wrong | Click **Get OAuth Token**, then re-check the External Client App key and secret |
| Exception, no status | REST Message or method name does not resolve | Names are case sensitive and must match the instance: `EBOND Salesforce Case` + the method's own Name (`patch_case` or `patch_case_test`) |

**2. Check the rule.** Active; `async`; Update checked / Insert unchecked; no `u_sync_source` test; filter on `u_ebond_sf_case_id`.

**3. Make a NEW edit.** Async rules do not replay past changes. Saving identical text produces no update event, so nothing fires.

**4. Read the log.** `syslog.list` filtered on `EBOND`. `EBOND patch failed NNN` means the rule ran and the HTTP call failed (log the body too). No entry at all means the rule never ran — go back to step 2.

## Content body: placeholders, not literals

The method's **Content** must be the template, never a test string:

```json
{ "Subject": "${subject}", "Description": "${description}", "Snow_Number__c": "${number}", "Snow_Sync_Source__c": "servicenow" }
```

A hardcoded `{"Subject": "Updated from ServiceNow"}` writes the same frozen text on every call, never touches the other three fields, and looks like "the sync is working" in a manual test. Check the endpoint and the Content together — both can be hardcoded at once, and fixing only one still leaves the integration dead.
