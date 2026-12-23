# CMDB Field Placement Decision (cmdb_ci vs Model Table)

When documenting a new CI attribute, decide where it lives before writing the dictionary change.

## Decision Table

| Place on | Use When | Example Fields | IRE Usable? |
|----------|----------|----------------|-------------|
| `cmdb_ci` (base) | Every CI class needs it; used in IRE identification, CMDB Health completeness, or cross-class reporting | `name`, `serial_number`, `asset_tag`, `location`, `data_source`, `install_status` | Yes — on the CI hierarchy |
| Model table (`cmdb_model` / `cmdb_hardware_product_model`) | Describes a hardware/software model only; not every CI instance | CPU type, RAM, form factor, vendor, model number, warranty term | No — IRE identifies CIs, not models |
| Specific CI subclass | Only one CI class needs it; inherits from `cmdb_ci` | `ip_address` (server), `port` (database) | Yes — on that subclass hierarchy |

## Rule of Thumb

> If every CI (server, network device, database, application) needs the field → put it on `cmdb_ci` or extend the appropriate class.
> If only a specific model/class needs it → put it on the Model table or extend that class.

## Why It Matters

- Fields used in identification rules (serial number, MAC, hostname + DNS) **must** be on `cmdb_ci` (or inherited) so IRE can match across all CI classes.
- Model-table fields cannot be identification criteria — IRE identifies the CI record, not the model.
- Dictionary changes on `cmdb_ci` cascade to all extending classes — test in sub-prod first.

## Cross-Reference

See procedure step 5 in SKILL.md: "CMDB / IRE documentation patterns — New field placement."

## Dot-Walk Syntax — CI Attribute vs Model Attribute

A CI record references its model via `cmdb_ci.model` → `cmdb_model`. To read a model attribute from a CI record, dot-walk through the reference:

**Server-side (GlideRecord / Business Rule / Script Include):

```javascript
var ci = new GlideRecord('cmdb_ci_computer');
ci.get('some_sys_id');
gs.print(ci.getValue('hostname'));              // CI attribute — direct field access
gs.print(ci.getValue('model.model_number'));    // Model attribute — dot-walk
gs.print(ci.getValue('model.manufacturer.name'));// Model attribute — dot-walk through reference
```

**Form / UI Policy condition:**

```
model.model_number IS [ISR-4331]
model.cpu_type CONTAINS [Xeon]
```

**Structure:**

```
cmdb_ci_computer (WEB01)
  ├─ hostname = WEB01            ← CI attribute (instance-specific)
  ├─ serial_number = SN-12345    ← CI attribute (instance-specific)
  ├─ u_slots = 2                 ← CI attribute (custom)
  ├─ model → cmdb_model record   ← reference to model
  │    ├─ model_number = ISR-4331   ← Model attribute (shared)
  │    ├─ manufacturer = Cisco       ← Model attribute (shared)
```

**Key distinction:** CIs of the same model share one model record (shared model attributes) but each has its own CI attributes (hostname, serial number, custom fields).
