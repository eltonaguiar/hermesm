---
description: Use when creating or editing ServiceNow module guides.
name: servicenow-module-guides
category: web
version: 1.4
author: Hermes Agent
license: private
metadata:
  hermes:
    tags:
      - servicenow
      - module-guides
      - jekyll
      - github-pages
      - mermaid
      - documentation
    related_skills:
      - service-now-learning-site
---

# ServiceNow Module Guides — Module Guide Creation

## When to Use

Create, edit, or expand a ServiceNow module guide in `eltonaguiar/ServiceNow_Learning_TSOM-_CSM_FSM_SalesCRM_HAM_ITSM`. Each module guide lives at `docs/modules/<module>/<module>-guide.md` and follows a consistent structure. Use this skill when adding a new module guide, expanding an existing guide with missing sections, or fixing guide structure and cross-linking.

## Procedure

### 1. Verify the repo state

```bash
cd C:/Users/zerou/AppData/Local/hermes/cache/tsom_repo
git status --short
git log --oneline -3
git fetch origin
git log origin/main --oneline -1
```

If local `main` is behind `origin/main` or the working tree has uncommitted changes from a prior session, reset first:

```bash
git reset --hard origin/main
```

Pages deploys from `origin/main` via a workflow on push — never edit on a stale or dirty clone.

### 2. Create or edit a module guide

File location: `docs/modules/<module>/<module>-guide.md` (e.g., `docs/modules/itsm/itsm-guide.md`).

**Front matter:** Top-level module guides (one per module, e.g. `itsm-guide.md`, `cmdb-guide.md`) have NO front matter. Topic guides under existing module directories (e.g. `scripting/angular-guide.md`, `ai/javascript-reference.md`, `scripting/gliderecord-guide.md`) MAY include a front matter block with `Agent`, `Date`, `Module`, `App`, `Confidence`, `Source` fields — follow the pattern of existing topic guides in the same directory.

**Required sections** (in order):

| Section | Heading | Required? |
|---------|---------|-----------|
| Purpose | `## Purpose` | Yes |
| Where to Find It | `## Where to Find It` | Yes — breadcrumb table with breadcrumb paths |
| Prerequisites & Setup | `## Prerequisites & Setup` | Yes — plugins, guided setup, system properties, ACLs, breadcrumbs order |
| Goals, Benefits & Key Metrics | `## Goals, Benefits & Key Metrics` | Yes — 6+ metrics in a table |
| Core Concept Diagrams | `## Core Concept Diagrams` | Yes — 3+ Mermaid diagrams |
| Related Guides | `## Related Guides` | Yes — cross-link to related module guides |
| SLAs, Dashboards & Workspaces | `## SLAs, Dashboards & Workspaces` | Yes — `task_sla` usage, OOTB dashboards, OOTB workspaces with breadcrumb paths |
| Security & ACLs | `## Security & ACLs for <Module>` | Yes for CMDB and data-heavy modules — ACL operation matrix (read/write/create/delete/list), module-specific ACL patterns, where to configure (System Security → Access Control), ACLs and IRE interaction, common ACL mistakes |
| Performance Tweaks & Debugging | `## Performance Tweaks & Debugging for <Module>` | Yes for CMDB and data-heavy modules — query performance (setLimit(), indexes, avoid dot-walks), Business Rule and Client Script performance, debugging tools (System Logs, ECC Queue, Thread Dump), quick wins |
| Best Practices: When to Use What | `## Best Practices: When to Use What` | Yes — decision matrix comparing Business Rule vs Client Script vs Flow Designer vs Decision Table vs Playbook vs Approval Action, with when-to-use guidance for each |
| Coding JavaScript — Platform Script Types & Order of Operations | `## Coding JavaScript — Platform Script Types & Order of Operations` | Yes — script type reference table (before/after/async BR, onLoad/onChange/onSubmit/onCellEdit CS, UI Policy, Transform Script, Script Include, GlideAjax), order of operations for record save, Order field vs Priority field, field-level execution context, platform backend vs custom script distinction |
| Common Mistakes | `## Common Mistakes` | Yes |
| Memory Aids & Mnemonics | `## 💡 Memory Aids & Mnemonics` | Yes — hidden `<details>`/`<summary>` section with lightbulb reveal, mnemonics for BAA (Business Rules), LOCS (Client Scripts), U→D→C (UI Policy/Data Policy/Client Script), I before R (IRE), ARM (Update Set conflicts), R before D (retire vs delete), Lower = First (Order vs Priority), Coalesce, Log First (debugging) |
| Quiz | `## Quiz` | Yes — Q&A with `<details><summary>Answer</summary>` |
| Official Learning Resources | `## Official Learning Resources` | Yes |
| Visual & Video Guides | `## Visual & Video Guides` | Yes |
| Further learning | `## Further learning:` | Yes — trailing section; bullets for every module, then deep dives. See step 22. |

### 2.5. Platform-feature guides (Events, Portals, NLU) — different section set

Platform-feature guides (Events, Portals/Next Experience, NLU/AI Search) do not have CMDB tables, ACLs, SLAs, dashboards, or CI classes. Do **not** force `Security & ACLs`, `SLAs/Dashboards/Workspaces`, or `Performance Tweaks & Debugging` onto them — those sections are N/A and should be omitted rather than stubbed.

Use this section set instead:

| Section | Heading | Purpose |
|---------|---------|---------|
| Purpose | `## Purpose` | What the feature is and who uses it (ELI5) |
| How it works | `## How <feature> works` | Producer → event/record → consumer chain, step-by-step |
| Register & trigger | `## Create and Trigger <Feature> — Step by Step` | Register (Event Registry), fire (`gs.eventQueue()` or equivalent), method signature with parameter table |
| Consume | `## Consume the <Feature>` | Email notification, Script Action, Flow, alert rule — with breadcrumbs |
| Decision table | `## <Feature> vs Flow — Which One for <Task>?` | Scenario → recommended approach table (event vs flow vs business rule) |
| Interview Q&A | `## Interview Question: When Would You Use <Feature>?` | Suggested answer + when to prefer vs avoid |
| Important terms | `## Important Terms to Remember` | Glossary of tables, APIs, and concepts |
| Many consumers | `## Many consumers — what can react to a single <feature>?` | Consumer table + fan-out explanation (fire once, react many times) |
| Official Resources | `## Official Resources` | Cited ServiceNow docs URLs |

The same Mermaid quoting rules, Contents TOC, quiz (`<details><summary>Answer</summary>`), `markdown="1"` on `<details>` blocks, and JS cache-busting rules from §3–§22 apply unchanged to platform-feature guides.

