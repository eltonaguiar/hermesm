# Documentation portals that render through a content API

Worked example: ServiceNow product docs (`www.servicenow.com/docs`), which is a **Fluid Topics**
reader. The pattern generalises to most enterprise doc portals (Fluid Topics, Paligo, Zoomin,
MadCap, ReadMe, Docusaurus-with-search-backend).

## Symptom that is NOT a block

| Signal | What it means |
|---|---|
| HTTP 200, correct `<title>`, body text ~20 chars ("Skip to main content") | The reader shell loaded; the client never hydrated |
| `Loading application...` / `FT-application-loader` still visible after 30-60 s | App boot failed in this browser (shadow DOM stays empty) |
| `document.querySelectorAll('*')` shows shadow roots but `shadowRoot.innerText === ''` | Content is fetched at runtime into a component that never populated |
| Extractor returns `422 content_not_extracted` | Server-side extractor also saw only the shell — retrying will not help |

A 200 with an empty shell is a **render failure**, not a WAF. Do not conclude "the site blocks me"
and do not jump to Wayback; pivot to the content API first.

## Find the backend in one call

From the loaded shell page, list the network calls that look like data:

```js
performance.getEntriesByType('resource').map(e => e.name)
  .filter(n => /api|khub|content|topics|json/i.test(n))
```

Then fetch the candidate **in-page** (same-origin, no CORS) and read its shape:

```js
const j = await (await fetch('/docs/api/khub/maps/MAP_ID/topics')).json();
return j.slice(0, 2);
```

If you control the browser only loosely, do the same fetch from Python with a normal desktop
User-Agent — public doc portals usually do not require cookies:

```python
requests.get(url, headers={"User-Agent": "Mozilla/5.0 ... Chrome/131.0 Safari/537.36"}, timeout=30)
```

## Fluid Topics shape (ServiceNow, verified)

```
GET /docs/api/khub/maps
    → all bundles (≈1,500 across releases/languages)
      each: {id, title, metadata[{key, values}], prettyUrl, readerUrl}

GET /docs/api/khub/maps/{mapId}/topics
    → every topic (≈3,000 per bundle)
      each: {id, title, contentApiEndpoint, readerUrl, breadcrumb}

GET /docs/api/khub/maps/{mapId}/topics/{topicId}/content
    → clean HTML fragment (10-130 KB), including tables and code blocks
```

Pick the bundle by `metadata` value such as `ft:originId = brazil-bundle-itom-en-us` (release +
product family), not by guessing ids. Different product areas are different bundles: for ServiceNow
Discovery you need the ITOM bundle, for CMDB/IRE the "ServiceNow AI Platform Capabilities" bundle.

### The base-path pitfall (costs a false "403 blocked")

`contentApiEndpoint` comes back as `/api/khub/...`, but it is relative to the **portal base path**
(`/docs`), not to the origin root. Fetching it as `https://host/api/khub/...` returns
**403 Access Denied** from the CDN — which looks like an auth wall but is just the wrong path.

```python
url = BASE + "/docs" + topic["contentApiEndpoint"]   # correct
# https://www.servicenow.com/docs/api/khub/maps/<map>/topics/<topic>/content
```

Generalise: when an API response contains relative `*ApiEndpoint` / `*Url` fields, resolve them
against the app base path you observed in the network log, not against the origin.

## Bulk fetch recipe

1. Resolve the map and fetch its topic list once; cache `{id: {title, contentApiEndpoint}}`.
2. Select topics by title regex (e.g. `properties|identification|reconciliation|duplicate`) — do not
   fetch all 3,000.
3. Fetch each content endpoint, strip HTML with stdlib `HTMLParser` (keep `h1-h6`, `li`, `tr/td`,
   `pre`), and prepend a provenance header:

```html
<!-- source: https://www.servicenow.com/docs/r/... -->
<!-- api:    https://www.servicenow.com/docs/api/khub/maps/.../content -->
<!-- title:  Discovery properties -->
```

4. Save raw text to disk (one file per topic) and write a `SOURCES.md` index. The API is
   undocumented and can change; cached text keeps claims checkable.

## Why not just use the browser

Even when Chromium runs, the reader may never hydrate (headless detection, blocked boot API, slow
app). The backend API is the same public data with none of that fragility, and it returns HTML you
can parse deterministically. Keep the browser for pages that genuinely need interaction.

## Related

- `scripts/recover_page.py` in this skill covers archives/Jina; this reference covers the
  **API-first** route when the page is a client-rendered documentation portal.
