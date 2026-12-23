---
name: blocked-page-recovery
description: "Use when a fetch fails: 403/429, paywall, WAF, bot wall."
version: 1.0.0
author: Hermes Agent
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [Research, Archives, Wayback, Paywall, WAF, Fallback]
    related_skills: [grounded-citations]
---

# Blocked-Page Recovery

When a page won't fetch — 403/429, Cloudflare "Just a moment...", a paywall,
or a bot-detection interstitial — don't give up and don't loop on the same
URL. Third-party services often hold a **copy** of the page. Work down this
ladder, cheapest first.

## The ladder

```
1. Wayback Machine  — archive.org "available" API  (snapshot + timestamp)
2. archive.today    — domain rotation: archive.ph → .md → .li → .is
3. Jina Reader      — only if JINA_API_KEY is set  (live server-side render)
4. API-first pivot  — look for /api/, /graphql, .json, or RSS on the same host
5. TLS impersonation — curl_cffi with a *stable* JA3 family (safari/firefox); cheap, no browser
6. Real browser     — *installed* Chrome, headful (channel="chrome"); last resort
```

Run it in one shot with the bundled script:

```bash
python3 scripts/recover_page.py "https://example.com/blocked-article" --json
```

The script tries each route in order, validates every body (see "Fake
successes" below), and prints the first genuine hit with its provenance.

## Climb by defense layer, not by habit

WAFs fail at four different layers and the fix differs per layer. Diagnose
which one you hit before escalating — climbing in the wrong order wastes the
most expensive rungs on blocks they cannot fix.

| Symptom | Layer | Climb to |
|---|---|---|
| 403 / connection reset on plain HTTP, but a real browser renders it | TLS + HTTP/2 fingerprint (JA3/JA4) | `curl_cffi` `impersonate="safari"` or `"firefox133"` (rung 5) — Chrome profiles churn their JA3 |
| 200 carrying a tiny body ("Just a moment", "Performing security verification", "Access Denied") | JS document challenge | installed Chrome, headful, persistent profile (rung 6) |
| Document renders fine but the results/data XHR returns 403 | protected data endpoint | find the site's own JSON API, or **drop the target** |
| DNS/connection failure, no HTTP at all | host gone or wrong domain | re-resolve / verify the domain before blaming a WAF |
| 412 with an empty body for a scripted client, same URL 200 from a browser | WAF user-agent rule | send a real browser `User-Agent` (+ `Accept`) and retry before escalating anywhere |

Rules that cost the most time to learn:

- **Playwright's bundled `chromium_headless_shell` is detectable.** Pass
  `channel="chrome"`, `headless=False` and a persistent profile so you drive the
  *installed* browser — the identical page goes 403 → 200. Reach for this before
  any fingerprint-patching library.
- **TLS impersonation fixes handshakes, not document challenges.** `curl_cffi`
  legitimately unlocks sites that only fingerprint the handshake, and still
  returns a 200 challenge page on sites that run a JS interstitial. Judge by
  content, never by status code.
- **`nodriver`'s `evaluate` returns `None` for JS objects** (CDP needs
  `returnByValue`). Make the JS return a string — `JSON.stringify((() => {...})())`
  — then `json.loads` it. Same for any result you expect to be a dict.
- **When the data endpoint itself 403s, browser stealth is the wrong answer.**
  No fingerprint patch makes a server-side authorization check pass: the
  document renders, the search API refuses. Find the real endpoint or stop.
- **Pace a residential IP.** One page every 5–10 s with jitter needs no proxy for
  small-to-medium jobs; hammering it converts a genuine residential address into
  a flagged one.
- **A persistent profile accumulates clearance — retry in the SAME profile before
  calling a site unscrapable.** A 403 whose body already carries the correct
  `<title>` is the challenge layer, not the TLS layer, and the next load in that
  same profile often returns 200 because the interstitial just minted its
  clearance cookie. A fresh profile and any non-JS client (`curl_cffi`) must
  solve the challenge every single time, so their repeated 403s prove nothing
  about the site.
- **Never generalise "unscrapable" from fingerprint-only tests, and never import
  another target's verdict.** Fingerprint, TLS and headful-with-a-fresh-profile
  failures all leave the same axis untested: a browser session with accumulated
  history. Two sites can share a vendor and still differ in whether the cookie
  gate is solvable.
