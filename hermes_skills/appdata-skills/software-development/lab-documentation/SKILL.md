---
name: lab-documentation
description: Clarify EBOND lab markdown for Salesforce OAuth setup.
version: 1
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags:
      - lab-documentation
      - salesforce
      - servicenow
      - oauth
    related_skills: []
---

# Lab Documentation: EBOND ServiceNow↔Salesforce Integration

Class-level skill for clarifying and updating EBOND lab markdown on GitHub Pages. Covers Salesforce External Client App OAuth setup, ServiceNow REST Message OAuth 2.0 profile configuration, and Jekyll site deployment verification.

## When to Use
Use when updating or clarifying EBOND ServiceNow↔Salesforce lab markdown (site/labs/<lab-name>.md) — especially Salesforce External Client App OAuth setup, ServiceNow REST Message OAuth 2.0 profile configuration, or Jekyll/GitHub Pages deployment verification.

## Always-on rules

### Repo and file layout
- Clone with `C:/Program Files/Git/cmd/git.exe` — `git` at `/mingw64/bin/git` is blocked (Permission denied).
- **There are TWO EBOND repos and only one serves the live lab page.** The GitHub Pages site at `eltonaguiar.github.io/EBOND_ServiceNowSalesforce/` is built from `eltonaguiar/EBOND_ServiceNowSalesforce` (the repo that contains `site/labs/<lab-name>.md` and `.github/workflows/gh-pages.yml`). The `eltonaguiar/EBOND_ServiceNowSalesforce_RUN` repo is run notes / a README only — editing its `README.MD` does NOT change the live lab page. Before editing, confirm which repo has `site/labs/`; when the user says "update our lab page", they mean the `site/labs/*.md` source in `EBOND_ServiceNowSalesforce`, not the `_RUN` README. Getting this wrong means the user sees no change after a successful push.
- Lab markdown lives under `site/labs/<lab-name>.md` (Jekyll site under `site/`), even though the public URL path is `/labs/<lab-name>/`.
- The lab page has its own rich section set. Grep the file for the target heading/anchor (e.g. `id="rule"`, `## 4.`) before inserting — the live page's structure differs from the `_RUN` README.
- **Fetch before you edit, not before you push.** Run `git fetch origin` and compare `git rev-parse HEAD` with `git rev-parse origin/main` as the FIRST action of the session. Editing on a clone that is behind origin produces a commit you then cannot push (`! [rejected] main -> main (non-fast-forward)`), and the fix is a rebase that re-writes your work. If behind and nothing is committed yet, `git reset --hard origin/main` and redo the edit; if you already committed, `git pull --rebase origin main` then push again. A `fix/...` branch appearing under `* [new branch]` in the fetch output means someone (including a prior session) already worked this area — check it before duplicating the change.
- Commit and push to `main`; GitHub Pages deploys via `.github/workflows/gh-pages.yml` (in the site repo).
- After every push, run `gh run list --repo eltonaguiar/EBOND_ServiceNowSalesforce --branch main -L 3` and wait for the Pages deploy run to report `conclusion: success` before declaring the change live.
- Verify the live page actually contains the new text: `curl -s https://eltonaguiar.github.io/EBOND_ServiceNowSalesforce/labs/<lab-name>/ | grep -c "<unique new phrase>"` — a push + green deploy is not proof the section rendered.

### Before every commit
- Grep the file for the user's email (`eaguiar2015@yahoo.ca`) — must not appear anywhere. Redact email and Consumer Secret from all screenshot instructions.
- Grep for `eaguiar2015` specifically; do not rely on visual scan.

### Salesforce External Client App section
- Distribution State: choose **Local** for single-org labs. Local is permanent (cannot promote to Packaged later) and is **not copied into cloned/refreshed sandboxes** — recreate in each sandbox. Choose **Packaged** only for 2GP managed-package distribution to other orgs.
- Contact Email: a support contact Salesforce uses to reach you/your team (security/compliance issues). Not shared with installing admins; no per-call or data emails. Use your own email or a team alias.
- OAuth scopes: select exactly **Manage user data via APIs (`api`)** for client-credentials labs. `full` is too broad and does not return a refresh token by itself.
- Tab locations: OAuth settings (Enable OAuth, Client Credentials flow, Callback URL, scopes, Consumer Key/Secret) are on the **Settings** tab of the app detail page. Permitted Users (Admin approved users are pre-authorized) is on the **Policies** tab. Both are only accessible **after clicking Create** on the New form — they are not on the New form itself.
- Consumer Key/Secret: write down immediately after Create — never shown again. Belong in ServiceNow's credential record, not in a file or repo.
- Token URL: `https://YOUR_DOMAIN.my.salesforce.com/services/oauth2/token` — **not displayed anywhere in the Salesforce UI**. Construct from the org's My Domain (browser address bar or Setup → Domain Management → My Domain). `login.salesforce.com` does not work for client credentials.

