# Events Module Guide Content Pattern

## Required sections (add after `## Contents`)

| Section | Heading | Purpose |
|---------|---------|---------|
| Event tables | `## Key Tables & Breadcrumbs` | em_event, sysevent_register, sysevent_email_action, sysevent_queue, em_mapping_rule, em_alert with breadcrumb paths |
| Event flow | `## How Events Flow Through the System` | Mermaid diagram: producer → em_event → scheduled job → event/alert rules → alert/email/flow/record |
| When to use | `## When to Use Events — Decision Guide` | Decision table: fan-out, context passing, async vs single-reaction sync, sync validation, high-volume |
| Events vs Flow | `## Events vs Flow — Which One for Email?` | Side-by-side table + decision rule table |
| Many consumers | `## Many consumers — what can react to a single event?` | Consumer table + fan-out steps |
| Quick lab | `## Fire a Custom Event (Quick Lab)` | Register event, fire via gs.eventQueue(), create notification, test |
| Common mistakes | `## Common Mistakes` | sys_id vs name, unregistered event, BR on em_event, custom columns, high-volume loop |

## Key facts (verify per instance)

- **em_event**: stores every event, status = Ready → processed → consumed. Scheduled job "Event Management Process events" runs every 5 seconds.
- **sysevent_register**: Event Registry — event must be registered before firing or consuming.
- **sysevent_email_action**: Event-based email notification. generationType = event, eventName = name string (not sys_id).
- **gs.eventQueue('<event_name>', current, parm1, parm2)**: fires event asynchronously from business rule.
- **eventParm1WithRecipient: true**: sends email to the address in parm1.
- **Do not add custom columns to em_event** — store extra data in Additional information field.
- **Business rules on em_event do not run** — event injection uses REST URL where BRs don't run.
- **Email only for low-volume sources** — use script/SNMP/MID Server for high volume.

## Common mistakes table

| Mistake | Why it fails | Fix |
|---------|--------------|-----|
| Notification references event by sys_id | Matches on name string only | Use event_name from sysevent_register |
| Event not registered before firing | Nothing consumes | Register in sysevent_register first |
| Business rule on em_event | REST URL injection, BRs don't run | Use event rules / alert rules |
| Custom columns on em_event | Not supported, breaks upgrades | Use Additional information field |
| High-volume event loop | Floods 5s processor | Use custom queue (sysevent_queue) |

## Mermaid diagram notes

Flow TD: producer → em_event(status Ready) → scheduled job every 5s → event rules/alert rules → alert/email/flow/record → em_event(status Processed/Consumed).