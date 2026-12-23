---
name: servicenow-docs
description: Maintain the ServiceNow Learning repository and guides.
version: 1.0.0
author: opencode
license: MIT
tags: [docs, jekyll, servicenow]
related_skills: []
---

# ServiceNow Docs Maintenance

## When to Use
Use this skill when adding new modules, updating guide content (quizzes, videos, ToCs), modifying site-wide navigation, or appending appendices/sections to existing guides for the ServiceNow Learning repository.

## Procedure

1. **Content Update**:
   - Use `read_file` (without pagination) to get the full file content before modifying.
   - **Quiz Updates**: When updating answers, always strip existing `<details>` tags from the Quiz section before appending new ones to prevent duplication.
   - **Video Embeds**: Use `<iframe src="https://www.youtube.com/embed/<ID>">` wrapped in a centered `div` for visual players. Always provide a markdown fallback link.
   - **ToC Sync**: After editing a guide, update the `## Contents` section at the top of the file.

## Restructure a Guide with Progressive Disclosure

Use this pattern when a guide has grown into one dense reference wall (~100 flat ToC entries, repeated "Deep Dive:" headings, newest material bolted at the end) and a beginner can't tell what to read first.

1. **Front-load a glossary** — define CI, CMDB, MID Server, ECC Queue, Shazzam, IRE, FBD, Schedule (8 terms max) in a plain table before any configuration content. Link jargon on first use instead of making readers infer it.
2. **Add a Part 0 "Start Here" lab** — one guaranteed early win: discover one IP, confirm a CI in the CMDB, prove File-Based Discovery executed on the target (~30 min). Put it before any theory so the learner gets a visible result first.
3. **Number every heading** (e.g. 2.4 Credentials, 3.4.1 How filtering works) so cross-references and "you are here" links work.
4. **Group into numbered Parts** with type + time in the Contents table: Concept / Task / Reference + estimated minutes + "why it matters" line. Example Parts: 0 Start here (Lab), 1 Understand the model (Concept), 2 Set up Discovery (Task), 3 Run/verify/prove (Task+Lab), 4 Troubleshoot & operate (Reference), 5 Advanced deep dives (collapsed), 6 Quick reference (collapsed).
5. **Collapse advanced sections** by default (Parts 5–6) — specialist tuning (MID architecture, affinities, pattern customization) that most readers don't need on first pass.
6. **Move appendices off-page** — IntegrationHub & e-Bonding, SGC/OpenTelemetry, SLAs, exam prep, official resources, related guides become linked appendices (A–F) rather than inline sections that interrupt the core flow.
7. **Add micro-quizzes** after each major section (3–5 questions in `<details>` answers), not one end-of-page quiz after 15,000 words.
8. **Add prev/next navigation** at the bottom of every numbered section ("Next: 3.8 Credentials ◀ Prev: 2.9 Key system properties").
9. **Add a hidden rationale block** — HTML comment (`<!-- ... -->`) under Reading paths explaining why numbering skips and a TL;DR bullet of what each part covers. It stays in source but doesn't render.
10. **Rebuild `## Contents` from actual headings** — don't hand-maintain. Verify every ToC link resolves to a real heading ID on the live page (fetch, grep `id="..."`, grep `href="#..."`, `comm -13` to find broken links).
11. **Remove debug headings** — strip `[NEW-<date>]`, `[NEW-Nov242026]`-style markers from headings; replace with a small "Updated <Month> <Year>" badge and a "last reviewed against release X" line.

2. **Site-Wide Navigation**:
   - When adding new modules, update all four navigation surfaces:
     - `index.md` — add a module card to the card grid
     - `README.md` — add a row to the module table, the Repository Structure tree, and the Module Quick Reference table
     - `getting-started/index.md` — add a row to the module comparison table
     - `_layouts/default.html` — update the sidebar and top nav
   - Update any cross-links in `getting-started/*.md` files to ensure navigation consistency.

4. **Appending appendices or sections to existing guides**:
   - When adding a new appendix or standalone section to an existing guide (e.g., IntegrationHub & e-Bonding to Discovery), insert it between the last content section and the `## Official Learning Resources` section, or before `## Visual & Video Guides` if no learning-resources section exists.
   - Use a clear `## Appendix: <Topic>` heading so it appears in the ToC.
   - Do not split the guide into multiple files just to add a section — keep appendices inline in the same guide file.
   - Update the `## Contents` ToC at the top of the file to include the new appendix.

