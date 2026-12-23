# Auditing a published artifact (JSON payload / data bundle)

Goal: catch defects that a green run cannot reveal — stale data, misleading field names, non-unique keys,
and size claims that were never true.

## 1. Fetch and measure it the way a client does

```bash
URL=https://example.com/audit/data/dashboard_data.json

# what a browser actually pays
curl -sS -H 'Accept-Encoding: gzip' -o NUL -w 'code=%{http_code} size=%{size_download}\n' "$URL"

# headers worth reading
curl -sSI -H 'Accept-Encoding: gzip' "$URL" | grep -iE 'content-length|content-encoding|last-modified|cache-control'

# for analysis, save the decompressed body
curl -sS --max-time 120 -o /tmp/payload.json "$URL"
```

Pitfalls:
- **`-o /dev/null` under Git-bash on Windows** creates a literal file and can report `size=0` for a
  28 MB payload. Use `-o NUL`.
- Always send `Accept-Encoding: gzip` before judging size. A 28.8 MB JSON that gzips to 1.27 MB is not a
  performance defect; claiming it is makes the whole report untrustworthy.
- `Last-Modified` is the server's upload time, `generated_at` inside the body is the producer's run time.
  A large gap between them means the deploy pipeline, not the generator, is the slow part.

## 2. Read the metadata block first

Most of these payloads carry a `metadata` / `summary` object: `generated_at`, `repo_sha`,
`last_code_change_at`, `payload_lag_seconds`, counts. Use it to answer "is this run's data the current
code's data" before looking at any of the rows.

## 3. Find where the bytes are

```python
import json
sizes = []
for k, v in d.items():
    if isinstance(v, list):
        sizes.append((len(v), k, len(json.dumps(v))))
    elif isinstance(v, dict):
        for k2, v2 in v.items():
            if isinstance(v2, list):
                sizes.append((len(v2), f"{k}.{k2}", len(json.dumps(v2))))
sizes.sort(key=lambda x: x[2], reverse=True)
```

Two arrays holding ~87% of the payload is the normal shape; name them in the report instead of quoting the total.

## 4. Challenge the field names

```python
import collections
collections.Counter(str(r.get('status')).lower() for r in rows).most_common()
```

A field called `active*` / `open*` / `pending*` is a claim, not a fact. Expired/closed rows inside it mean every
consumer that trusts the name is wrong. Same for `recent*`: check the actual date span rather than assuming a window.

## 5. Check key uniqueness before trusting any join

```python
from collections import Counter
ids = [r.get('id') for r in rows]
dup = [k for k, n in Counter(ids).items() if n > 1 and k]
identical = sum(1 for k in dup if len({json.dumps(r, sort_keys=True) for r in rows if r.get('id') == k}) == 1)
print(f"{len(rows)} rows / {len(set(ids))} ids / {len(dup)} duplicated ids / {identical} byte-identical")
```

- Mostly-**different** rows sharing an id = a lifecycle key (e.g. trader+symbol+time spanning two systems), not a
  row key. Defensible, but a consumer that dedupes on it drops the partner row — report it as a linkage hazard and
  recommend a separate `row_id`.
- Byte-identical duplicates = a real duplicate-emission bug in the generator.

## 6. Verdict table

| Observation | Verdict |
|---|---|
| `generated_at` older than a few cron intervals | writer/reader are different stores — trace both endpoints |
| field name contradicts its status distribution | misleading contract; report, do not "fix" the payload unilaterally |
| duplicated ids, mostly non-identical | linkage hazard; propose a distinct row id |
| byte-identical duplicate rows | generator bug, safe to dedupe |
| raw size large but gzip small | not a defect; record the gzip number so it is not re-raised |
| array carries months of expired history | cap by window or split the field |

Payload schema changes touch live dashboards: get numbers first, and when the cap is actually in scope use
section 7 rather than editing the generator freehand.

## 7. If the cap is in scope: bound the field, keep its intent

An over-wide diagnostic field usually has a **deliberate reason** for being wide. Read the dated comment above
the code that builds it before moving or trimming anything — a snapshot taken *before* a filter is often
intentional ("so the pre-gate pool stays visible"), and relocating the snapshot silently removes that purpose.
The fix is a bound on the existing snapshot, not a relocation.

Recipe that worked:

1. **Locate the capture, not just the assembly.** The payload assignment is usually far from where the list is
   snapshotted; grep both, then read the comment block at each.
2. **Window only the terminal rows.** Non-terminal rows stay at any age (that is the diagnostic value); rows
   whose status is terminal (`expired/closed/tp_hit/sl_hit/won/lost/cancelled/canceled`, matched
   case-insensitively on a lowercased `.strip()`) survive only inside the window.
3. **Keep rows with no parseable date.** Dropping them silently hides picks — worse than carrying one stale row.
   Try `timestamp` / `entry_time` / `created_at` / `closed_at` / `detected_at`; treat `Z` as `+00:00` and
   assume UTC for a naive value.
4. **Default the window, allow an env override, and fall back safely.** A non-numeric or `<= 0` override must
   fall back to the default rather than crash or disable the cap.
5. **Pick the window from measured outcome, not guesswork.** Compute kept/dropped at several candidate windows
   against the real payload and read the surviving status distribution; a window that drops recently-expired
   rows too removes the diagnostics the field exists for.
6. **Wire it at the assembly site** and prove it there, not in a scratch script: import the shipped function and
   run it over the downloaded payload — `before / after / dropped` plus the post-filter status counter.
7. **Test the guard directly with a fixed `now`.** Inject `now` so the cases are deterministic: old terminal
   dropped, recent terminal kept, open kept at any age, undated kept, empty/non-dict preserved, every terminal
   status case-insensitive, explicit override, env valid/invalid/unset, default value. Then run the existing
   payload/dashboard suites and report the pass/skip counts as they come.

### Splitting a two-defect issue

When one issue reports both an over-wide field and a non-unique `id`, fix them separately and say why. The wide
field is a local presentation change; changing `id` alters the key the UI uses to track a row and can silently
merge or drop rows for every consumer. Ship the behaviour-free half, and leave the key change open with the
consumer audit named as the prerequisite — a silent key change is the same class of defect as the one being fixed.
