# Reading X / Twitter posts without an API key

Use when the user asks what is circulating on X and x.com itself is walled
(403, login interstitial) or an authenticated scraper is unavailable.

## Why the HTML surface is useless

- `x.com/<user>/status/<id>` and `x.com/search?q=...` return 403 to plain HTTP
  clients and to a driven browser without a logged-in session.
- The free X API tier is write-only (no search, no reads except the caller's
  own profile); read access starts at a paid tier.
- Cookie-auth scrapers (Scweet and friends) authenticate by replaying the
  logged-in session's `auth_token`. Installed, `Scweet()` with no credentials
  raises `AccountPoolExhausted (total=0)` — it needs a real session, not a key.

**Credential rule:** never ask the user to paste an `auth_token` (or any
session cookie) into chat, and never lift it out of a browser profile on your
own initiative. Tell them to put it in a local file or env var themselves; if
they decline or cannot, the syndication route below still answers the question.

## What works: the public syndication endpoint

```
https://cdn.syndication.twimg.com/tweet-result?id=<STATUS_ID>&lang=en&token=a
```

- No key, no cookies, no signup. `token` is ignored — any value works.
- Returns JSON: `text`, `user.screen_name`, `user.name`, `created_at`,
  `favorite_count`, media metadata.
- Non-existent / deleted / protected posts return an error object or non-200;
  swallow per-ID and keep going.
- It returns ONE post body only: no thread, no replies, no timeline, no search.
  Long-form `/user/article/<id>` URLs are a different surface the endpoint does
  not serve — recover those through a search-engine snippet or the author's
  timeline, not by guessing at IDs.

## Procedure

1. **Harvest status IDs** with a search engine using `site:x.com` plus the
   topic, and run several phrasings (`.site:x.com free tier LLM`, `site:x.com
   "free tokens" API no credit card`, and one query per product name). Search
   results also return ready-extracted X article/thread text — often enough on
   its own for author, date and gist.
2. **Hydrate in one batch** rather than one call per ID:

```python
import json, urllib.request
ids = ["2119394013010649440", "2071735771124400128"]
posts = []
for i in ids:
    u = f"https://cdn.syndication.twimg.com/tweet-result?id={i}&lang=en&token=a"
    try:
        d = json.load(urllib.request.urlopen(
            urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=25))
        posts.append({"id": i, "user": d.get("user", {}).get("screen_name"),
                      "date": d.get("created_at"), "likes": d.get("favorite_count"),
                      "text": d.get("text", "")})
    except Exception as e:
        print("ERR", i, type(e).__name__)
json.dump(posts, open("x_posts.json", "w", encoding="utf-8"), indent=1)
```

3. **Rank and filter in code**, not while reading: sort by likes/date, then
   read only the top slice. Append each batch to a JSONL file in the workspace
   so a timeout does not lose earlier IDs.
4. **Treat every claim as a lead.** Post text is marketing. Before repeating a
   number (free tokens, price, "unlimited"), confirm it on the provider's own
   pricing / rate-limit / signup page — see the offer-verification reference in
   the `ai-model-benchmark` skill. Report the ones that failed verification in
   a separate "claims that did not survive" section; that section is usually
   the most valuable part of the answer.

## Pitfalls

- **Do not quote a tweet as evidence of availability.** The same claim gets
  reposted for months after the offer changes; hydration gives you the date,
  so check it against the offer's own docs before presenting it as current.
- **Engagement is not accuracy.** High-like posts are frequently the least
  verified; the lower-engagement hands-on "I tested it, here is the catch"
  posts are where the real gate (SMS/phone KYC, hidden RPM cap, card required)
  shows up. Search for those explicitly.
- **Threads and quote-tweets lose context** in syndication. If a post is a
  reply whose meaning depends on its parent, say so instead of paraphrasing a
  fragment.