- **A bare HTTP client gets a 412 here; the same URL returns 200 with a browser User-Agent.** A
  412 Precondition Failed with **zero bytes** is a UA/fingerprint policy, not a challenge page and not
  a dead site — every monitoring probe that omits a UA will report the surface as broken while it is
  fine for real users. Set a normal `Mozilla/5.0 … Chrome/…` UA plus `Accept: text/html,*/*` as the
  default for health checks on a site you already know is up, and only escalate to the ladder when the
  body still looks wrong *with* that header. Corollary for reporting: "all surfaces 412" from a
  header-less loop is a probe defect, so re-probe before telling the user their site is down.
- **A 4xx carrying a JSON error body is a schema error, not a block.** Read the
  message before escalating: `{"errorCode":"1101","errorMessage":"Invalid query
  parameter: …"}` means the request was malformed, and a browser will not fix it.
  Batch parameters are the usual culprit — many endpoints reject comma-joined
  lists and need one request per item.

- **A 403 that only affects datacenter/CI ranges is rate/agent policy, not permissions.** The same
  URL returning 403 inside GitHub Actions while returning 200 (full, valid body) from a residential
  IP means the host is throttling automation — no auth header, cookie or header tweak fixes it, and
  escalating to a browser is wasted effort. Confirm the asymmetry by fetching from a different
  network before diagnosing further, then reduce the load instead: honour the `ETag` the server
  already sends (send `If-None-Match`, treat 304 as "unchanged"), fetch on change rather than every
  cycle, and prefer a static mirror (Pages/CDN) over the live origin.
- **Measuring a body with `curl -o /dev/null` can report 0 bytes and a write error.** In Git-Bash/
  MSYS the null device loses large or compressed responses: curl exits 23 (`CURLE_WRITE_ERROR`) and
  `%{size_download}` prints 0 while the server is answering 200 with the full `Content-Length`. Write
  to a real file and `wc -c` it when the size is the finding — otherwise you will report a healthy
  server as serving empty bodies, and chase a defect that does not exist. A 206 with "0 bytes" from a
  ranged request is the same artifact.

Transport-by-layer outcomes, site-class JSON recipes (Shopify storefronts,
retail availability microservices, Next.js payloads) and working snippets:
`references/anti-bot-escalation.md`.

## Your extractor's quota is not the target's block

An extraction tool answering `usage limit exceeded` / `plan limit` says nothing about the page: the target is
fine and every rung of the ladder above is wasted on it. The fix is to change transport, not strategy.

- **Go direct.** For source code use the raw host — `https://raw.githubusercontent.com/<owner>/<repo>/<branch>/<path>`
  returns the exact file with no HTML, no JS, and no quota. For anything else, `curl -sS --max-time 25 <url>`
  plus a parse in code is usually enough.
- **Distrust `200` without a body check.** Several extractors answer with an empty string and no error when a
  per-call limit trips, which reads as "the page is empty". Retry once with a small output budget; if it is
  still empty, switch transport rather than concluding the page is gone.
- **List your sources, don't stop at one.** The user's standing rule is that a single dead source is not a
  finding: chain raw host, direct curl, Wayback, and a search engine before reporting a source unavailable, and
  say which one answered. A one-line "the endpoint is down" after a single failed call is a false negative that
  costs more trust than the missing data.
- **Never report a tool error as a site verdict.** "Source unavailable" must mean every route failed on the
  target's own response — not that one tool was out of credit for the hour.

## Provenance discipline (non-negotiable)

Every recovered copy carries a provenance you MUST preserve when citing:

| Route | Provenance | How to cite |
|-------|-----------|-------------|
| Wayback / archive.today | `snapshot` | Cite WITH the snapshot date: "as archived 2026-08-06". Never present a snapshot as the live page — it may be stale. |
| Jina Reader | `live` | Server-side re-render of the live page; cite normally. |
| Live fetch / browser | `live` | Cite normally. |

If the user needs *current* data (prices, availability, breaking news), a
snapshot is context, not an answer — say so explicitly and note its age.

## Manual routes

### 1. Wayback Machine (best provenance, try first)

```bash
# Discovery: returns closest snapshot URL + timestamp as JSON
curl -sL "https://archive.org/wayback/available?url={URL}"
# Then fetch archived_snapshots.closest.url
```

