# Adding a new caveated snapshot page to the evidence site

Use when asked to "find valid picks and update the pages" (or add any new data page) on
`eltonaguiar/antigravity_review_Nov192026`. The site's purpose is to NOT overclaim, so a new page is
a claim-discipline problem before it is an HTML problem.

## 1. Read the site's own claim rules first

`docs/FORWARD_CLAIM_RULES.md` is the governing text. It says an open paper leg is **not** an
observation, a test with `realized_n = 0` is a clock rather than a result, and the phrase
"forward validated" is **unsupported** while only open legs exist — the strongest defensible claim is
"forward monitored (paper)". Write the page to that standard or do not publish it.

Also check what the existing picks surfaces are: `docs/best_picks.json` is flagged historical
("HISTORICAL - contest votes, never re-stamped") and `docs/best-picks.html` renders it. Do **not**
append live picks to a historical artifact; give the snapshot its own page.

## 2. Use the source's own validity flags, not your own ranking

A live payload usually encodes its own gate. In the findtorontoevents `dashboard_data.json`,
`picks.active` rows carry `_gate_passed`, `_below_gate`, `_dup`, `_cross_feed_dup`, `_pick_lifecycle_id`
and `_smart_reject_reasons`. The correct filter is `_gate_passed is True` **plus** a TP/SL-side check
per direction — score alone is not validity, and in practice the highest-scored rows are exactly the
ones flagged `_below_gate=true`.

Two rules that make the page honest:

- **Publish the rejected rows too, with the reason.** They outrank the kept rows on score, and hiding
  them would let the table imply the top-scored picks were chosen on merit.
- **Quote the payload's own caveat string** (e.g. `_smart_reject_reasons: ["forward_validated=false"]`)
  rather than paraphrasing it.

## 3. Snapshot the provenance, not just the rows

Return, in the JSON twin beside the HTML: source URL, byte size at capture, `generated_utc` of the
capture, the exact selection rule in one sentence, the rejected list, and a `caveats[]` array. The page
prints the same things. A page that shows rows without a capture time is unfalsifiable a day later.

## 4. Know which gates a new page has to satisfy

`pages.yml` runs ~20 gates but it triggers **only on push to main** (`paths: docs/**`), so a pull
request does **not** exercise them — nothing tells you whether the page is shippable until it is on main.
Run the cheap ones locally in the clone before merging:

```bash
python tools/check_merged_page.py
python tools/render_status_gate.py --check
python PLAN/tools/check_ledger_integrity.py
python tools/publish_gate.py
```

All four exit 0 on a clean tree and none of them enumerate `docs/*.html`, so an extra page is not
rejected by them. Also know that the landing-page link-integrity step only walks
`docs/PROVEIT/index.html`, so a new top-level page does **not** need registering in a list — but every
relative link inside the new page must resolve.

Do not weaken or skip a gate to get a page out; if a gate genuinely blocks, the page is making a claim
the repo cannot support.

## 5. Verify the SERVED page, and the deploy run

After the merge, wait for the `pages.yml` run for your head sha and require `conclusion=success` — that
is the only evidence all gates passed with the page present. Then fetch the published URL and assert
both HTTP 200 and that the content contains expected tokens:

```bash
curl -s -o /tmp/p.html -w '%{http_code} %{size_download}' https://<pages-host>/<page>.html
```

The Pages host may be the `github.io` project URL or a custom domain from `docs/CNAME`; check for the
CNAME before assuming the github.io form.

## 6. Style

Match the existing dark theme variables (`--bg #0d1117`, `--card #161b22`, `--border #30363d`,
`--accent #58a6ff`, `--green #3fb950`, `--red #f85149`), put a red-bordered caveat banner above the
table, and end with a "what would change this page's claim" block. Derive TP/SL distance and R:R from
the payload's own prices and say that they were not re-priced.
