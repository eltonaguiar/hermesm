# Job Bank: dated harvest + body verification

Job Bank is the only public source in this stack that publishes an **absolute** posting date per
listing, which is what a merge needs (an undated row is dropped, never backfilled). Its search is
fuzzy, so the harvest is two passes: collect, then verify each body.

## Pass 1 — collect (dated, paginated)

```
https://www.jobbank.gc.ca/jobsearch/jobsearch?searchstring=<q>&sort=D&page=<N>
```

`sort=D` is date-posted. Desktop UA + `Accept-Language: en-CA`. 25 results per page; stop when a page
returns zero `<article>`. Cards:

```python
ART = re.compile(r'<article id="article-(\d+)".*?</article>', re.S)
```

Per article: `span.noctitle` (title), `li.date` (`"November 25, 2026"` — absolute, parse with
`%B %d, %Y`), `li.business`, `li.location`, `span.new` (freshness flag). Posting URL is
`https://www.jobbank.gc.ca/jobsearch/jobposting/<id>`.

`ITSM administrator` and other broad phrases page out to 4x25 unrelated rows; budget pages by how much
noise the query returns.

## Pass 2 — verify the body (this is the gate, not the title)

Fetch each posting and slice the description — counting mentions over the whole document inflates them
with nav/footer boilerplate (that is how a purchasing officer scored as a Salesforce hit):

```python
i = html.find('class="job-posting-detail')
if i > 0:
    html = html[i:]
    for cut in ('Report a problem', 'Similar job', 'Similar Job', 'job-matching'):
        j = html.find(cut)
        if 0 < j < 60000:
            html = html[:j]
text = re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', html)))
```

Score `sn = text.count('servicenow') + text.count('service now')`, `sf = text.count('salesforce')`, and
derive `role_kind` from the title (`developer|administrator|admin|architect|consultant|analyst|specialist|engineer`).

Thresholds that held on 226 dated rows:

| evidence | verdict |
|---|---|
| SN >= 3 in the description **and** a build/admin/consulting role | keep — inspect the snippet |
| SN == 2 with a generic title (`buyer`, `LAN administrator`) | incidental mention, drop |
| SF 2+ in a sales / marketing / purchasing / administrative posting | CRM **user**, not a platform role — drop |
| title names the platform but body does not | drop (partner/sales titles name products too) |

Leaving out the title gate is deliberate: real rows arrived as "architect", "business consultant",
"programmer analyst" x2, and their bodies were explicit ServiceNow work (platform ownership, CSA+CAD
certifications, ITOM/CMDB/CSAM consulting). A title-only rule loses those.

## Merge contract

Build candidate dicts from the verified rows — the single-writer merger reads these keys, and the two
common mistakes are silent drops:

| key | value | note |
|---|---|---|
| `posted` | `YYYY-MM-DD` | **not** `postedDate` — the merger regexes `^\d{4}-\d{2}-\d{2}` and counts anything else as undated |
| `id` | Job Bank numeric id | merger prefixes `source:` |
| `source` | `jobbank` | |
| `family` | `servicenow` / `salesforce` | becomes `tags`; an empty value skips the family filter |
| `title`,`company`,`location`,`url` | verbatim | a missing one counts as malformed |

Location arrives as `Toronto (ON)` — convert to `Toronto, ON`. Then dry-run the merger and read
`incoming / duplicates / undated-dropped / off-family / NEW` before `--apply`; at saturation expect
~half to be duplicates on title+company.

## Landing the push

- **Never pipe `git push` and trust the chain.** `git push … | tail -3 && echo PUSHED` prints `PUSHED`
  when the push was *rejected* — the pipe's exit status is `tail`'s. Run the push un-piped, or confirm the
  ref moved (`git log -1 origin/main`) and re-check the remote ref afterwards.
- **A non-fast-forward push means the hourly scan committed while you worked.** Rebase, then resolve the
  six generated files by taking upstream wholesale — `git checkout origin/main -- jobs.json public/...`
  — and **re-run the merger + `build_site.py` on that base** so your rows survive. Hand-merging
  `jobs.json` is how rows vanish; the merger is idempotent on the duplicates it finds.
- Verify after the deploy: live `jobs-data.json` count, and each new **company + title** present in it
  (URL presence is unreliable — mirror collapse can drop a twin URL while the role still renders).