For enumerating many snapshots (or recovering deleted pages), the CDX index:

```bash
curl -sL "https://web.archive.org/cdx/search/cdx?url={URL}&output=json&limit=10"
```

CDX intermittently returns 503 under load — if it does, fall back to the
`available` API; don't retry-hammer it.

Works for: any publicly crawled URL. Fails for: robots-blocked sites,
never-crawled URLs, JS-only SPAs (snapshots don't render).

### 2. archive.today (paywalls, deleted content)

User-submitted archives — often has paywalled news articles Wayback lacks.
Rate-limits aggressively (429) and rotates domains, so iterate:

```bash
for d in archive.ph archive.md archive.li archive.is; do
  curl -sL --max-time 20 "https://$d/newest/{URL}" -o ~/.hermes/cache/scratch/page.html \
    -w "%{http_code}" && break
done
```

**Validate the body, not the status code** — a 429 still ships several KB of
rate-limit HTML that looks like a success to a size check alone.

### 3. Jina Reader (requires JINA_API_KEY)

`r.jina.ai` re-renders the live page in a real browser server-side and
returns markdown. Anonymous access is dead (401 → Turnstile); a key is
required:

```bash
curl -s -H "Authorization: Bearer $JINA_API_KEY" "https://r.jina.ai/{URL}"
```

Handles JS SPAs that archives can't. Skip this route entirely when the env
var is unset.

### 4. API-first pivot

WAFs protect the HTML surface far more aggressively than the data endpoints
behind it. After 2-3 blocked attempts on a site, stop fighting the HTML and
look for:

- `/api/...`, `/graphql`, or `.json` variants of the page URL
- An RSS/Atom feed (`/feed`, `/rss`, `<link rel="alternate">` in any copy
  you did recover)
- A sitemap (`/sitemap.xml`) revealing canonical URLs that may not be gated

**Documentation portals are the highest-value case.** Their reader SPA is a
thin client over a public content API (`/api/khub/...`, `/api/search`, etc.).
List the page's own network calls with
`performance.getEntriesByType('resource')`, then call the data endpoint
directly with a normal browser User-Agent — no cookies are usually needed.
A 200 response with an empty shell (`Loading application...`, empty shadow
roots) is a render failure, not a block: pivot here before trying archives.
Worked Fluid Topics recipe (bundle discovery, topic list, content endpoint,
base-path pitfall): `references/spa-docs-backends.md`.

**Social platforms are the same story.** x.com's HTML and its `/search` route
answer 403 to non-browser clients and to a driven browser with no logged-in
session — stop retrying and pivot. Individual post bodies are still served by
the public syndication endpoint, no key and no cookies:

```
https://cdn.syndication.twimg.com/tweet-result?id=<STATUS_ID>&lang=en&token=a
```

It returns JSON with `text`, `user.screen_name`, `created_at`,
`favorite_count`. Harvest status IDs from a search engine's `site:x.com`
operator, then hydrate them in one batch script. Recipe, long-form-article
gap, and the credential rule for full search/timeline crawls:
`references/x-post-reading.md`.

## Fake successes — routes that LIE

These return HTTP 200 with a plausible body that is NOT the page. The script
rejects them automatically; reject them manually too:

- **Google Cache is dead** (since mid-2024). `webcache.googleusercontent.com`
  returns 200 + tens of KB, but it's a Google Search interstitial with a JS
  redirect, not a cache. Never use it.
- **AMP caches** (`*.cdn.ampproject.org`) mostly return a ~300-byte
  `<title>Redirecting</title>` meta-refresh stub pointing back at the
  original (blocked) URL. Treating that as success creates a fetch loop.
- **Rate-limit bodies**: archive.today 429 pages are multi-KB HTML. Check for
  the target's actual content (title words, expected strings), not just size.

Detection heuristics the script applies: body under a per-route byte floor;
meta-refresh/JS-redirect stubs whose target is the original host; interstitial
titles ("Just a moment", "Redirecting", "Google Search", "Attention Required").

## Proxy relays: don't

Generic "web proxy" relays are man-in-the-middle by construction. Never send
cookies or Authorization headers through one, and don't use them for anything
the user will rely on — provenance is unverifiable. Prefer archives, which at
least timestamp their copies.