**Contents:** The manual `## Contents` list at the top of each guide must list all sections in order with correct anchor links (`#section-slug`). Anchor slugs are generated by lowercasing, replacing spaces with hyphens, removing punctuation (except hyphens). Verify against the rendered page's heading IDs.

### 3. Mermaid diagrams

Use `graph TD`, `graph LR`, `flowchart TD`, `flowchart LR`, or `stateDiagram-v2`. **Critical rules:**

- **Quote every node label containing `(`, `)`, `:`, `,`, `/`, `->`, `&`, or `<br/>`** — e.g. `D["Controller: function($scope, server)"]`, never `D[Controller: function($scope, server)]`. Unquoted parentheses are the most common real-world breaker: `E[server.update() / GlideAjax]` kills the whole diagram with only a generic "Syntax error in text" bubble. **When the user reports ONE diagram broken, scan EVERY mermaid block in the file**, not just the one they named — the same unquoted-paren pattern usually exists in its siblings. Programmatic check: per line regex `\[([^\]]*)\]`, flag any label containing `(` or `)` that does not start and end with a double quote, and also flag any label containing `<br/>`.
- **Do NOT use `note right of` or `note left of`** in `flowchart` or `graph` diagrams — Mermaid 10 rejects them.
- **Do NOT use `note right of` or `note left of`** in `stateDiagram-v2` diagrams — Mermaid 10 rejects them.
- Replace `→` with `->`, `—` with `-`, `“”` with `''`, `…` with `...`, `·` with `.` in node/edge labels.
- **Dark theme:** Mermaid is initialized with `theme: 'dark'`. Use light fill colors (`#e1f5e1`, `#e3f2fd`, `#fff3e0`, `#f3e5f5`, `#ffebee`) on dark node styles.

**Critical rendering pitfalls (Jekyll / GitHub Pages):**

- **Raw `-->` works; HTML entities break.** Jekyll/kramdown escapes `-->` to `--&gt;` inside fenced code blocks. Using HTML entities like `&#45;&#45;&#62;` causes *double-escaping* (`&amp;#45;`) when the site's JS extracts mermaid text via `textContent` — Mermaid sees literal `&#45;` and fails to parse. Always write raw `-->`; kramdown will escape `>` to `&gt;` and `textContent` decodes it back.
- **Missing closing fence merges blocks.** The site JS converts `pre code` blocks starting with `flowchart|graph|...` into `.mermaid` divs using a regex. If a mermaid block lacks its closing ` ``` ` fence, two blocks merge into one invalid diagram. Every mermaid block must have both opening and closing fences.
- **Double-indented style lines break parsing.** Mermaid style declarations (`style X fill:...`) must use the same indentation as node lines (4 spaces). 8-space indentation breaks the diagram.
- **Verify after push.** GitHub Pages deploys from `origin/main`. After pushing, verify every `.mermaid` div renders an SVG with no `Syntax error` or `Parse error` text. Use Playwright or browser inspection — check `svg.inner_html()` for error strings. **A raw `curl` of the page HTML always shows zero `<svg>`** because Mermaid renders client-side in JS — a curl SVG count of 0 is a false negative, not a broken diagram. Confirm rendering in a real browser (count `svg` elements and grep `document.body.innerText` for `Syntax error`).

**Example valid diagram:**

```mermaid
flowchart TD
    A["Node A with special chars"] --> B["Node B with -> arrows"]
    B --> C[Node C]
    style A fill:#e1f5e1,color:#000
    style B fill:#e3f2fd,color:#000
```

### 4. Cross-linking between guides

Every module guide must have a `## Related Guides` section linking to related module guides AND to its getting-started page:

- Module guide → getting-started: `./../../getting-started/<module>.md` (relative to `docs/modules/<module>/`)
- Module guide → other module guide: `./<other-module-guide>.md` (relative to same directory)
- Getting-started page → module guide: `./docs/modules/<module>/<module>-guide.md` (relative to `getting-started/`) or `./<module>.md` (relative to `getting-started/`)

Never leave a module guide orphaned without cross-links.

### 5. Update `index.md` Available Guides

Add a card for the new guide to the Available Guides card grid in `index.md`. Place it alphabetically or thematically near related guides (e.g., Angular card after JavaScript Reference under the scripting section). Follow the existing card format:

```html
<div class="card">
  <h3>Guide Name</h3>
  <p>One-line description of what the guide covers.</p>
  <p class="meta"><a href="./docs/modules/<module>/<module>-guide/">Open the <module> guide</a></p>
</div>
```

### 6. Verify and push

```bash
git add -A
git commit -m "<descriptive commit message>"
git push origin main
```

GitHub Pages deploys automatically on push. Verify via the Actions tab: `gh run list --repo eltonaguiar/ServiceNow_Learning_TSOM-_CSM_FSM_SalesCRM_HAM_ITSM -L 1`.

**Do not verify against the live URL immediately** — GitHub Pages may be cached. Wait for the workflow run to complete (`success`), then refresh the page with a cache-busting query parameter (`?v=1`) or in an incognito window.

**Verify deployment via Actions API (faster than the web UI):**
```bash
# Get the latest Pages deploy run
gh run list --repo eltonaguiar/ServiceNow_Learning_TSOM-_CSM_FSM_SalesCRM_HAM_ITSM --workflow=pages.yml --limit 1 --json databaseId,status,conclusion
# Then check a specific run via the API:
curl -s "https://api.github.com/repos/eltonaguiar/ServiceNow_Learning_TSOM-_CSM_FSM_SalesCRM_HAM_ITSM/actions/runs/{run_id}"
```
Wait until `status: completed` and `conclusion: success` before considering the page live. The live URL 404s until the workflow finishes.

**Git push divergence (non-fast-forward)** — If `git push origin main` is rejected because origin/main has new commits:
1. Do NOT force-push — it overwrites the remote's scan/build results.
2. `git reset --hard origin/main` to discard local commits atop origin/main.
3. Re-apply your changed files (`git checkout <commit-sha> -- <files>` or re-create them).
4. Re-commit and push again.

### 5.5. TOC alignment and header deduplication

After editing any guide, verify the manual `## Contents` list matches the actual H2/H3 headings. Guides drift as sections are added, renamed, or removed.

**Regenerate the TOC:**
1. Extract all H2 headers (skip `## Contents`) and H3 subheaders from the file
2. Compare against TOC entries — any H2/H3 not in the TOC is missing; any TOC entry not matching an H2/H3 is stale
3. Regenerate the TOC with correct anchor slugs: lowercase, replace spaces with hyphens, remove punctuation (except hyphens)
4. Re-add any H2/H3 that's missing from the TOC with its correct anchor

