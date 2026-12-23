# Anti-bot escalation: transports, layers, recipes

Companion to the ladder in SKILL.md. Use when rungs 1–4 (archives, Jina,
API pivot) are exhausted or the user needs *live* data that snapshots cannot
carry — prices, stock, search results.

## 1. Match the transport to the defense

| Defense | Cheapest transport that wins | Why it works |
|---|---|---|
| Nothing (normal site) | plain `requests`/`curl` | baseline; check this before adding dependencies |
| Handshake fingerprint only (JA3/JA4, HTTP/2 frame order) | `curl_cffi` `impersonate="safari"` / `"firefox133"` | reproduces a real ClientHello; Safari/Firefox profiles are byte-stable, Chrome profiles are not |
| JS document challenge (Cloudflare interstitial, PerimeterX) | installed Chrome, headful, persistent profile | challenge scripts execute against a genuine engine with real GPU/font surfaces |
| Server-side authz on the data call | the site's own JSON endpoint, or nothing | the block is not a fingerprint problem; it is an authorization problem |
| Login-gated content | user's real session/profile | see "Session reuse" below |

**Order of attempts:** plain HTTP → `curl_cffi` → headful installed Chrome →
site-specific JSON API. Do not open a browser to fetch a page that answers
plain HTTP, and do not keep fighting a 403 data call with browsers.

## 2. `curl_cffi` — TLS impersonation without a browser

```python
from curl_cffi import requests as creq

r = creq.get(url, impersonate="chrome", timeout=35,
             headers={"Accept-Language": "en-CA,en;q=0.9"})
```

- **Pick the impersonation family by stability, not by target brand.** Measured
  against a server-side TLS echo, 5 runs each: `chrome` and `chrome124` produced
  **5 distinct JA3 values in 5 runs** — real Chrome varies its ClientHello per
  connection, so there is no stable Chrome JA3 to imitate. `safari`,
  `safari17_0`, `firefox133` and `firefox` each produced **1 unique JA3 across 5
  runs**. JA4 and the HTTP/2 fingerprint were single-valued for all seven
  profiles.

  So against a JA3 allowlist, impersonating Chrome is the *worst* choice of the
  six; use a Safari or Firefox profile. Do not read a Chrome-impersonation
  success as evidence that JA3 mattered — it means the site was not checking
  JA3 at all.

  | profile | unique JA3 / 5 runs | unique JA4 | unique h2 |
  |---|---|---|---|
  | `chrome`, `chrome124` | 5 | 1 | 1 |
  | `safari`, `safari17_0` | 1 | 1 | 1 |
  | `firefox133`, `firefox` | 1 | 1 | 1 |

- It returns fast and cheap — use it as the *diagnostic* as well as the fix: if
  `curl_cffi` gets the real page, the site only fingerprints the handshake.
- It does **not** execute JS, so an interstitial will still be an interstitial,
  and it can never obtain a clearance cookie that only the challenge script can
  mint. Four different TLS profiles returning a **byte-identical** block (same
  byte count) is proof the decision is not fingerprint-based — stop tuning the
  handshake at that point.

## 3. Installed Chrome, headful, persistent profile

This is the single highest-leverage change when a page must actually render.

```python
from playwright.sync_api import sync_playwright

ctx = p.chromium.launch_persistent_context(
    user_data_dir=PROFILE_DIR,          # persisting makes it look like a returning user
    channel="chrome",                   # INSTALLED Chrome — not the bundled headless shell
    headless=False,                     # headful: GPU/font/window surfaces are real
    no_viewport=True,
    args=["--disable-blink-features=AutomationControlled"],
    ignore_default_args=["--enable-automation"],
)
```

A headful window will appear on the user's desktop — that is expected and
acceptable when they asked for the scrape.

**Clearance is cumulative: keep the profile and retry in it.** On a DataDome-class
site the sequence in one persistent profile is `403` (body already carrying the
real `<title>`) and then `200` on the next load, because the interstitial ran and
minted `datadome` / `__cf_bm` cookies. Practical consequences:

- Reuse one `user_data_dir` across runs; a fresh profile starts the challenge over
  and will make a solvable site look unsolvable.
