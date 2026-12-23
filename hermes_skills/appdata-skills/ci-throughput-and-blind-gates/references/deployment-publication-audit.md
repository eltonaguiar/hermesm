# Deployment publication audit — recipe

For answering "is the page actually live", and for proving it with numbers instead of a green badge.
Companion to §14 of the skill.

Everything here needs only `curl` and `gh api`; no clone.

## 1. Enumerate the publishers

```bash
# every mechanism that can write to a Pages site / web host
rg -n "peaceiris/actions-gh-pages|publish_branch|publish_dir|upload-pages-artifact|deploy-pages|lftp|FTP-Deploy|ftp_upload" .github/workflows
```

Record a table before measuring anything:

| workflow | mechanism | writes | schedule |
|---|---|---|---|
| `live_tracker.yml` | `actions-gh-pages` → branch `gh-pages` | `./dashboard` (N top-level entries) | cron `24 * * * *` |
| `deploy-*.yml` | artifact + `deploy-pages` | `_site/` (incl. subdirs) | ~every 20 min |
| `audit-dashboard.yml` | FTP `ftp_upload()` | `/{SITE_ROOT}/audit` | hourly-ish |

Then read the Pages source of record — it decides who wins:

```bash
gh api repos/OWNER/REPO/pages --jq '{source:.source, build_type:.build_type, status:.status}'
```

`build_type: legacy` + `source.branch: gh-pages` means the **branch** is served; an artifact deploy is
transient. `build_type: workflow` means the reverse. If two workflows assume different winners, that is
the defect.

## 2. Measure the visible window and the duty cycle

Sort **ascending** on both lists before pairing — GitHub returns newest-first and the naive pairing takes
the wrong neighbour (it produced a 290 % "duty cycle" once).

```python
import datetime as dt

def d(s): return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))

deploys = sorted(d(r["created_at"]) for r in artifact_runs)   # the rival publisher
gitref  = sorted(d(c["commit"]["author"]["date"]) for c in branch_commits)

windows = [(min(b for b in gitref if b > t) - t).total_seconds() / 60 for t in deploys]
print(windows, "median", statistics.median(windows), "duty %", 100 * statistics.median(windows) / 60)
```

Interpretation: the median window over the rival's period is the **duty cycle** — the share of time the
artifact-published URLs are actually reachable. In the measured case, windows alternated 12–32 min against
a 60-min branch cycle → **38 %**. Anything below ~90 % means "the site is live" is false most of the time.

Also record both cadences (they jitter): artifact deploys alternated 19–22 / 38–42 min, branch pushes
59.7 min median. A cadence assumption is what makes a prediction fail.

## 3. Prove reachability per host, not per assumption

Build the list from the workflows themselves — `SITE_ROOT` literals, FTP host secrets, the Pages `html_url`
— and probe every one, including mirrors.

```bash
for h in https://example.ca https://www.example.ca https://other.net \
         https://owner.github.io/repo ; do
  for p in / /audit/ /strategies.html /hub/ ; do
    printf '%s%-18s ' "$h" "$p"
    curl -sS -o /dev/null -w '%{http_code} %{size_download}\n' -L --max-time 25 "$h$p"
  done
done
```

Read the result as a matrix, and name the authoritative host in the artifact. Warning signs of probing the
wrong target: every path 404s with an identical body size (a custom 404), or `/` is a small page whose
title names a different product than the one under audit — a `docs/`-less Pages mirror serves only the few
files its own publisher writes.

## 4. A repo file is not a published page

```bash
ls -l docs/<area>/page.html           # exists?
rg -l "docs/<area>|/<area>/" .github/workflows   # who uploads it?
gh api repos/OWNER/REPO/commits?path=docs/<area>/page.html --jq '.[0].commit.author.date'  # still regenerating?
```

If the file is large, freshly committed, and **no uploader references its directory**, the page is
published nowhere — and no job will ever fail, because no job owns it. Say that in one line: *regenerated
hourly, committed, published nowhere*.

## 5. Verification placement

| placement | what it can prove |
|---|---|
| inside the publishing job, seconds later | the artefact was served at that instant |
| separate job ~15 min after the deploy | whether the URL survived a rival publish |
| scheduled sweep that probes every published path | drift and disappearance over days |

Only the second and third catch a collision. Put the URL list in one place (a manifest with an owner per
prefix) so a workflow writing outside its prefix fails loudly.

## 6. File the finding with the duty cycle, not the anecdote

Severity follows from the number: `38 % uptime on every artifact-published page` outranks "a deploy looked
flaky". Carry four facts — publishers and their mechanisms, the Pages source of record, the measured duty
cycle, and which host is authoritative — so the fix (one publisher, or a superset branch tree) is obvious
without re-deriving anything.
