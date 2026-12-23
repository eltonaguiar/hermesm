# Schedule frequency: measuring it, and changing a cron without breaking the step

The recurring questions are "what runs most?" and "can the frequency be reduced?". Both have honest answers only if
the method is stated, because the API cannot answer either one naively.

## 1. Ask and delivery are different measurements

| number | how to get it | what it means |
|---|---|---|
| **asked** runs/day | expand every `cron:` in `schedule:` arithmetically (per minute, per hour, day fields) | what was requested |
| **delivered** runs/24h | per-workflow `GET /actions/workflows/{file}/runs?per_page=100`, count `created_at >= now-24h` | what actually ran |

Quote both. A workflow asking 176/day and delivering 150 is a scheduling finding, not a rounding error — and delivery
is the number that costs runner minutes.

Cron expansion needs all five fields: `m,h,dom,mon,dow`, with `*/n` and `a-b/n` and comma lists. Honour `dom`/`dow`
when they are constrained, or weekly jobs are counted as daily ones.

## 2. API limits that corrupt a naive census

- **`GET /repos/{o}/{r}/actions/runs?created=>=…` stops at 1,000 results.** A busy repo exceeds that in a day, so a
  repo-wide 24h census is *not obtainable*. Say so; do not present a page-capped count as a total.
- **`GET /repos/{o}/{r}/actions/workflows` pages at 30 by default.** Concluding "workflow not registered" from page 1
  of a repo with hundreds of workflows is wrong — page it (`per_page=100&page=N`) until `total_count` is reached.
- **The per-workflow runs endpoint is exact** and is the right instrument for "how often does THIS run".
- **Page 1 is newest-first.** If you iterate a page and keep assigning `last = run["created_at"]`, you end up holding the
  *oldest* item and will misreport "latest run" by hours. Take `runs[0]` for newest.
- A `per_page` cap is not a delivery count: a workflow running 150/day cannot show more than 100 runs in one page.

## 3. Changing a cron: the `if:` guard drifts silently

A step gated on the literal cron string breaks the moment the cron changes:

```yaml
- name: Scan meme coins
  if: github.event.schedule == '6-59/10 * * * *' || inputs.action == 'scan'
```

Change `schedule:` to `7 * * * *` and leave that guard: the step **never runs on schedule again**, nothing fails, the
badge stays green, and the only symptom is the staleness the workflow exists to detect. This fails open.

- Change the cron and every `github.event.schedule == '…'` reference in the same edit.
- Then assert it mechanically: extract every `github.event.schedule == '…'` string and check it is a member of the
  `schedule:` list. Cheap, and it is the only thing that catches a half-edit.
- Treat "`if:` names a cron the file no longer schedules" as a P1 rule of its own — a permanently skipped step under a
  green badge. A rule with two pins (dangling fires, matching is silent) and zero repo findings is still worth keeping:
  it catches the edit before it ships.

## 4. Before planning a dispatch as validation, check the workflow's state

`GET /actions/workflows` returns a `state` per workflow. `disabled_manually` means `gh workflow run` fails with
`HTTP 422: Cannot trigger a 'workflow_dispatch' on a disabled workflow` — there is no dispatch path at all until someone
re-enables it in Actions settings.

Two consequences:

1. **You cannot claim end-to-end validation.** Say the fix is verified at step level (stub harness) and name what is
   missing. Never narrate a run that did not happen.
2. **Re-enabling is not a CI action when the workflow moves money or writes live tables.** If a dispatch would run
   `auto_place`/`settle`-style steps against production data, that is the owner's decision — do not enable it to obtain a
   run id. A scrapped-feature workflow with a commented-out cron is exactly this case.

## 5. Deciding which cadence to cut

Three measurements justify a throttle; preference does not:

1. **Served freshness is capped by something downstream.** If the deploy cron is hourly, sub-hourly scans produce data
   nobody can be served. This alone usually settles it.
2. **The finer cadence is not buying what it was added for.** A scan every 10 minutes whose payload still reports
   `data_freshness: CRITICAL` with a stale timestamp, and whose runs fail N% of the time on exactly that, is evidence the
   cadence is not the remedy — the producer is broken. Fewer probes report the same true failure; say the underlying
   defect is unfixed rather than implying the throttle repaired it.
3. **Output quality per run.** Signals per scan, win rate, average pnl. A feed producing a handful of losing signals over
   hundreds of scans does not need 144 attempts a day.

Keep the neighbouring crons staggered off the minutes you move into (the `:28`/`:29` jobs), or you trade a stampede for a
collision.

## 6. What the answer should look like

State asked/day, delivered/24h with the failure split, the cron string, and what the workflow produces — then the one
change made, its arithmetic (176 → 56 runs/day), the expected failure delta, and the run id that proved the workflow still
works. An unreviewed workflow is not a candidate: throttling something whose purpose and outputs you have not read is a
guess, and should be listed as the next item rather than acted on.
