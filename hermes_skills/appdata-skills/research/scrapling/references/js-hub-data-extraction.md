# Extracting data from JS-hub pages

Recipe for a listing page that returns HTTP 200 but yields zero parsed items. Order matters: the cheapest source wins.

## 1. Rule out real content in the HTML

```python
soup = BeautifulSoup(r.text, "lxml")
len(soup.find_all("script", type="application/ld+json"))   # structured data?
len(soup.find_all("article"))                               # semantic cards?
```

Zero on both means the HTML is a shell; stop tuning selectors.

## 1b. Look for an open feed before scraping anything

Many city/event sites publish the same data as a feed, which beats both HTML and hand-rolled API calls (no selectors, no pagination logic, licensed reuse):

```
/feeds/events.json     /feeds/events.rss     /feeds/events.ics    /feeds/events.csv
/.well-known/api-catalog      /sitemap.xml      /llms.txt
```

Probe them with plain `requests` and a browser UA. A JSON feed often carries `count`, `windowDays`, `truncated` and `items`; read those fields before assuming you got everything -- `truncated: true` means the feed caps at `limit` and older items are outside the window. Respect the licence field (e.g. ODbL needs attribution).

## 2. Discover the JSON API from the app bundle

```python
import re, requests
js = requests.get(bundle_url, headers=UA).text
sorted(set(re.findall(r'"/api/[^"]+"', js)))
```

The bundle names its own endpoints (e.g. `/api/v2/events/`, `/api/v2/favourites/`). Cross-reference with the page's data-rendering code to see which query params it sends (`offset`, `ordering`, `date`, `limit` are common).

Probe without auth first:

```python
requests.get(API, params={"limit": 2}, headers={"User-Agent": UA, "Accept": "application/json"}).json()
```

If the response has `count` / `next` / `results`, you have a paginated public API -- prefer it permanently over HTML parsing (stable schema, no selector drift). Iterate by date or offset; stop when `results` is shorter than `limit`.

## 3. Parse escaped framework payloads

Next.js App Router inlines flight data as `self.__next_f.push([1, "..."])` strings. Event records appear as escaped JSON inside them, e.g. `\"events\":[{...}]`. Extract by bracket-walking the escaped text (never regex a nested array):

```python
def extract_escaped_array(html, key='\\"events\\":['):
    i = html.find(key)
    if i < 0:
        return []
    start, depth, j = i + len(key) - 1, 0, i + len(key) - 1
    while j < len(html):
        c = html[j]
        if c == "\\":
            j += 2
            continue
        if c == "[":
            depth += 1
        elif c == "]":
            depth -= 1
            if depth == 0:
                break
        j += 1
    real_json = json.loads('"' + html[start:j + 1] + '"')   # unescape once
    return json.loads(real_json)                            # then parse
```

`__NEXT_DATA__` (Pages Router) and Nuxt `__NUXT__` are plain JSON in a script tag -- `json.loads` directly.

## 4. Validate before trusting

- Assert a non-zero count and print a sample record's fields (title + date must both exist).
- Check the record keys against what the scraper needs (venue, price, coordinates may be absent from list payloads -- default them, do not fabricate).
- Re-run the scraper standalone (not the whole unified pipeline) so one slow source does not hide a fix.

## Pitfalls

- Detail pages are often the same JS shell: do not assume a per-event detail fetch will give JSON-LD.
- HTTP 202 with an empty body is a bot challenge, not a redirect -- switch to a stealth fetcher, do not parse it.
- Stablecoin/duplicate entries slip through naive filters; validate the id universe, not just the count.
- Recurring events repeat the SAME id once per occurrence in feed payloads: dedupe on `(id, start_time)`, not on id alone (collapses a season into one row) and not on title (merges distinct shows at different venues).