**Fix duplicate headers:**
1. Search for duplicate H2/H3 header text (same text appearing on multiple lines)
2. Remove the duplicate section — usually a copy-paste artifact
3. Regenerate the TOC after removing duplicates

**Add missing `## Contents` header:**
1. If the file has TOC entries but no `## Contents` heading, add it before the first TOC entry
2. Verify the TOC block is bounded by `## Contents` on top and `---` on bottom

**Verify Mnemonics in TOC:** Every guide's TOC must include `💡 Memory Aids & Mnemonics` with all 8 sub-mnemonics (BAA, LOCS, U→D→C, I before R, ARM, R before D, Lower = First, Coalesce, Log First).

---

### 6. Security & ACLs section content pattern

Add a `## Security & ACLs for <Module>` section with:

**ACL operation matrix** — table with columns: Operation | What it gates | Typical `<module>` use
- `read` — Can a user/query see this table or field?
- `write` — Can a user modify this table or field?
- `create` — Can a user insert new records?
- `delete` — Can a user delete records?
- `list` — Can a user see this table in list views?

**How ACL evaluation works** — numbered list:
1. Most specific match wins (field-level beats table-level beats wildcard)
2. First matching grant with a true condition wins — evaluation stops
3. If no ACL matches or all deny, access is denied
4. `admin` role bypasses ACLs

**Module-specific ACL patterns** — table with Target | Condition Example | Purpose. Example CMDB patterns:
- `cmdb_ci.create` = `false` — block manual CI creation, force IRE-driven creation
- `cmdb_ci.delete` = `false` — block CI deletion, force retirement (`install_status = retired`)
- `cmdb_ci.serial_number.write` = `gs.hasRole('cmdb_admin')` — only admins change serial numbers

**Where to configure** — System Security → Access Control (ACL) → New. Key fields: Type (record/field), Name/Operation, Table, Element, Condition, Roles.

**ACLs and IRE interaction** — IRE runs as system process and bypasses ACLs; manual form saves go through ACL engine; business rules run as admin and bypass ACLs unless `gs.hasRole()` is checked; Transform Maps run as the import user.

**Common ACL mistakes** — table with Mistake | Symptom | Fix.

### 7. Performance Tweaks & Debugging section content pattern

Add a `## Performance Tweaks & Debugging for <Module>` section with:

**Query performance table** — Problem | Symptom | Fix:
- `get()` without `setLimit()` — full table scan — add `setLimit(1)` for existence checks
- Selecting all fields — loads every column — use `addQuery()` + `setLimit()` + access needed fields only
- Dot-walking in queries — forces table join — query related table first, collect sys_ids, use `IN` clause
- Looping with individual queries — N+1 problem — use single query with `sys_id IN [idList]`
- No index on filtered field — full table scan on large tables — add database index (Dictionary → Indexed = true)

**Indexes table** — Index Type | When to Use | Example:
- Standard index — frequently filtered field — `serial_number`, `name`, `data_source`, `install_status`
- Text index — contains/starts-with searches — `short_description`, `u_comments`
- Composite index — queries filtering on 2+ fields — `install_status` + `data_source`

**Debugging tools table** — Tool | What It Shows | How to Access:
- System Logs (`sys_log`) — `gs.print()`, `gs.error()`, `gs.info()` output — All > System Logs > System Logs
- ECC Queue — MID Server probe/sensor results — MID Server > ECC Queue
- Thread Dump — long-running threads blocking — System Diagnostics > Thread Dump
- Node Stats — instance CPU/memory pressure — System Diagnostics > Stats > Stats

**Quick wins** — numbered list: always use `setLimit()`, prefer `async` business rules, guard with `.changes()`, avoid dot-walks in queries, add indexes on filter fields, profile with `gs.print()`.

### 8. Best Practices: When to Use What section content pattern

Add a `## Best Practices: When to Use What` section with:

**Decision matrix table** — Goal | Business Rule | Client Script | Flow Designer | Decision Table | Playbook | Approval Action:
- Validate field on form save — ✅ (before) | ✅ (onSubmit) | ❌ | ❌ | ❌ | ❌
- Auto-set a field value — ✅ (before) | ✅ (onChange) | ✅ | ✅ | ❌ | ❌
- Send email when record created — ✅ (after/async) | ❌ | ✅ | ❌ | ✅ | ✅
- Route to approval group — ❌ | ❌ | ✅ | ❌ | ✅ | ✅
- Complex multi-step process — ❌ | ❌ | ✅ | ❌ | ✅ | ❌
- Field depends on another field value — ❌ | ✅ (onChange) | ❌ | ✅ | ❌ | ❌
- Show/hide UI sections — ❌ | ✅ (onLoad) | ❌ | ✅ (UI Policy) | ❌ | ❌
- Integrate with external system — ✅ (async) | ❌ | ✅ | ❌ | ❌ | ❌
- Bulk update many records — ✅ (GlideRecord) | ❌ | ✅ | ❌ | ❌ | ❌
- Decision based on multiple conditions — ✅ | ❌ | ✅ | ✅ | ❌ | ❌
- User interaction needed — ❌ | ✅ | ✅ (wait for input) | ❌ | ❌ | ✅

**When to use each** — bullet list per type with 3-4 bullet points of typical use cases.

### 9. Coding JavaScript — Platform Script Types & Order of Operations section content pattern

Add a `## Coding JavaScript — Platform Script Types & Order of Operations` section with:

**Script type reference table** — Type | Where It Runs | When It Runs | Typical Use:
- Business Rule — before | Server | Before DB write | Validate/modify field values, cancel save
- Business Rule — after | Server | After DB write | Trigger downstream actions
- Business Rule — async | Server | After DB commit | Long-running tasks without blocking user
- Client Script — onLoad | Browser | Form loads | Set defaults, show/hide fields
- Client Script — onChange | Browser | Field value changes | Dynamic field behavior
- Client Script — onSubmit | Browser | Form submits | Final validation
- Client Script — onCellEdit | Browser | List cell edits | Inline list editing validation
- UI Policy | Browser | Form loads / field changes | Mandatory, read-only, visible control
- Transform Script | Server | Import Set transformation | Field-level transformation
- Script Include | Server | Called from server-side scripts | Reusable library functions
- GlideAjax | Browser → Server | On-demand from client script | Call server logic without page reload