5. **CMDB / IRE documentation patterns** (recurring on CMDB guide updates):
   - **New field placement** — decide `cmdb_ci` base vs Model table (`cmdb_model` / `cmdb_hardware_product_model`) before writing the dictionary change:
     - `cmdb_ci` when every CI class needs the field AND the field is used in IRE identification, CMDB Health completeness, or cross-class reporting. Fields on `cmdb_ci` cascade to all subclasses.
     - Model table when the attribute describes a hardware/software model only (CPU type, RAM, warranty term, vendor model number) — not every CI instance.
     - Never put model-specific attributes on `cmdb_ci` — they bloat every CI form and distort CMDB Health completeness.
   - **New CI class/table** — two supported paths; both observe IRE only if the table extends `cmdb_ci`:
     - CI Class Manager (All > Configuration > CI Classes): create class extending `cmdb_ci`. Automatically registered, visible in CI List / CI Classes / CMDB Health.
     - sys_db_object Tables (All > System Definition > Tables): create table with Extends table = `cmdb_ci`, then manually register in CI Class Manager for visibility.
     - Which path observes IRE: both, provided `Extends table = cmdb_ci`. IRE is driven by the `cmdb_ci` hierarchy, not by the creation tool.
   - **IRE invocation from a CI form** — manual edits bypass IRE by default (IRE runs on inbound Discovery/Import/SGC, not UI saves). Force re-identification via:
     - UI Action / Identify related link on the CI form (one-off).
     - After-update Business Rule on `cmdb_ci` (or subclass) calling the Identification API when `serial_number`, `name`, `dns_domain`, or `mac_address` change.
     - Scheduled Job for bulk remediation (not per-form).
   - **Field-specific reconciliation precedence** — different sources can own different fields on the same CI record. Do not pick one source to win all fields on a table.
     - Example: `cmdb_ci_computer` where SCCM = priority 100 owns `name`, Soroc = priority 200 owns `serial_number`, Discovery = priority 300 owns everything else.
     - Configure each reconciliation rule with its source, target table, priority, and the specific fields it owns. Losing sources' values are discarded per-field.
   - **Data refresh / staleness rules** — reconciliation is priority-based, not time-based, by default. A stale value from priority-100 beats a fresh value from priority-200.
     - Configure staleness-aware refresh per reconciliation rule (not per table): set Refreshable = true and a stale threshold (e.g., 90 days).
     - Use strict priority for identity fields (serial number, name); staleness-aware only for non-identifying attributes to avoid ping-pong.
   - See `references/cmdb-field-placement.md`, `references/cmdb-ire-precedence.md`.

6. **TSOM / Telecom discrepancy audit** (recurring on CMDB guide updates for telecom service providers):
   - Four discrepancy types, each with examples and ServiceNow-endorsed prevention:
     1. **Inventory-to-CMDB mismatch** — OSS/BSS inventory (ONTs, circuits, SIMs) doesn't match `cmdb_ci` / `cmdb_ci_network` / `sn_tsom_network_element`. Fix: CMDB Health + Data Manager, IRE identifier rules on `cmdb_ci_network`, transform map syncing inventory lifecycle to `cmdb_ci.install_status`, Flow Designer provisioning hooks.
     2. **Circuit topology / termination mismatch** — `cmdb_rel_ci` paths don't match actual SD-WAN/MPLS topology. Fix: Discovery/Service Mapping patterns populating `cmdb_rel_ci`, telecom-specific CI Relationship Types (keep stable — renaming breaks references), periodic reconciliation job comparing `sn_tsom_circuit` terminations to `cmdb_rel_ci` paths.
     3. **Service-to-resource alignment (CSDM gap)** — `sn_tsom_service` / `cmdb_ci_service` not `Realized by::Realizes`-linked to delivery CIs. Fix: CSDM design pattern, CMDB Health correctness dashboards for orphaned services, Service Mapping ADM, mandatory service→resource mapping in activation Flow Designer.
     4. **SD-WAN discrepancy audit** — vManage-discovered edges with no `cmdb_ci_network` CI, decommissioned edges still `production`, overlay path vs `cmdb_rel_ci` stale. Fix: Discovery/Service Mapping to vManage/vSmart, IRE on serial/device ID/mgmt IP, CMDB Health dashboards filtered for SD-WAN class, periodic vManage-vs-CMDB reconciliation job routed to Data Manager, Flow Designer create/retire on provision/decommission.
   - See `references/tsom-discrepancy-audit.md`.

7. **HRSD Roles & Role Containment** (recurring on HRSD guide updates)

ServiceNow roles can **contain** other roles — anyone with the containing role inherits all capabilities of the contained role, transitively. This is the root cause of the most common HRSD security misconfiguration.

### How role containment works
- **Role contains role:** If Role A contains Role B, a user with Role A automatically has Role B's capabilities.
- **Grant flow:** Granting access to a role also grants access to every role that role contains.
- **Where configured:** User Administration > Roles > open a role > **Contains Roles** tab > move roles between Available and Collection columns.

### Default containment that creates an HR security risk
When the HR Core / HRSD plugin (`sn_hr_core`) activates:
- **HR Administrator (`sn_hr_core.admin`)** is contained in **System Administrator (`admin`)** — every IT System Administrator automatically has full HR Administrator access (salary, medical info, all HR cases/profiles via forms, lists, UI).
- Only the HR Administrator (`sn_hr_core.admin`) can assign scoped HR roles.
- Lifecycle Events Administrator (`sn_hr_le.admin`) is part of/contained in HR Admin (`sn_hr_core.admin`) when Lifecycle Events is active.

### Recommended end state (security best practice)
After HRSD system configuration is complete:
1. **Assign `sn_hr_core.admin` to at least two dedicated HR administrators.** The base system enforces a minimum admin count (property `sn_hr_core.min_admin_count`, default `2`) so you cannot accidentally delete your only HR admin. If only one person has the HR admin role and is deactivated, no one can perform HR admin duties.
2. **Remove `sn_hr_core.admin` (and `sn_hr_le.admin`) from the `admin` role.** Prevents IT System Administrators from viewing sensitive HR information.
   - Navigate to **User Administration > Roles > admin > Contains Roles > Edit**.
   - Highlight `sn_hr_core.admin` (and `sn_hr_le.admin`) in the Contains Roles List and move them to the Collection column.
   - Click **Save**, then log out and log back in for the change to take effect.