### Salesforce OAuth Provider section (ServiceNow)
This skill's OAuth tables below focus on **Client Credentials**. If the lab instead uses the **Authorization Code** flow (User OAuth entity, `oauth_redirect.do` callback, browser sign-in), read `references/authorization-code-and-patch.md` first — it carries the flow-specific fixes (`.develop.` My Domain, self-authorize, PKCE, blank scope, Basic Authorization Header, PATCH `Content-Type`, External-ID REST URL) that are NOT in the client-credentials tables and cost hours when missed.

Before configuring ServiceNow's REST Message OAuth Entity Profile, create an OAuth Provider record in ServiceNow:
- Navigate: **System OAuth → OAuth Providers**. If that menu item doesn't exist on your instance, try **System OAuth → Application Registry** — some PDI releases use that name instead.
- Click **New** and fill in:

| Field | Value |
|---|---|
| Name | `Salesforce` |
| Client ID | The **Consumer Key** from the Salesforce External Client App |
| Client Secret | The **Consumer Secret** from the Salesforce External Client App |
| Default Grant type | **Client Credentials** — change from the default "Resource Owner Password Credentials" |
| Token URL | `https://YOUR_DOMAIN.my.salesforce.com/services/oauth2/token` |
| Authorize URL | `https://YOUR_DOMAIN.my.salesforce.com/services/oauth2/authorize` |
| Token Revocation URL | `https://YOUR_DOMAIN.my.salesforce.com/services/oauth2/revoke` |
| Redirect URL | Leave as-is (`.../oauth_redirect.do`) |
| Accessible from | All application scopes (default) |
| Active | ✅ checked |

- Click **Submit** to save the provider.

### OAuth Provider tabs (fill all three before Submit)

**Critical navigation note:** The three tabs (OAuth Entity Profiles, OAuth Entity Scopes, OAuth Entity Resources) are on the **main OAuth Provider form** — the list/detail page you see after clicking the provider name in Application Registries/OAuth Providers. If you click into a profile row to edit it, you're on a separate **profile detail view** that does NOT have those tabs. You must be on the main provider form to see and fill all three tabs.

**OAuth Entity Profiles tab** — click **+** → insert a new row:
| Field | Value |
|---|---|
| Name | `Salesforce OAuth Client Credentials` |
| Is default | ✅ checked |
| Grant type | **Client Credentials** |

**OAuth Entity Scopes tab** — click **+** → insert a new row:
| Field | Value |
|---|---|
| Name | `api` |
| OAuth scope | `api` |

**OAuth Entity Resources tab** — click **+** → insert a new row:
| Field | Value |
|---|---|
| OAuth Resource | `https://YOUR_DOMAIN.my.salesforce.com/services/data/latest` |

<details>
<summary><strong>Default Grant type dropdown — every option explained</strong> <em>(tap to open)</em></summary>
| Option | What it does | Use it for this lab? |
|---|---|---|
| Authorization Code | User signs in via browser redirect; ServiceNow exchanges an authorization code for a token. Needs a human to log in. | No — interactive user login |
| Resource Owner Password Credentials | ServiceNow sends the user's Salesforce username + password directly for a token. Less secure; being phased out. | No — we don't want to handle passwords |
| Client Credentials | Machine-to-machine. ServiceNow authenticates as the app itself using Client ID + Client Secret. No user involved. | **Yes — this is what we need** ✅ |
| JWT Bearer | ServiceNow sends a signed JWT instead of a client secret. Advanced; needs certificate setup. | No — overkill for this lab |
| SAML2 Bearer | ServiceNow sends a SAML assertion. Used for enterprise SSO. | No — not for server-to-server |
| Token Exchange | ServiceNow exchanges one token for another with different scope/audience. | No — not needed here |