**Order of operations** — code block showing execution sequence for record save:
1. Client Script onLoad
2. Client Script onChange
3. UI Policy evaluation
4. Client Script onSubmit
5. Business Rule — before (can abort)
6. Database write
7. Business Rule — after
8. Business Rule — async
9. Transform Script (Import Set only)

**Order field vs Priority field table** — Feature | Ordering Field | Lower Number Runs First? | Notes:
- Business Rule | `Order` | Yes | Before-type rules run lowest order first
- UI Policy | `Order` | Yes | First matching policy wins
- Decision Table | `Order` | Yes | First match wins
- Scheduled Job | `Priority` | Yes | Lower = runs sooner
- Identification Rule entry | `Priority` | Yes | Lowest priority evaluated first
- Reconciliation Rule | `Priority` | Yes | Lower number = higher source priority

**Key distinction** — lower number means "runs first" for ordering fields, but platform features run in fixed sequence regardless of order number:
- Business Rule — before always runs before DB write
- Business Rule — async always runs after commit
- Client scripts always run before server-side business rules
- UI Policies evaluate before Business Rules on form load

**Platform backend vs custom script** — three sequences:
- Discovery data → IRE → Transform Map → Business Rules (before/after/async)
- Manual form save → Client scripts → Business Rule — before → DB write → after → async
- API/REST save → Business Rule — before → DB write → after → async (no client scripts)

**Rule of thumb:** before BR affects what gets saved; after/async affects what happens after save; client script gives immediate UI feedback. Never rely on client scripts for security — API calls bypass them.

---

### 10. Memory Aids & Mnemonics section content pattern

Add a `## 💡 Memory Aids & Mnemonics` section hidden behind a `<details>`/`<summary>` with lightbulb icon (`💡 Click to reveal mnemonics & memory aids`). Include these mnemonics:

**Business Rule Types — BAA:** Before, After, Async — run in that order.

**Client Script Types — LOCS:** Load, OnChange, Click (Submit), CellEdit (Save).

**UI Policy vs Data Policy vs Client Script:** U→UI (looks), D→Data (truth), C→Client (feel). Never rely on Client Script for security.

**IRE — Identification Before Reconciliation:** I before R — identify first, reconcile only matched CIs.

**Update Set Conflicts — ARM:** Accept Remote, Skip remote update, Merge. For script conflicts, always choose Merge.

**CMDB — Retire Before Delete:** R before D — retire (`install_status = retired`) preserves `cmdb_rel_ci`; delete breaks relationships.

**Order vs Priority — Lower = First:** Business Rule, UI Policy, Decision Table use `Order`; Scheduled Job, Identification Rule entry, Reconciliation Rule use `Priority`. Lower number always runs first.

**Transform Script — Coalesce = Match:** `coalesce = true` updates existing CI; `false` inserts duplicate.

**Debugging — Log First:** `gs.print()` for server, `console.log()` for client. `console.log()` does NOT work in server-side business rules.

Each mnemonic gets a small table or bullet block followed by a "**Remember:**" one-liner.

---

### 11. Update Set Conflict Resolution section content pattern

Add a `## Resolving Update Set Conflicts` section covering:

**How conflicts happen** — table with Scenario | What happens | Why it conflicts:
- Two developers edit same record — last write wins, first change lost — both Update Sets contain snapshot of same record
- Production modified directly — Update Set overwrites prod fix — Update Set built on stale dev clone
- Previous Update Set not applied — dev missing prod changes — reintroduces old bugs

**Conflict resolution options** — table with Option | What it does | When to use:
- Accept Remote — Update Set version overwrites target — Update Set version is newer/correct
- Skip remote update (Accept Local) — keep target version — target has fix that must be preserved
- Merge — review both versions, combine manually — both versions have valid changes; for scripts always Merge

**Step-by-step resolution:** 1) Preview before committing → 2) Review each conflict → 3) Choose per-record → 4) Commit → 5) Fix-forward if wrong

**Best practices:** one Update Set per feature/bug fix, never edit production directly, retrieve before building, don't share one Update Set across developers, use Git for code (true line-by-line merge), complete update sets before retrieving.

---

### 12. Debugging Across Contexts section content pattern

Add a `## Debugging Across Contexts — Client Script, Business Rule, UI Builder, Workspace, Portal` section covering:

**Debugging decision diagram** — Mermaid flowchart: Something isn't working → Where does code run? → Browser/Client-side / Server-side / Next Experience / AngularJS widget

**Debugging by context table** — Context | Primary Tools | Key Techniques | What to Watch For:
- Client Script (onLoad, onChange, onSubmit, onCellEdit) — Browser DevTools F12, Console, Sources, Field Watcher — `console.log()`, `debugger;`, `g_form.getControl()`, GlideAjax Network tab — `getXMLWait()` freezes browser, not supported on Portal/Workspace; use async GlideAjax
- Business Rule (before/after/async) — System Log, Script Debugger, Debug Business Rule (Session Debug) — `gs.print()`, `gs.error()`, `gs.addInfoMessage()`, breakpoints, logpoints — Rules run as admin, ACLs don't apply unless `gs.hasRole()` checked; async runs after commit
- Script Include — Script Debugger, System Log, Studio syntax editor — breakpoints, step-through, `gs.print()` — verify `Accessible from` scope settings
- UI Builder page / Workspace — Browser DevTools, Vue.js devtools, Session Log, `glide.debugger.log.ui` — component inspection, event handler tracing — variant audience mismatch shows base page not variant
- Service Portal widget — CTRL+right-click widget, `$sp.log()`, `angular.element($0).scope()`, Network tab — widget scope inspection, `$sp.log()` to Log [syslog] — too many widgets, auto-refresh, scripted menu items loading large data cause portal slowness
- Transform Script — System Log, Import Set History, Transform Map logs — `gs.print()` inside transform script — runs per-row, heavy logic slows bulk imports

**Common cross-context gotchas** — table with Issue | Symptom | Root Cause | Fix:
- `gs.print()` not visible in UI — server-side debug output missing — `gs.print()` writes to System Log, not browser console — use System Logs > System Log or `gs.addInfoMessage()`
- `console.log()` not seen in business rule — client-side debug in server code — `console.log()` is browser-only — use `gs.print()`/`gs.error()` for server-side
- Client script runs on form but not API save — validation bypassed via REST — client scripts only run in browser — move validation to before Business Rule
- Business rule changes not reflected immediately — form still behaves old — cached client-side state — refresh form, verify BR is Active on right table
- UI Builder variant not showing — user sees base page — user doesn't match variant audience — verify audience conditions, user roles/groups
- Portal slow on all pages — every page loads slowly — scripted menu items loading large data — check header menu scripts and theme assets
- Portal slow on one page — specific page loads slowly — too many widgets, unfiltered queries — isolate data-heavy widgets to separate pages

