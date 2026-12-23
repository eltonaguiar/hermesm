---
name: retail-stock-check
description: "Find in-stock retail products; browser-validate."
version: 1.0.0
author: Hermes Agent
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [Shopping, Availability, Stock, Retail, Browser]
    related_skills: [product-price-monitor, browser-use]
---

# Retail Stock Check

Answer "is this product actually in stock" (online delivery and/or in-store pickup near a location) and report it truthfully in a form the user can act on.

## When to Use

- "Find me an in-stock X in <city>."
- "Is this console / GPU / phone available for pickup near me?"
- Refreshing a stock-tracker repo (a README of availability tables).

For recurring "alert me when the price drops" watches, use `product-price-monitor` instead.

## Hard rules (this user — apply every time)

1. **Browser-validate before you assert in stock.** Load the real product page in a real browser (`browser_exec`) and read `In Stock` / Add-to-cart / a concrete delivery date. An availability API or scraped HTML is a *lead*, never proof. The user's words: "no guess work, you must playwright validate."
2. **Report as exactly TWO tables**: one **Verified** (browser-checked) and one **Unverified / manual check** (the site blocks bots). Every row carries a **last-updated date/time, EST**.
3. **Bot-walled retailers are manual-check, not "sold out."** Put them in the Unverified table with the direct product/search URL — and a phone for local shops — so the user can finish the check. "If needs user to manually check then specify so, and give their website link."
4. **When asked to update a repo "as you go," write and commit the file immediately** with current findings, then keep enriching it in later commits. Never keep probing while the deliverable sits stale. Endless checking with no committed artifact is the single biggest trigger for user anger here.
5. **Publish to the tracker repo's `main`** (the user wants findings on GitHub, not only in chat).

## Procedure

1. **Enumerate current SKUs/variants.** Use the retailer's own search/JSON API or category page to get exact SKU + name + price. SKUs drift; never reuse an old one.
2. **Prefer per-store truth where it exists.** Some sites embed a store-by-store stock table (see reference). Reading that gives real pickup availability per branch.
3. **Browser-validate each candidate.** In `browser_exec`: `new_tab(url)` → `wait_for_load()` → `js(...)` to extract the availability block → `capture_screenshot()`. Dismiss cookie/ads overlays first (e.g. Amazon's "Continue Shopping").
4. **Classify, then build the two tables** with a timestamp on each row. Verified = you literally saw in-stock/add-to-cart/delivery in the browser. Unverified = blocked or not reached.
5. **Commit and verify** (see Publishing).

## Pitfalls

- **An availability API that reports "pickup: NotAvailable / locations: []" does NOT mean sold out in store.** Best Buy's API returns online-shipping status only and leaves the pickup array empty for every postal code and store id, even for trivially pickable items. Do not read that field as store stock.
- **`browser_exec` helpers are synchronous.** Call `new_tab(url)`, `wait_for_load()`, `page_info()`, `js(...)` directly — no `await`. Top-level `await` is a `SyntaxError`, and `await new_tab(...)` raises `'str' object can't be awaited`.
- **A fresh browser can still be fingerprinted.** With the real Chrome profile locked, the tool falls back to a clean browser that Akamai/Cloudflare still block — that is *manual-check*, not a dead end to keep hammering.
- **Marketplace sellers inflate prices.** A listing "In Stock" at $1,300 for a $1,000 console is a third-party seller; confirm the seller and price before recommending.
- **Don't trust `raw.githubusercontent.com` right after a push.** The CDN can serve the pre-push file for a while. Verify the committed blob with `gh api repos/<owner>/<repo>/contents/README.md --jq .content | base64 -d`.
- **A non-fast-forward push means someone/something committed first.** `git pull --no-rebase -X ours origin main` keeps your consolidated file over the remote's, then push again.
- **A parsed `0` is not proof of zero stock.** When you pair a store-name column with a quantity column, an unmapped or misaligned pair yields `0` *silently*. Validate the mapping against one store you know carries the item before reporting a list of zeros — otherwise a selector bug reads as a city-wide sellout. (A `shop-online-box` qty parse returned `0` for every sampled branch, which was the mapping, not the stock.)
- **Assert on parsed shape, not on a status code or a proxy for content.** A feed is live only if the `Content-Type`, the *element name*, and a count all check out: Atom uses `<entry>` and `application/atom+xml`, RSS uses `<item>`. A 200 with `text/html` is a page containing no listings; a 0 from counting the wrong element is the same false negative in a different costume. Before eliminating a source, confirm you tried its canonical URL — `/feed/forum/9` works where `/feeds/hot_deals/` returns a 202 challenge body.
- **Marketplace listing counts include wanted-ads and accessories.** A classifieds search for a console returns "Wanted" ads, controllers, and gift cards under the same query. Filter by a price band and an explicit `wanted|seeking|iso` exclusion before you report a count or a median.

## Publishing to a tracker repo

```bash
gh repo clone <owner>/<repo> <dir>   # empty repos clone fine
type README.md                        # write the consolidated tables
git add README.md && git -c user.name=... -c user.email=... commit -m "..."
git push origin main
```
If rejected: `git pull --no-rebase -X ours origin main && git push origin main`. Then confirm the live blob with the `gh api .../contents` decode above.

## Verification

- [ ] Each "in stock" claim was seen in a real browser, not inferred from an API.
- [ ] Two tables: Verified and Unverified; every row has an EST timestamp.
- [ ] Every blocked retailer lists a direct link (and phone where local).
- [ ] README pushed to `main` and the live blob was checked (not raw CDN cache).

## Reference

`references/canadian-retailers.md` — concrete endpoints, embedded stock-table selectors, and which Canadian retailers block bots.
