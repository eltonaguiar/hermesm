# Portals & UI Builder Content Pattern

## Required sections

| Section | Heading | Purpose |
|---------|---------|---------|
| Two stacks | `## The two portal stacks — choose the right one` | Service Portal (AngularJS) vs UI Builder/Next Experience comparison table |
| Service Portal deep dive | `## Service Portal (classic) — deep dive` | Architecture tables, page anatomy, widget anatomy, themes, route maps |
| UI Builder deep dive | `## UI Builder / Next Experience — deep dive` | What UI Builder is, pages/variants/audiences, components + data resources, Configurable Workspaces, page URLs |
| Employee Center | `## Employee Center (Employee Service Portal)` | Modern employee portal on Next Experience, topics, mega menu, Employee Center Pro licensing |
| OOB portals catalog | `## Out-of-the-box portals catalog` | Table of portals with audience, use, stack |
| Decision guide | `## Decision guide — which portal, which stack` | Decision table by use case |
| Governance & pitfalls | `## Governance & best practices` / `## Common pitfalls` | Audience-first, don't fork OOB, upgrade testing, widget reuse trap |

## Key facts

- **Service Portal** = AngularJS 1.x, sp_* tables, Widget Editor/Page Designer. `sp_portal`, `sp_page`, `sp_widget`, `sp_instance`, `sp_page_route_map`, `sp_theme`.
- **UI Builder** = Seismic web components, Next Experience runtime. Pages, page variants, components, data resources (GraphQL/REST/Transform).
- **Page variant** = same URL, different content per audience (user criteria + order).
- **Widget vs component**: classic sp_widget does NOT run in UI Builder — different runtimes, no reuse.
- **Employee Center** = Next Experience-based employee front door (IT/HR/Facilities/Legal/Procurement). Employee Center Pro = licensed add-on.
- **Page route maps** (classic) vs **Page Variants** (Next Experience) — not interchangeable.

## Mermaid diagram notes

Page → Container → Row → Column → Widget Instance → Widget (Service Portal). Page → Variant selection by Audience → Variant → Components + Data Resources (UI Builder).