---

### 13. Dependency Views vs Schema Map section content pattern

Add a `## Application Service Dependency Views vs Schema Map — Upstream vs Downstream Dependencies` section covering:

**Dependency Views vs Schema Map comparison table** — | | Dependency Views | Schema Map:
- Purpose — Show CIs that support a business/application service and their relationships — Show CI class hierarchy and how tables/fields relate
- Root — A root CI (node you start from) — pulsing border — The whole CMDB class hierarchy or selected table
- Direction — Shows both upstream and downstream dependencies — Shows class inheritance (extends) and field relationships
- Levels — Configurable depth (default 3 each direction) — Typically full hierarchy
- Status indicators — Shows incident/alert/problem/change/task counts per node — No operational status indicators
- Best for — Impact analysis — "if this CI fails, what breaks?" — Data modeling — "which CI class extends which?"
- Access — CI record → Dependency Views icon, or CMDB Workspace — System Definition → Tables → Schema Map
- Roles — `itil` or `ecmdb_admin` — `admin`

**Upstream vs Downstream table** — Direction | Meaning | Example (ATM scenario):
- Upstream — CIs this CI depends on — what it needs to function — ATM server depends on: network switch, database server, power supply, WAN router
- Downstream — CIs that depend on this CI — what breaks if it fails — ATM server supports: ATM kiosks, mobile banking app, online banking portal, branch teller systems

**Rule of thumb:** Upstream = "what does this need?" Downstream = "what needs this?"

**Practical ATM example:** ATM-SERVER-01 goes down → open Dependency Views map from CI record → root CI with pulsing border → 3 levels upstream/downstream default → count downstream ATMs and services → check upstream cause.

**How to see upstream vs downstream** — table with Method | Where to Find It | What It Shows:
- Dependency Views map — CI form → map icon, or CMDB Workspace → Dependency Views — graphical map, upstream + downstream nodes, status indicators, task/incident counts
- CI Relations Formatter — CI form → Related Links → Show Relations in Split/Merge Layout — flat or tree list; Split shows upstream/downstream separately
- Unified Map — CMDB Workspace / Service Graph Workspace — combines Dependency Views + Service Mapping
- cmdb_rel_ci table query — System Definition → Tables → cmdb_rel_ci → list view — raw relationship records: parent → child via type
- Service Mapping ADM — All > Service Mapping > Application Services — application service topology

**Split view steps:** 1) Open CI record → 2) Related Links → Show Relations in Split/Merge Layout → 3) Click Split — shows Upstream (CI is child) and Downstream (CI is parent) separately.

**Common mistakes** — table with Mistake | Symptom | Fix:
- No CI relationships defined — map shows only root CI — populate cmdb_rel_ci via Discovery, Service Mapping, Import Sets, or manual entry
- Wrong relationship direction — downstream impact shows upstream CIs — check cmdb_rel_ci.parent and .child — parent depends on child, child supports parent
- Only 3 levels shown — deep dependency chains not visible — configure Dependency Views to show more levels
- Using Schema Map for impact analysis — shows class hierarchy, not runtime dependencies — use Dependency Views or Unified Map for impact analysis
- Stale relationships — map shows deleted CIs or misses new ones — run Discovery/Service Mapping regularly; retire not delete; run CMDB Health de-duplication
- CI not extended from cmdb_ci — CI doesn't appear in Dependency Views — only tables extending cmdb_ci appear

**Mermaid diagram:** Full dependency flow showing Business Service → Application Tier → Infrastructure Tier → Edge Devices with color-coded root CI and downstream nodes.

---

### 14. UI Builder — Key Items, Reusable Components, and Page Variants section content pattern


Add a `## UI Builder — Key Items, Reusable Components, and Page Variants` section covering:

**What UI Builder is:** ServiceNow's Next Experience page builder for Agent Workspace, App Engine Studio workspaces, portals, and custom web experiences using a component-based layout system.

**Key items table** — Item | What It Is | Purpose:
- Page — collection of components making up a workspace/portal UI — top-level container users navigate to
- Component — UI building block (button, label, list, form, chart) — individual elements on a page
- Data Resource — bindings exposing data from tables/records/elements — connects components to ServiceNow data; enables reuse
- Variant — variation of a page at same URL targeted to an audience — role/group-based page personalization
- Audience — user criteria (roles, groups, conditions) — controls which users see which variant
- Custom Component — reusable component built in Component Builder — encapsulates heading/list/form/buttons for reuse across pages
- Page Collection — reusable full page layout — replicate page design across multiple pages/experiences
- Preset — predefined configuration values and event mappings — apply standard configuration to compatible components
- Theme — styling (colors, fonts, branding) — visual consistency across experience
- Event Handler / Event Mapping — actions triggered when events fire on components — component-to-component communication

**Reusable components beyond widget instances table** — Reusable Unit | Description | Scope of Reuse:
- Custom Component — built in Component Builder; lists, forms, visualizations, buttons — All pages in same instance; edits propagate to every page using it
- Page Collection — full page layout and configuration — Multiple pages or entire experiences
- Data Resource — data binding definition reused across components — Any component on any page binding to same data
- Preset — preconfigured properties + event mappings — Compatible components across pages
- Theme — styling applied globally — All pages in an experience

**Note:** Custom components are especially valuable for different user types — build one component (list + visualization), tailor content by user group — consistent layout, role-specific information. Editing a custom component updates it on every page where used.

**Page variants — customized pages for different users:**
| Concept | Description |
|---------|-------------|
| Page Variant — variation at same URL path targeting different audiences using user criteria | Agents and managers visit `.../it_workspace` but see different content based on variant |
| Audience — roles, groups, encoded query conditions — who sees the variant | Determines who uses the page variant |
| Same URL — one URL, different content per audience | Agents see request form; managers see approval queues at same URL |

**How to create a variant:**
1. All → Now Experience Framework → UI Builder
2. Open the experience containing the page
3. Pages and variants → + → Add a variant to a page
4. Name variant, select audience (role/group), set conditions
5. Build variant content (components, data resources, layout)
6. Users matching audience see variant; everyone else sees base page

---

## Related Skills