Choose **Client Credentials** — ServiceNow authenticates as the app itself, which is exactly what this lab needs (ServiceNow calling Salesforce's API without a human logging in).
</details>

<details>
<summary><strong>OAuth Entity Profile Grant type dropdown — every option explained</strong> <em>(tap to open)</em></summary>
| Option | What it does | Use it for this lab? |
|---|---|---|
| Authorization Code | User signs in via browser redirect. Needs a human to log in. | No — interactive user login |
| Resource Owner Password Credentials | ServiceNow sends username + password for a token. | No — we don't want to handle passwords |
| Client Credentials | Machine-to-machine. ServiceNow authenticates as the app itself. | **Yes — this is what we need** ✅ |
| JWT Bearer | ServiceNow sends a signed JWT token instead of a client secret. | No — overkill, needs certificates |
| SAML2 Bearer | ServiceNow sends a SAML assertion for enterprise SSO. | No — not for server-to-server |
| Token Exchange | ServiceNow exchanges one token for another with different scope/audience. | No — not needed here |

Choose **Client Credentials**. Your screenshot may show "Resource Owner Password Credentials" selected — change it.
</details>

<details>
<summary><strong>Client ID / Client Secret = Consumer Key / Consumer Secret</strong> <em>(tap to open)</em></summary>
Yes — they're the same values with different names. Salesforce calls them **Consumer Key** and **Consumer Secret**; ServiceNow calls them **Client ID** and **Client Secret**. Copy them from the Salesforce External Client App (written down at Create time) into the corresponding ServiceNow fields.
</details>

<details>
<summary><strong>OAuth scope column — what does it need to match?</strong> <em>(tap to open)</em></summary>
The **Name** column is a local ServiceNow label — it can be anything. The **OAuth scope** column is the actual value sent to Salesforce's token endpoint, so it must match a scope Salesforce recognizes.

| Scope value | What it means | Use it? |
|---|---|---|
| `api` | Manage user data via APIs — read, create, update, delete records via REST/Bulk API | **Yes — this is what we need** ✅ |
| `full` | Full access to all data the user can reach | No — too broad, and doesn't return a refresh token by itself |
| `web` | Access Salesforce web pages / Visualforce | No — browser-based flows only |
| `refresh_token` / `offline_access` | Return a refresh token for long-lived access | Optional — usually unnecessary for client credentials |
| `abcd` (or anything made up) | Not a real Salesforce scope | **No — Salesforce will reject it** |

You cannot use "abcd" — Salesforce checks the scope value against its valid scopes list and rejects unknown values. `api` is the narrowest scope that lets ServiceNow update Cases via REST API.
</details>

<details>
<summary><strong>OAuth Resource — what is this URL?</strong> <em>(tap to open)</em></summary>
The OAuth Resource is the **base URL of the Salesforce API** that this OAuth Provider authorizes ServiceNow to access. It must use the **same domain** as the Token URL on your OAuth Provider form — e.g. if your Token URL is `https://orgfarm-e1f47f3d5e-dev-ed.my.salesforce.com/services/oauth2/token`, your OAuth Resource must be `https://orgfarm-e1f47f3d5e-dev-ed.my.salesforce.com/services/data/latest`.

```
https://YOUR_DOMAIN.my.salesforce.com/services/data/latest
```

Replace `YOUR_DOMAIN` with your actual Salesforce domain. Use `latest` as the API version — Salesforce resolves this to the most recent version your org supports automatically.

It is **not** the same as the Token URL:
- Token URL: `https://YOUR_DOMAIN.my.salesforce.com/services/oauth2/token` — where ServiceNow goes to *get* the access token
- OAuth Resource: `https://YOUR_DOMAIN.my.salesforce.com/services/data/latest` — the API the token will be used to *call*</details>
</details>

### ServiceNow REST Message section
- Find the Salesforce domain from the browser address bar (`https://YOUR_DOMAIN.my.salesforce.com/lightning/...`) or Setup → Domain Management → My Domain.
- REST Message Endpoint: `https://YOUR_DOMAIN.my.salesforce.com/services/data/latest` (replace domain; use `latest` so Salesforce resolves the newest version automatically — do not hardcode a version number like v68.0).
- **To verify which API versions your org supports**, call the Versions endpoint (no auth required): `https://YOUR_DOMAIN.my.salesforce.com/services/data/` — returns a JSON list of all available versions. Use the highest version number, or just `latest`.
- Authentication: `OAuth 2.0` + an OAuth 2.0 profile. Create the profile on the REST Message record's Authentication lookup → New:
  - Choose **Connect to a third party OAuth Provider - Outbound** when the dialog appears.
  - OAuth provider: select the **Salesforce** provider created above.
  - Grant type: **Client Credentials**.
  - OAuth Entity Profile Scopes: add scope `api`.
  - Name: `Salesforce OAuth Client Credentials`.
- Save the profile, then select it back on the REST Message Authentication field.
- Why PATCH not POST/PUT: PATCH updates only fields sent; POST creates; PUT replaces whole record.
- Request body field mapping (paste into the HTTP Method record's Content text area under HTTP Query Parameters):

| Salesforce Case field | ServiceNow Incident field / value |
|---|---|
| Subject | `${subject}` (Incident short_description) |
| Description | `${description}` (Incident description) |
| Snow_Number__c | `${number}` (Incident number) |
| Snow_Sync_Source__c | `servicenow` (fixed text) |

<details>
<summary><strong>Full JSON body (copy-paste)</strong> <em>(tap to open)</em></summary>

```json
{
  "Subject": "${subject}",
  "Description": "${description}",
  "Snow_Number__c": "${number}",
  "Snow_Sync_Source__c": "servicenow"
}
```
</details>

<details>
<summary><strong>What the ?? means</strong> <em>(tap to open)</em></summary>
The Authentication field shows `OAuth 2.0` plus a profile name — e.g. `OAuth 2.0, Salesforce OAuth Client Credentials`. The profile is the reusable credential block. You create it once here and reuse it for every REST Message that calls this same Salesforce org.
</details>

### Deployment verification
- **A table or code block rendered in the chat reply is NOT the deliverable.** The deliverable is the pushed commit plus a green Pages run plus the string present on the live URL. Never claim a page change from chat output alone — the user checks the URL.
- After `git push origin main`, run `gh run list --repo eltonaguiar/EBOND_ServiceNowSalesforce --branch main` to find the Deploy GitHub Pages run.
- Wait for `conclusion: success`; do not declare done until the deploy run completes. A push triggers three workflows (Validate SWARM, Lab contract, Deploy GitHub Pages) — all three must be `success`, and Deploy GitHub Pages is the slowest, so poll it last.
- Verify the live page actually contains the new text: `curl -s https://eltonaguiar.github.io/EBOND_ServiceNowSalesforce/labs/<lab-name>/ | grep -c "<unique new phrase>"` — a push + green deploy is not proof the section rendered. For several strings at once, run `scripts/verify_live_lab.py <url> "<string>" "<string>"`.
- **`terminal(timeout=...)` is in SECONDS.** Pass `90`, never `60000`. A huge value is over the 600 s foreground cap, so the tool silently promotes the call to a background process and returns no output; you then re-poll, get promoted again, and flood the session with "Status running" lines. To wait for a deploy, put the wait inside ONE call: `for i in 1 2 3 4 5 6; do gh run list --repo … -L 3; sleep 30; done` with `timeout=300`.
- Only stop that loop when a run reports `completed success` (or `failure`) for your commit message; `queued` / `waiting` / `in_progress` mean keep waiting.
- **Browsers and the CDN serve stale copies right after a deploy.** A cached page shows the old section with zero `.highlight` spans and reads as “the formatting never applied” while the deployed HTML is fine. Verify with `curl -sS -o file.html "<url>?cb=$RANDOM"` and grep that file; in a browser set `cdp('Network.setCacheDisabled', cacheDisabled=True)` before `goto_url`. A path passed to `curl -o` in a later `cd` lands somewhere you did not expect — write it with an absolute path and confirm it exists with `search_files (target='files')`.
- A phrase you removed can still appear in the HTML as an example inside a warning callout. Before concluding the deploy is stale, check whether the match sits inside prose rather than inside the code block you edited.

### Sync direction and loop guards
- Each side fires on exactly ONE event: the Salesforce Flow is **Case created** only; the ServiceNow business rule is `async` with **Update checked, Insert unchecked**. One create-edge plus one update-edge cannot loop, so no echo flag is needed.
- **Guard on the event, never on a data field.** `u_sync_source` is a birth label: the inbound Flow writes `salesforce` once and nothing ever changes it. A rule that tests it returns on every later human edit — the return path dies silently while the page still looks correctly configured. This is the single most common “nothing happens” bug in these labs.
- If a side must fire on update in both directions, guard on the **writer**: ServiceNow `current.getDisplayValue('sys_updated_by') === '<integration user>'`; Salesforce `Snow_Sync_Source__c != 'servicenow'`. A data field cannot say who changed the record just now.
- Describe `u_sync_source` in lab prose as a birth label for reporting, and say explicitly that it is not a loop guard.
- Every automation row in the lab (Flow, business rule, REST Message, OAuth profile) belongs in a table with: system, type, **which lab defines it**, when it fires, and the guard it carries. “That insert fires the rule” is meaningless without naming the rule, its type, and its lab.
- Full model, field-ownership rules, and the diagnostic ladder for “the Case never updated”: `references/bidirectional-sync.md`.

### Step tables and code blocks (site formatting)
- When the user asks for a step's settings **and** its script "in a table with a border", build a **raw HTML table** with inline styles, not a Markdown pipe table. Kramdown will not render a fenced code block inside a Markdown table cell — the fences come out as literal text.
- Shape that works: `<table style="border-collapse:collapse; width:100%; border:2px solid #333;">` with `<th>`/`<td>` each carrying `border:1px solid #333; padding:8px;`, a header row `Step | Action | Details`, one row per step, and the script inside `<pre style="margin:0; white-space:pre-wrap; font-size:0.85em;"><code>…</code></pre>` in the Details cell.
- **Escape the script's `<` and `>` as `&lt;` / `&gt;` inside `<pre><code>`.** Unescaped `< 200` / `>= 300` are parsed as tags and silently swallow the rest of the line.
- Inside a raw HTML block, write markup explicitly — `<strong>`, `<code>`, `<br>`, `<ul>` — do not assume Markdown inside the block will be processed.
- Keep the prose that explains the code **outside** the table; the table carries what to click and what to paste, the paragraph carries why it works.
- For any non-trivial server-side script (Business Rule, Script Include, etc.), present **two versions** inside the table cell: (1) a collapsed `<details markdown="1">` block titled `CODE WITH COMMENTS` that contains the fully-annotated version with header block, per-line comments, CRUD equivalence, parameter-escaping rationale, and breadcrumb to the REST Message / HTTP Method record; (2) an open `<details open markdown="1">` block titled `CODE` that contains only the production-ready script. The commented version is the learning aid; the open version is the one the learner copies.
- Syntax highlighting is mandatory for every code block that contains comments or keywords. Use the single dark-friendly palette in `references/code-presentation.md`: the `pre` background is dark in BOTH themes (`--pre-bg`), so one palette covers light and dark and GitHub-light colours (dark-blue strings on `#0f1720`) are invisible.
- **A long script goes in its own `colspan="3"` row of the bordered table, never inside the 3-column Details cell.** A 150-line `<pre>` in a narrow cell forces the whole page wider than the viewport. Add `table-layout:fixed` on the table, widths on the `<th>`s (~17% / 15% / 68%), a new `<tr><td colspan="3">` holding both code blocks, and `td pre { max-width:100%; overflow-x:auto; }` so only the block scrolls.
- Verify the palette by measurement, not by eye: `getComputedStyle` on `.highlight .cm/.c1` (comments), `.kd/.k` (keywords), `.s1/.s2` (strings) inside the deployed page.

### Completeness: every field on the form
- When a lab step has the learner fill in a platform form, document **every field visible on that form**, in form order, starting with **Name**. A reader with the form open in front of them should never have to invent a value.
- The fields that are easy to omit and always get missed: the record **Name**, the **Condition / filter**, **Advanced** checkboxes (Insert/Update/Delete/Query/Display), **Priority**, **Application** scope, and **Active**.
- Recommend a concrete name that encodes system + object + direction + timing, e.g. `EBOND Salesforce Incident Async`, and mark it as "or any descriptive name" so the learner knows it is a label, not a magic string.
- When the user sends a screenshot of the form, diff the fields on the screenshot against the documented list and add the missing ones — the screenshot is the acceptance test for the step, not a decoration.

### Resolving stubborn patches (line endings / large files)
- When `patch` keeps reporting "no match" on a block copied from `read_file`, suspect line-ending mismatch (CRLF vs LF). Do not keep re-guessing the anchor: do one full `read_file`, then replace in Python — `open().read()` → `str.replace()` → `open(...,'w').write(...)` — which is line-ending agnostic.
- Anchor patches on **headings / section markers** rather than code-block tails; headings are unique, code tails repeat and drift in whitespace.

### User preferences (standing)
- End-to-end execution with real verification — no clarifying questions, snippets to paste, or alternatives instead of the change itself.
- ELI5 explanations in technical documentation.
- Include "What's next" callouts at section boundaries so the user knows where to go.
- Add vendor documentation references for URLs not shown in the platform UI.
- Use collapsed `<details>` blocks for dropdown option tables and deep-dive reference material so the non-hidden section stays focused on exactly what to select.
- **Plain wording over jargon.** If a term needs a paragraph to defend it, replace the term and explain with a concrete example — “birth label” beats “provenance”; “the text "servicenow" is not your sys_id” beats “literal substitution”. The user stops reading at words that need decoding.
- **Read attached screenshots as evidence, not decoration.** Load them with vision and transcribe the actual field values (endpoint string, Content body, status code, error message). The exact text on the screen is what identifies the fault; a summary of the page does not.

## Pitfalls
- **Editing a stale clone.** Fetch and compare against `origin/main` before the first edit; otherwise the push is rejected non-fast-forward and you rebase work you already believed was done.
- **Claiming a change that was never committed.** Rendering the requested table in the chat reply leaves the live page untouched; the user will open the URL and see the old formatting. Edit `site/labs/<lab>.md`, commit, push, watch the deploy, then say it is live.
- **Live page edited in the wrong repo.** The live lab page comes from `EBOND_ServiceNowSalesforce/site/labs/*.md`, not `EBOND_ServiceNowSalesforce_RUN/README.MD`. Confirm the repo has `site/labs/` before editing; a successful push to `_RUN` changes nothing the user can see.
- **OrgFarm My Domain needs `.develop.`.** OrgFarm/playground orgs resolve at `<name>-dev-ed.develop.my.salesforce.com`; the same host without `.develop.` returns `DNS_PROBE_FINISHED_NXDOMAIN`. Every URL (authorize/token/revoke/REST/OAuth Resource) must use the `.develop.` host.
- **PATCH returns `INVALID_CONTENT_TYPE` without a `Content-Type: application/json` HTTP header** on the REST Message method. Send Credentials = Basic Authorization Header for the auth-code flow (In Request Body for client credentials — they differ by flow).
- **`${param}` in a REST Message endpoint DOES substitute — keep the placeholder.** `sn_ws.RESTMessageV2` replaces `${snow_sys_id}` in the URL path when `setStringParameterNoEscape` is set (verified: an empty parameter produced `/sobjects/Case/Snow_Sys_Id__c/`, a real sys_id produced `HTTP 200` for the right Case). Do NOT hardcode a test value in the endpoint: a literal like `/Snow_Sys_Id__c/servicenow` silently targets a Case that does not exist and every test looks green while nothing updates. The External ID field must still be created as **External ID (and Unique)** in Salesforce.
- OAuth token URL is not in Salesforce Setup — construct it from My Domain. Do not tell the user to look for it in the UI.
- External Client App OAuth settings are on the Settings tab, not Policies. Policies holds Permitted Users only.
- Policies fields may appear read-only until an Edit button is clicked on the detail page.
- `git` at `/mingw64/bin/git` is blocked; always use `C:/Program Files/Git/cmd/git.exe`.
- Consumer Secret is shown once after Create; if missed, it cannot be recovered.
- `login.salesforce.com` does not work for client credentials token exchange.
- `System OAuth → OAuth Providers` may not exist on some PDI instances — try **System OAuth → Application Registry** instead.
- Default Grant type on the OAuth Provider form defaults to "Resource Owner Password Credentials" — must be changed to **Client Credentials**.
- OAuth Entity Profile Grant type may also default to "Resource Owner Password Credentials" — must be changed to **Client Credentials** on the profile tab too.
- OAuth scope value must match a Salesforce-recognized scope — made-up values like "abcd" are rejected by Salesforce's OAuth server.
- Send Credentials on the OAuth Provider form should be **In Request Body (Form URL-Encoded)** for client credentials.

## References
- Verification helper: `scripts/verify_live_lab.py <url> "<string>" …` — asserts the deployed page contains the strings you added (a green deploy is not proof of rendering).
- Code presentation (two-version collapsed/visible blocks + Rouge CSS): `references/code-presentation.md`
- Bidirectional sync: event model, field ownership, guard design, and the “Case never updated” diagnostic ladder: `references/bidirectional-sync.md`
- Salesforce Help — OAuth Tokens and Scopes: https://help.salesforce.com/s/articleView?id=sf.remoteaccess_oauth_tokens_scopes.htm&language=en_US&type=5
- Salesforce Developer Guide — REST API: https://developer.salesforce.com/docs/atlas.en-us.api_rest.meta/api_rest/intro_what_is_rest_api.htm
- Salesforce Developers — List Available REST API Versions: https://developer.salesforce.com/docs/platform/api-rest/guide/dome-versions.html
- Salesforce Developers — Versions Resource: https://developer.salesforce.com/docs/platform/api-rest/guide/resources-versions.html