3. **Re-point scheduled jobs.** The base system still requires an `admin` user to run scheduled jobs. Change the **Run as** field on each HR scheduled job to a dedicated user with the HR admin role.
4. **Validate System user context.** The `system` user inherits `admin`. Removing HR admin from `admin` removes it from `system` too — validate any customizations/business rules running as `system`.

### Key HRSD roles
| Role | What it can do | Contained in |
|------|---------------|--------------|
| `sn_hr_core.admin` (HR Administrator) | Assign any HR role; view/create/edit HR cases and HR profiles (incl. salary); access HR Administration, dashboards, reports; associate users to HR roles/groups/skills | `admin` (by default — remove after setup) |
| `sn_hr_le.admin` (Lifecycle Events Admin) | Manage Lifecycle Events groups, roles, UI config, dashboards; onboarding/offboarding journeys | `sn_hr_core.admin` |
| `sn_hr_pa.admin` (HR Performance Analytics Admin) | HR PA content packs, PA properties, Admin Console, dependency assessment | `sn_hr_core.admin` |
| `hr_case_agent` / `hr_case_admin` | HR case read/write on `sn_hr_core_case` | — |
| `hr_profile_agent` / `hr_profile_admin` | HR profile read/write on `sn_hr_core_profile` (sensitive: salary, benefits, medical) | — |

### Common HRSD role mistakes
| Mistake | Symptom | Fix |
|---------|---------|-----|
| Leaving `sn_hr_core.admin` inside `admin` | Every IT admin can see salary and HR cases | Remove HR admin from `admin` after setup |
| Only one HR admin | No one can assign HR roles if that person leaves/is deactivated | Maintain ≥ 2 active HR admins (`sn_hr_core.min_admin_count`) |
| Storing sensitive HR data in `sys_user` | IT admins and broad roles can read private HR data | Use `sn_hr_core_profile` (HR Profile) instead |
| Forgetting scheduled-job `Run as` after removing HR admin from `admin` | HR scheduled jobs fail or lose access | Re-point Run as to a dedicated HR admin user |

3. **Site-Wide JS/CSS Feature (e.g., TTS read-aloud)**:
   - Place the feature script in `assets/js/<feature>.js`, self-invoking IIFE, gated on `window.speechSynthesis` or equivalent API presence.
   - Add styles to `assets/css/style.scss` (the Jekyll SCSS source, not a plain `.css`).
   - Include the script in `_layouts/default.html` just before `</body>` so every page inherits it.
   - Persist user prefs (on/off, voice, rate, volume) in `localStorage` with a namespaced key so settings survive reloads.
   - Make content clickable for jump-to: add `data-tts-index` on block elements, ignore clicks on links/buttons/inputs **and on `summary`/`details`** (a parent-block click handler that calls `preventDefault()` swallows the native `<details>` toggle, silently killing quiz/mnemonic expansion — see the web-tts-accessibility skill for the guard).
   - **Voice dropdown**: `speechSynthesis.getVoices()` loads asynchronously in Chrome. Never call it once at init — always poll with `setTimeout` retry (up to 10x at 500ms) until `voices.length > 0`, then call `populateVoices()`. Do NOT set `synth.onvoiceschanged = null` after assigning it — that wipes the handler before voices load.
   - Add a manual "Refresh voices" (↻) button next to the voice dropdown as a user-triggered fallback for browsers where async loading fails.
   - Verify on a deployed page, not just locally — the layout CSS may interact unexpectedly with the feature panel.

