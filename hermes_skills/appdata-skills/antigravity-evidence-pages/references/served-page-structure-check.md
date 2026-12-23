# Served-page structure check (strategies_merged.html and siblings)

Use when asked to validate the DEPLOYED page (github.io), not the local checkout — local can differ from live.

## Recipe

```python
import urllib.request, re, json, time, os
URL = "https://eltonaguiar.github.io/antigravity_review_Nov192026/strategies_merged.html"
req = urllib.request.Request(URL, headers={"User-Agent": "Mozilla/5.0"})
with urllib.request.urlopen(req, timeout=45) as resp:
    html = resp.read().decode("utf-8", errors="replace")
    status = resp.status
```

Invariants to report:
- `tab_buttons` = `<button[^>]*data-tab=...>`; `unique_tabs`; `panes` = `id="f-..."`.
- iframe balance: `<iframe` vs `</iframe>` counts.
- aria-controls: every value must resolve to an id on the page (see pitfall below).
- data-src: every target must exist locally under `docs/` (strip query/fragment; skip http URLs).
- structural: DOCTYPE, closing `</html>`, div/section/table open-vs-close balance.

Write results to `docs/review_<YYYY-MM-DD>/live_structure.json` with fields checked_utc, http_status,
bytes, counts, and the per-check verdicts. Verify the artifact parses before reporting.

## Pitfalls

- **aria-controls must be validated against ALL ids on the page, not just the `f-*` pane ids.**
  A validator that builds its target set only from `id="f-..."` will report a false dangling control:
  the Legend toggle's `aria-controls="status-legend"` correctly targets `<details id="status-legend">`.
  Collect the full id set (`re.findall(r'id=["\']([^"\']+)["\']', html)`) and diff against that.
  One such false positive made a whole kanban task ("fix dangling aria-controls") out of nothing.
- Fetch the SERVED page; the local file and the deployed bytes can differ after a deploy/regress.
  The structural check answers "what is live", so it must run against the github.io URL.
- Report counts, not just OK/FAIL: tab count, pane count, iframe balance, aria-controls total vs
  missing, data-src total vs missing targets — these numbers are what a follow-up fix task consumes.
