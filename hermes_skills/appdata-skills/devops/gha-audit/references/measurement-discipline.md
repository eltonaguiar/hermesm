# Measurement discipline for a workflow audit

Rules that changed conclusions in this audit. Each one exists because a plausible-looking number
survived right up until it was computed correctly.

## Frequency: minute totals are not concurrency

Summing `cron` minute fields across every workflow answers "how many workflows use minute :41",
not "how many start together". Those are different questions and the first one manufactures
alarm: 15 workflows at minute :41 and 31 in hour 06 sound like a stampede, while the real
simultaneity is zero, because the 15 sit in 15 different hours.

Compute exact slots instead - only crons with a numeric hour AND minute can collide:

```python
import collections, os, re
slots = collections.defaultdict(list)
for f in os.listdir(wfdir):
    for c in re.findall(r"cron:\s*['\"]([^'\"]+)['\"]", open(...).read()):
        p = c.split()
        if len(p) >= 5 and p[0].isdigit() and p[1].isdigit():
            slots[(int(p[1]), int(p[0]))].append(f)
print(sorted(((k, len(v)) for k, v in slots.items()), key=lambda kv: -kv[1])[:10])
```

Report the denominator with the result: "N of M crons are pinned to an exact hour+minute across S
slots, worst slot = K workflows". A worst slot of 1-2 means cron de-confliction is done and further
frequency reduction has **no cron-level win left** - the remaining lever is consumers of the output,
not the schedule. Say that explicitly rather than proposing a stagger that changes nothing.

## Non-scheduled workflows: rank by minutes, then read the trigger

The question "are these one-offs or are they costing something" is answered by joining trigger type
to the usage export, not by counting them. 108 non-scheduled workflows split as 52 dispatch, 24 PR,
10 push, 15 unknown, 4 workflow_run, 3 workflow_call - only the push/PR/workflow_run ones can cost
anything, and the top ten by minutes was ~6.5% of total estate minutes.

Before calling a high failure rate "flaky", read the failing runs' branches:

```
gh api "/repos/<o>/<r>/actions/workflows/<wf>/runs?status=failure&per_page=5" \
  --jq '[.workflow_runs[]|{at:.created_at[11:16],br:.head_branch,t:.display_title[0:50]}]'
```

A PR-triggered guard whose failures are all on `fix/*` branches is producing **true positives** on
other people's YAML (this audit's `workflow-lint` at 15.35% was exactly that), not noise. Conversely,
a high-run deploy on `workflow_run` is not necessarily waste either: check for a concurrency group,
an `if:` on the upstream conclusion, and a diff-gate step that skips when artifacts already match the
live copy before proposing to cut it. Both of those were already in place.

## A verdict distribution is not a review count

`GREEN_VERIFIED` means run success AND a real side effect AND no masked failure. A review whose stated
basis is "no failure marker in N log lines" satisfies none of those three: it cannot see a secret
literal, a skipped step, or a success that wrote nothing. When the published distribution and the
rubric-meeting review count disagree by an order of magnitude (402 vs 2), the distribution is the
claim and the review count is the evidence - quote the second, and treat the first as unverified.

## Search for an existing counter before building a gate

A new gate over data the repo already measures is a second number for one fact, and the two will
diverge. Grep the tool tree's docstrings for the measurement before writing anything:

```
search_files(pattern="quotes_log|meets_rubric|no failure marker", path=<corpus>/tools)
```

A `count_reviews.py`-style tool often documents the exact gap in its own rationale (how many
documents exist, how many cite a run id, how many quote a line, and which published figure is
therefore unsupported). When that exists, the missing work is a *decision* (reclassify N rows), not a
new checker - report it and stop. Drafting then deleting a redundant gate is the correct outcome and
costs less than shipping the duplicate.

## Verify drift live before reporting it

A page snapshot embedded in a prompt or a cached extract lags the deployed site by hours. Claiming
page-to-data drift from one is a false positive: three separate "drifts" that survived inspection of
the attached context were absent from the live HTML and from both committed data files.

```
# fetch the live page and the committed sources in the same breath
urllib.request.urlopen(Request("https://<site>/", headers={"User-Agent": "Mozilla/5.0"}))
raw.githubusercontent.com/<o>/<r>/main/...  # INDEX.json AND data/*.json
```

A drift claim needs all three: the live page's rendered numbers, the committed data, and the
generator that maps one to the other. Also search for a number before reporting it missing - a fixed
literal often survives only inside the comment explaining that it was fixed.