- Retry once in the same profile before concluding failure, and watch whether body
  length grows across visits — growth means the challenge cleared.
- Deleting that profile is deleting your access. Pacing stops mattering for the
  first request (it is allowed or refused on its own) and starts mattering for
  keeping the session.

`nodriver` drives the same browser over raw CDP with no webdriver surface at
all; it is the fallback if Playwright is still detected. Two API traps:

```python
# evaluate() returns None for JS objects — return a STRING instead
data = json.loads(await page.evaluate("JSON.stringify((() => { ... return out; })())"))

# and guard the probe the same way; a bare arrow returns the function itself
probe = json.loads(await page.evaluate(
    "JSON.stringify((() => ({t: document.title, n: document.body.innerText.length}))())"))
```

`patchright` (patched-CDP Playwright fork) was tested on one cloud-protected
retail target and showed no advantage over plain headful Playwright. Not a
general verdict — just do not treat it as a silver bullet.

## 4. Site-class JSON recipes

Retailers and storefronts that render HTML also serve the same data as JSON,
usually less protected than the page. Grep the recovered HTML for the platform
tell before writing selectors.

### Shopify storefronts

Tell: `shopify` appears hundreds of times in the HTML; `cdn.shopify.com` script
srcs. Public search endpoint, no key:

```python
r = creq.get("https://<store>/search/suggest.json", params={
    "q": "playstation 5",
    "resources[type]": "product",
    "resources[limit]": "10",
    "resources[options][unavailable_products]": "last",
}, impersonate="chrome", timeout=35)
prods = r.json()["resources"]["results"]["products"]
# each: title, price, available, url
```

This converts a JS-only search page into structured data with **no browser at
all**. Check for Shopify before trying to parse markup.

### Next.js sites

Tell: `<script id="__NEXT_DATA__">`. Parse that JSON and walk it for objects
carrying a name + price rather than scraping DOM nodes — the DOM is a render of
the same payload and is far more brittle.

### Retail availability microservices

Product HTML is often WAF-protected while the availability/fulfilment service
is open, taking SKU + postal code and returning stock state directly:

```
https://<retailer>/ecomm-api/availability/products?accept-language=en-CA
  &postalCode=M5G&skus=<SKU>&quantities=1
```

Returns per-SKU `shipping.status` (`InStock` / `SoldOutOnline`) and
`pickup.status`, plus a seller id. A `sellerId` that is not the retailer's own
means a marketplace/scalper listing — compare that price against first-party
stock before reporting anything as "available at retail price".

**One SKU per request.** These endpoints commonly reject a comma-joined list with
HTTP 412 and a JSON body (`Invalid query parameter: …skus`) — that is a schema
error, not a bot block. Loop the SKUs instead of batching them, and check the
response body before reaching for a browser.

## 5. Validate the body, never the status

Every blocked response in this space is a 200 or a 403 with *something* in it.
Accept a fetch only when all three hold:

1. body exceeds a floor for the route (a rendered search page is tens of KB;
   a challenge page is ~0.3–8 KB);
2. none of the challenge markers appear in the first few KB — `just a moment`,
   `access denied`, `performing security verification`, `verifying you are
   human`, `attention required`, `perimeterx`, `px-captcha`;
3. the expected content is actually present — the search term, a price token,
   an expected JSON key.

A 200 that fails (3) is a render failure or a block, not a success. This is the
same discipline as the "Fake successes" section in SKILL.md.

## 6. Pacing on a residential IP

A home connection is already a residential address — the scarce asset. For
small-to-medium jobs, one page every 5–10 s with random jitter, over a stealth
transport, needs no proxy at all. Batching into fewer, denser queries beats
many thin ones. Never parallelise aggressively from the user's own IP: the
downside is a flagged household address, not a banned datacenter.

## 7. Session reuse

When content is login-gated, drive the user's own profile (their real cookies
and history) rather than exporting cookies into a fresh context — cookie
export breaks on rotation and puts credentials in places they do not belong.
Never type a password, and never accept one in chat; use the vault or ask the
user to complete the login in the window that opens.