- `service-now-learning-site`: Use when editing the site navigation (`_layouts/default.html`), topnav, sidebar, or GitHub Pages deploy workflow for the ServiceNow Module Guides site.
- `references/itom-deep-dive.md`: content pattern + authoritative sources for ITOM/Discovery deep-dive sections (end-to-end design, MID tuning, discovery debugging, cloud discovery, relationships, CMDB store apps, upgrade/instance strategy).
- `references/events-guide.md`: content pattern + authoritative sources for the Events module guide (em_event, sysevent_register, gs.eventQueue, event-based email notification, event→alert→notification chain, events vs Flow decision table, many-consumers fan-out table).
- `references/portals-guide.md`: content pattern for the Portals & UI Builder guide (Service Portal vs UI Builder/Next Experience vs Employee Center, page variants + audiences, Configurable Workspaces, OOB portals catalog, decision guide).
- `references/nlu-section.md`: content pattern for the NLU section of the AI guide (sys_nlu_model/intent/utterance/entity tables, utterance guardrails, system vs user-defined entities, vocabulary @vocabName, Intent Discovery & Conflict Review, Traditional NLU vs Now Assist comparison).
- `references/upgrade-audit.md`: content pattern for upgrade/skipped-changes audit (sys_upgrade_history_log table, dispositions, merge/revert/retain resolutions, update_synch caveat, audit trail procedure).
- `references/verifying-guide-claims.md`: how to confirm a table/field/plugin name against ServiceNow's docs source repo, plus the verified-vs-nonexistent identifier table. Read before any accuracy audit or bulk correction.

---

### 15. CSDM Service Taxonomy — BA/BS/TS/AS Abbreviations, BSO/TSO Offerings, CSDM v5 Rename

**Four main concepts** — table with Abbreviation | Full Name | Meaning | Example:
- **BA** — Business Application — The logical application owned/used by the business — Online Banking
- **BS** — Business Service — A service consumed by business users — Online Banking Service
- **TS** — Technical Service — A service provided to support technology (renamed **Technology Management Service** in CSDM v5) — Database Hosting
- **AS** — Application Service — A deployed application stack (e.g., Production or Development) — Online Banking – Production

**These are distinct records, not interchangeable names.**

**Other two abbreviations** — table with Abbreviation | Full Name | Example:
- **BSO** — Business Service Offering — Online Banking – Premium
- **TSO** — Technical Service Offering — Database Hosting – Production

**Service Mapping interview distinction table** — Abbreviation | What It Is | Service Mapping's Role:
- **BA** — The application being managed — Not created by Service Mapping — defined in CMDB / App Portfolio
- **AS** — The deployed application stack being mapped — **This is what Service Mapping maps** to underlying infrastructure CIs and dependencies
- **BS** — The business-facing service — Not created by Service Mapping — defined in CMDB / Service Portfolio
- **TS** — The underlying technology service — Not created by Service Mapping — defined in CMDB
- **BSO / TSO** — Service package with environment, availability, support commitments — Not created by Service Mapping


### 20. CI Relationship Determination — OOB, Detection, Fixes & Manual Creation

Add a `## How CI Relationships Are Determined — OOB, Detection, Fixes & Manual Creation` section covering:

**Does ServiceNow provide relationships OOB?** — Relationship *types* (`cmdb_rel_rel_type`) ship OOB. Discovery/Service Mapping auto-create relationship *instances*. Gaps remain for custom apps, business services, logical dependencies. Cover both in the section.

**How relationships are determined (creation flow)** — table with Method | How It Works | Best For:
- Discovery — MID Server probes target, classifiers identify device type, patterns explore processes/ports/connections — writes `cmdb_rel_ci` rows (server→OS, server→network, VM→hypervisor) — Infrastructure CIs
- Service Mapping (top-down) — starts at entry point URL/IP, executes patterns, follows outbound connections, builds `cmdb_rel_ci` + `cmdb_ci_service_discovered` — Application services (web→app→db→service)
- Import Set + Transform Map — bulk-load parent/child pairs; set `coalesce = true` on key fields — Initial seed data, external CMDB migration, bulk loads
- Manual — All > Configuration → CI Relationships → New → select parent, child, type — Exceptions, logical relationships Discovery can't see
- Script / API — Business rules, Script Includes, REST API writing `cmdb_rel_ci` — Custom integration logic, dynamic relationship creation

**Key principle:** Relationships are determined by what Discovery/Service Mapping *observe*, not by what you wish existed. If Discovery doesn't see a connection, no relationship row is created.

**Detecting wrong or inconsistent relationships** — table with Problem | How to Detect | Where to Look:
- Missing relationships — CI exists but no `cmdb_rel_ci` rows as parent or child — CI List → open CI → Related Lists → CI Relationships
- Orphaned relationships — points to deleted/retired CI — `cmdb_rel_ci` list → filter parent/child IS NULL
- Wrong relationship type — downstream impact shows upstream CIs — CI Relationships list → review `type` values
- Circular dependencies — CI A → CI B → CI A — `cmdb_rel_ci` query → self-referencing chains
- Duplicate relationships — same parent/child/type appears multiple times — `cmdb_rel_ci` group by parent+child+type, count > 1
- Stale relationships — connected CI retired/decommissioned — cross-reference `cmdb_rel_ci` with `cmdb_ci.install_status = retired`

**Detection queries** — GlideRecord examples:
- Orphaned: `gr.addQuery('parent', 'ISEMPTY', '').addOrCondition('child', 'ISEMPTY', '')` on `cmdb_rel_ci`
- Duplicates: groupBy parent/child/type, addAggregate COUNT, addHaving COUNT > 1

**Fixing wrong relationships** — table with Issue | Fix:
- Wrong type — open `cmdb_rel_ci` record, change `type`, save
- Wrong parent/child — delete incorrect row, create new one with correct parent/child
- Orphaned row — delete `cmdb_rel_ci` row (removes relationship only, not CIs)
- Duplicate rows — keep one, delete rest
- Missing relationship — create manually (see below)

**Warning:** Deleting a `cmdb_rel_ci` row removes only the relationship, not the CIs. Removing relationships breaks impact analysis paths until recreated.

**Creating a relationship manually — steps:**
1. Navigate to All > Configuration → CI Relationships → New
2. Fill form: Parent (CI that depends on/uses child), Child (CI that is depended on), Type (from `cmdb_rel_rel_type`, e.g. `Depends on::Used by`), Start Date, End Date (optional)
3. Submit

**Via script (Business Rule / Script Include):**
```javascript
var gr = new GlideRecord('cmdb_rel_ci');
gr.initialize();
gr.parent = 'parent_sys_id';
gr.child = 'child_sys_id';
gr.type = 'Depends on::Used by';
gr.start_date = new Date();
gr.insert();
```

