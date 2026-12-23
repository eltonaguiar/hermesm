# Canadian retailer stock-check notes

Concrete, reusable facts for checking consumer-electronics stock in Canada. Endpoints and DOM selectors change; re-verify before trusting.

## Best Buy Canada (bestbuy.ca)

- **Blocked to automated browsers.** Akamai returns an `Access Denied` page (title contains a horse emoji) even to a real Chrome via Playwright. Treat as manual-check unless you can reach it another way.
- **Availability = online shipping only** (does NOT prove store pickup):

  ```
  GET https://www.bestbuy.ca/ecomm-api/availability/products
        ?accept=application%2Fvnd.bestbuy.standardproduct.v1%2Bjson
        &accept-language=en-CA&skus=<SKU>&postalCode=<A1A1A1>
  ```
  Read `availabilities[0].shipping.status` (`InStock` / `SoldOutOnline`) and `.quantityRemaining`.
  `availabilities[0].pickup.locations` is empty and `pickup.status` is `NotAvailable`/`OnlineOnly` for **every** postal code and store id — this is a known limitation, not evidence of store stock.

- **SKU discovery:**

  ```
  GET https://www.bestbuy.ca/api/v2/json/search?query=<q>&lang=en-CA&pageSize=40
  ```
  Use `products[].sku`, `.name`, `.salePrice`, `.productUrl`. Some `ecomm-api/.../typeahead` endpoints hang (30s x3 retries) — prefer this one.

- Category/product pages (`/en-ca/category/...`, `/en-ca/product/...`) return **403** to bots.

## Canada Computers (canadacomputers.com)

- Accessible to both `browser_exec` and scrapling `Fetcher`.
- **Search:** `https://www.canadacomputers.com/en/search?controller=search&s=<q>` (product links carry `?keyword=`).
- **Per-store stock is embedded in the product HTML** (no JS needed): each store row is
  `<span class="col-3">STORE NAME</span>` followed by `<span class="ml-2 shop-online-box">QTY</span>`.
  An an "Online" quantity box sits near the "Stock Availability" modal header.
  Parse: pair the `col-3` text with the sibling `shop-online-box` number; `0` = out of stock.
- **Toronto Downtown = 312 Yonge Street, Toronto, ON M5B 1R4** (its only truly downtown branch).

## Amazon.ca

- Accessible to Playwright. The header shows `Delivering to <city> <postal>` — set the postal to the target city first so delivery dates are real.
- On a `/dp/<ASIN>` page, dismiss the interest-based-ads overlay by clicking a button matching `/Continue Shopping/i`, then read:
  - `#productTitle`
  - `.a-price .a-offscreen` (price)
  - `#availability` — `In Stock` / `Only N left in stock.`
  - `#add-to-cart-button` presence
  - `#mir-layout-DELIVERY_BLOCK` / `#deliveryBlockMessage` (delivery date)
- Marketplace sellers list consoles well above MSRP ($1,299 vs $999) — confirm seller + price.

## Kijiji (kijiji.ca) — structured JSON in the page, no API key

- **The search page ships its data as Next.js JSON.** `GET https://www.kijiji.ca/b-video-games/...` is
  reachable without a key; parse the `__NEXT_DATA__` script tag and walk to the listing array rather
  than scraping cards. Cards are virtualised, so DOM scraping under-counts while the JSON is complete.
- **Prices are integer cents.** A `price` of `45000` is **$450.00**, not $45,000. Divide by 100 before
  any comparison, median, or "below market" claim — a missed divide produced a 100×-wrong median that
  made every listing look like a bargain.
- **Filter wanted-ads and accessories.** The result set mixes "Wanted" ads, controllers, and currency
  cards under a console query. Drop `wanted|seeking|iso` titles and anything outside a sane price band
  before reporting counts.
- **Comparison baseline:** compute the median of *in-stock new* retail pricing for the same SKU and
  flag any listing below ~60% of it as likely bait or a parts-only unit.

## RedFlagDeals (forums.redflagdeals.com) — Atom, not RSS

```
GET https://forums.redflagdeals.com/feed/forum/9      (forum 9 = Hot Deals)
```
HTTP 200, `Content-Type: application/atom+xml`, ~24 KB, ~15 `<entry>` elements. Useful as a deal/price
signal feed for consoles and GPUs. **The `/feeds/hot_deals/`, `/feed/`, `/deals/feed/` paths are dead**
or return HTTP 202 with a ~3 KB challenge body — those are the wrong paths, not a blocked site. Count
`<entry>`, not `<item>`.

## Bot walls

- **Walmart.ca** — HTTP `Forbidden` bot block.
- **Staples, EB Games, Memory Express** — Cloudflare `Just a moment...`; the Turnstile checkbox is inside an iframe and coordinate clicks rarely clear it.
- **gamestop.ca** does not resolve (NXDOMAIN); EB Games Canada lives at **ebgames.ca**.

## Local Toronto video-game shops (phone verification)

- Gamerama — 2470 Yonge St — 416-487-8802
- Queen East Appliance Centre — 1180 Queen St E — 416-463-6551
- ReserveRoom.ca — +1 647-809-5721
- Buy & Sell Kings — 2852 Danforth Ave — 647-348-1763