3. **New Module Guide Creation**:
   - When adding a module that has no guide yet (e.g., Service Mapping, Discovery), follow the full template:
     - **Create `docs/modules/<module>/<module>-guide.md`** with these sections in order:
       - `## Contents` — auto-updated ToC after writing all sections
       - `## Purpose` — ELI5 explanation and business purpose
       - `## Where to Find It` — navigation breadcrumbs table
       - `## Re-usable Code / Metadata` — scoped app, metadata patterns, re-usable inventory, code snippets
       - `## Out-of-Box Features` — feature table
       - `## Key Table Hierarchy` — table relationships + relationship diagram
       - `## Integrations` — integration table
       - `## Key Fields` — table/field/type/why-it-matters table
       - `## Common Mistakes` — mistake/symptom/fix table
       - `## Deep Dive: <topic>` — worked example with tables/diagrams
       - `## Lab: <step-by-step>` — hands-on walkthrough
       - `## Quiz` — Q&A with `<details>` answers
       - `## Official Learning Resources` — videos + Now Learning + docs links
       - `## Visual & Video Guides` — iframe embeds + fallback links
       - `## Out-of-Box Values & Dropdowns` — choice list values, states, subtypes, identifier rules with table/field references. Verify against your instance — values vary by release. Do not hardcode these in scripts; reference by display value or sys_id.
     - **Create `getting-started/<module>.md`** — shorter interview-prep page with five sections: what you build, OOB features, table hierarchy, reusable code/metadata, integrations + lab + mistakes.
     - **Update navigation** — see Site-Wide Navigation above for all four surfaces.
     - **Update `## Contents`** at the top of the guide file to match the sections written.
     - **Commit and push to `main`**, then verify GitHub Actions Pages deploy is green.
   - **Deployment & Verification**:
     - Commit and push changes to `main`.
     - **Verify Deployment**: Check the GitHub Actions "Deploy to GitHub Pages" run. Do NOT claim the live site is updated until the action is green (build + deploy both ✓). Then verify the *rendered* artifact with a headless browser (see Mermaid pitfalls) — a green deploy does not prove the page looks right.

     - **Verify rendered content**: Fetch the deployed URL with `curl -sL -H "Cache-Control: no-cache"` (busts GitHub Pages' ~10-min HTML cache), confirm HTTP 200, then grep for key new-section strings that must be present and removed markers that must be absent (e.g., new Part 0 heading present; `[NEW-Nov242026]` count = 0). A green deploy proves the build, not that the right content is live.

## Official Exam Alignment — Certification Blueprints

When creating or updating a module guide, always align it with the official ServiceNow certification blueprint from `learning.servicenow.com` (KB articles, e.g., KB0011560 for CIS-ITSM). Third-party study guides are not official — do not cite them.

| Step | Action |
|------|--------|
| 1 | Find the official exam blueprint KB article on `learning.servicenow.com/lxp/en/credentials/`. Search by certification name (e.g., "CIS-ITSM Mainline Blueprint"). |
| 2 | Extract the exam domains table: domain name, weight (%), and sub-topics. |
| 3 | Add an `## Official Exam Alignment` section to the guide with a table mapping each guide section to its exam domain and weight. |
| 4 | List official preparation courses from the blueprint under `## Official Learning Resources`. |
| 5 | Add an "Exam focus" line at the end of each relevant subsection stating the domain number and weight. |

**Note:** HRSD does not have a dedicated mainline CIS exam. HRSD concepts are tested within CIS-CSM (Domain 1: CSM foundational data model — 27%, install base/entitlements/contracts overlap), CSA (Domain 5: Database Management and Platform Security — 30%, data schema/access control/CMDB overlap), and CAD (Domain 1: Designing and Creating an Application — 20%, data model design). Treat HRSD-specific preparation via the HR Service Delivery Essentials training path on Now Learning.

**Exam domains by certification (current):**
- CIS-ITSM: Incident 25%, Problem 15%, Change 25%, Service Catalog 25%, Service Portfolio 5%, CMDB 5%
- CIS-CSM: Data model 27%, Configuration 38%, Case management 17%, Workspace/Portals 8%, Best Practices/KM 10%
- CIS-HAM: ITAM fundamentals 20%, Data integrity 27%, Practical management 30%, Operational integration 18%, Financial 5%
- CIS-Data Foundations: CI class mgmt 15%, IRE 25%, Govern 35%, Insight 15%
- CIS-Discovery: Pattern design 35%, Config 35%, CMDB 15%, Readiness 15%
- CIS-EM: Event overview 7%, Architecture/Discovery 10%, Event config 27%, Alerts/tasks 30%, Sources 16%, Metric Intelligence 10%
- CIS-Service Mapping: Pattern design 30%, Config 20%, Discovery 15%, ML 10%, CMDB 15%, Readiness 10%
- CSA: Platform overview 7%, Instance config 10%, Collaboration 20%, Self-service 20%, Database mgmt 30%, Data migration 13%
- CAD: App design 20%, App UI 20%, Security 20%, Automation 20%, External data 10%, App mgmt 10%

## Mermaid Diagrams

The theme (`jekyll-theme-minimal`) does **NOT** render Mermaid. Without explicit setup every ```mermaid fence shows as a raw code block, and once you add Mermaid it will render an error bomb. Working setup for this repo:

1. **Load Mermaid + convert fences in `_layouts/default.html`**, immediately before `</body>`:
   - Add `<script src="https://unpkg.com/mermaid@10.9.1/dist/mermaid.min.js"></script>`.
   - `mermaid.initialize({ startOnLoad: false, ... })` — **`startOnLoad: true` only scans `<div class="mermaid">` elements, never ```mermaid code fences**, so keep it `false` and do the conversion yourself.
   - On `DOMContentLoaded`, walk `document.querySelectorAll('pre code, code')` (broad — kramdown/rouge wraps fences in nested `div.highlight > pre > code`, so `pre > code.language-mermaid` misses them), detect bodies starting with `flowchart|graph|sequenceDiagram|classDiagram|stateDiagram|gantt|pie|mindmap|requirementDiagram|block-beta|C4Context`, replace the enclosing `<pre>` (or the code el) with `<div class="mermaid">` holding `textContent`, then call `window.mermaid.init(undefined, undefined, document.querySelectorAll('.mermaid'))`.
   - Full working snippet: see `references/mermaid-in-jekyll.md`. Verify rendered output with `scripts/verify-mermaid.py <url|file>` (Python Playwright; reports syntax-error count + saves a screenshot; exit 0 = clean). See that script for its one-time install lines.
2. **Add cache-control meta tags** in `<head>` (`Cache-Control: no-cache, no-store, must-revalidate`, `Pragma: no-cache`, `Expires: 0`) — GitHub Pages serves HTML from a CDN and stale pages mislead you into thinking a fix failed.

3. **Diagram viewer — scrollable fullscreen slideshow.** The layout ships an `enhanceMermaid()` post-process (run after `mermaid.init(...)` resolves and again on `load`): it wraps every rendered `.mermaid` in `.mermaid-scroll` (overflow:auto, so oversized diagrams pan instead of overflowing the page), and when a page has ≥2 diagrams it injects a `.mermaid-slideshow-btn` ("▶ View diagrams as slideshow (N)") plus a hidden `.mm-overlay` fullscreen viewer — ◀/▶ buttons, ←/→ keys, Esc to close, live "n / N" counter, scrollable `.mm-stage`; clicking any diagram opens it. Skip this on the dedicated `getting-started/tsom-diagrams.md` page (its root `.diagram-slideshow` owns its own nav) to avoid a double viewer. Verify with Playwright: button present, click opens `.mm-overlay.open`, counter "1 / N", ArrowRight advances to "2 / N", Esc closes.

Diagram-type guidelines:
- **Table hierarchy**: `graph TD` with subgraphs for base/child/related tables. Style base tables with a distinct color.
- **Lifecycle/state**: `stateDiagram-v2` for record lifecycle (Incident, Change, Asset, etc.).
- **Process flow**: `flowchart TD` / `flowchart LR` for multi-step processes (Discovery PCIE phases, Event → Incident flow).
- **Always include an "Exam focus" line** after the diagram stating which exam domain it supports and the weight.

## ITOM / MID Server & Discovery content

When writing or expanding ITOM, MID Server, or Discovery content, start from `references/mid-server-and-discovery.md` — it holds the verified facts, exact table/breadcrumb names, capacity math, and monitoring thresholds (one-MID-per-host rule and why, VM support + hardware/network minimums, Windows 10/11 unsupported, Mac-as-target classification, MID clustering for load balancing, discovery debugging via ECC Queue/logs/ports). Keep every claim tied to a cited ServiceNow doc or KB, and give exact navigation paths, table names, and numeric thresholds rather than generalities — this user wants operational depth, not an overview.

## Style Guide (Interview-Ready):
   - Content must focus on **Business Value + Technical Mechanism**.
   - Use "Interview Insights" callouts that explain *why* a feature is used and *how* to describe it to a recruiter (e.g., "I use X to achieve Y, which results in Z").

## Standard Cross-Cutting Sections (every module guide)

The user expects these on **every** module guide, kept consistent across all of them:

| Section | Must contain |
|---|---|
| `## Goals, Benefits & Key Metrics` | Table: goal / benefit / KPI / example target. At least 6 metrics per module (e.g. ITSM first-time-resolution rate, MTTR, MTBF, SLA compliance %). |
| `## Core Concept Diagrams` | 3+ Mermaid diagrams illustrating the module's core flows/state/hierarchy (see Mermaid section). |
| `## Prerequisites & Setup` | Plugins/scoped apps, guided setup, system properties, cross-module dependencies, ACLs on core tables, breadcrumbs to enable in order. |
| `## SLAs, Dashboards & Workspaces` | `task_sla` usage + typical SLA metrics; OOTB dashboards; OOTB workspaces with breadcrumb paths. |
| `## Related Guides` | Cross-links to sibling module guides **and** back to the matching `getting-started/<module>` page (and the capabilities page where one exists). |

**Routing/coverage reference (verify per instance):** `task_sla` is the SLA table across all task-driven modules; AI has no native `task_sla` (governance via AI Control Tower metering). OOTB workspaces: ITSM Service Operations Workspace, CSM CRM Workspace, FSM Field Service Management Workspace, HRSD HR Service Delivery Workspace, HAM Hardware Asset Workspace, CMDB Workspace, TSOM Workspace, ITOM Cloud Operations Workspace.

## REST Integration Documentation (recurring on CMDB guide updates)

When a module guide documents sending or receiving CI data via REST, cover both supported patterns and the authentication setup:

**RESTMessageV2 vs IntegrationHub REST Spoke — decision table:**

| | RESTMessageV2 (`sn_ws.RESTMessageV2`) | IntegrationHub REST Spoke |
|---|---|---|
| What it is | Server-side API for REST calls from scripts (Business Rules, Script Includes) | Low-code spoke for REST-based integration flows in Flow Designer |
| Best for | Custom logic, dynamic endpoints, custom error handling, one-off callouts | Reusable flows, non-developer maintenance, scheduled pulls |
| Where configured | System Web Services > REST Messages (`sys_rest_message`) | IntegrationHub > Spokes > REST Message Spoke |
| Authentication | Set on the REST Message record (Basic, Bearer, OAuth, API Key) | Set on the Spoke / connection configuration |
| Response handling | Parsed in script: `response.getBody()`, `response.getStatusCode()` | Mapped via output variables in Flow Designer |

**Authentication — where it is set up and how:**

Authentication is configured **once on the REST Message / Spoke**, not per call. All calls inherit it.

| Auth type | RESTMessageV2 (System Web Services > REST Messages) | IntegrationHub REST Spoke |
|---|---|---|
| Basic Auth | Authentication type = `Basic`; enter username/password, optionally select a credential record | Connection or spoke input: Basic; enter credentials |
| Bearer Token | Authentication type = `Bearer Token`; paste token or reference a credential | Connection or spoke input: Bearer Token |
| OAuth 1.0 / 2.0 | Authentication type = `OAuth`; configure consumer key/secret, token, signature method | Connection or spoke input: OAuth |
| API Key | Authentication type = `None` + `message.setRequestHeader('X-API-Key', value)` in script | Connection or spoke input: API Key header |

> Store secrets in **System Definition > Secrets** (Credential record), never hard-coded in the REST Message or script.

**End-to-end example pattern (collapsible by default):**

Use `<details><summary>...</summary>` for worked examples so the page stays scannable:

```
<details>
<summary>Example: <one-line description></summary>

**Scenario:** <one-line scenario>

**Steps:**
1. Create the REST Message — Name, Endpoint, HTTP method, Authentication type
2. Add request headers (e.g., `Content-Type: application/json`)
3. Create the calling script (Business Rule / Flow) — build payload, `new sn_ws.RESTMessageV2('<name>')`, `setRequestBody()`, `execute()`, check `response.getStatusCode()`
4. Test — insert a CI / trigger the flow, check System Log

</details>
```

**Key differences to remember:**
- Use **RESTMessageV2** when you need code-level control (Business Rules, Script Includes, dynamic endpoints, custom error handling).
- Use **IntegrationHub REST Spoke** when you want a low-code, reusable flow operations teams can maintain without JavaScript.
- For CMDB **inbound** (external → ServiceNow), prefer Service Graph Connector or Import Set + Transform Map over pushing via REST, so IRE and reconciliation run natively.

See `references/cmdb-rest-integration.md`.

## Sourcing ServiceNow documentation text

The docs reader at `servicenow.com/docs/r/...` is a cross-origin FluidTopics SPA: the page body stays at
"Loading application…", the reader's own frame is empty, `web_extract` cannot reach it, and the
`/docs/api/khub/documents/<contentId>` endpoints return 404 (the `/api/khub/maps` index does answer, so the
API is live — document bodies are simply gated). Do not burn turns trying to crack it.

**Working method:** search instead of fetch. The search backends (`exa`, `parallel`, `firecrawl`) return the
**verbatim doc body** as the result snippet, and you can tell it is verbatim because it carries the docs'
own metadata headers (`ft:locale`, `ft:publication_title`, `ft:clusterId`). Quote from that, and cite the
real doc URL so a reader can verify in one click. One search per fact is usually enough; a second search
per page is usually needed to reach the specific section.

**When a model or an AI Overview hands you a summary of these pages, verify the specific claims before
trusting them.** Two failure modes observed: an AI Overview can be substantially right while still
useless for citation, and a model can cite a real source whose *content does not support the inference*
(e.g. citing a research-quality ranking to justify an event-*volume* claim — the ranking measures
reputation, not counts). If a claim rests on a PDF ranking, download the PDF and extract it
(`pdftotext -layout`) rather than trusting the snippet: that is the difference between "a source exists"
and "the source says this".

## Pitfalls

- **Audit rendering, not just the deploy, before claiming a page is fixed.** 50 pages, ~840 tables, ~113 diagrams: run `references/render-audit.md` (Playwright DOM checks + Mermaid `parse()` on the md source). A green Pages run proves the build, not the rendering.
- **A mis-indented closing fence merges two code blocks.** A ```` ``` ```` with leading spaces does not close the block, so the next diagram/fence is swallowed into it and the merged text fails to parse as one giant diagram (symptom: one diagram missing, one error bubble, and following headings/tables rendered as code). Grep `^[ ]+```` before blaming Mermaid syntax.
- **Mermaid inside a hidden container renders empty.** `display:none` ancestors (slide decks, tabs) give Mermaid no width: the SVG comes out 16×16 or as an error bubble. Hide with `visibility:hidden; height:0; overflow:hidden` instead, or re-render when the container becomes visible.
- **`\|` inside an inline code span renders a visible backslash.** Table-cell pipe escaping works in plain text only; inside `` `code` `` kramdown keeps the `\`. Rewrite the cell (`A OR B`, `type ∈ {…}`) instead of escaping.
- **Every `<details>` holding block markdown needs `markdown="1"`** — not just tables. Bold, code spans, lists and headings all render literally without it; audit by scanning `<details>` bodies for `**`, backticks or a `|---|` row.
- **5–6 column prose tables are unreadable at 780 px** even when they render correctly: every column collapses to ~120 px. Restructure to 3–4 columns rather than adding CSS.

- **Verify WHICH repo/workflow publishes a live URL before editing its markdown.** A GitHub Pages site can be backed by a different repo than the README you are looking at — e.g. a lab page at `.../EBOND_ServiceNowSalesforce/labs/03-.../` is built from `EBOND_ServiceNowSalesforce/site/labs/*.md`, NOT the sibling `..._RUN` repo's README. Editing the wrong repo (or only a README) leaves the live page unchanged and the change looks like it vanished. Confirm the publish source first: find the repo whose Actions `pages.yml`/deploy job targets that URL, or trace the live page's content back to a source path, before writing.
- **Orphaned pages**: a guide reachable only by URL is a bug to the user. Every module guide must link out to its siblings and back to its `getting-started/<module>` page, and every getting-started page must point at its full guide. Audit with a quick scan for each guide's `## Related Guides` block and a back-link to `getting-started/`.
- **`note right of` is INVALID in `flowchart`/`graph` — it silently rejects the entire diagram** with only a generic "Syntax error in text / mermaid version 10.9.1" bubble. `note` is only valid in `stateDiagram`/`sequenceDiagram`/`classDiagram`. Strip every `note right of X: ...` / `note left of` line from flowchart/graph blocks (put the content in a caption or a commented `%%` line instead). One bad line kills the whole diagram, so a diagram can look 90% correct and still render nothing.
- **Mermaid's error bubble is itself an `<svg>`** — counting SVG elements is NOT proof the diagram rendered. Verify by reading `svg.textContent` for `"Syntax error"` or by screenshotting; a working diagram and an error bomb both produce one `<svg>`.
- **Quote node labels that contain `(`, `)`, `:`, `,`, `/`, `->`, `·`, `—`, `…`, `<br/>`** — e.g. `A["text (with) punctuation"]`. Unquoted special characters can break parsing in Mermaid 10.x.
- **Prefer ASCII in diagram source** (`->` not `→`, `-` not `—`, `'...'` not smart quotes) — smart punctuation pasted from prose is a common silent parse breaker.
- **HTML inside mermaid blocks gets HTML-escaped by Jekyll/kramdown** — `<br/>` inside a mermaid node label becomes `&lt;br/&gt;` in the rendered HTML, and Mermaid cannot parse escaped HTML. A diagram with `<br/>` inside `[]` labels will fail with "Syntax error in text / mermaid version 10.9.1" and render as an error bubble instead of the diagram. Fix: remove all `<br/>` tags from mermaid node labels; use single-line labels instead. If you need line breaks, use two separate nodes or accept wrapping. After editing, verify by fetching the deployed page HTML and checking the mermaid code block still contains raw `<br/>` (not `&lt;br/&gt;`).
- **White text on light fills is unreadable** — mermaid `style` rows set `fill` and `stroke` but not text color. On the site's dark theme, light fills (e.g. `#e1f5fe`, `#fff3e0`) render with default white text, producing invisible text. Fix: add `color:#000` to every `style` row: `style A fill:#e1f5fe,stroke:#01579b,stroke-width:2px,color:#000`.
- **Duplicate heading IDs break TOC links** — two headings with the same text generate the same kramdown slug ID. The second one wins; the first becomes unreachable. Fix: add explicit anchors `{: #unique-id }` after the second occurrence, or rename one heading.
- **Deploy Lag vs. Feature Block**: If an iframe or change is missing on the live site but present on `main`, check the GitHub Actions tab first. Do not misdiagnose this as a Jekyll/Kramdown restriction. GitHub Pages also caches HTML for ~10 min, so even a green deploy can serve a stale page. Verify the deployed bytes by fetching with a unique `?cb=<timestamp>` query param (a distinct cache key), and when the user says "still broken" hand them a `?fresh=1` URL — the `no-cache` meta tags only affect future loads, not the response their browser already cached.
- **Browser-cached static JS/CSS runs old code even when the HTML is fresh.** The `?cb=`/`?fresh=` param busts the HTML, but `<script src=.../tts.js>` is a separate cache entry, so a JS fix can be live on the server yet not run in a returning browser (symptom: "still broken" after a green deploy of a JS change). Fix: version the asset at include time in `_layouts/default.html` — `<script src="{{ '/assets/js/tts.js' | relative_url }}?v={{ site.time | date: '%Y%m%d%H%M' }}">` (same for `site.js`) so each build gets a new URL. When verifying a JS change, disable the cache (Playwright CDP `Network.setCacheDisabled`) or the stale script makes the fix look broken; confirm the served JS via `curl` before concluding.
- **Write-File Pagination Error**: `write_file` refuses to overwrite files that were last read with pagination. Use a full read or `terminal` cat before writing.
- **Table Bleeding**: A markdown table row must be followed by a blank line before any paragraph text. Without the blank line, the paragraph merges into the last table cell and renders inline with the table instead of as a separate block. Always insert a blank line between a closing table row `|` and the next paragraph.
- **Markdown inside `<details>` is not parsed unless the tag carries `markdown="1"`.** This repo's `_config.yml` does not set kramdown `parse_block_html: true`, so a table or `###` heading wrapped in a plain `<details>...</details>` renders as literal pipe text / raw `#` — collapsible "Memory Aids"/FAQ blocks look jumbled. Fix: `<details markdown="1">` makes kramdown parse the inner block as markdown. Inline `<details><summary>…</summary>text` quiz answers are fine without it. When auditing, grep for `<details` and confirm every block that wraps a table or heading carries `markdown="1"`.
- **Manual `## Contents` drifts — rebuild it from headings, don't hand-maintain it.** The top-of-file ToC silently rots: anchors point at deleted sections, and newly added sections never get listed. Regenerate it from the guide's actual headings. kramdown's anchor rule is: lowercase; drop every char outside `[a-z0-9 _-]`; then replace each space with `-`. The safe half: `Goals, Benefits & Key Metrics` becomes `goals-benefits--key-metrics` (the dropped comma leaves two spaces → two hyphens).
- **Never compute a slug from source text when the heading contains an emoji, arrow, or symbol — read the rendered id instead.** Measured on the live site, the same heading produces DIFFERENT ids on different pages: `🎓 Official Learning Resources` rendered as `official-learning-resources` on one guide and as `-official-learning-resources` (leading hyphen) on another; `⚙️ Change Management` kept the U+FE0F variation selector, giving `\ufe0f-change-management`; and an arrow `→` collapses to a SINGLE hyphen (`spoke-ire-…`) while an em dash `—` leaves TWO (`strategy--agentless-…`). So a source-derived guess cannot be trusted for any heading carrying non-ASCII punctuation, and a rule of thumb like "emoji leaves a leading hyphen" is false. The rendered page is the only oracle: fetch it, read the real `id="…"` values, and rewrite the ToC to match.
- **Pin explicit anchors on every emoji heading (`## 🎓 Official Learning Resources {#official-learning-resources}`) and point the ToC at the pinned slug.** This removes the class of bug entirely instead of chasing each emoji's hyphen behaviour. Do it once per heading and the id stops depending on how kramdown strips that particular glyph.
- **A ToC line with no matching heading must be deleted, not left pointing nowhere.** Before removing, grep for the section by keyword: sometimes the content exists as a bold paragraph label (convert `**CI class scoping:** text` into `#### CI class scoping` so the existing link resolves) and sometimes it was never written (delete the ToC line — a ToC that promises unwritten sections is worse than a shorter one).
- **TOC link auditing procedure** — to verify every `## Contents` link resolves to an actual heading on the live page:
  1. `curl -s -H "Cache-Control: no-cache" <page-url>` to fetch the deployed HTML.
  2. Extract all heading IDs: `grep -o 'id="[^"]*"' | sed 's/id="//;s/"//' | sort -u`
  3. Extract all TOC link targets: `grep -o 'href="#[^"]*"' | sed 's/href="#//;s/"//' | sort -u`
  4. Find broken links: `comm -13 /tmp/live_ids.txt /tmp/live_links.txt` (links with no matching heading ID).
  5. Find unused IDs: `comm -23 /tmp/live_ids.txt /tmp/live_links.txt` (headings with no TOC link — informational, not necessarily an error).
  6. Fix each broken link by updating the TOC href to match the actual generated ID, or add `{: #explicit-id }` to the heading and point the link at it.
- **Manual CI edits bypass IRE** — documenting that a CI was "updated" on a form is not enough; IRE only runs on inbound Discovery/Import/SGC. Any procedure that writes identifying fields outside those channels must explicitly invoke IRE (UI Action Identify, after-update Business Rule, or Scheduled Job), or duplicates will accumulate.
- **IRE identification fields must live on `cmdb_ci` (or inherited subclass), never only on a Model table.** A field that exists solely on `cmdb_model` / `cmdb_hardware_product_model` cannot be used as an identification criterion — IRE identifies the CI record, not the model. Document the field-placement decision before the dictionary change.
- **Relationship type renaming breaks `cmdb_rel_ci` references** — `cmdb_rel_ci.type` references the relationship type name by string. Renaming an OOB or user-defined type severs existing links and Service Maps. Deactivate and create new, or bulk-update `cmdb_rel_ci` rows, instead of renaming.
- **Deleting CIs instead of retiring** — hard-delete on `cmdb_ci` does not cascade-delete `cmdb_rel_ci` rows, leaving orphaned relationships and broken incident/problem references. Document `install_status = retired` as the required pattern, never delete.
- **Data source precedence conflicts produce silent wrong-wins** — without per-field reconciliation rules, the last write wins and the highest-priority source always beats a fresher lower-priority source. Document the field-owner matrix (which source owns which field) rather than a single table-wide winner.
- **Staleness-aware refresh causes ping-pong** — enabling Refreshable on two sources for the same field can make them overwrite each other alternately. Use strict priority for identity fields; staleness-aware only for non-identifying attributes with a documented stale threshold. The top-of-file ToC silently rots: anchors point at deleted sections, and newly added sections (e.g. `Core Concept Diagrams`, `Goals, Benefits & Key Metrics`, `SLAs, Dashboards & Workspaces`) never get listed. Regenerate it from the guide's actual `##` headings. kramdown's anchor rule: lowercase; drop every char outside `[a-z0-9 _-]`; then replace each space with `-`. Because `&`, `/`, `(`, `)`, and an em-dash `—` are dropped but their surrounding spaces are not, `Goals, Benefits & Key Metrics` becomes `goals-benefits--key-metrics` and `📺 Visual & Video Guides` becomes `-visual--video-guides` (double hyphen / leading hyphen are correct). Verify before trusting: fetch the deployed page, collect its real `<h2 id="...">` values, and assert every local anchor exists in that set.
- **Node id reused as a subgraph/cluster id aborts the diagram.** `subgraph X[...]` where `X` is also a node makes Mermaid treat `X` as its own parent and reject the whole diagram. Give each cluster a distinct id from every node.
- **Manual CI edits bypass IRE** — documenting that a CI was "updated" on a form is not enough; IRE only runs on inbound Discovery/Import/SGC. Any procedure that writes identifying fields outside those channels must explicitly invoke IRE (UI Action Identify, after-update Business Rule, or Scheduled Job), or duplicates will accumulate.
- **IRE identification fields must live on `cmdb_ci` (or inherited subclass), never only on a Model table.** A field that exists solely on `cmdb_model` / `cmdb_hardware_product_model` cannot be used as an identification criterion — IRE identifies the CI record, not the model. Document the field-placement decision before the dictionary change.
- **Relationship type renaming breaks `cmdb_rel_ci` references** — `cmdb_rel_ci.type` references the relationship type name by string. Renaming an OOB or user-defined type severs existing links and Service Maps. Deactivate and create new, or bulk-update `cmdb_rel_ci` rows, instead of renaming.
- **Deleting CIs instead of retiring** — hard-delete on `cmdb_ci` does not cascade-delete `cmdb_rel_ci` rows, leaving orphaned relationships and broken incident/problem references. Document `install_status = retired` as the required pattern, never delete.
- **Data source precedence conflicts produce silent wrong-wins** — without per-field reconciliation rules, the last write wins and the highest-priority source always beats a fresher lower-priority source. Document the field-owner matrix (which source owns which field) rather than a single table-wide winner.
- **Staleness-aware refresh causes ping-pong** — enabling Refreshable on two sources for the same field can make them overwrite each other alternately. Use strict priority for identity fields; staleness-aware only for non-identifying attributes with a documented stale threshold.