**When manual creation is realistic** — table with Scenario | Manual? | Why:
- Standard server discovered by Discovery — No — Discovery creates server→OS, server→network, VM→hypervisor automatically
- Standard application discovered by Service Mapping — No — creates app→db, app→server dependencies
- Custom application with no Discovery pattern — Yes — Discovery can't see inside proprietary app
- Business service → technical service mapping — Yes — logical business relationships aren't discoverable
- Cloud resources with consistent tags — Maybe — tag-based mapping associates resources, not detailed dependencies
- Initial CMDB seed data — Yes — need relationships before Discovery runs
- Relationship Discovery got wrong — Yes — correct or supplement

**Rule of thumb:** Aim for 80–90% automated (Discovery + Service Mapping), 10–20% manual. If creating most relationships manually, Discovery/Service Mapping configuration is wrong.

**Common relationship mistakes** — table with Mistake | Symptom | Fix:
- Reversing parent/child — impact analysis shows wrong direction — swap parent/child in `cmdb_rel_ci`
- Using wrong type — `Runs on::Runs` for `Depends on::Used by` — change `type` field
- Creating relationships to retired CIs — impact analysis includes decommissioned systems — add `end_date` or delete relationship
- Circular dependencies — impact analysis loops forever — find and break cycle
- Not using coalesce in import — duplicate `cmdb_rel_ci` rows — set `coalesce = true` on parent/child fields in Transform Map

### 21. Service Portal & AngularJS Widget Documentation Standards

Trigger: any guide page covering Service Portal widgets, AngularJS, `$http`, GlideAjax, Scripted REST from a widget, or widget instances. See `references/service-portal-widgets.md` for the canonical code blocks with parameter comments to paste into new pages.

**Widget execution lifecycle — state it in this exact order (do not guess):**

| Step | What runs | Where |
|---|---|---|
| 1 | **Server Script** | ServiceNow server — runs FIRST, queries GlideRecord, populates the `data` object |
| 2 | **HTML Template** | Browser — renders SECOND against the server's initial data (`{{ }}`, `ng-if`, `ng-repeat`) |
| 3 | **Client Controller** (client script tab) | Browser — runs THIRD; user interactions, `$scope` updates, `server.get()` / `$http` |
| 4 | **Link Function** | Browser — optional; after template compile/link; direct DOM manipulation |

The intuitive-but-wrong answer is "client runs first, then server". Server-side data population precedes template render. Getting this backwards is a factual error the user will correct.

**Beginner-friendly rules (standing standard for this user's JS/frontend pages):**

- **Expand every acronym on first use, in brackets** — SPA (Single-Page Application), JDBC (Java Database Connectivity), JVM, OAuth. Never leave a bare acronym.
- **Label client vs server everywhere** — for each code block and each UI location. Add a `Runs Where` column to concept tables; write "runs client-side in the browser" / "runs server-side on the ServiceNow server" above each snippet. The AngularJS controller template is client-side — say so explicitly.
- **Explain every function parameter** with what it is AND when/why to use it: `$scope`, `server`, `options`, `$http`, `request`, `response`, `ga.addParam`, `getXML(callback)`. A bare signature is not acceptable.
- **Explain aliases on first use** — `var c = this;` needs a comment: `'c'` is shorthand for `this`, the controller object the HTML template calls (`c.refresh()`).
- **Plain-English definition before the code** — "`$http` is a messenger that runs in the browser; hand it a web address and it fetches the data".
- **Exact breadcrumbs for UI locations** — e.g. `Service Portal > Widgets > [widget] > client script tab`.

**Widget setup options — the page must cover all of these, not just the scripts:**

| Option | Where configured | Purpose |
|---|---|---|
| Widget Options / client state parameters | Widget > Options related list | Admin-configurable key/values, read as `options.x`; instance options override widget options |
| Data parameter | `response.setBody()` in server script → `response.data` client-side | Server-to-client data bridge |
| Widget variables | `$scope.widget.x` in controller → `{{ widget.x }}` in template | Controller-to-template bridge |
| Client Script Dependencies | Widget > Client Script Dependencies | External JS libraries |
| CSS | Widget > CSS tab | Widget styling |
| Choice list | Widget > Choice related list | Dropdown values |
| ACL | System Security > ACL | Who may call the REST endpoint |
| **Widget Instance** (`sp_instance`) | Service Portal Editor > drag widget onto a page | One placement of a reusable widget; its own `$scope`/controller copy; instance options take precedence |

**"Different view per user on the same URL" — cover BOTH stacks, they are not interchangeable:**

- **UI Builder / Next Experience / Workspaces** → **Page Variants** with an Audience (roles/criteria) and Order (first match wins).
- **Classic Service Portal** → **Page Route Maps** (`sp_page_route_map`, redirect page ID by role/condition), **User Criteria** (`Can View` / `Cannot View` related lists on the widget instance), and Widget Instances with different options.

Never present Page Variants as *the* Service Portal answer — that is a UI Builder mechanism.

**Server-side approach decision table:**

| Approach | Use when |
|---|---|
| Widget server script (`server.get` / `server.update`) | Single widget, ServiceNow data only, no reuse |
| Scripted REST API + `$http` | Shared across widgets/mobile/external sites, async background load, custom headers/status, external SQL via JDBC |
| GlideAjax + client-callable Script Include | Shared server logic with no REST endpoint; response is **XML** — read `response.documentElement.getAttribute('answer')` |

**`server.get('name', ...)` binds to a NAMED server function — explain this, it is the #1 beginner confusion.** The string is not a variable you invent on the client; it must match a function declared in the widget's server script, exactly. Two valid wirings:

- **Named function (default):** server declares `function getIncidents() { ... return rows; }`; the return value becomes `response.data`. Client calls `server.get('getIncidents', {}, cb)`.
- **Routed method:** server keeps the `process(request, response)` wrapper and branches on a method name carried in the request; the client passes that name inside the params object instead of as the first argument.

Raise the mismatch explicitly when documenting: renamed on one side only → silent failure, empty `response.data`, no error surfaced. If a page's client example calls `server.get('getIncidents', ...)`, the server block on that same page MUST declare `function getIncidents()` — never pair a `server.get('someName')` call with an anonymous `process()` server script, or you ship the exact broken example this session had to correct.

**Every such page must end with:**

- `## How to Test` — call the API URL directly in a browser to see JSON; DevTools Network tab to confirm a 200 on the portal page; Console tab for AngularJS errors.
- `## Where This Is Deployed` — the full GitHub Pages URL, and whether the page is a standalone page or a sub-section.

**Editing pitfalls (Hermes tooling):**

- `patch` `old_string` must contain **real newlines**. Writing a literal `\n` escape inside `old_string` will never match — copy blocks verbatim from `read_file` output.
- When a patch fails twice on a large guide, stop guessing: `read_file` the whole file (limit ≥ `total_lines`), then re-patch against an exact anchor or rewrite with `write_file`. `write_file` is refused when the file was last read with offset/limit pagination — do one full read first.
- Anchor patches on **headings** (`## Calling Server-Side Code from AngularJS`) rather than code-block tails; code tails repeat across a page and drag in whitespace mismatches (leading indentation inside fenced blocks is significant and the mismatch error names it).

---

- **Quiz/mnemonic `<details>` click interception** — A parent block (e.g. `li.tts-clickable`) with a click handler calling `e.preventDefault()` swallows the browser's native `<details>` toggle, so quiz answers and memory aids stop expanding. Fix: in any block-level click handler, `return` early when `e.target.closest('summary, details')` is truthy — let the native toggle run.
- **JS asset browser cache** — A green GitHub Pages deploy ships new JS, but a returning browser runs the stale cached copy. Fix: version the asset at include time in `_layouts/default.html` — `<script src="{{ '/assets/js/tts.js' | relative_url }}?v={{ site.time | date: '%Y%m%d%H%M' }}">` — so each build gets a new cache key. Verify JS changes with cache disabled (Playwright CDP `Network.setCacheDisabled`) or `curl` the raw file first.
- **Markdown inside `<details>` is not parsed unless `markdown="1"`** — kramdown does not set `parse_block_html: true`, so tables, bold, code spans, and headings inside a plain `<details>` render as literal pipe/raw text. Fix: `<details markdown="1">` for any block wrapping tables or headings; inline `<details><summary>…</summary>text` quiz answers are fine without it.

### 22. The `Further learning:` section — standing structure for every module guide

The user's required shape for expanding these guides: every module guide **ends** with a
`## Further learning:` section, built in two passes in this order.

**Pass 1 — bullets across all modules.** 6-10 bullets per module covering what a module-only guide
omits: the module's own workspaces and where they sit in the nav, its OOTB dashboards *and which
indicator actually matters*, the supported integration paths with the gotcha on each, and the
capabilities routinely missed (multisource CMDB, CMDB 360, CMDB Data Manager, Agent Client Collector,
SOW/AIOps dashboards, Journey Designer, AEMC, Service Graph Connectors, reclamation, order guides,
CSDM/TSOM service models). Bullets first, everywhere, so no module is left behind.

**Pass 2 — deep dives, per module.** Add 3-4 `###` subsections under the same H2, each carrying a
table of surface | what it answers | caveat. One or two modules per commit, deploy-verify each time —
do not batch twenty.

**Publisher-pack deep dives (SAM).** The repo carries `docs/modules/sam/publisher-packs-validated-notes.md`,
a per-claim validation log against ServiceNow's own docs. Build publisher-pack content from that log, never
from memory: a one-row-per-pack matrix (plugin ID → metric group → hard gate/prerequisite → the rule that
changes the number) plus a "what to re-verify each release" deep dive. Register both H3s in the Contents
TOC and link the validation log from the bullet in `## Further learning:`. A pack whose plugin ID or gate
cannot be cited from the log does not go in the table.

Pitfalls, each of which cost a cycle:

- **Register the section in the manual `## Contents` TOC.** A section that exists but is absent from
the TOC is invisible to anyone navigating by contents. Any structural check must assert BOTH the
heading and the TOC entry — checking only the heading passes a broken page.
- **Bullets need the `- ` prefix.** A block of `**Bold** — text` lines without it renders as one
merged paragraph, not eight bullets. When appending programmatically, write the prefix explicitly
rather than assuming the renderer infers it.
- **Keep the trailing caveat last.** Each guide ends with `- **Verify in your instance**: …`; insert
new content *above* it. Note the wording is "items below" — if the caveat ends up above the new
material, reword it to "items above" instead of leaving a sentence that points at nothing.
- **Path shape differs for topic guides.** Module guides are `docs/modules/<module>/<module>-guide.md`.
Topic guides are `docs/modules/<topic>/<name>-guide.md` (`scripting/angular-guide.md`). A helper that
derives `docs/modules/<key>-guide.md` from a bare module key writes nothing and reports "file
missing" — for module keys build `<module>/<module>-guide.md`.
- **Hedge anything release- or plugin-gated** — "available from Utah onward", "check All › System
Applications › All Available Applications" — these guides are read across Washington→Zurich, so an
unqualified assertion is wrong on someone else's instance.

Verify the live page with a cache-busting query (`?v=$(date +%s)`); a plain fetch can serve a cached
copy and report zero matches for content that did deploy.

### 23. Verifying a claim before you rewrite it (or believe a reviewer)

Any audit, critique, or "fix the guides" task reduces to one question per fact: **is this identifier
citable?** Do not answer it from the rendered documentation site — `docs.servicenow.com` is a JS app,
so `curl` returns a ~140-char shell and a headless browser lands on `Skip to main content`. Fetch the
vendor's own docs source instead, which is markdown and greppable:

```bash
REPO=ServiceNow/ServiceNowDocs; B=australia        # branch = release codename, not 'main'
gh api "repos/$REPO/contents/markdown/it-asset-management/asset-management?ref=$B" --jq '.[].name'
curl -sL "https://raw.githubusercontent.com/$REPO/$B/markdown/<path>.md" -o t.md
```

**Absence of hits is the finding.** A name that appears **0 times** across that repo is not citable:
drop it or hedge it. Presence is equally useful — `substatus` and `ecc_agent` are real, while
`install_substatus`, `sys_mid_server` and `alm_asset_model` return nothing. `gh search code` works but
its quota is small and it starts erroring after a handful of queries, so prefer directory listing +
raw fetch, and re-run the count rather than trusting an earlier one.

Three traps, each of which will make a wrong "correction" look authoritative:

1. **Verify the CORRECTION, not only the claim.** A reviewer that flags an invented table can propose
   an invented replacement. Two such corrections here were themselves absent from the docs source —
   swapping to them would have moved the error, not fixed it.
2. **Verify the claim against the FILE.** A critic asserted an impact matrix with four rows where the
   guide plainly has three urgency columns. Read the offending line before editing anything.
3. **Never trade one unverified name for another.** If you cannot confirm the replacement, remove the
   specific identifier or mark it "verify in your instance" — a hedged gap beats a confident error.

Full table of verified vs non-existent identifiers, and the workflow that produced it, in
`references/verifying-guide-claims.md`.

*Skill version: 1.8*